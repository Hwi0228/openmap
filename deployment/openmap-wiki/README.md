# OpenMap Wiki deployment

This directory contains the Render deployment wrapper for the upstream TheTree wiki.

- The upstream engine, frontend, and Liberty skin are cloned and built into the Docker image.
- The `ip-location-api` country database is generated in the image build. TheTree only reads the country code, so the runtime does not need to run the updater before opening its HTTP port.
- Runtime GeoIP configuration is pinned to `ILA_FIELDS=country` with automatic updates disabled; a new image build refreshes the bundled database.
- The running container starts the already-built application with `node main.js`; it does not install packages, run Vite, or generate IP-location data at startup.
- The upstream application source is not patched by this wrapper.
- MongoDB and session secrets remain in Render environment variables and are deliberately not stored in this repository.

The free Render filesystem is ephemeral. Configuration changes made through the wiki admin UI may not survive replacement of the container unless a persistent configuration-storage strategy is added.
