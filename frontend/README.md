# OpenMap frontend

GitHub Pages publishes two separate entry points:

- `/`: upstream OpenStreetMap iD editor, built from the pinned `v2.42.3` release.
- `/map.html`: OpenMap-authored MapLibre GL JS viewer using OpenMap's MVT endpoint.

The viewer requests only `https://openmap-renderer.onrender.com/tiles/{z}/{x}/{y}.mvt`. It does not use public OSM raster/vector tiles or import external map data.

The editor build uses these GitHub Actions variables when configured:

- `OPENMAP_OAUTH_URL`: OpenMap website origin used for OAuth.
- `OPENMAP_API_URL`: OpenMap API v0.6 base URL.
- `OPENMAP_OAUTH_CLIENT_ID`: OAuth client ID registered for iD.

Until all three are configured, the build points iD at the reserved `.invalid` domain. This is deliberate: iD must not silently use the public OpenStreetMap API.
