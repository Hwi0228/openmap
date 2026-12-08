# OpenMap architecture: OpenStreetMap-native

## Goal

Build OpenMap by reusing upstream OpenStreetMap software, interfaces, protocols, and data models instead of maintaining a parallel OSM-inspired application.

**Data policy:** OpenMap stores its own fictional-world data. No OpenStreetMap planet dump, regional extract, or bulk OSM feature dataset is imported into the primary database. Reusing software and protocols is separate from importing OSM data.

## Upstream components

### Website and API: openstreetmap-website

Use the upstream Rails application as the canonical website and OSM API v0.6 implementation. It owns accounts, OAuth, changesets, history, API writes, and the authoritative database schema.

### Editor: iD

Use the upstream iD editor without a custom React recreation or custom tool UI. GitHub Pages builds a pinned upstream release and publishes the original iD HTML, CSS, JavaScript, and assets.

The build receives the OpenMap OAuth origin, API URL, and OAuth client ID through GitHub Actions variables. Until these are configured, the build uses `api.openmap.invalid` for both authentication and API traffic. This is a fail-closed placeholder: do not replace it with public OSM endpoints.

### API acceleration: cgimap

Use cgimap only for endpoints it implements and only after the Rails-managed API database exists. It is an optimization layer, not a Rails replacement. Both applications must use the same Rails-compatible database.

### Rendering

Evaluate the upstream OSM rendering stack after OpenMap's API and data flow are stable. A renderer must consume OpenMap's own edits; do not import OSM planet data to populate the map.

## Database

Neon remains a candidate managed PostgreSQL + PostGIS provider, but compatibility must be verified against the upstream Rails migration set.

The existing prototype schema is not compatible with Rails/cgimap:
- It stores simplified current objects in `nodes`, `ways`, and `relations`.
- It uses a generic `object_tags` table.
- It does not implement the complete Rails API schema, historical tables, constraints, indexes, and supporting tables.

The Rails application owns its schema. Do not hand-author a partial substitute. Test upstream migrations only against a fresh, isolated database. Do not migrate or modify the existing Neon default branch.

## Hosting

- GitHub Pages: upstream iD static assets.
- Render: candidate host for the Rails website/API; verify Ruby runtime, asset compilation, database connectivity, secrets, and process topology before cutover.
- Existing FastAPI Render service: retain until the replacement is proven.
- Neon default branch: retain unchanged.

## Non-goals

- Importing OSM planet data or regional extracts.
- Sending OpenMap edits to the public OSM API.
- Recreating the upstream iD interface.
- Replacing the upstream OSM API with a small hand-written subset while claiming full v0.6 compatibility.
- Enabling cgimap before the Rails schema and API behavior are verified.
