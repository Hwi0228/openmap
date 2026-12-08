# Upstream OpenStreetMap website/API deployment

This directory deploys the official OpenStreetMap Rails website and API, not a locally recreated interface.

## Upstream source

The Dockerfile checks out the upstream `openstreetmap-website` repository at:

`d6dda62f79c81856e6f429b302bbe75c5c9ea00b`

The upstream Rails application provides the website, accounts, OAuth provider, changesets, history, and OSM API v0.6. The container adds Puma as the production HTTP server and supplies deployment configuration.

OpenMap carries one narrowly scoped policy patch in `patches/disable-signup-email-confirmation.patch`: newly registered accounts are activated immediately instead of being left pending until an email confirmation link is used. Email addresses remain required for account identity and account-related communication. The upstream email-change confirmation flow is unchanged.

## Database safety

The service must use a **new, empty PostgreSQL + PostGIS database**. Do not point it at the existing prototype Neon branch or the legacy FastAPI schema.

The Render Blueprint deliberately requests `DATABASE_URL` as a manual environment variable. Add the connection string for the new isolated Neon database in the Render Dashboard; never commit it or paste it into source control.

Database initialization is disabled by default:

- `OPENMAP_DB_BOOTSTRAP=false`: start the app without running migrations.
- Set `OPENMAP_DB_BOOTSTRAP=true` only after verifying that `DATABASE_URL` targets the new, empty database. The entrypoint checks that the public schema has no application tables before running upstream `rails db:prepare`; it refuses to initialize a non-empty database.

No prototype tables are copied or migrated.

## Render deployment

A separate Blueprint is defined in this directory's `render.yaml`. It creates only the new `openmap-website` service and does not adopt or replace the existing `openmap-api` service.

The first sync is intentionally not auto-approved. Review the planned service, set the manual `DATABASE_URL`, and approve the sync from Render when ready.

The service uses Render's generated hostname through `RENDER_EXTERNAL_HOSTNAME`. Set the production host and database first; keep the app in a non-editing state until the iD OAuth client is registered and the Pages variables are configured.

## Current limitations

- This is the upstream Rails website/API layer; the renderer is not deployed yet.
- OpenMap has no imported OSM planet or regional data. The API database starts empty.
- The map tile endpoint must be replaced with an OpenMap-owned renderer before map browsing can show OpenMap features. The config intentionally disables OSM's public geocoder, Overpass, and routing endpoints.
- Email delivery is not required for initial signup; password-reset and account-notification email delivery still need SMTP configuration and a mail-job worker.
- OAuth client registration, storage persistence, backups, and production process sizing still require configuration.
