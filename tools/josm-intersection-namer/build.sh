#!/usr/bin/env sh
set -eu

JOSM_JAR="${JOSM_JAR:-lib-josm-tested.jar}"
[ -s "$JOSM_JAR" ] || {
  echo "JOSM API JAR not found: $JOSM_JAR" >&2
  echo "Download it from https://josm.openstreetmap.de/download/josm-tested.jar" >&2
  exit 1
}

ROOT=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
cd "$ROOT"
rm -rf build dist
mkdir -p build dist
find src -name '*.java' -print > sources.txt
javac --release 17 -encoding UTF-8 -cp "$JOSM_JAR" -d build @sources.txt
cat > manifest.mf <<'MANIFEST'
Manifest-Version: 1.0
Plugin-Class: org.openstreetmap.josm.plugins.intersectionnamer.IntersectionNamerPlugin
Plugin-Mainversion: 19700
Plugin-Version: 1.0.0
Plugin-Description: Automatically generate unique names for road intersections.
Plugin-Minimum-Java-Version: 17
Author: Hwi0228

MANIFEST
jar cfm dist/IntersectionNamer.jar manifest.mf -C build .
echo "Built $ROOT/dist/IntersectionNamer.jar"
