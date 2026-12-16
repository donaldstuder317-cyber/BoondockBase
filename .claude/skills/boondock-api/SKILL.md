---
name: boondock-api
description: Conventions for building BoondockBase Django REST Framework models, serializers, ownership-protected views, and Redis-cached external API helpers.
---

# BoondockBase API Development Conventions

## URL & REST Structure
- Use plural resource nouns under `/api/`:
  - Auth: `/api/auth/register/`, `/api/auth/login/`, `/api/auth/logout/`, `/api/auth/profile/`
  - Basecamps: `/api/basecamps/`, `/api/basecamps/<int:id>/`
  - Loadout Items: `/api/basecamps/<int:basecamp_id>/items/`, `/api/items/<int:id>/`
  - External Scout APIs: `/api/scout/conditions/`, `/api/scout/land-check/`, `/api/scout/discover/`

## Ownership & Permissions
- Every `Basecamp`, `LoadoutItem`, and `/api/auth/profile/` endpoint MUST enforce `IsAuthenticated`.
- Always filter list querysets by `user=request.user` (or `basecamp__user=request.user` for `LoadoutItem`).
- Enforce object-level `IsOwner` permissions so users receive `403` or `404` when attempting to access another user's records.

## External APIs & Redis Caching
- All external calls (Open-Meteo, USGS PAD-US, OSM Nominatim/Overpass) run server-side in `scout/services.py` using `requests` with explicit timeouts.
- Send the `APP_USER_AGENT` env var in the `User-Agent` header for all OpenStreetMap requests.
- Use consistent Redis cache keys via `django.core.cache`:
  - Weather & elevation: `conditions:<lat>:<lon>` (TTL: 3600s)
  - Land ownership: `land:<lat>:<lon>` (TTL: 86400s)
  - Geocoding: `geocode:<normalized_query>` (TTL: 86400s)
  - Nearby dispersed sites: `discover:<lat>:<lon>` (TTL: 43200s)

  
## Authentication (HttpOnly Cookie JWT)
- Tokens are issued ONLY as HttpOnly cookies (`boondock_access` on `/`, `boondock_refresh` on `/api/auth/`) via `users.cookies.set_auth_cookies()`. Never return tokens in a JSON body and never store them in `localStorage`.
- `users.authentication.CookieJWTAuthentication` is the default DRF authentication class and enforces CSRF on unsafe methods. The frontend sends `X-CSRFToken` (from the `csrftoken` cookie set by `GET /api/auth/csrf/`) with `withCredentials: true`.
- `DEFAULT_PERMISSION_CLASSES` is `IsAuthenticated`; public endpoints must opt out explicitly with `permission_classes = [AllowAny]` (and `authentication_classes = []` when they take no cookie).
- `AUTH_COOKIE_SECURE` follows `not DEBUG`. `localStorage` is allowed only for non-sensitive public API caches and UI preferences.



## Sessions: Login, Refresh, Logout
- `POST /api/auth/login/` takes `{identifier, password}` (email OR username, case-insensitive). Failure is always `401 {"detail": "Invalid email or password"}`, never revealing which part was wrong. Return the 401 `Response` directly; raising `AuthenticationFailed` in a view with `authentication_classes = []` becomes a 403.
- `POST /api/auth/refresh/` rotates: blacklist the old refresh token, issue a new pair via `set_auth_cookies()`. On any token failure, clear cookies and return 401.
- `POST /api/auth/logout/` is `AllowAny` (must work with an expired access token), calls `enforce_csrf(request)`, blacklists the refresh cookie if valid, clears cookies via `clear_auth_cookies()`, and returns 204.
- Any view that authenticates by cookie but uses `authentication_classes = []` MUST call `users.authentication.enforce_csrf(request)` itself.
- `/api/auth/profile/` supports GET and PATCH only, always operating on `request.user` (no id in the URL). Writable fields are whitelisted in `ProfileUpdateSerializer`.
- Frontend: all calls go through `src/api/client.js`, whose interceptor refreshes once on 401 (single in-flight promise) and replays the request. Never hand-roll token handling in components.


