#!/bin/sh
set -eu

printf '%s\n' '[startup-trace] entrypoint started'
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
  printf '%s\n' '[startup-trace] MongoDB URI normalized (value hidden)'
else
  printf '%s\n' '[startup-trace] MONGODB_URL is not set'
fi

printf '%s\n' '[startup-trace] launching TheTree with module tracing'
if [ "${1:-}" = 'node' ]; then
  shift
  exec node --require /usr/local/bin/openmap-wiki-startup-trace.cjs "$@"
fi
exec "$@"
