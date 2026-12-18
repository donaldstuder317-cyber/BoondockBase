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



## Scout: Discover & Save
- Campsite discovery lives ONLY in `scout/services.py`: `discover()` = `coordinates_for()` -> `discover_sites()` (Overpass) -> `_nearest()` (30 nearest, distance computed per request) -> `get_elevations_ft()` (ONE batched Open-Meteo call) -> `_classify_sites()` (PAD-US land status for every site in a thread pool, 6 workers, 12 s deadline). No user text ever goes into an Overpass query; only rounded numeric coordinates do.
- Overpass is unreliable. `_fetch_overpass()` rejects anything that isn't a JSON object with an `elements` list (HTML served with HTTP 200, `remark` containing "runtime error" or "timed out"), the endpoints in `settings.OVERPASS_URLS` are tried in order, and upstream attempts are gated app-wide with `cache.add("overpass:slot", ..., 2)`.
- Cache: `discover:<lat>:<lon>` (2 decimals, 12 h) holds the raw sites; `discover:<lat>:<lon>:stale` (7 days) is a last-known-good copy served ONLY when every endpoint fails (response `stale: true`). Failures are never cached.
- `GET /api/scout/discover/?q=` (scope `scout_discover`, 6/min): 404 "No location found for '<q>' — try a nearby town or ZIP", 503 "Map service busy — try again in a moment". `GET /api/scout/inspect/?lat=&lon=` (scope `scout`) returns land status and elevation for any point and never fails when an upstream service is down (`unavailable` / `null`).
- Saving from Scout reuses `POST /api/basecamps/` with `latitude`, `longitude` and `osm_id` (`node/123` or `way/123`). `osm_id` is unique per user (partial unique constraint + a check inside the user row lock), a duplicate is a 409 `{"detail", "existing_id"}`, and it is immutable after creation. The server still decides elevation and land status.
- Pin colors come from the same palette as `LandStatusBadge` (green public, amber restricted, red unverified, grey unavailable). Never invent a second palette.
- Frontend: `TopoMap` takes a `view` (a new `view.key` flies there) and reports clicks; `ScoutPage` keeps the last search in `localStorage` for 12 hours (public data only) and clears it on logout; always provide a keyboard path (the Sites list) for anything that only works by tapping a map.

- Hardening rules (do not "simplify" away): every Overpass element is parsed defensively (`_parse_site`: real JSON numbers only, `tags` must be a dict, names pass through `_clean_name`, ids are 1-15 ASCII digits) and one bad element is skipped, never fatal. The reply is read with `stream=True` through `_read_capped` (no trust in `Content-Length`) and `Infinity`/`NaN` are rejected. A request that loses the app-wide gate WAITS up to `OVERPASS_GATE_WAIT_S` (and adopts the cell another request just filled) instead of returning 503. Land checks run on ONE shared bounded pool (`_get_land_pool`) and a failed check is remembered for 60 s (`landfail:` key). `OVERPASS_URLS` is validated in settings (https only; http only when DEBUG).
- `osm_id` is matched with `[0-9]` and `\Z` (never `\d`). A duplicate is refused in `validate()` before any upstream call, again under the user row lock in `create()`, and an `IntegrityError` from the unique constraint maps to the same 409.
- `lastSearch.js` keys the saved search by user id (`boondock:last-scout-search:v2:<id>`), validates every field it reads back, and `clearLastSearch()` runs on logout AND whenever the session is lost.

