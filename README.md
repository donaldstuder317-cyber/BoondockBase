# BoondockBase

Off-grid dispersed camping, public-land ownership verification, and a vehicle-specific gear loadout planner.

Pick a spot on a map (or search a town or ZIP), see whether it is on public BLM or Forest Service land, check the wind and freeze forecast, and keep a packing list for each basecamp.

## Features

- **Accounts:** register, sign in with email or username, edit your profile. Sessions are HttpOnly cookies (no tokens in the browser's storage), with CSRF protection and rate limits on every auth endpoint.
- **Basecamps:** save campsites with a vehicle clearance, cell-signal rating and notes. The **server** looks up the elevation and land status, so a client can't fake them. Filter by vehicle, land type and signal.
- **Scout:** discover nearby dispersed campsites on a topographic map, tap any point to inspect its land status and elevation, and save a site as a basecamp in one tap.
- **Conditions:** current weather and a 7-day forecast with high-wind (gusts of 30 mph or more) and freezing (32°F or lower) advisories.
- **Gear loadouts:** a packing checklist per basecamp (water and food, power, recovery, shelter, protection, utilities, other) with instant check-off, progress, and Undo for removals.
- **Preset loadouts:** five ready-made lists (Survivalist, Bushcraft, Cold Weather / Alpine, Overlander, Desert Heat) you can add to a basecamp's list or use to replace it.
- **Map pins:** drop color-coded flags with short messages ("Water source", "Fishing spot") on the Scout map. Private to you; deleting a basecamp also removes your pins within 10 miles of it, unless another basecamp you keep still covers them.
- **Profile photo:** upload a photo; the server re-encodes it to a clean 256-pixel square (no hidden metadata).
- **Accessible and resilient:** WCAG-checked colors, keyboard navigation with a skip link, reduced-motion support, a 404 page and an error boundary.

## Tech Stack

| Layer | Technology |
|---|---|
| API | Django 5.2, Django REST Framework, SimpleJWT (cookie auth), drf-spectacular (OpenAPI) |
| Data | PostgreSQL 16, Redis 7 (cache and upstream rate-limit gates) |
| Web | React 19, Vite, Tailwind CSS v4, React Router, Leaflet |
| Serving | Nginx (reverse proxy), Gunicorn |
| Tooling | Docker Compose, GitHub Actions, Vitest, Claude Code (skill, agent, MCP) |

## External APIs (all free, no keys)

| Service | Used for | Called from |
|---|---|---|
| Open-Meteo | Elevation, current weather, 7-day forecast | Django, cached in Redis |
| USGS PAD-US (ArcGIS REST) | Public land ownership at a point | Django, cached in Redis |
| OpenStreetMap Nominatim | Geocoding towns, ZIP codes and places | Django, cached, 1 request per second |
| OpenStreetMap Overpass | Discovering nearby dispersed campsites | Django, cached, with fallback servers |
| OpenTopoMap tiles | The map background | The browser |

The browser never calls these services except for map tiles; Django does, with timeouts, size limits and caching.

## Architecture

```text
 Browser ──http(s)──> Nginx ──/api/ /admin/──> Gunicorn + Django REST ──> PostgreSQL
                        │                              │
                        │                              ├──────────────> Redis (cache, rate-limit gates)
                        │                              └──────────────> Open-Meteo, USGS, Nominatim, Overpass
                        └──────/──────> React app (Vite dev server in development)
```

## Quick Start

Requires Docker Desktop (with WSL integration on Windows) and Git.

```sh
git clone <this repository>
cd BoondockBase
cp .env.example .env          # then edit the values marked in the file
docker compose up -d --build
docker compose exec backend python manage.py migrate
```

Open **http://localhost**. API documentation (development only) is at **http://localhost/api/docs/**.

Optional: `docker compose exec backend python manage.py createsuperuser` for the admin site at `/admin/`.

## Configuration

Everything is read from environment variables; `.env.example` lists them all with explanations.

| Variable | Purpose |
|---|---|
| `DJANGO_SECRET_KEY` | Signing key. In production it must be 50+ random characters or the app refuses to start |
| `DEBUG` | `true` for development; `false` turns on every production security setting |
| `ALLOWED_HOSTS` | Comma-separated host names Django will serve |
| `FRONTEND_ORIGINS` | Comma-separated origins allowed for CORS and CSRF (https only in production) |
| `POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT` | Database connection |
| `REDIS_URL` | Cache connection |
| `APP_USER_AGENT` | Identifies the app to OpenStreetMap services (their policy requires a real contact) |
| `OVERPASS_URLS` | Optional, comma-separated Overpass endpoints, tried in order (https only) |
| `LOG_LEVEL` | Optional: DEBUG, INFO, WARNING, ERROR or CRITICAL |
| `SECURE_SSL_REDIRECT`, `SECURE_HSTS_SECONDS`, `SECURE_HSTS_INCLUDE_SUBDOMAINS` | Optional production security tuning |
| `DATABASE_URL` | Used only by `.mcp.json` (Claude Code's database tool); see below |

## Running the Tests

```sh
docker compose exec backend python manage.py test          # API: unit and integration tests
docker compose exec frontend npm test                       # client logic (Vitest)
docker compose exec frontend npm run lint
docker compose exec frontend npm run build
node frontend/scripts/contrast.mjs                           # color-contrast audit
python3 scripts/check_env_example.py                         # every env var is documented
```

GitHub Actions runs the same checks (with real PostgreSQL and Redis) on every pull request, plus a check that `docs/openapi.yaml` matches the code.

## API Overview

Authentication is an HttpOnly JWT cookie. Unsafe requests (POST, PUT, PATCH, DELETE) also send an `X-CSRFToken` header; call `GET /api/auth/csrf/` first. Every endpoint except those marked *public* requires a signed-in user and returns only that user's data. The full machine-readable description is in [`docs/openapi.yaml`](docs/openapi.yaml).

| Method | Path | Notes |
|---|---|---|
| GET | `/api/health/` | *Public.* 200 when PostgreSQL and Redis answer, 503 otherwise |
| GET | `/api/auth/csrf/` | *Public.* Sets the CSRF cookie |
| POST | `/api/auth/register/` | *Public.* Create an account and sign in |
| POST | `/api/auth/login/` | *Public.* Email or username plus password |
| POST | `/api/auth/refresh/` | Rotates the session cookies |
| POST | `/api/auth/logout/` | Ends the session |
| GET, PATCH | `/api/auth/profile/` | The signed-in user's profile |
| POST, DELETE | `/api/auth/profile/avatar/` | Upload (multipart, field `avatar`) or remove the profile photo |
| GET, POST | `/api/basecamps/` | List (filters: `vehicle_clearance`, `land_status`, `min_signal`) or create |
| GET, PUT, PATCH, DELETE | `/api/basecamps/{id}/` | One basecamp |
| POST | `/api/basecamps/{id}/reverify/` | Re-run the elevation and land lookups |
| GET, POST | `/api/basecamps/{id}/items/` | Gear loadout (filter: `category`) |
| GET, PUT, PATCH, DELETE | `/api/items/{id}/` | One gear item |
| GET | `/api/loadout-presets/` | The five preset loadouts |
| POST | `/api/basecamps/{id}/items/apply-preset/` | Apply a preset: `{"preset": key, "mode": "add" or "replace"}` |
| GET, POST | `/api/pins/` | My map pins (up to 200) |
| GET, PATCH, DELETE | `/api/pins/{id}/` | One pin (its message and color can change; its position can't) |
| GET | `/api/basecamps/{id}/pin-cleanup/` | How many pins would be deleted with this basecamp |
| GET | `/api/scout/land-check/` | Land status of a point |
| GET | `/api/scout/locate/` | Geocode and verify a place |
| GET | `/api/scout/conditions/` | Weather, forecast and advisory |
| GET | `/api/scout/discover/` | Nearby dispersed campsites |
| GET | `/api/scout/inspect/` | Land status and elevation of a tapped point |
| GET | `/api/docs/`, `/api/schema/` | Interactive docs and schema (development only) |

## Project Structure

```text
backend/            Django project
  boondock_proj/    settings, URLs, health check
  users/            accounts, cookie JWT auth, profile
  basecamps/        basecamp model, API, server-side verification
  loadouts/         gear items and the five preset loadouts
  pins/             map pins and the basecamp-delete cleanup rule
  scout/            outside-API services (weather, land, geocoding, discovery) and endpoints
frontend/           React app (src/pages, components, hooks, api, utils)
nginx/              reverse-proxy configuration
docs/               committed OpenAPI schema
scripts/            repository checks (.env.example audit)
.github/workflows/  continuous integration
.claude/            Claude Code skill, agent and permissions
```

## Claude Code Configuration

- **Skill** `.claude/skills/boondock-api`: the project's conventions for endpoints, ownership, outside calls, caching, production settings and the frontend. Claude loads it when working on API code.
- **Agent** `.claude/agents/rest-security-reviewer`: a read-only reviewer that checks 14 points (REST status codes, ownership, secrets, auth hardening, outside-call safety, frontend safety, information leaks, docs drift).
- **Permissions** `.claude/settings.json`: tests, lint, build and read-only git are allowed; destructive commands (`rm -rf`, force-push, `down -v`, `reset --hard`) and reading `.env` are denied.
- **MCP** `.mcp.json`: a read-only view of the development database. It reads `DATABASE_URL` from your shell, never from a file. Export a URL that uses `localhost` (not the Docker name `db`) before starting Claude Code:
  `export DATABASE_URL="postgresql://<user>:<password>@localhost:5432/<database>"`

## Branching

`main` is always releasable. `dev` is the integration branch. Work happens on `feature-phase-N` branches, merged into `dev` by pull request after CI passes; `dev` is merged into `main` for a release.

## Live site

**https://boondockbase.duckdns.org**: the deployed app (AWS EC2, Docker Compose, HTTPS by Let's Encrypt).

## Deployment

Production runs the same code as development, packaged differently:

| Piece | How |
| :-- | :-- |
| Edge | Nginx container: serves the built React app, `/static/` and `/media/`, forwards `/api/` and `/admin/` to Django, terminates TLS, restricts `/admin/` to one IP |
| API | Gunicorn (2 workers x 4 threads) in a non-root container |
| Data | PostgreSQL 16 and Redis 7 (password-protected) on the Compose network only; named volumes for the database, uploaded photos and static files |
| HTTPS | Let's Encrypt certificate, renewed automatically (`scripts/renew_cert.sh`) |
| Server | AWS EC2 (free tier), Ubuntu 24.04, Docker Engine |
| DNS | DuckDNS, kept current by `scripts/duckdns_update.sh` |

Files: `docker-compose.prod.yml`, `backend/Dockerfile.prod`, `frontend/Dockerfile.prod`, `nginx/prod.conf.template`, `.env.prod.example` (copy to `.env.prod`; never commit it).

Everyday commands (on the server, from `~/BoondockBase`):

- Deploy the latest `main`, with automatic rollback: `scripts/deploy.sh`
- Any Compose command: `scripts/dcp.sh ps`, `scripts/dcp.sh logs -f backend`
- Back up now: `scripts/backup.sh` (nightly at 03:15 UTC, kept 14 days locally and 30 days in a private S3 bucket)

Run `scripts/dcp.sh` commands through the script: it adds the production env file for you.

