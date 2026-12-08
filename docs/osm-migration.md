# OpenMap OSM-native migration plan

## Safety boundary

This migration is staged. The current GitHub `main`, Render FastAPI service, and Neon default branch are not overwritten during the initial work.

Working targets:
- Git branch: `feat/osm-native-stack`
- Neon test branch: `osm-native-stack`
- Neon project: existing `openmap` project

The existing `nodes`, `ways`, `relations`, and `changesets` tables were inspected and contained zero rows at the start of this migration. This makes a future schema replacement simpler, but it does not authorize destructive changes to the default branch.

## Stage 1 — Architecture and compatibility gate

- [x] Confirm the current FastAPI schema is not the OSM API database schema.
- [x] Confirm cgimap expects an existing Rails-compatible API database and implements only a subset of API v0.6.
- [x] Preserve the GitHub Pages viewer and existing Render service during migration.
- [x] Create isolated Git and Neon working branches.
- [ ] Verify the exact upstream Rails release, Ruby/Rails versions, database extensions, and migration behavior.
- [ ] Verify Neon privileges and extension support against the upstream migration set.
- [ ] Decide whether Render can run the Rails + FCGI topology within its operational limits.

## Stage 2 — Bring up the upstream OSM application

1. Pin a specific upstream `openstreetmap-website` release/commit; do not build production from a floating branch.
2. Use the upstream Docker/development setup as the local reference environment.
3. Configure the Rails application for OpenMap branding, canonical URL, email, OAuth2, and storage.
4. Run the upstream Rails migrations against a disposable PostgreSQL database first.
5. Repeat the migration test on the isolated Neon branch using the direct (non-pooled) database connection.
6. Do not use the existing simplified `001_initial.sql` as a substitute for Rails migrations.

Acceptance checks:
- Rails boots in production mode.
- Rails database migrations complete without skipped or manually patched schema steps.
- `/api/versions`, `/api/capabilities`, `/api/0.6/map`, and representative node/way/relation reads return OSM API-compatible responses.
- No request is sent to the public OSM API.

## Stage 3 — iD editor integration

1. Build and serve upstream iD from the OpenMap editing origin.
2. Replace/configure iD's OSM service so all reads and writes target the OpenMap API.
3. Configure OAuth2 against OpenMap's own account service.
4. Configure CORS and allowed origins for the GitHub Pages viewer.
5. Verify read-only editing loads, then test create/update/delete and changeset upload only on test data.

Acceptance checks:
- The editor loads OpenMap's own data.
- The editor's API requests target only the configured OpenMap API.
- A test edit creates the expected changeset and object versions in the isolated database.
- Version conflicts and validation errors are surfaced correctly.

## Stage 4 — cgimap

1. Build cgimap from a pinned upstream revision.
2. Configure it to use the same Rails-managed API database.
3. Route only the endpoints supported by cgimap through it; leave all other endpoints on Rails.
4. Compare response semantics against the Rails implementation.

Acceptance checks:
- cgimap and Rails return equivalent results for supported read/download endpoints.
- Unsupported operations continue to route to Rails.
- API behavior remains correct for empty databases and test fixtures.

## Stage 5 — Viewer and rendering

- Keep the GitHub Pages React/MapLibre viewer.
- Replace the viewer's legacy API dependency only after the target tile/data API is selected.
- Keep the existing PostGIS MVT endpoint temporarily if it can read the canonical OSM API database without introducing a second source of truth.
- Evaluate Mapnik + mod_tile/renderd only after an explicit, tested pipeline can update the rendering database from OpenMap edits.

## Stage 6 — Production cutover

Cut over only after:
- Rails, iD, cgimap routing, and database migrations pass in the isolated environment.
- A backup/restore test is complete.
- Production secrets and object storage are configured.
- Render (or the selected host) passes cold-start, health, and persistence tests.
- The viewer's API base URL and editor link point to OpenMap endpoints.
- The previous API remains available for rollback until the new stack is stable.

## Rollback

Do not drop the legacy schema or delete the current Render service as part of initial migration. Keep the old viewer/API path until the new stack has passed the production acceptance checks. Database branch experiments are disposable; production schema changes require a separate reviewed migration and explicit cutover.
