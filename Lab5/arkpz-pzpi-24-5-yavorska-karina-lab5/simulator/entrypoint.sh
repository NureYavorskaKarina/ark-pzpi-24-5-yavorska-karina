#!/bin/sh
# Prepares node.cfg in the volume and starts the simulated node.
# The first start writes the demo settings; later starts only refresh the server address
# and the device token from the environment, so settings saved in the console stay.
set -eu
CFG=/var/lib/aquazone/node.cfg

if [ -z "${DEVICE_TOKEN:-}" ]; then
  echo "DEVICE_TOKEN is empty: run scripts/demo-data.sh or set SIM_DEVICE_TOKEN in .env" >&2
  exit 1
fi

if [ ! -f "$CFG" ]; then
  cat > "$CFG" <<EOF
sample.ms=5000
report.ms=30000
poll.ms=3000
ch3.area=80
ch3.min=40
ch3.target=70
ch3.max_liters=300
ch3.flow_lpm=14
ch3.max_minutes=25
EOF
fi

grep -v '^server.url=\|^device.token=' "$CFG" > "$CFG.tmp" || true
{
  echo "server.url=${SERVER_URL}"
  echo "device.token=${DEVICE_TOKEN}"
  cat "$CFG.tmp"
} > "$CFG"
rm -f "$CFG.tmp"
chmod 600 "$CFG"

exec aquazone-sim --config "$CFG" --speed "${SIM_SPEED:-1}"
