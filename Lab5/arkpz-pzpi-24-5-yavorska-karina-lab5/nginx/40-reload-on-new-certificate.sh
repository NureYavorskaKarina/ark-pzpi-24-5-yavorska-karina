#!/bin/sh
# Runs before Nginx starts and leaves a watcher in the background: when the administrator
# activates another certificate through the API, Nginx reloads it within 30 seconds.
CERT=/data/certs/server.crt

(
  last=$(md5sum "$CERT" 2>/dev/null)
  while sleep 30; do
    now=$(md5sum "$CERT" 2>/dev/null)
    [ "$now" = "$last" ] && continue
    last=$now
    if nginx -t -q; then
      nginx -s reload && echo "aquazone: new certificate loaded"
    else
      echo "aquazone: new certificate rejected by nginx -t, the old one stays"
    fi
  done
) &
