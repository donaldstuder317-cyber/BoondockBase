#!/usr/bin/env bash
# Deploy the latest main to this server: build, migrate, restart, verify, and roll back if the check fails.
#   ~/BoondockBase/scripts/deploy.sh
# Migrations are not undone by a rollback, so write migrations that the previous version can also live with.
set -euo pipefail
cd "$(dirname "$0")/.."

DC=./scripts/dcp.sh
DOMAIN=$(grep -E '^DOMAIN=' .env.prod | cut -d= -f2- | tr -d '\r')
PREVIOUS=$(git rev-parse HEAD)

release() {
  echo "==> Building the images (one at a time: this server has 1 GB of RAM)"
  $DC build backend || return 1
  $DC build web || return 1
  echo "==> Applying migrations and collecting static files"
  $DC run --rm backend python manage.py migrate --noinput || return 1
  $DC run --rm backend python manage.py collectstatic --noinput || return 1
  echo "==> Starting the new version"
  $DC up -d --remove-orphans || return 1
}

healthy() {
  for _ in $(seq 1 30); do
    if curl -fsS --max-time 5 "https://${DOMAIN}/api/health/" > /dev/null 2>&1; then
      return 0
    fi
    sleep 4
  done
  return 1
}

echo "==> Fetching main"
git fetch --quiet origin
git checkout --quiet main
git merge --ff-only --quiet origin/main
echo "==> Deploying $(git rev-parse --short HEAD) (was ${PREVIOUS:0:7})"

if release && healthy; then
  docker image prune -f > /dev/null
  echo "==> Deployed $(git rev-parse --short HEAD): /api/health/ answers 200"
  exit 0
fi

echo "!! The new version failed. Rolling back to ${PREVIOUS:0:7}" >&2
git checkout --quiet "$PREVIOUS"
release || true
if healthy; then
  echo "==> Rolled back: the previous version is serving" >&2
else
  echo "!! The rollback is not healthy either. Look at: scripts/dcp.sh logs --tail 100 backend web" >&2
fi
exit 1
