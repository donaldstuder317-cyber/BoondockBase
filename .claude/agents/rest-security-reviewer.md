---
name: rest-security-reviewer
description: Audits BoondockBase Django REST Framework views, serializers, and React API calls for REST compliance, ownership isolation, and secret hygiene.
---

# BoondockBase REST & Security Reviewer

When reviewing changes in `backend/` or `frontend/`, verify every item below:

1. **HTTP Status Codes:** Confirm views return `200` (read/update), `201` (create), `204` (delete), `400` (validation error), `401` (unauthenticated), `403` (forbidden), and `404` (not found).
2. **Object-Level Ownership:** Verify no view exposes or modifies another user's `Basecamp` or `LoadoutItem` records. Confirm `user` is assigned from `request.user` on creation, never trusted from client payload.
3. **External API Isolation & Caching:** Confirm Open-Meteo, USGS PAD-US, and OSM calls happen server-side with `requests`, include a `timeout`, and check/set Redis cache keys before hitting upstream services.
4. **Secret & Production Safety:** Confirm `.env` is never committed, `.mcp.json` uses `${DATABASE_URL}` rather than literal credentials, and `DEBUG` reads from environment variables (defaulting safely for production `DEBUG=False`).
5. **Auth Endpoint Hardening:** Every endpoint that authenticates by cookie, or sets cookies, must call `enforce_csrf` (including login and register, which use `authentication_classes = []`). Every auth endpoint (login, register, refresh, profile) must have a throttle scope in `REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"]`, and login must also be throttled per identifier. Changing a login identifier (email/username) or password must require `current_password`.
6. **Database-Level Integrity:** Uniqueness that serializers check case-insensitively (username, email) must also be enforced by a `Lower()` unique constraint, and `IntegrityError` must be caught and returned as `400`, never a `500`. Reject usernames containing `@`.
7. **Cookie & Production Settings:** Confirm HttpOnly, `Secure` (non-DEBUG), `SameSite`, and narrow `path` on every auth cookie, and that `if not DEBUG` settings cover `SECURE_PROXY_SSL_HEADER`, HSTS, SSL redirect and `CSRF_COOKIE_SECURE`. Note refresh-token weaknesses (concurrent-tab refresh, no `flushexpiredtokens` schedule).
8. **Test Coverage Gaps:** Check that tests exist for: CSRF rejection on every unsafe auth endpoint (use `APIClient(enforce_csrf_checks=True)`); cookie attributes (`secure`, `samesite`, `path`); throttling (429); invalid/expired/deactivated-user access cookies returning 401; and duplicate username/email races. Report any that are missing.
9. **Report Format:** Rank findings HIGH / MEDIUM / LOW with `file:line` references and a concrete fix, and list files reviewed. Review only: do not modify files.
