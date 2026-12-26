#!/usr/bin/env bash
# First deployment and updates of AquaZone.
#   ./scripts/deploy.sh            build images, start or update the stack, run the checks
# On the first run .env is created from .env.example with random passwords.
set -euo pipefail
cd "$(dirname "$0")/.."

need() { command -v "$1" >/dev/null || { echo "missing: $1" >&2; exit 1; }; }
need docker
need openssl
need curl
docker compose version >/dev/null

secret() { openssl rand -base64 24 | tr -d '/+=' | cut -c1-24; }

if [[ ! -f .env ]]; then
  cp .env.example .env
  sed -i "s/^MONGO_ROOT_PASSWORD=CHANGE_ME$/MONGO_ROOT_PASSWORD=$(secret)/" .env
  sed -i "s/^AQUAZONE_ADMIN_PASSWORD=CHANGE_ME$/AQUAZONE_ADMIN_PASSWORD=$(secret)/" .env
  chmod 600 .env
  echo "created .env with random passwords (administrator password: see AQUAZONE_ADMIN_PASSWORD)"
fi
if grep -q "=CHANGE_ME$" .env; then
  echo ".env still contains CHANGE_ME: set the passwords" >&2
  exit 1
fi

echo "== build"
docker compose build api
echo "== start"
docker compose up -d --remove-orphans mongo api nginx

echo "== wait for the services"
for _ in $(seq 1 40); do
  unhealthy=$(docker compose ps --format '{{.Service}} {{.Health}}' mongo api nginx | grep -vc " healthy$" || true)
  [[ "$unhealthy" == "0" ]] && break
  sleep 3
done
docker compose ps
if [[ "$unhealthy" != "0" ]]; then
  echo "services are not healthy, see: docker compose logs api nginx" >&2
  exit 1
fi
docker compose logs api 2>/dev/null | grep "provision:" | tail -2 || true

./scripts/check.sh
