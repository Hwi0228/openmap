# OpenMap environmental terrain generator

A deterministic synthetic world generator built from continuous coastline
functions and an irregular triangulated irregular network (TIN). It does not
use raster grids, regular cells, heightmap masks, marching squares, or
post-generation curve smoothing. It does not import OpenStreetMap source data.

## Environmental model

The generator evaluates continuous fields at irregularly distributed TIN
vertices and triangle centroids. The fields are coupled rather than painted as
independent decorations:

- **Temperature** — latitude, elevation and broad climate variation.
- **Humidity / moisture** — latitude, coastal influence, prevailing wind and
  approximate orographic rain-shadow variation.
- **Altitude / elevation** — continental crust, broad tectonic uplift and
  continuous multi-scale relief fields.
- **Continentalness** — distance from the generated coastline.
- **Slope and aspect** — derived from local elevation gradients.
- **Erosion** — slope, moisture and elevation dependent.
- **Peaks and valleys** — relief and broad basin variation.
- **Distance to water** — distance to the coastline.
- **Flow / drainage** — downhill flow accumulation over the irregular TIN graph.
- **Sunlight** — latitude and slope aspect approximation.
- **Latitude** — geographic position.
- **Wind speed / direction** — prevailing zonal flow with continuous variation.
- **Soil fertility / bedrock** — derived from moisture, valley position,
  erosion, elevation and a continuous bedrock field.

The fields determine biome classes, high-relief polygons and drainage edges.
Values are preserved as `openmap:env:*` tags on terrain ways and sample nodes.

## Geometry

Continental coastlines are continuous parametric functions. Terrain samples
are seeded and irregularly distributed, then connected with Delaunay
triangulation. The resulting TIN is not a regular grid. Rivers follow downhill
edges with accumulated flow. OSM nodes are created only when serializing the
vector geometry.

This is a stylized fictional environment model, not a physically calibrated
climate, geology, erosion or hydrology simulator.

## Run

    python3 tools/terrain-generator/generate.py \
      --seed 20261208 \
      --points-per-continent 190 \
      --output data/generated/openmap-terrain.osm

The legacy `--resolution` option is accepted but ignored. Only the Python
standard library is required.

## Validation

    python3 -m unittest discover -s tools/terrain-generator -p 'test_*.py'

Tests cover deterministic TIN construction, environmental variable ranges,
coordinate bounds, and OSM node/way integrity.

Generation trigger: environmental TIN model v6.
