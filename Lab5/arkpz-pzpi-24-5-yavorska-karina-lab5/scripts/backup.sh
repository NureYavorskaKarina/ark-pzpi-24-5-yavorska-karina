#!/usr/bin/env bash
# Full backup: MongoDB dump (mongodump, gzip archive) and the data volume (certificates,
# backups made from the API). Keeps the last BACKUP_KEEP copies.
# Daily at 03:30 (crontab -e):  30 3 * * * /path/to/Lab5/scripts/backup.sh >> /var/log/aquazone-backup.log 2>&1
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a

mkdir -p backups
stamp=$(date -u +%Y%m%dT%H%M%SZ)
db_file="backups/aquazone-db-$stamp.archive.gz"
data_file="backups/aquazone-data-$stamp.tar.gz"

docker compose exec -T mongo sh -c 'mongodump --quiet \
  --username "$MONGO_INITDB_ROOT_USERNAME" --password "$MONGO_INITDB_ROOT_PASSWORD" \
  --authenticationDatabase admin --db "$1" --archive --gzip' _ "${AQUAZONE_DB_NAME:-aquazone}" > "$db_file"
docker compose exec -T api tar czf - -C /data . > "$data_file"

# A dump that cannot be read back is not a backup.
docker compose exec -T mongo sh -c 'mongorestore --dryRun --quiet \
  --username "$MONGO_INITDB_ROOT_USERNAME" --password "$MONGO_INITDB_ROOT_PASSWORD" \
  --authenticationDatabase admin --archive --gzip' < "$db_file"
tar tzf "$data_file" >/dev/null
chmod 600 "$db_file" "$data_file"

keep=${BACKUP_KEEP:-14}
for kind in db data; do
  ls -1t backups/aquazone-$kind-*.gz 2>/dev/null | tail -n +"$((keep + 1))" | xargs -r rm -f
done
echo "$(date -u +%FT%TZ) backup ok: $db_file ($(du -h "$db_file" | cut -f1)), $data_file"
