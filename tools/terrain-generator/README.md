# OpenMap terrain generator

The active terrain generator is the **physical TIN landscape-evolution pipeline** in [README-physical.md](./README-physical.md).

It supersedes the earlier Mapgen2 Voronoi-cell exporter as the intended generator. The old `generate.mjs` and its one-time workflow are retained as historical implementation artifacts; they are not the active generator.

Quick start:

```sh
npm install --no-audit --no-fund
npm test
npm run generate -- --seed 20261212 --spacing 10 --iterations 48 --output ../../data/generated/openmap-terrain.osm
```

The physical generator uses Poisson-disc sampling and a Delaunay TIN, never a regular terrain grid. It exports merged biome regions and river paths, not mesh cells. The generated candidate is staged separately as `data/generated/openmap-terrain-tin-candidate.osm`; it does not replace the current dataset until its rendered appearance is reviewed.
