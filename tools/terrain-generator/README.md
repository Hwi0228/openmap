# OpenMap procedural terrain generator

A deterministic, dependency-free terrain generator that exports real OSM-compatible
closed ways. It creates only natural terrain: continent/island landmasses, mountain
belts, biome patches, and lakes. It does not create roads, buildings, cities,
administrative boundaries, labels, or import OpenStreetMap source data.

## Generation model

- 2D gradient Perlin noise for irregular coastlines and terrain boundaries
- FBM (multi-octave noise) for large and small-scale detail
- Domain warping to bend noise coordinates and avoid circular/blob-like shapes
- Ridged noise for mountain-belt geometry
- Seeded placement for reproducible output

## Run

```bash
python3 tools/terrain-generator/generate.py \
  --seed 20261208 --continents 4 --islands 12 \
  --output openmap-terrain.osm
```

The script uses only Python's standard library. It writes an OSM XML file with
negative temporary IDs. Review it and upload through an OSM-compatible editor
such as JOSM to the OpenMap website. The generator itself never connects to or
writes directly into the production database.

## Terrain tags

- `natural=land`: base landmass
- `natural=bare_rock`: stylized mountain belts
- `natural=wood`, `natural=scrub`, `natural=grassland`: biome patches
- `natural=water`: lakes

Generated features carry `openmap:generated=terrain` and a terrain type tag,
so they can be identified separately from user-created features.

## Rendering

The Mapnik renderer has a dedicated terrain polygon style. Ocean remains the map
background; generated land, mountain, biome, and lake polygons are drawn from
OpenMap's own Rails current-object tables. No external tile or map-data source is
used.
