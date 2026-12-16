# OpenMap Wiki deployment

This directory contains the Render deployment wrapper for the upstream TheTree wiki.

- The upstream engine, frontend, and Liberty skin are cloned and built into the Docker image.
- The running container starts the already-built application with `node main.js`; it does not install packages or run Vite at startup.
- The upstream application source is not patched by this wrapper.
- MongoDB and session secrets remain in Render environment variables and are deliberately not stored in this repository.

The free Render filesystem is ephemeral. Configuration changes made through the wiki admin UI may not survive replacement of the container unless a persistent configuration-storage strategy is added.
