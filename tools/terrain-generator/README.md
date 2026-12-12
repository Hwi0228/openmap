# OpenMap terrain generator

The current generator combines an irregular Poisson-disc TIN with a simplified landscape-evolution model and an explicit Voronoi tectonic plate partition.

## Tectonic plate diagram

- 18 named plate nuclei define a finite planar Voronoi tessellation across the map extent.
- Each terrain vertex belongs to its nearest plate nucleus.
- Every shared Voronoi edge is calculated once by clipping the pair's perpendicular bisector against all other plate half-planes and the map rectangle.
- Plate boundary lines are exported as two-node OSM ways; Voronoi cell polygons and TIN faces are not exported.
- Boundary type is classified from relative normal plate velocity: convergent, divergent or transform.
- The renderer styles the three boundary classes separately.

The plate layout is an intentional fictional-world layout, not an attempt to reproduce modern Earth's observed plate geometry. Its velocity vectors are qualitative and do not represent measured plate motion.

## Terrain simulation

- Poisson-disc point placement; no regular raster or square grid.
- Delaunay TIN for vertex neighbourhoods and simulation connectivity.
- Simplified convergent-boundary uplift and divergent-basin subsidence.
- Stream-power incision, priority-flood drainage, flow accumulation and hillslope diffusion.
- Latitude/elevation temperature, precipitation and a simple orographic rain-shadow approximation.
- Adjacent terrain triangles are merged before OSM export; mesh cells remain internal.

## Run

```sh
npm install --no-audit --no-fund
npm test
npm run generate -- --seed 20261212 --spacing 10 --iterations 48 --output ../../data/generated/openmap-terrain-voronoi-plates.osm
```

The generated plate boundaries are saved as `geological=plate_boundary` line ways and tagged with:
- `openmap:plate:boundary=convergent|divergent|transform`
- `openmap:plate:left`
- `openmap:plate:right`
- `openmap:plate:relative_velocity`

## Limitations

This is a physically-inspired procedural model, not a calibrated plate-kinematics or landscape-evolution solver. The Voronoi partition is deliberately used to make plate regions and their boundaries explicit; it should not be interpreted as a scientific reconstruction of Earth's tectonic plates.
