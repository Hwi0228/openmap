# OpenMap

OpenMap is a collaborative fictional-world mapping platform built on the **OpenStreetMap software ecosystem**. It reuses upstream OSM software and protocols while storing only OpenMap's own map data. It does not import OpenStreetMap planet data or regional extracts.

## Product direction

- Use the upstream `openstreetmap-website` Rails application as the authoritative OSM API v0.6 and website implementation.
- Use upstream **iD** as the editor, without recreating its interface.
- Use `cgimap` only for the API endpoints it supports, alongside Rails.
- Host the upstream iD static build on GitHub Pages where practical.
- Keep PostgreSQL + PostGIS on Neon as a candidate, initializing the Rails schema only in a new, empty database.
- Evaluate Render for the Rails/API deployment; the existing FastAPI service is not a drop-in OSM API.

## Target architecture

| Component | Responsibility | Target |
|---|---|---|
| Website and editing API | Accounts, map browsing, changesets, history, OSM API v0.6 | Upstream `openstreetmap-website` |
| Editing UI | OSM-native map editing | Upstream iD |
| API acceleration | Supported read/download endpoints | `cgimap` alongside Rails |
| Primary data | OpenMap nodes, ways, relations, tags, versions, changesets | PostgreSQL + PostGIS (Neon candidate) |
| Static editor hosting | Serve upstream iD assets | GitHub Pages |
| Rendering | Render OpenMap-owned data | Evaluate upstream OSM renderer stack after API is stable |

No custom React/MapLibre interface is part of the product. The GitHub Pages workflow checks out the pinned upstream iD release and builds its original UI and assets.

## Data policy

- Do not import OSM planet files, regional extracts, or bulk OSM feature datasets into OpenMap.
- Do not migrate the legacy prototype's database tables. They contain no user map data and are not the target schema.
- Initialize the OSM Rails schema only in a fresh, empty OpenMap database when the editing backend is ready.
- Do not send OpenMap editing traffic to `api.openstreetmap.org`.

## Current implementation status

- `.github/workflows/deploy-pages.yml`: builds upstream iD `v2.41.2` and deploys its static files to GitHub Pages.
- The iD build is fail-closed: until OpenMap OAuth/API variables are configured, it uses the reserved `.invalid` domain instead of public OSM endpoints.
- `backend/`: legacy FastAPI + asyncpg prototype; not the target editing API.
- `database/migrations/001_initial.sql`: legacy prototype schema; do not migrate it.
- `docs/osm-architecture.md`: architecture decisions and constraints.
- `docs/osm-migration.md`: backend replacement and validation plan.

## Deployment

- GitHub Pages: https://hwi0228.github.io/openmap/
- Existing legacy API: https://openmap-api.onrender.com
- Repository: https://github.com/Hwi0228/openmap

The current Render service and Neon default branch are retained. Do not run schema migrations against the existing Neon default branch or overwrite the legacy database. The replacement editing service must use a fresh database.

## Development

Use upstream OSM software and its documented setup. Do not recreate a partial OSM API by hand or claim full v0.6 compatibility without conformance tests.

Never commit database URLs, OAuth client secrets, or other credentials.
