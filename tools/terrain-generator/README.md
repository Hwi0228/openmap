# OpenMap procedural terrain generator

A deterministic, dependency-free synthetic world generator. It creates one
shared global elevation field and derives land, mountain belts, rivers, lakes,
and biomes from that field. It does **not** download, trace, or import
OpenStreetMap source data.

## Terrain model

1. **Continental cratons** — authored synthetic control polygons establish
   coherent continental silhouettes. A domain-warped signed-distance field
   creates irregular coastlines and peninsulas.
2. **Tectonic plates** — a seeded moving-plate field approximates convergent and
   divergent boundaries. A warped Voronoi metric avoids perfectly straight
   plate edges; convergent boundaries contribute localized uplift.
3. **Elevation** — continental crust, tectonic uplift, multi-scale gradient
   noise, and ridged detail are combined into one global elevation field.
4. **Erosion** — conservative thermal-relaxation passes reduce isolated steep
   spikes while retaining major relief.
5. **Hydrology** — D8 steepest-descent routing and flow accumulation derive
   river paths. Inland lakes are extracted from explicit low-elevation
   intermontane/tectonic basin depressions in the same elevation field.
6. **Climate and biomes** — latitude, elevation, moisture noise, and a simple
   coastal humidity term classify forest, grassland, scrub, desert, and tundra.
7. **OSM extraction** — raster classes are traced into closed OSM ways; rivers
   are emitted as open ways. Polygon ways reuse the first node reference to
   form valid closed rings.

This is a stylized procedural model, **not** a physically calibrated plate
simulation, climate model, or hydrological solver. Its purpose is to produce a
coherent fictional world for OpenMap, not to reproduce Earth's geography.

## Run

    python3 tools/terrain-generator/generate.py \
      --seed 20261208 \
      --resolution 720 \
      --output data/generated/openmap-terrain.osm

The grid is global equirectangular: resolution columns by half as many rows.
The default 720 × 360 grid has 0.5-degree cells. Valid resolutions are even
integers from 180 through 1440. Only the Python standard library is required.

The generator writes OSM XML with negative temporary IDs. Review the output
before uploading through an OSM-compatible editor or a controlled import path.
The generator never connects to or writes directly into a database.

## Generated tags

- natural=land — continental landmass
- natural=bare_rock — elevated, rugged mountain terrain
- natural=wood, grassland, scrub, sand, heath — climate-derived biome
- natural=water — basin lakes
- waterway=river — D8-derived drainage paths
- openmap:generated=terrain — identifies generator-owned features
- openmap:terrain:type — continent, mountain, biome, lake, or river

All generated features carry source=OpenMap synthetic elevation model. No
roads, buildings, settlements, administrative boundaries, labels, or external
map features are generated.

## Validation

    python3 -m unittest discover -s tools/terrain-generator -p 'test_*.py'

The tests check deterministic output and OSM node/way integrity. They do not
validate visual realism or claim geophysical accuracy.
