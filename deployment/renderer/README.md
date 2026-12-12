# OpenMap Mapnik tile renderer

This service uses the upstream Mapnik rendering engine to produce raster PNG tiles from the **OpenMap Rails database**. It is deployed at `https://openmap-renderer.onrender.com` and serves `/tiles/{z}/{x}/{y}.png`.

## Data boundary

The renderer reads only these tables from the isolated `openmap_osm` database:

- `current_nodes`
- `current_ways`
- `current_way_nodes`
- `current_node_tags`
- `current_way_tags`

It does not download, import, replicate, or query OpenStreetMap planet files, regional extracts, public tile servers, or public OSM APIs. Empty OpenMap data therefore produces an intentionally empty base map.

## Endpoints

- `GET /health`: process liveness
- `GET /health/db`: PostGIS connectivity and OpenMap object counts
- `GET /tiles/{z}/{x}/{y}.png`: Mapnik raster tile

Tiles use Web Mercator (EPSG:3857), 256 × 256 pixels, and zoom levels 0–22. A small in-process LRU cache reduces repeated database work; it is disposable and does not store map data.

## Render deployment

Create a Docker web service from this repository:

- Name: `openmap-renderer`
- Region: Singapore
- Plan: Free for initial smoke testing
- Dockerfile: `deployment/renderer/Dockerfile`
- Docker context: `deployment/renderer`
- Health check: `/health`
- Environment: `DATABASE_URL` set to the isolated Neon branch `openmap_osm`
- Environment: `OPENMAP_WEBSITE_ORIGIN=https://openmap-website-hrzf.onrender.com`

The database URL is a secret and must never be committed.

## Rendering model

Mapnik's PostGIS input plugin reads the upstream Rails current-object tables directly. The SQL assembles way geometries from ordered node references and pivots the current way tags into style attributes. No second copy of map objects or imported OSM dataset is created.

The initial stylesheet is deliberately lightweight: land use, water, buildings, roads, and waterways. It is an OpenMap style, not a copy of the public OSM Carto tile service. More detailed cartography can be added without changing the data boundary.

## Operational notes

- Render Free services can sleep when idle; the first tile request after sleep may be slow.
- The in-memory cache is lost on restart and is not a durable tile store.
- The Neon database is the source of truth. The renderer has read-only application behavior.
- The Rails database schema has no geometry columns for current objects; the renderer constructs geometry at query time from the Rails latitude/longitude and way-node tables. For large maps, add maintained PostGIS geometry/indexes via a reviewed Rails-compatible migration or a dedicated derived-data pipeline.
- This first deployment is a direct Mapnik raster endpoint, not the full `mod_tile/renderd` cache topology. It keeps the initial service small and can later be moved behind renderd without changing the tile URL contract.


## Environmental terrain style

The terrain layer renders dissolved biome and mountain polygons rather than TIN
faces. Environmental elevation values drive multiple bare-rock tones; desert,
tundra, woodland, wetland, scrub, grassland, and water each have distinct fills.
The analysis mesh itself is never rendered as a polygon boundary layer.
