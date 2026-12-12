# OpenMap procedural terrain generator

A deterministic, dependency-free synthetic world generator. It creates
continents and terrain directly as vector geometry. It does **not** download,
trace, or import OpenStreetMap source data.

## Geometry model

1. **Continents** — five authored continental-scale parametric landmasses are
   evaluated from continuous superelliptic boundary functions with harmonic
   coastline variation. There is no raster grid, cell classification, or
   marching-squares polygonization.
2. **Mountains** — long continental-scale tectonic ridge paths are represented
   by vector centerlines and variable-width ridge polygons.
3. **Rivers** — drainage courses are authored as cubic Bezier curves and
   sampled directly for OSM serialization; they are not traced across cells.
4. **Lakes** — inland basins are generated as vector ellipses within the
   continental interiors.
5. **OSM serialization** — continuous curves are sampled only to create the
   node sequences required by OSM XML. No Chaikin pass or other post-generation
   curve-smoothing algorithm is applied.

The vector model is stylized and fictional, not a physically calibrated
geological or hydrological simulation. It intentionally prioritizes coherent
continental geography over simulating real-world Earth.

## Run

    python3 tools/terrain-generator/generate.py \
      --seed 20261208 \
      --resolution 720 \
      --output data/generated/openmap-terrain.osm

The `--resolution` option is retained for workflow compatibility and controls
boundary sampling density only; it does not create a grid. Only the Python
standard library is required.

The generator writes OSM XML with negative temporary IDs. Review the output
before uploading through an OSM-compatible editor or a controlled import path.
The generator never connects to or writes directly into a database.

## Generated tags

- natural=land — continental landmass
- natural=bare_rock — mountain ridge polygons
- natural=water — inland lakes
- waterway=river — vector river courses
- openmap:generated=terrain — identifies generator-owned features
- openmap:terrain:type — continent, mountain, lake, or river

All generated features carry source=OpenMap continuous vector model. No roads,
buildings, settlements, administrative boundaries, labels, or external map
features are generated.

## Validation

    python3 -m unittest discover -s tools/terrain-generator -p 'test_*.py'

The tests check deterministic vector geometry, coordinate bounds, and OSM
node/way integrity. They do not validate visual realism or claim geophysical
accuracy.