## Basecamps & Location Services
- `scout/services.py` is the ONLY place that calls Nominatim, Open-Meteo and USGS PAD-US. Every call uses `requests` with `TIMEOUT`, the `APP_USER_AGENT` header for OSM, and the Redis cache. Add new outside calls there, never in views or serializers.
- Cache keys round coordinates to 4 decimals: `geocode:<normalized query>` (24h), `land:<lat>:<lon>` (24h), `elevation:<lat>:<lon>` (30 days). A failed lookup is NEVER cached.
- Failures degrade, they don't crash: elevation returns `None`, land status returns `"unavailable"`; neither blocks saving a basecamp. Geocoding failures raise `ExternalServiceError` (503) or `LocationNotFound` (400 on the field / 404 on `locate`).
- Land status values: `public_blm`, `public_usfs`, `restricted`, `unverified`, `unavailable`. PAD-US knows only protected public land, so `unverified` means "not found on public land", never "confirmed private".
- The SERVER decides `elevation_ft`, `land_status` and `user` on a Basecamp: they are read-only/absent in `BasecampSerializer`. Never trust client-sent values for them.
- `BasecampViewSet` filters by `request.user`; other users' rows return 404. Every scout endpoint uses `ScopedRateThrottle` with scope `scout`.
- Tests mock `scout.services.requests.get` (or the names imported into `scout.views` / `basecamps.serializers`); tests must never call the real APIs. Call `cache.clear()` in `setUp`.
- Frontend: look up locations on blur/Enter, never per keystroke (Nominatim policy).


## Weather, Filters & Basecamp Screens
- Weather comes ONLY from `scout/services.get_conditions()` (Open-Meteo, °F / mph / inches, `timezone=auto`), cached as `conditions:<lat>:<lon>` with 2 decimals for 1 hour, and exposed at `GET /api/scout/conditions/` (throttle scope `scout_conditions`). Failures raise `ExternalServiceError` (503 "Weather temporarily unavailable — refresh to retry") and are never cached.
- The advisory is computed on the SERVER by `compute_advisory()` from the ROUNDED values shown to the user: gust_mph >= 30 or low_f <= 32 (inclusive). The frontend only words it. Never re-implement the thresholds in React.
- Forecast dates are plain `YYYY-MM-DD` strings in the camp's own time zone; format them with `utils/dates.weekday()` (noon trick), never `new Date("YYYY-MM-DD")`.
- `GET /api/basecamps/` filters are validated by `BasecampFilterSerializer`: `vehicle_clearance`, `land_status` (`public` = BLM or USFS, or an exact status), `min_signal` 0-4. Invalid values are a 400. Filters run AFTER the `user=request.user` filter, apply only to `list`, and unknown params are ignored.
- `gear_packed_count` / `gear_total_count` are placeholders returning 0 until Phase 5.
- Frontend patterns: data hooks derive "loading" by comparing a stored result key with the current request key (no synchronous `setState` in effects) and abort stale requests; one-time toasts travel through router state via `useRouterToast`; pages with the bottom nav live under the `AppShell` layout route, form pages do not; destructive actions use `ConfirmDeleteModal` (native `<dialog>`, Cancel focused first).
- Edit mode sends only the fields that changed (PATCH); the server re-geocodes only when `location_query` or the coordinates change. A 404 or 403 on a basecamp page redirects to `/basecamps` with a "Basecamp not found" toast.


## Gear Loadouts
- `LoadoutItem` belongs to a `Basecamp` (`related_name="items"`, `on_delete=CASCADE`). Fields: `item_name` (<= 100), `quantity` (1-99, also a DB check constraint), `category` (`water_food`, `power`, `recovery`, `shelter`), `is_packed`. Ordered by creation.
- Endpoints: `GET/POST /api/basecamps/<id>/items/` and `GET/PUT/PATCH/DELETE /api/items/<id>/`. The basecamp comes from the URL (looked up THROUGH `request.user`, so another user's id is a 404); `basecamp` is read-only on the serializer and an item can never be moved. Detail views filter by `basecamp__user=request.user`.
- Limits: 100 items per basecamp, checked inside `transaction.atomic()` after `select_for_update()` on the Basecamp row; item writes use throttle scope `loadout_write` (120/min), reads are not throttled. Cap errors arrive as `non_field_errors`.
- `?category=` on the item list is validated by `ItemFilterSerializer` (invalid value = 400).
- Gear counts: `BasecampViewSet.get_queryset()` annotates `gear_total` / `gear_packed` so a list is ONE query; the serializer falls back to counting only when the annotation is absent. Profile `gear_item_count` counts items across the user's basecamps. Never count per basecamp in a loop (N+1); the guard test compares query counts.
- Error messages are part of the contract: "Enter a gear item name", "Quantity must be at least 1", "Quantity can be at most 99", "Enter a whole number".
- Frontend: `useLoadout` owns all item state. Check-off is optimistic with ONE in-flight PATCH per item and rollback to the last server-confirmed value on failure; add/edit/remove wait for the server. Progress (`packed` / `total`) is derived from the item list, never stored. Category tabs filter in the browser; they never change the progress numbers.
- Gear screens live under the `AppShell` layout route (`/gear`, `/basecamps/:id/loadout`); the Gear tab is active on both. Use `Modal` (native `<dialog>`) for forms and render the form only while the modal is open.



