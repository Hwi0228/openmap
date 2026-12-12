# OpenMap vector tile service

This service generates Mapbox Vector Tiles (MVT) from the **OpenMap Rails database** using PostGIS `ST_AsMVT`. It does not rasterize images. The browser renders the returned vector features with MapLibre GL JS.

## Data boundary

The service reads only these tables from the isolated `openmap_osm` database:

- `current_nodes`
- `current_ways`
- `current_way_nodes`
- `current_way_tags`

It does not download, import, replicate, or query OpenStreetMap planet files, regional extracts, public tile servers, or public OSM APIs. The Neon database remains the source of truth.

## Endpoints

- `GET /health`: process liveness
- `GET /health/db`: PostGIS connectivity and visible OpenMap object counts
- `GET /tiles/{z}/{x}/{y}.mvt`: MVT tile with `areas` and `lines` source layers

Tiles use Web Mercator (EPSG:3857), vector extent 4096, a 64-unit buffer, and zoom levels 0–22. Tile geometry is assembled from Rails current-object tables for the requested tile bounds. The candidate-way bounding-box filter avoids rebuilding unrelated ways for every request.

## Client rendering

GitHub Pages publishes `frontend/map.html` at:

`https://hwi0228.github.io/openmap/map.html`

MapLibre GL JS fetches MVT tiles and renders polygons, roads, waterways, tectonic boundaries, and labels in the browser using WebGL. The existing upstream iD editor remains at the Pages root and is not replaced.

## Deployment

- Render service: `openmap-renderer`
- Dockerfile: `deployment/renderer/Dockerfile`
- Docker context: `deployment/renderer`
- Health check: `/health`
- Environment: `DATABASE_URL` set to the isolated Neon branch `openmap_osm`

The database URL is a secret and must never be committed. The service uses one Gunicorn worker with four threads to keep the free instance's memory footprint controlled. Each tile query has a 45-second statement timeout.

## Operational notes

- Render Free services can sleep when idle; the first tile request after sleep may be slow.
- The renderer returns vector features, not PNG images. CPU-heavy rasterization is moved to the browser GPU.
- PostGIS still performs candidate selection, geometry construction, clipping, and MVT encoding. This is not zero server work, but it avoids rendering a separate 256 × 256 image for every tile.
- The short HTTP cache is disposable. The Neon database remains authoritative.
- This initial implementation builds geometry from Rails node/way tables at request time. For very large datasets, a reviewed derived-geometry/index pipeline may be warranted; do not add geometry columns to the upstream Rails schema casually.