## Production, Docs & Frontend Conventions (Phase 7)
- `settings.py` has an `if not DEBUG` block (SSL redirect, HSTS, secure cookies, nosniff, referrer policy, frame denial) and REFUSES to start in production with a short or `django-insecure` secret key, empty `ALLOWED_HOSTS`, or a non-https `FRONTEND_ORIGINS`. `ProductionSettingsTests` reloads settings to prove it. `SECURE_REDIRECT_EXEMPT` must keep `^api/health/$` (health checks arrive over plain http).
- EVERY outside HTTP call goes through `_get_json()` (GET) or `_fetch_overpass()` (POST): `stream=True`, `timeout`, `allow_redirects=False`, body read with `_read_capped()` (1 MB), `Infinity`/`NaN` rejected, response always closed. Never call `response.json()` on an outside reply. Overpass attempts stop after `OVERPASS_TOTAL_BUDGET_S` (25 s); the Nginx `/api/` read timeout (75 s) must stay above the worst-case search.
- `GET /api/health/` is a plain Django view (`boondock_proj/views.py`): no auth, GET only, 200/503, checks PostgreSQL (`SELECT 1`) and the cache, reports only `ok`/`error` per part, never exception text, never cached.
- Every new environment variable gets an entry in `.env.example` (commented if optional); `scripts/check_env_example.py` runs in CI and fails otherwise. Python dependencies: edit `backend/requirements.in`, then regenerate the pinned `backend/requirements.txt`.
- API docs: every new `APIView` needs `@extend_schema` / `@extend_schema_view` with its request, responses and query parameters. A `get_queryset()` that uses `request.user` starts with `if getattr(self, "swagger_fake_view", False): return Model.objects.none()`. After ANY endpoint change regenerate `docs/openapi.yaml` (`manage.py spectacular --validate --file ...`); CI fails on drift. `/api/docs/` and `/api/schema/` exist only when `DEBUG` is true.
- Frontend accessibility rules: color pairs must pass `node frontend/scripts/contrast.mjs` (4.5:1 text, 3:1 borders; never put real information in `text-*/NN` opacity below 60); every control has a visible label or `aria-label`; every page renders exactly ONE `<main>` and gets a title in `RouteEffects`; motion must respect `prefers-reduced-motion`; use `Toast` with `action` for undoable actions (it pauses on hover and focus).
- Frontend safety rules: no `dangerouslySetInnerHTML`, `innerHTML` or `eval`; no tokens, passwords or personal data in `localStorage`/`sessionStorage`; every stored key is per-user, versioned, validated when read, and cleared on logout; all HTTP goes through `src/api/client.js`; nothing secret in a `VITE_` variable (they are public in the built bundle).
- Frontend tests are Vitest + Testing Library, next to the file they test (`*.test.js`); mock `../api/client`, never the network. Run `npm test`, `npm run lint` and `npm run build` before every PR; CI runs the same three.

## Profile Photos, Preset Loadouts & Map Pins (Phase 7.2)
- Uploaded files go through `users/avatars.process_avatar()` ONLY: size cap first, then format (by content, never by file name or Content-Type) and pixel count from the header, then decode, `exif_transpose`, flatten onto the cream background, square-crop, and RE-ENCODE to a fresh 256x256 JPEG. The stored file is never the bytes the user sent. The stored name is `avatars/<uuid4 hex>.jpg`; no user text reaches the file system. Replacing or removing a photo deletes the old file. `MultiPartParser` only; throttle scope `avatar_write`.
- Files live on the `media_data` Docker volume (backend: read-write at `/app/media`; Nginx: read-only at `/usr/share/nginx/media`) and are served from `/media/` with `nosniff` and a locked-down CSP. Nginx allows 6 MB on `/api/`; the app enforces the real 5 MB limit.
- The five presets (`survivalist`, `bushcraft`, `cold_weather_alpine`, `overlander`, `desert_heat`) are fixed data in `loadouts/presets.py`, never database rows and never taken from the client. `POST /api/basecamps/<id>/items/apply-preset/` accepts only `{preset, mode}`, runs in ONE transaction under the basecamp row lock, honours the 100-item cap, and `mode` is `add` (skips names the user already has, case-insensitive, leaves their versions untouched) or `replace` (deletes the list first; rolled back if it fails).
- `Pin` (`pins/`): private to its owner, message <= 80 characters, color one of `blue purple teal pink orange white` (never the land-status colors), at most 200 per user (checked under a lock on the user row), position immutable after creation. Throttle scope `pin_write`; reading is not throttled.
- Basecamp delete cleanup lives in `pins/services.py` and is called from `BasecampViewSet.perform_destroy` inside one transaction: delete the OWNER's pins within 10 miles of the basecamp being deleted, EXCEPT pins also within 10 miles of another basecamp the owner keeps. A bounding box in the database, then an exact haversine check. `GET /api/basecamps/<id>/pin-cleanup/` previews the count with the SAME function. Never delete another user's pins and never count another user's basecamps as protection.
- Frontend: pins are drawn as FLAG markers (not dots) so they can't be confused with land-status dots; colors and suggestions live in `utils/pinColors.js`; photo checks in `utils/avatarFile.js`. The profile photo is changed only through `useAuth().uploadAvatar/removeAvatar`. `useLoadout.applyPreset` adopts the server's returned list as the new confirmed state.
