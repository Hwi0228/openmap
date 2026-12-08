# OpenMap

OpenMap is a collaborative fictional-world mapping platform built on the **OpenStreetMap software ecosystem**. It uses OpenStreetMap's editing model and software, but stores and serves **OpenMap's own map data**. It does not import OpenStreetMap planet data.

## Product direction

- Use the OpenStreetMap API v0.6 data model and editing protocol.
- Use the upstream `openstreetmap-website` Rails application as the authoritative API/site implementation.
- Use `cgimap` for the API endpoints it supports, while Rails remains the reference implementation and handles the endpoints cgimap does not implement.
- Use the upstream iD editor against OpenMap's own API.
- Keep the public map viewer on GitHub Pages where practical.
- Keep PostgreSQL + PostGIS on Neon if the upstream Rails migrations and required extensions are compatible.
- Evaluate Render for the Rails/API deployment; do not assume the current FastAPI service can host the full OSM stack unchanged.

## Target architecture

| Component | Responsibility | Target |
|---|---|---|
| Public viewer | Browse OpenMap maps | React + MapLibre on GitHub Pages |
| Editing UI | OSM-style map editing | Upstream iD, configured for OpenMap |
| Editing API/site | OSM API v0.6, accounts, changesets, history | `openstreetmap-website` |
| API acceleration | Supported read/download endpoints | `cgimap` alongside Rails |
| Primary data | Nodes, ways, relations, tags, versions, changesets | PostgreSQL + PostGIS (Neon candidate) |
| Vector tiles | Viewer tiles from OpenMap data | Existing PostGIS MVT endpoint during transition |
| Raster tile stack | Mapnik / mod_tile / renderd | Evaluate after API and data flow are stable |

The GitHub Pages viewer and the editing service are separate deployables. The viewer must never send edits to `api.openstreetmap.org`; all editing traffic must target the OpenMap API.

## Current implementation status

The original FastAPI schema and API are a prototype, **not an OSM API implementation**. They remain in the repository during the migration so that the existing deployment is not broken while the replacement is tested.

- `backend/`: legacy FastAPI + asyncpg prototype; not the target editing API.
- `database/migrations/001_initial.sql`: legacy OSM-inspired schema; not compatible with cgimap.
- `frontend/`: GitHub Pages map viewer using MapLibre and the legacy MVT endpoint.
- `docs/osm-architecture.md`: architecture decisions and constraints.
- `docs/osm-migration.md`: staged migration and validation plan.

## Deployment

- Viewer: https://hwi0228.github.io/openmap/
- Legacy API: https://openmap-api.onrender.com
- Repository: https://github.com/Hwi0228/openmap

The current Render service and Neon default branch are retained during migration. The OSM migration is developed on `feat/osm-native-stack` and tested against a separate Neon branch. Do not point production traffic at the new stack until the API, editor, database migrations, and deployment checks pass.

## Development

See the migration and architecture documents before changing API or database code. The upstream OSM Rails application has its own supported installation and database migration workflow; do not recreate its API database schema by hand.

Never commit database URLs, OAuth client secrets, or other credentials.
