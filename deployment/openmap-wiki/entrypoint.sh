#!/bin/sh
set -eu

mkdir -p config cache customStatic skins
for name in publicConfig serverConfig devConfig stringConfig; do
  if [ ! -f "config/$name.json" ] && [ -f "$name.example.json" ]; then
    cp "$name.example.json" "config/$name.json"
  fi
done

# MongoDB connection URIs require reserved characters in credentials to be
# percent-encoded. Normalize only the userinfo section without logging it.
if [ -n "${MONGODB_URL:-}" ]; then
  MONGODB_URL="$(node /usr/local/bin/normalize-mongodb-uri.cjs)"
  export MONGODB_URL
fi

if [ -n "${INITIAL_ADMIN_USERNAME:-}" ] || [ -n "${INITIAL_ADMIN_PASSWORD:-}" ]; then
  node /usr/src/app/bootstrap-admin.cjs
fi

exec "$@"
