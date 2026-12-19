#!/usr/bin/env bash
# Run docker compose against the PRODUCTION file and env file, from anywhere:
#   scripts/dcp.sh ps        scripts/dcp.sh logs -f backend        scripts/dcp.sh exec backend python manage.py check
set -euo pipefail
cd "$(dirname "$0")/.."
exec docker compose --env-file .env.prod -f docker-compose.prod.yml "$@"
