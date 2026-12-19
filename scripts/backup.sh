#!/usr/bin/env bash
# Back up the database and the uploaded photos to ~/backups, keep 14 days, and copy to S3 if BACKUP_BUCKET is set.
set -euo pipefail
cd "$(dirname "$0")/.."

DIR="${BACKUP_DIR:-$HOME/backups}"
STAMP=$(date -u +%Y%m%d-%H%M%S)
BUCKET=$(grep -E '^BACKUP_BUCKET=' .env.prod | cut -d= -f2- | tr -d '\r' || true)
mkdir -p "$DIR"

# pipefail makes a failed pg_dump fail the whole line instead of leaving an empty "good" file.
./scripts/dcp.sh exec -T db sh -c 'pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --no-owner' | gzip > "$DIR/db-$STAMP.sql.gz"
./scripts/dcp.sh exec -T backend tar -czf - -C /app media > "$DIR/media-$STAMP.tar.gz"
chmod 600 "$DIR"/*-"$STAMP".*

find "$DIR" -name 'db-*.sql.gz' -mtime +14 -delete
find "$DIR" -name 'media-*.tar.gz' -mtime +14 -delete

if [ -n "$BUCKET" ]; then
  aws s3 cp "$DIR/db-$STAMP.sql.gz" "s3://$BUCKET/db/" --only-show-errors
  aws s3 cp "$DIR/media-$STAMP.tar.gz" "s3://$BUCKET/media/" --only-show-errors
  echo "$(date -u +%FT%TZ) backup $STAMP saved locally and to s3://$BUCKET"
else
  echo "$(date -u +%FT%TZ) backup $STAMP saved locally (no BACKUP_BUCKET set)"
fi
