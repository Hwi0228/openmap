# OpenMap terrain generator v8

A deterministic fictional terrain generator using continuous-coordinate environmental fields.
No OpenStreetMap source geometry, regular raster grid, or post-generation curve smoothing is used.

## Landmasses and relief

- Three dominant vector landmasses: connected Americas, Afro-Eurasia, and Australia.
- Coast irregularity is introduced in the initial vector construction; no Chaikin or other smoothing pass is applied.
- TIN is an internal analysis structure only. Adjacent same-biome faces are dissolved by shared-edge cancellation; only exterior multi-vertex polygons are exported.
- Stronger mountain belts, ridged fractal relief, high-frequency terrain variation, incised valleys, escarpments, and broad basins create more rugged topography.
- Rivers are assembled into connected multi-node reaches and split at headwaters/confluences using downhill flow accumulation; lakes are limited to larger inland lowlands.

## Environmental fields

Temperature, humidity, elevation, continentalness, slope, erosion, peaks, valleys, distance to water, flow, sunlight, aspect, latitude, wind speed/direction, soil fertility, and bedrock are coupled in the environmental model and retained as `openmap:env:*` tags.

## Run

```sh
python3 tools/terrain-generator/generate.py --seed 20261212 --points-per-continent 420 --output data/generated/openmap-terrain.osm
python3 -m unittest discover -s tools/terrain-generator -p 'test_*.py' -v
```

The generator uses only Python's standard library. It is a stylized procedural model, not a physically calibrated climate, geology, erosion, or hydrology simulator.

Generation trigger: dissolved continental terrain v8.
