#!/usr/bin/env bash
# Restores the database from a mongodump archive made by backup.sh.
#   ./scripts/restore.sh backups/aquazone-db-<time>.archive.gz [--yes]
# The current data of the database is replaced, so the script asks for confirmation.
set -euo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a

archive=${1:-}
[[ -f "$archive" ]] || { echo "usage: $0 backups/aquazone-db-<time>.archive.gz [--yes]" >&2; exit 1; }
if [[ "${2:-}" != "--yes" ]]; then
  read -r -p "Replace database ${AQUAZONE_DB_NAME:-aquazone} with $archive? Type yes: " answer
  [[ "$answer" == "yes" ]] || { echo "cancelled"; exit 1; }
fi

docker compose exec -T mongo sh -c 'mongorestore --quiet --drop \
  --username "$MONGO_INITDB_ROOT_USERNAME" --password "$MONGO_INITDB_ROOT_PASSWORD" \
  --authenticationDatabase admin --archive --gzip' < "$archive"
# init_db on start recreates validators and indexes if the dump was older.
docker compose restart api
echo "restored from $archive"
