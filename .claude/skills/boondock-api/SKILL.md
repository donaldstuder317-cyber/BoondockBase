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

