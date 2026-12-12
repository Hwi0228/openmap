# OpenMap physical terrain generator (TIN-LEM)

This generator replaces Mapgen2's Voronoi-region export with a graph-based landscape evolution model over a **Poisson-disc sampled Delaunay triangulated irregular network (TIN)**.

It is designed specifically to avoid the previous visual failure: simulation triangles and Voronoi cells are never exported as individual OSM features.

## Model

1. **Irregular sampling:** Poisson-disc points create a nonuniform, non-raster vertex distribution. Delaunay triangulation supplies the simulation connectivity.
2. **Continental crust:** three broad continental nuclei are used as a large-scale crustal prior. Their coast margins are gently perturbed by low-amplitude, multi-scale noise; the generator does not create a random archipelago.
3. **Plate kinematics:** moving plate seeds define local plate ownership. Relative normal velocity classifies convergent and divergent boundaries. Convergence contributes broad uplift; divergence contributes basin subsidence.
4. **Landscape evolution:** repeated graph-based iterations combine tectonic uplift, stream-power incision, and hillslope diffusion. The fluvial term follows the family of equations
   `E = K A^m S^n`.
5. **Hydrology:** a Priority-Flood-style depression fill builds a drainage receiver graph. Rainfall-weighted contributing area is accumulated downstream.
6. **Climate:** latitude bands, elevation lapse, maritime moisture supply and a simple orographic rain-shadow approximation determine temperature, precipitation and biome classes.
7. **Vector extraction:** land is clipped against the zero-elevation contour on TIN faces. Adjacent faces with the same biome and continent are unioned by cancelling shared edges. Only resulting multi-vertex region boundaries and river paths are exported. TIN faces are not exported.

## Environmental attributes

The OSM features include temperature, humidity, elevation, continentalness (distance to ocean), slope, accumulated erosion, local peak/valley position, water distance, flow accumulation, sunlight proxy, aspect proxy, latitude, wind speed/direction, soil fertility proxy and bedrock class.

These fields are model estimates, not observations. In particular, the climate and lithology parameters are intentionally simplified and must not be interpreted as calibrated Earth-science data.

## Run

```sh
npm install --no-audit --no-fund
npm test
npm run generate -- --seed 20261212 --spacing 25 --iterations 48 --output ../../data/generated/openmap-terrain.osm
```

- `--spacing`: Poisson minimum distance in model coordinates; smaller values increase TIN resolution.
- `--iterations`: landscape-evolution iterations.
- `--seed`: deterministic generation seed.

The world extent is longitude -180° to 180° and latitude -82° to 82° in an equirectangular export projection. The simulation itself is not a regular grid.

## Scientific basis and limitations

The implementation is an OpenMap-specific, explicit TIN approximation; it is **not** a direct port of Badlands or a full calibrated landscape-evolution solver. Badlands is a strong research LEM, but its documented workflow constructs its TIN from regularly sampled input datasets, which conflicts with OpenMap's no-grid requirement. The DavudK procedural-world project has a rich pipeline, but its documented landscape and climate stages use regular grids, so it was not adopted either.

The physical components here are based on established model families:
- Stream-power incision and uplift/diffusion landscape evolution: Braun & Willett (2013), *A very efficient O(n), implicit and parallel method to solve the stream power equation governing fluvial incision and landscape evolution*, DOI: 10.1016/j.geomorph.2012.10.008.
- Priority-Flood depression filling: Barnes, Lehman & Mulla (2014), *Priority-Flood: An optimal depression-filling and watershed-labeling algorithm for digital elevation models*, DOI: 10.1016/j.cageo.2013.04.024.

This is a procedural fictional world. It aims for coherent geomorphology, not a scientifically validated reconstruction of Earth.


## Explicit Voronoi plate partition

The earlier nearest-random-seed approximation has been replaced by 18 named, fixed plate nuclei. OpenMap constructs the exact bounded Voronoi diagram by clipping each seed-pair bisector against all other plate half-planes. Each shared edge is exported exactly once as a line feature. Relative normal velocity assigns a convergent, divergent or transform label. The plate layout and velocities are a fictional-world design, not measured Earth plate data.
