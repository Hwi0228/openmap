# OpenMap vector tile service

This service generates Mapbox Vector Tiles (MVT) from the OpenMap Rails database using PostGIS ST_AsMVT. The browser renders the returned vector features with MapLibre GL JS through the Rails website's existing MapLibre-Leaflet adapter.

## Data boundary

The service reads only these tables from the isolated openmap_osm database:

- current_nodes
- current_ways
- current_way_nodes
- current_way_tags
- current_relations
- current_relation_members
- current_relation_tags
- current_node_tags (for relation label nodes)

It does not download, import, replicate, or query OpenStreetMap planet files, regional extracts, public tile servers, or public OSM APIs. The Neon database remains the source of truth.

## Endpoints

- GET /health: process liveness
- GET /health/db: PostGIS connectivity and visible OpenMap object counts
- GET /stats/tiles: read-only cache statistics for the GitHub Pages dashboard
- GET /style.json: MapLibre GL style document used by the Rails homepage
- GET /tiles/{z}/{x}/{y}.mvt: MVT tile with areas and lines source layers

Tiles use Web Mercator (EPSG:3857), vector extent 4096, a 64-unit buffer, and zoom levels 0–22. Tile geometry is assembled from Rails current-object tables for the requested tile bounds. The candidate-way bounding-box filter avoids rebuilding unrelated ways for every request.

## Client rendering

The production frontend is the upstream Rails website at https://openmap-website-hrzf.onrender.com. Its native layer switcher loads the OpenMap style from /style.json and requests MVT tiles from this service. The existing map-notes, map-data, and public-GPS-traces overlays remain in the Rails interface. The embedded iD editor and its OAuth flow are not replaced.

GitHub Pages hosts the tile operations dashboard at https://hwi0228.github.io/openmap/tiles.html. The dashboard reads only the public, read-only `/stats/tiles` endpoint; database credentials remain on the renderer.

## Deployment

- Render service: openmap-renderer
- Dockerfile: deployment/renderer/Dockerfile
- Docker context: deployment/renderer
- Health check: /health
- Environment: DATABASE_URL set to the isolated Neon branch openmap_osm

The database URL is a secret and must never be committed. The service uses one Gunicorn worker with four threads to keep the free instance's memory footprint controlled. Each tile query has a 45-second statement timeout.

## Operational notes

- `/stats/tiles` reports current-revision tile count, stored byte size, zoom-level distribution, and the latest 100 generated tile coordinates. It does not expose database credentials or tile payloads.

- Render Free services can sleep when idle; the first tile request after sleep may be slow.
- The renderer returns vector features, not PNG images. CPU-heavy rasterization is moved to the browser GPU.
- Administrative boundaries follow the OSM data model: `type=boundary` with `boundary=administrative`, `admin_level`, relation-owned names/refs, `outer`/`inner` way members, and optional `label`/`admin_centre` node members. Historical `type=multipolygon` administrative relations and directly tagged `boundary=administrative` ways are also accepted.
- Shared boundary ways are emitted once per referencing administrative relation, so adjacent jurisdictions can reuse the same way with different `admin_level` and names. `label` nodes take precedence over `admin_centre` nodes for relation labels.
- The renderer follows OSM Carto's administrative-boundary zoom hierarchy: major levels 2–4 appear first, and progressively smaller levels appear at higher zooms; labels are placed along boundary ways at level-specific zooms. `admin_level` is passed through as a string because its administrative meaning is jurisdiction-specific.
- Apply `database/migrations/003_administrative_boundary_cache.sql` after migration 002 on the isolated `openmap_osm` branch so edits to relations, relation members, relation tags, and boundary-label node tags invalidate cached tiles.
- PostGIS still performs candidate selection, geometry construction, clipping, and MVT encoding. This is not zero server work, but it avoids rendering a separate 256 × 256 image for every tile.
- Generated MVT tiles are persisted in `openmap_vector_tile_cache` in the same isolated Neon `openmap_osm` database as the source map data. Cache keys include the zoom, x/y coordinates, and a data revision.
- Statement-level triggers on `current_nodes`, `current_ways`, `current_way_nodes`, and `current_way_tags` advance the cache revision after map edits. Requests then ignore tiles from older revisions; stale generations are opportunistically removed on cache misses.
- Neon remains the only persistent storage system for both source map data and generated vector tiles. No Redis, S3, MBTiles, or PMTiles service is required.
- Cache schema is defined in `database/migrations/002_vector_tile_cache.sql` and must be applied to the isolated `openmap_osm` database.
- On a cache miss, geometry is still built from Rails node/way tables. On a cache hit, the MVT is returned directly from Neon without rebuilding geometry.


## Road metadata API

`GET /roads/search` searches named roads in the isolated `openmap_osm` database and calculates their lengths from the current way-node geometry.

Query parameters:

- `name` (required): road name.
- `match` (optional): `exact` (default), `prefix`, or `contains`; matching is case-insensitive and checks `name`, `name:ko`, and `name:en`.
- `limit` (optional): maximum number of distinct road names, 1–100 (default 20).
- `include_segments` (optional): include individual way details (default `true`).
- `include_geometry` (optional): include each segment's GeoJSON LineString (default `false`; requires segments).

Example:

```http
GET /roads/search?name=%EC%84%A4%ED%95%B4%ED%95%AD%EB%8C%80%EB%A1%9C
```

Each road result includes total length in metres and kilometres, segment count, road classes, lane/speed/surface/oneway metadata, and a WGS84 bounding box. Segment details include way ID, version, length, node count, endpoint coordinates, tags, and optional GeoJSON. Length is calculated with PostGIS `ST_Length(geom::geography)`, so it is measured on the WGS84 ellipsoid rather than in Web Mercator map units.

The endpoint is read-only. It does not edit map objects or write to the database.
