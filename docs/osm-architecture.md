# OpenMap architecture: OpenStreetMap-native

## Goal

Build OpenMap with the OpenStreetMap software ecosystem from the start: reuse upstream software and protocols instead of maintaining a parallel, merely OSM-inspired map API.

**Data policy:** OpenMap stores its own fictional-world data. No OpenStreetMap planet dump, regional extract, or OSM-hosted map data is imported into OpenMap's primary database. Reusing software, schemas, protocols, and editor tooling is distinct from reusing OSM data.

## Decisions

### 1. Editing API and web application: openstreetmap-website

Use upstream `openstreetmap-website` as the canonical implementation of the OSM API v0.6 and its related account, changeset, history, and editor integration features.

Reasons:
- iD expects an OSM-compatible editing API, not the current OpenMap FastAPI routes.
- The Rails application provides the reference behavior for API operations and endpoints not implemented by cgimap.
- The API data model includes versioning, visibility/deletion, changesets, ordered way-node references, ordered relation members, tags, and historical state.

The current FastAPI API is not a drop-in substitute. It should remain only as a temporary legacy viewer/tile API until the replacement has passed validation.

### 2. API acceleration: cgimap beside Rails

Use cgimap only for the endpoints it implements and only after the Rails-managed API database exists.

Important constraints:
- cgimap does not create or migrate the API database schema.
- cgimap directly accesses the OSM API database.
- It implements a subset of API v0.6, not the entire Rails API.
- Rails remains required as the reference implementation and for endpoints/operations outside cgimap's scope, including important write and user-facing functionality.

Therefore cgimap is an optimization layer, not a replacement for `openstreetmap-website`.

### 3. Editor: upstream iD

Use the upstream iD editor and configure its OSM service to communicate exclusively with the OpenMap API.

iD documents custom deployments through replacement of its OSM service and custom OAuth2/API connection configuration. This is not achieved safely by merely embedding the public iD demo URL: that would target the public OSM service and could submit edits to the wrong database.

Deployment split:
- GitHub Pages hosts the public React/MapLibre viewer.
- The editor is served from the OpenMap Rails site/API origin initially, so the editor and API can share a coherent authentication and CORS configuration.
- The viewer links to the OpenMap editor. It must not silently fall back to `api.openstreetmap.org`.

A later build may host the static iD assets on GitHub Pages, but only after the custom OSM service and OAuth2 configuration are built and tested.

### 4. Database: PostgreSQL + PostGIS

Neon remains the preferred managed PostgreSQL candidate, but compatibility is a gate, not an assumption.

The existing schema is not cgimap-compatible:
- It uses `nodes`, `ways`, and `relations` as simplified current-object tables.
- It stores tags in a generic `object_tags` table.
- It stores geometry directly on nodes and ways.
- It does not implement the full Rails OSM API database schema, all constraints/indexes, API-specific current/history tables, or the full set of supporting tables.

The OSM Rails application owns its schema through its migrations. Do not hand-author a partial imitation of its tables. Run the upstream Rails migration workflow on an isolated database branch and verify every required extension, index, trigger, role privilege, and migration.

The current Neon default branch is retained unchanged. Migration experiments use a separate branch named `osm-native-stack`.

### 5. Map viewer and tiles

Keep React + MapLibre on GitHub Pages for the public viewer. During the transition, the existing PostGIS MVT endpoint can remain a read-only compatibility path.

Mapnik + mod_tile/renderd are candidates for a later raster-tile stack. They are not enabled yet: a renderer requires an explicit data pipeline from OpenMap edits into its rendering database. Do not point the renderer at OSM's public tile service or import OSM data to make the map appear populated.

## Hosting constraints

The current Render Free FastAPI service is not automatically a suitable host for Rails + cgimap:
- Rails needs a production web-server configuration, asset compilation, secrets, and storage configuration.
- cgimap is a FastCGI application and needs an HTTP/FCGI frontend or a compatible service topology.
- The two components must access the same OSM API database schema.
- Uploaded files and other persistent assets must not depend on an ephemeral container filesystem.
- Free-instance sleep/cold starts and resource limits must be tested.

Render remains a candidate, not a confirmed deployment target. If the combined Rails/FCGI runtime or persistent storage cannot be operated reliably there, keep the viewer on Pages and move the editing backend to a host that supports the required process topology. Do not dismantle the current Render service until a replacement is live.

## Non-goals

- Importing OSM planet data or regional extracts.
- Sending OpenMap edits to the public OSM API.
- Replacing the upstream OSM API with a small set of hand-written endpoints while claiming full v0.6 compatibility.
- Enabling cgimap before the Rails schema and its API behavior are verified.
- Enabling Mapnik/mod_tile before a correct OpenMap edit-to-render data pipeline exists.
