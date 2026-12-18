# Upstream OpenStreetMap website/API deployment

This directory deploys the official OpenStreetMap Rails website and API, not a locally recreated interface.

## Upstream source

The Dockerfile checks out the upstream openstreetmap-website repository at:

d6dda62f79c81856e6f429b302bbe75c5c9ea00b

The upstream Rails application provides the website, accounts, OAuth provider, changesets, history, and OSM API v0.6. The container adds Puma as the production HTTP server and supplies deployment configuration.

The service at https://openmap-website-hrzf.onrender.com is the production website and frontend. Its homepage uses the upstream Rails map UI, including the existing layer switcher, map notes, map data, public GPS traces, and embedded iD editor.

OpenMap carries one narrowly scoped policy patch in patches/disable-signup-email-confirmation.patch: newly registered accounts are activated immediately instead of being left pending until an email confirmation link is used. Email addresses remain required for account identity and account-related communication. The upstream email-change confirmation flow is unchanged.

## iD editor OAuth

The embedded upstream iD editor reads its OAuth client ID from the Rails id_application setting. The entrypoint maps the Render environment variable OPENMAP_ID_APPLICATION to that setting.

Register an OAuth 2 application on the OpenMap website with the website origin as its redirect URI, then set only its Client ID as OPENMAP_ID_APPLICATION in Render. Do not put the Client Secret in this variable. Without the Client ID, the upstream website intentionally reports that iD is not configured.

The GitHub Pages build of iD has separate build-time variables (OPENMAP_OAUTH_CLIENT_ID, OPENMAP_OAUTH_URL, and OPENMAP_API_URL); those do not configure the Rails-embedded editor. GitHub Pages is intentionally left unchanged and is not the production frontend.

## Base map and overlays

The Rails homepage uses the upstream MapLibre-Leaflet integration for vector-style base layers. Its only configured base layer is OpenMap:

- Style URL: https://openmap-renderer.onrender.com/style.json
- Vector tiles: https://openmap-renderer.onrender.com/tiles/{z}/{x}/{y}.mvt
- No public OSM tile, CyclOSM, HOT, MapTiler, or other third-party base layers are configured as fallbacks.

The upstream layer panel already provides the map-notes, map-data, and public-GPS-traces overlays. The Korean text "지도 문제를 해결하기 위해 오버레이를 활성화" is the section heading for those overlays, not a separate overlay. These controls remain part of the Rails UI.

## Database safety

The service must use the isolated PostgreSQL + PostGIS database openmap_osm. Do not point it at the existing prototype Neon branch or the legacy FastAPI schema.

The Render Blueprint deliberately requests DATABASE_URL as a manual environment variable. Add the connection string for the new isolated Neon database in the Render Dashboard; never commit it or paste it into source control.

Database initialization is disabled by default:

- OPENMAP_DB_BOOTSTRAP=false: start the app without running migrations.
- Set OPENMAP_DB_BOOTSTRAP=true only after verifying that DATABASE_URL targets the new, empty database. The entrypoint checks that the public schema has no application tables before running upstream rails db:prepare; it refuses to initialize a non-empty database.

No prototype tables are copied or migrated.

## Current limitations

- The vector style currently renders the feature classes exposed by the MVT service: land use, natural areas, parks, buildings, roads, waterways, tectonic boundaries, and way labels.
- Point features and relation-derived geometry are not yet included in the MVT service.
- The embedded iD editor remains a separate editing interface and is not replaced by MapLibre.
- Email delivery, persistent storage, backups, and production process sizing still require configuration.


## Road-name lookup API

The read-only road lookup is exposed on the same public host as the OSM-compatible website:

`GET https://openmap.kro.kr/api/0.6/roads?name=설해항대로`

This follows the OSM API v0.6 path and response negotiation. XML is the default, matching the OSM API; JSON is available with `?format=json` or `Accept: application/json`.

Query parameters:

- `name` (required): value matched against `name`, `name:ko`, and `name:en`.
- `match`: `exact` (default), `prefix`, or `contains`; matching is case-insensitive.
- `limit`: maximum distinct road names, from 1 to 500 (default 100).

The XML response uses standard OSM `<osm>`, `<node>`, `<way>`, `<nd>`, and `<tag>` elements. OpenMap adds a namespaced `<openmap:roads>` extension containing aggregate road length, segment count, bounding box, recommended map center/zoom, per-way length and lane counts, and connected intersections. JSON returns the same road aggregates plus each way's tags, ordered centerline coordinates, and GeoJSON LineString geometry.

Additional response fields:

- `center`: midpoint of the road's combined bounding box (`lat`, `lon`), suitable as an initial map camera target.
- `recommended_zoom`: estimated MapLibre/Slippy-map zoom for fitting the road's bounding box in a typical desktop viewport; it is a suggestion, not a guaranteed exact fit for every viewport.
- `ways[].centerline`: GeoJSON LineString built from the ordered OSM way nodes. Coordinates use GeoJSON order: longitude, latitude.
- `ways[].lane_details`: explicit `total`, `forward`, `backward`, and turn-lane tag values when present. Original tags remain available in `ways[].tags`.
- `intersections[]`: named OSM nodes and shared OSM nodes connecting the selected road to other visible highway ways. Each item includes `node_id`, `name` (resolved in `name:ko`, `name`, `name:en` order), optional `name_ko`/`name_en`, coordinates, and connected way IDs, names, road classes, lane counts, and bridge/tunnel/layer tags. A named node is returned even when no other highway way shares it; an unnamed node is returned when it connects to another highway.

Intersection detection is topological: another highway must share the same OSM node ID. A geometric crossing without a shared node is not reported as a connected intersection; bridge/tunnel and layer tags are included so clients can distinguish grade-separated structures. Missing lane tags remain null/absent rather than being inferred.

Length is calculated per way using PostGIS `ST_Length(geometry::geography)` and summed across ways sharing the selected road name. Coordinates are WGS84. The endpoint does not write to the database and does not alter the standard OSM API node/way endpoints.

Examples:

```bash
curl -H 'Accept: application/xml' \
  'https://openmap.kro.kr/api/0.6/roads?name=%EC%84%A4%ED%95%B4%ED%95%AD%EB%8C%80%EB%A1%9C'

curl -H 'Accept: application/json' \
  'https://openmap.kro.kr/api/0.6/roads?name=%EC%84%A4%ED%95%B4%ED%95%AD%EB%8C%80%EB%A1%9C'
```
