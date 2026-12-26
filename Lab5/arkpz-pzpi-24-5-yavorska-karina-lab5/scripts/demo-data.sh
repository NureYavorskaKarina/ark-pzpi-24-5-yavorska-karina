#!/usr/bin/env bash
# Demo data for the presentation and the simulated IoT node.
# WARNING: seed_demo drops the database; afterwards the administrator is admin/admin12345.
set -euo pipefail
cd "$(dirname "$0")/.."

if [[ "${1:-}" != "--yes" ]]; then
  read -r -p "Drop the database and load demo data? Type yes: " answer
  [[ "$answer" == "yes" ]] || { echo "cancelled"; exit 1; }
fi

output=$(docker compose exec -T api python -m scripts.seed_demo)
echo "$output"
token=$(sed -n 's/^Device ESP32-0001 token: //p' <<<"$output")
[[ -n "$token" ]] || { echo "no device token in the output" >&2; exit 1; }

if grep -q '^SIM_DEVICE_TOKEN=' .env; then
  sed -i "s/^SIM_DEVICE_TOKEN=.*/SIM_DEVICE_TOKEN=$token/" .env
else
  echo "SIM_DEVICE_TOKEN=$token" >> .env
fi
# Demo users replace the administrator from .env.
sed -i 's/^AQUAZONE_ADMIN_USER=.*/AQUAZONE_ADMIN_USER=admin/; s/^AQUAZONE_ADMIN_PASSWORD=.*/AQUAZONE_ADMIN_PASSWORD=admin12345/' .env

docker compose --profile demo up -d --build simulator
echo "simulated node started; console: docker attach aquazone-simulator-1 (detach: Ctrl+P, Ctrl+Q)"
