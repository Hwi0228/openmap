# OpenMap OSM-native implementation plan

## Safety boundaries

- Work directly on GitHub `main`.
- Preserve the current Render FastAPI service and Neon default branch.
- Do not migrate the legacy prototype database schema; it contains no map data and is not the target schema.
- Run upstream Rails migrations only against a new, empty database.
- Never point the editor at the public OSM editing API.

## Stage 1 — Upstream editor on GitHub Pages

- [x] Replace the custom React/MapLibre deployment with the upstream iD build.
- [x] Pin the iD release used by Pages.
- [x] Configure fail-closed API/OAuth placeholders so the editor cannot silently target public OSM.
- [ ] Verify the GitHub Actions build and Pages deployment.
- [ ] After the OpenMap Rails API and OAuth client are deployed, set `OPENMAP_OAUTH_URL`, `OPENMAP_API_URL`, and `OPENMAP_OAUTH_CLIENT_ID` as repository Actions variables.
- [ ] Verify all iD requests target the OpenMap origin.

## Stage 2 — Bring up the upstream OSM application

1. Pin a specific `openstreetmap-website` release/commit.
2. Use the upstream installation/deployment instructions as the reference.
3. Configure the canonical URL, OAuth, email, and storage.
4. Run upstream migrations against a disposable PostgreSQL database.
5. Test Neon compatibility on a new isolated branch/database using a direct connection.
6. Keep the existing Render service and Neon default branch unchanged.

Acceptance checks:
- Rails boots in production mode.
- Upstream migrations complete without hand-written replacement tables.
- `/api/versions`, `/api/capabilities`, `/api/0.6/map`, and representative object reads return compatible responses.
- No request is sent to the public OSM API.

## Stage 3 — Connect iD

1. Configure the Actions variables with the OpenMap website origin, API URL, and OAuth client ID.
2. Rebuild and deploy iD.
3. Verify read-only loading against OpenMap data.
4. Test create/update/delete and changeset upload only against isolated test data.

## Stage 4 — cgimap

1. Build cgimap from a pinned upstream revision.
2. Configure it against the same Rails-managed database.
3. Route only supported endpoints through cgimap; leave all other requests on Rails.
4. Compare supported endpoint behavior against Rails.

## Stage 5 — Rendering

Use upstream rendering components only after the API and edit-to-render pipeline are established. Do not introduce a custom viewer UI or import OSM source data.

## Stage 6 — Production cutover

Cut over only after the API, editor, database, OAuth, backup/restore, and deployment checks pass. Keep the old Render service available for rollback until the new stack is stable.
