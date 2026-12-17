#!/usr/bin/env sh
set -eu
[ -f lib/josm-tested.jar ] || { echo "Put josm-tested.jar in lib/" >&2; exit 1; }
rm -rf build
mkdir -p build dist
find src -name '*.java' > sources.txt
javac --release 17 -encoding UTF-8 -cp lib/josm-tested.jar -d build @sources.txt
cat > manifest.mf <<'EOF'
Manifest-Version: 1.0
Plugin-Class: org.openstreetmap.josm.plugins.residentialareagenerator.ResidentialAreaGeneratorPlugin
Plugin-Mainversion: 19700
Plugin-Version: 1.0.0
Plugin-Description: Generate draft residential area layouts from a selected closed way.
Plugin-Minimum-Java-Version: 17
Author: Hwi0228

EOF
jar cfm dist/ResidentialAreaGenerator.jar manifest.mf -C build .
echo "Built dist/ResidentialAreaGenerator.jar"
