# OpenMap architecture: OSM-native editing with vector rendering

## Goal

Build OpenMap by reusing upstream OpenStreetMap software, interfaces, protocols, and data models instead of maintaining a parallel OSM-inspired editing backend.

**Data policy:** OpenMap stores its own fictional-world data. No OpenStreetMap planet dump, regional extract, or bulk OSM feature dataset is imported into the primary database. Reusing software and protocols is separate from importing OSM data.

## Upstream components

### Website and API: openstreetmap-website

Use the upstream Rails application as the canonical website and OSM API v0.6 implementation. It owns accounts, OAuth, changesets, history, API writes, and the authoritative database schema.

### Editor: iD

Use the upstream iD editor without a custom recreation of its editing interface. GitHub Pages builds a pinned upstream release and publishes the original HTML, CSS, JavaScript, and assets.

The build receives the OpenMap OAuth origin, API URL, and OAuth client ID through GitHub Actions variables. Until these are configured, the build uses `api.openmap.invalid` for both authentication and API traffic. This is a fail-closed placeholder: do not replace it with public OSM endpoints.

### Map browsing and rendering

Use MapLibre GL JS in the browser to render OpenMap vector tiles with WebGL. The Render tile service reads only the isolated OpenMap Rails database and uses PostGIS `ST_AsMVT` and `ST_AsMVTGeom` to produce tile-bounded MVT layers.

The viewer is a separate Pages entry point (`/map.html`); the upstream iD editor remains at the root. This keeps browsing/rendering separate from editing.

### API acceleration: cgimap

Use cgimap only for endpoints it implements and only after the Rails-managed API database exists. It is an optimization layer, not a Rails replacement. Both applications must use the same Rails-compatible database.

## Database

The Rails application owns its schema. Do not hand-author a partial substitute. Test upstream migrations only against a fresh, isolated database. Do not migrate or modify the existing Neon default branch.

The vector tile service constructs way geometry from the Rails current-object tables at request time. It does not create a second copy of map objects or alter the upstream Rails schema.

## Hosting

- GitHub Pages: upstream iD editor and MapLibre viewer.
- Render: upstream Rails website/API and PostGIS MVT tile service.
- Neon: isolated `openmap_osm` database for Rails data.
- Existing legacy FastAPI Render service and Neon default branch: retain unchanged.

## Non-goals

- Importing OSM planet data or regional extracts.
- Sending OpenMap edits to the public OSM API.
- Recreating the upstream iD editing interface.
- Replacing the upstream OSM API with a small hand-written subset while claiming full v0.6 compatibility.
- Enabling cgimap before the Rails schema and API behavior are verified.
