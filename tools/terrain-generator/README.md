# OpenMap terrain generator — Mapgen2

OpenMap now uses the established [Red Blob Games Mapgen2](https://github.com/redblobgames/mapgen2) polygon-map generation pipeline instead of the previous custom TIN/elevation-field generator.

## Algorithm

- **Point placement:** Poisson-disc sampling; no regular raster or square grid.
- **Mesh:** Delaunay triangulation plus the upstream dual-mesh structure, producing Voronoi regions.
- **Continents:** the upstream single-island water mask is replaced by three broad connected continental masses (Americas, Afro-Eurasia, Australia). Only the three largest connected land components are retained, removing accidental micro-islands.
- **Elevation:** Mapgen2 coast-distance propagation and elevation redistribution.
- **Drainage:** Mapgen2 downslope graph, spring selection and flow accumulation.
- **Moisture:** Mapgen2 river/lake seed propagation and moisture redistribution.
- **Biomes:** Mapgen2 temperature/moisture biome classifier, with temperature recalculated for the north-to-south equirectangular world.
- **OSM output:** Voronoi-region polygons and connected multi-node river ways. Triangle faces are not exported. The renderer fills polygons without cell outlines, so adjacent same-biome regions read as continuous terrain.

Environmental tags include temperature, humidity, elevation, continentalness, slope, erosion, peaks, valleys, water distance, flow, sunlight, aspect, latitude, wind speed/direction, soil fertility and bedrock.

## Coordinates

The generated world covers longitude -180° to 180° and latitude -85° to 85°. The projection is equirectangular and intended for the current OpenMap global renderer.

## Run

From this directory:

```sh
npm install --no-audit --no-fund
npx esbuild generate.mjs --bundle --platform=node --format=esm --outfile=dist/generate.mjs
node dist/generate.mjs --self-test
node dist/generate.mjs --seed 20261212 --spacing 30 --output ../../data/generated/openmap-terrain.osm
```

Smaller spacing produces more Voronoi regions and a larger OSM file. Use 25–35 for the initial world.

## Upstream attribution

The generation pipeline is adapted from Red Blob Games' Mapgen2 and dual-mesh source code, Copyright 2017 and 2023 Red Blob Games, licensed under Apache License 2.0. The upstream license is retained in `vendor/mapgen2/LICENSE`. OpenMap's custom continent water mask and OSM exporter are separate modifications.
