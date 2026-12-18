# JOSM Intersection Namer

JOSM plugin that scans the entire current editable data layer and assigns unique names to road intersections.

## Features

- Automatically scans the active editable data set; no manual node selection is required.
- Detects topological road junctions from shared nodes with at least three distinct adjacent road nodes.
- Leaves nodes that already have a `name` tag unchanged.
- Avoids every existing `name` value in the current data set and avoids duplicate names within the same run.
- Supports two generators:
  1. Randomly draw from a full-name list.
  2. Combine a prefix database and a suffix database.
- Saves the three name databases in JOSM preferences.
- Applies changes through JOSM's undo system (`Ctrl+Z`).

## Build locally

Requires JDK 17+ and the current tested JOSM JAR.

### Linux / macOS

```sh
curl --fail --location https://josm.openstreetmap.de/download/josm-tested.jar -o lib-josm-tested.jar
./build.sh
```

### Windows PowerShell / Command Prompt

```bat
curl.exe --fail --location https://josm.openstreetmap.de/download/josm-tested.jar -o lib-josm-tested.jar
build.bat
```

The plugin JAR is written to `dist/IntersectionNamer.jar`.

## GitHub Actions

The workflow at `.github/workflows/josm-intersection-namer.yml` builds the plugin on pushes to `main` when this directory or its workflow changes. It also supports manual runs through **Actions → Build JOSM Intersection Namer → Run workflow**. Download `IntersectionNamer.jar` from the run's Artifacts section.

## Install

Copy `IntersectionNamer.jar` into the JOSM plugins directory, restart JOSM, then run **Data → 교차로 이름 자동 생성**.

## Detection limitations

Detection is based on shared OSM node topology, not geometric line crossings. Roads that visually cross without sharing a node are not detected. A candidate must have at least three distinct neighboring nodes across `highway=*` ways; ordinary two-neighbor continuation nodes are excluded. Existing `name` tags are preserved.
