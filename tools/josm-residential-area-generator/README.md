# JOSM Residential Area Generator

A vector-first procedural residential master-planning plugin for JOSM.

## Build
Requires JDK 17+. Run `build.bat` on Windows or `./build.sh` on Linux/macOS. The GitHub Actions workflow downloads the current JOSM tested JAR, compiles and packages the plugin.

## Use
1. Select exactly one closed way representing the proposed site boundary.
2. Open **More tools → 주거단지 설계 생성기**.
3. Choose a development typology, road width, and deterministic seed.
4. Review the object-count preview and apply the draft. One Undo reverts the generated command sequence.

## Design pipeline
The generator creates a local metric coordinate frame from the selected polygon, proposes a curved collector and branches, samples staggered rotated building candidates against the actual polygon, then creates draft green and parking polygons and pedestrian links. The seed makes a layout reproducible.

## Important limitations
This is a procedural concept-plan generator, not an engineering-grade subdivision or a source of surveyed OSM facts. The generated buildings, roads, greens and parking must be checked against imagery and field knowledge before upload. It does not automatically connect roads to existing network nodes, perform cadastral subdivision, model terrain, or guarantee legal planning standards. The current collision test is approximate for rotated footprints and should be treated as a conservative first implementation. The plugin does not upload data to OSM.
