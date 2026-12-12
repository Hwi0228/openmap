# OpenMap

OpenMap is a collaborative fictional-world mapping platform built on the **OpenStreetMap software ecosystem**. It reuses upstream OSM software and protocols while storing only OpenMap's own map data. It does not import OpenStreetMap planet data or regional extracts.

## Product direction

- Use the upstream `openstreetmap-website` Rails application as the authoritative OSM API v0.6 and website implementation.
- Use upstream **iD** as the editor, without recreating its editing interface.
- Use **MapLibre GL JS** as the browser-side map renderer, consuming vector tiles generated from OpenMap's PostGIS database.
- Generate MVT tiles with PostGIS `ST_AsMVT`; do not render PNG tiles on the server.
- Keep the upstream iD editor and the OpenMap vector map viewer as separate Pages entry points.

## Target architecture

| Component | Responsibility | Target |
|---|---|---|
| Website and editing API | Accounts, changesets, history, OSM API v0.6 | Upstream `openstreetmap-website` |
| Editing UI | OSM-native map editing | Upstream iD |
| Map browsing | Interactive vector map rendering | MapLibre GL JS on GitHub Pages |
| Vector tile API | Tile-bounded geometry extraction and MVT encoding | PostGIS `ST_AsMVT` on Render |
| Primary data | OpenMap nodes, ways, relations, tags, versions, changesets | PostgreSQL + PostGIS (Neon) |

## Data policy

- Do not import OSM planet files, regional extracts, or bulk OSM feature datasets into OpenMap.
- Do not migrate the legacy prototype's database tables. They contain no user map data and are not the target schema.
- Initialize the OSM Rails schema only in a fresh, empty OpenMap database when the editing backend is ready.
- Do not send OpenMap editing traffic to `api.openstreetmap.org`.

## Current implementation status

- `.github/workflows/deploy-pages.yml`: builds upstream iD `v2.42.3` and publishes it with the OpenMap MapLibre viewer.
- `frontend/map.html`: MapLibre GL JS vector map at `/map.html`.
- `deployment/renderer/`: PostGIS MVT service for OpenMap-owned data.
- `backend/`: legacy FastAPI + asyncpg prototype; not the target editing API.
- `database/migrations/001_initial.sql`: legacy prototype schema; do not migrate it.
- `docs/osm-architecture.md`: architecture decisions and constraints.
- `docs/osm-migration.md`: backend replacement and validation plan.

## Deployment

- GitHub Pages: https://hwi0228.github.io/openmap/
- Vector map: https://hwi0228.github.io/openmap/map.html
- Vector tile service: https://openmap-renderer.onrender.com
- Existing legacy API: https://openmap-api.onrender.com
- Repository: https://github.com/Hwi0228/openmap

The current Render services and Neon default branch are retained. Do not run schema migrations against the existing Neon default branch or overwrite the legacy database. The renderer reads only the isolated `openmap_osm` database.

## Development

Use upstream OSM software and its documented setup. Do not recreate a partial OSM API by hand or claim full v0.6 compatibility without conformance tests.

Never commit database URLs, OAuth client secrets, or other credentials.
