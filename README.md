# OpenMap

OpenMap is a collaborative fictional-world mapping platform built on the **OpenStreetMap software ecosystem**. It uses OpenStreetMap's editing model and software, but stores and serves **OpenMap's own map data**. It does not import OpenStreetMap planet data.

## Product direction

- Use the OpenStreetMap API v0.6 data model and editing protocol.
- Use the upstream `openstreetmap-website` Rails application as the authoritative API/site implementation.
- Use `cgimap` for the API endpoints it supports, while Rails remains the reference implementation and handles the endpoints cgimap does not implement.
- Use the upstream iD editor against OpenMap's own API.
- Keep the public map viewer on GitHub Pages where practical.
- Keep PostgreSQL + PostGIS on Neon if the upstream Rails schema can be initialized on a **new, empty database**.
- Evaluate Render for the Rails/API deployment; do not assume the current FastAPI service can host the full OSM stack unchanged.

## Target architecture

| Component | Responsibility | Target |
|---|---|---|
| Public viewer | Browse OpenMap maps | React + MapLibre on GitHub Pages |
| Base map | Geographic reference layer | OpenStreetMap raster tiles with attribution |
| Editing UI | OSM-style map editing | Upstream iD, configured for OpenMap |
| Editing API/site | OSM API v0.6, accounts, changesets, history | `openstreetmap-website` |
| API acceleration | Supported read/download endpoints | `cgimap` alongside Rails |
| Primary data | Nodes, ways, relations, tags, versions, changesets | PostgreSQL + PostGIS (Neon candidate) |
| Vector tiles | Viewer tiles from OpenMap data | OpenMap-owned tile pipeline |
| Raster tile stack | Mapnik / mod_tile / renderd | Evaluate after API and data flow are stable |

The GitHub Pages viewer and the editing service are separate deployables. The viewer must never send edits to `api.openstreetmap.org`; all editing traffic must target the OpenMap API.

## Data policy

- Do not import OSM planet files, regional extracts, or bulk OSM feature datasets into OpenMap.
- Do not migrate the legacy prototype's database tables. They contain no user map data and are not the target schema.
- Initialize the OSM Rails schema only in a fresh, empty OpenMap database when the editing backend is ready.
- Public OSM raster tiles are currently used as a visual reference layer; they are not copied into OpenMap's database. Respect the tile service's attribution and usage policy.

## Current implementation status

The original FastAPI schema and API are a prototype, **not an OSM API implementation**. They remain in the repository during the transition so that the existing deployment is not broken while the replacement is prepared.

- `backend/`: legacy FastAPI + asyncpg prototype; not the target editing API.
- `database/migrations/001_initial.sql`: legacy prototype schema; do not migrate it.
- `frontend/`: GitHub Pages MapLibre viewer with an OpenStreetMap raster base layer.
- `docs/osm-architecture.md`: architecture decisions and constraints.
- `docs/osm-migration.md`: replacement plan; no legacy data migration is required.

## Deployment

- Viewer: https://hwi0228.github.io/openmap/
- Legacy API: https://openmap-api.onrender.com
- Repository: https://github.com/Hwi0228/openmap

The current Render service and Neon default branch are retained. Do not run schema migrations against the existing Neon default branch or overwrite the legacy database. The replacement editing service must use a fresh database.

## Development

Use upstream OSM software and its documented setup. Do not recreate a partial OSM API by hand or claim full v0.6 compatibility without conformance tests.

Never commit database URLs, OAuth client secrets, or other credentials.
