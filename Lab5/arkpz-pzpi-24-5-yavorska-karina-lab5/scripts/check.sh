#!/usr/bin/env bash
# Checks of the deployed system. Exit code 1 if any check fails.
set -uo pipefail
cd "$(dirname "$0")/.."
set -a; source .env; set +a

HOST=${AQUAZONE_PUBLIC_HOST:-localhost}
HTTPS=${HTTPS_PORT:-8443}
HTTP=${HTTP_PORT:-8080}
BASE="https://$HOST:$HTTPS/api/v1"
CA=$(mktemp)
trap 'rm -f "$CA"' EXIT
failed=0

ok()   { printf '  OK    %s\n' "$1"; }
fail() { printf '  FAIL  %s\n' "$1"; failed=1; }
check() { local name=$1; shift; if "$@" >/dev/null 2>&1; then ok "$name"; else fail "$name"; fi; }
# Requests are verified against the active certificate and sent to this machine.
api() { curl -sS --cacert "$CA" --resolve "$HOST:$HTTPS:127.0.0.1" "$@"; }

echo "== containers"
for service in mongo api nginx; do
  health=$(docker compose ps --format '{{.Health}}' "$service" 2>/dev/null)
  [[ "$health" == "healthy" ]] && ok "$service healthy" || fail "$service: ${health:-not running}"
done
published=$(docker inspect "$(docker compose ps -q mongo)" --format '{{json .NetworkSettings.Ports}}')
[[ "$published" == '{"27017/tcp":null}' ]] && ok "MongoDB port is not published" || fail "MongoDB published: $published"

echo "== TLS"
docker compose exec -T nginx cat /data/certs/server.crt > "$CA" 2>/dev/null
subject=$(openssl x509 -in "$CA" -noout -subject -enddate 2>/dev/null | tr '\n' ' ')
[[ -n "$subject" ]] && ok "certificate: $subject" || fail "no active certificate"
check "HTTPS with certificate verification" api -f "$BASE/health"
check "TLS 1.1 is refused" bash -c "! openssl s_client -connect 127.0.0.1:$HTTPS -tls1_1 </dev/null"
check "TLS 1.3 is accepted" bash -c "openssl s_client -connect 127.0.0.1:$HTTPS -tls1_3 </dev/null | grep -q TLSv1.3"
code=$(curl -s -o /dev/null -w '%{http_code} %{redirect_url}' "http://127.0.0.1:$HTTP/api/v1/health")
[[ "$code" == 301\ https://* ]] && ok "HTTP redirects to HTTPS ($code)" || fail "HTTP redirect: $code"
headers=$(api -sI "$BASE/health")
for header in strict-transport-security x-content-type-options x-frame-options; do
  grep -qi "^$header:" <<<"$headers" && ok "header $header" || fail "header $header missing"
done
server=$(grep -i "^server:" <<<"$headers" | tr -d '\r')
[[ "$server" =~ [0-9] ]] && fail "Nginx version disclosed: $server" || ok "Nginx version hidden (${server:-no Server header})"

echo "== application"
health=$(api "$BASE/health")
[[ "$health" == *'"database":"ok"'* ]] && ok "health: $health" || fail "health: $health"
token=$(api -X POST "$BASE/auth/login" -H 'Content-Type: application/json' \
  -d "{\"username\":\"$AQUAZONE_ADMIN_USER\",\"password\":\"$AQUAZONE_ADMIN_PASSWORD\"}" |
  python3 -c 'import json,sys; print(json.load(sys.stdin).get("accessToken",""))' 2>/dev/null)
if [[ -n "$token" ]]; then
  ok "administrator login"
  info=$(api -f "$BASE/admin/system" -H "Authorization: Bearer $token")
  [[ -n "$info" ]] && ok "system: ${info:0:160}" || fail "GET /admin/system"
  check "business settings" api -f "$BASE/admin/settings" -H "Authorization: Bearer $token"
  check "certificate list" api -f "$BASE/admin/certificates" -H "Authorization: Bearer $token"
  api -s -X POST "$BASE/auth/logout" -H "Authorization: Bearer $token" >/dev/null
else
  fail "administrator login (after demo-data.sh the administrator is admin/admin12345)"
fi
code=$(api -s -o /dev/null -w '%{http_code}' "$BASE/admin/system")
[[ "$code" == "401" ]] && ok "admin API without a token: 401" || fail "admin API without a token: $code"
code=$(api -s -o /dev/null -w '%{http_code}' -X POST "$BASE/device/telemetry" \
  -H 'Content-Type: application/json' -d '{"packetId":"check","readings":[]}')
[[ "$code" == "401" ]] && ok "device API without a device token: 401" || fail "device API without a device token: $code"

echo
[[ $failed == 0 ]] && echo "all checks passed" || echo "some checks failed"
exit $failed
