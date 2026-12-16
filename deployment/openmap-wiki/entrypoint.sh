#!/bin/sh
set -eu

mkdir -p config cache customStatic skins
for name in publicConfig serverConfig devConfig stringConfig; do
  if [ ! -f "config/$name.json" ] && [ -f "$name.example.json" ]; then
    cp "$name.example.json" "config/$name.json"
  fi
done

exec "$@"
