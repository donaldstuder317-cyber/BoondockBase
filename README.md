# BoondockBase

Off-grid dispersed camping, public-land ownership verification, and vehicle-specific gear loadout planner built with Django REST Framework, PostgreSQL, Redis, React (Vite), Nginx, Gunicorn, and Docker Compose.

## External APIs Used (All $0 / No Paid Keys)
- **Open-Meteo Weather & Elevation API** (server-side via Django `requests` + Redis cache): Fetches site elevation and 7-day wind gust and temperature forecasts to flag high-wind (>= 30 mph) and freezing (<= 32°F) advisories.
- **USGS Protected Areas (PAD-US) ArcGIS REST API** (server-side via Django `requests` + Redis cache): Verifies whether coordinates fall on public BLM/USFS land, restricted park land, or unverified/likely private land.
- **OpenStreetMap Nominatim & Overpass APIs** (server-side via Django `requests` + Redis cache): Geocodes towns/ZIP codes and discovers nearby dispersed public-land campsites.

## Running Locally with Docker Compose

