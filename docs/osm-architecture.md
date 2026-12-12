# OpenMap architecture: OSM-native editing with vector rendering

## Goal

Build OpenMap by reusing upstream OpenStreetMap software, interfaces, protocols, and data models instead of maintaining a parallel OSM-inspired editing backend.

Data policy: OpenMap stores its own fictional-world data. No OpenStreetMap planet dump, regional extract, or bulk OSM feature dataset is imported into the primary database. Reusing software and protocols is separate from importing OSM data.

## Upstream components

### Website and API: openstreetmap-website

Use the upstream Rails application as the canonical website and API v0.6 implementation. It owns accounts, OAuth, changesets, history, API writes, and the authoritative database schema.

The production frontend is the Render service at https://openmap-website-hrzf.onrender.com. Its homepage remains the upstream Rails map UI and layer switcher.

### Editor: iD

Use the upstream iD editor without a custom recreation of its editing interface. The Rails website embeds iD and uses the existing OAuth configuration through OPENMAP_ID_APPLICATION.

The separate GitHub Pages build is intentionally left unchanged and is not the production frontend.

### Map browsing and rendering

The Rails homepage uses the upstream MapLibre-Leaflet integration to display the OpenMap vector style while preserving the existing Rails map controls and overlays.

The Render tile service reads only the isolated OpenMap Rails database and uses PostGIS ST_AsMVT and ST_AsMVTGeom to produce tile-bounded MVT layers. The style document is served at /style.json and vector tiles at /tiles/{z}/{x}/{y}.mvt.

The built-in Rails overlays for map notes, map data, and public GPS traces remain available. The Korean label "지도 문제를 해결하기 위해 오버레이를 활성화" is the section heading above these overlays.

### API acceleration: cgimap

Use cgimap only for endpoints it implements and only after the Rails-managed API database exists. It is an optimization layer, not a Rails replacement. Both applications must use the same Rails-compatible database.

## Database

The Rails application owns its schema. Do not hand-author a partial substitute. Test upstream migrations only against a fresh, isolated database. Do not migrate or modify the existing Neon default branch.

The vector tile service constructs way geometry from the Rails current-object tables at request time. It does not create a second copy of map objects or alter the upstream Rails schema.

## Hosting

- Render: upstream Rails website/API and PostGIS MVT tile service.
- Neon: isolated openmap_osm database for Rails data.
- GitHub Pages: existing build left unchanged; not the production frontend.
- Existing legacy FastAPI Render service and Neon default branch: retain unchanged.

## Non-goals

- Importing OSM planet data or regional extracts.
- Sending OpenMap edits to the public OSM API.
- Recreating the upstream iD editing interface.
- Replacing the upstream OSM API with a small hand-written subset while claiming full v0.6 compatibility.
- Enabling cgimap before the Rails schema and API behavior are verified.
