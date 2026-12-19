#!/usr/bin/env bash
# Renew the Let's Encrypt certificate if it is due, then make Nginx load it. Meant for root's cron.
# Certbot decides for itself whether a renewal is due; pass --dry-run to test the whole path safely.
set -euo pipefail
cd "$(dirname "$0")/.."

FLAG=/etc/letsencrypt/renewed.flag
rm -f "$FLAG"

docker run --rm \
  -v /etc/letsencrypt:/etc/letsencrypt \
  -v /var/lib/letsencrypt:/var/lib/letsencrypt \
  -v /var/www/certbot:/var/www/certbot \
  certbot/certbot renew --quiet --deploy-hook "touch $FLAG" "$@"

if [ -f "$FLAG" ]; then
  ./scripts/dcp.sh exec -T web nginx -s reload
  rm -f "$FLAG"
  echo "$(date -u +%FT%TZ) certificate renewed and Nginx reloaded"
fi
