# OpenMap Voronoi-first world generator

The world is built **from the Voronoi diagram itself**. A Voronoi cell is the atomic geographic unit, and connected groups of cells form tectonic plates; the generator does not bolt a Voronoi overlay onto a TIN, raster, Mapgen2 or landscape-evolution pipeline.

## Core model

1. Seeded Poisson-disc sampling places irregular Voronoi nuclei.
2. Each cell is computed directly by clipping the world rectangle against the perpendicular bisectors between its nucleus and every other nucleus. There is no Delaunay TIN or raster elevation grid.
3. The cell adjacency graph is extracted from shared polygon edges.
4. Three continental regions grow through that graph. Their coastlines are unions of Voronoi cells, not ellipse masks.
5. Twelve macro-plates are seeded by farthest-point sampling and grown over the Voronoi adjacency graph with multi-source Dijkstra. Every plate is a connected union of Voronoi cells.
6. Each macro-plate receives one coherent velocity vector. Only shared cell edges between different plates become tectonic boundaries; relative normal motion classifies them as convergent, divergent or transform.
7. Boundary segments are stitched into continuous polylines by plate pair and boundary regime. Each path is anchored to the shared Voronoi-edge topology, then given a restrained multi-scale midpoint-displacement trace between junctions. This adds tectonic irregularity without raster grids or curve smoothing.
8. Cell-level elevation, latitude/temperature, humidity, precipitation, biome and flow attributes are computed from the Voronoi plate graph.
9. OSM contains plate-cell polygons, continuous shared plate-boundary ways and cell-graph river paths. Internal construction geometry is not exported.

## What is deliberately not used

- No regular raster or square grid.
- No Delaunay/TIN terrain evolution.
- No Stream Power / hillslope diffusion solver.
- No Mapgen2 pipeline.
- No Voronoi added as a decorative layer to another terrain generator.
- No post-generation curve smoothing.

## OSM tags

Plate cells use `openmap:terrain:type=plate_cell`, `openmap:plate:id`, `openmap:plate:crust`, and `openmap:continent`.

Continuous boundary ways use `openmap:terrain:type=plate_boundary` and `openmap:plate:boundary=convergent|divergent|transform`, together with both adjacent macro-plate IDs, relative normal velocity and the number of stitched Voronoi edge segments.

## Run

```sh
npm install --no-audit --no-fund
npm test
npm run generate -- --seed 20261212 --spacing 190 --output ../../data/generated/openmap-voronoi-world.osm
```

A smaller `--spacing` produces more cells. Valid spacing is 130–300 model units.

## Limitations

This is a deliberately simplified fictional-world model. Continental regions are connected graph-growth regions seeded at chosen map locations, and plate velocities are synthetic. The model demonstrates Voronoi-first topology and plate boundaries; it is not a reconstruction of Earth's actual plate map or a calibrated climate/geology simulation.
