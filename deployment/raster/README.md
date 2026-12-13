# OpenMap raster tile service

This service renders the existing OpenMap MapLibre GL style into raster PNG tiles for clients such as the iD editor, which accept XYZ raster backgrounds.

## Architecture

- Input style: https://openmap-renderer.onrender.com/style.json
- Input vector tiles: https://openmap-renderer.onrender.com/tiles/{z}/{x}/{y}.mvt
- Renderer: TileServer GL (server-side MapLibre GL rendering)
- Output: PNG XYZ tiles
- No OSM source data is downloaded or imported. The only map data source is the existing OpenMap renderer.

The existing PostGIS MVT service and its Neon-backed vector tile cache remain unchanged. This service requests MVT through that service, so cache misses and data revisions continue to be managed by the existing Neon cache. PNG rendering is performed on demand by TileServer GL; this initial deployment does not persist a second copy of PNG payloads in Neon.

## Endpoints

- `/`: TileServer GL landing page
- `/styles/openmap/style.json`: proxied OpenMap style
- `/styles/openmap/256/{z}/{x}/{y}.png`: 256 × 256 PNG tile
- `/styles/openmap/256/{z}/{x}/{y}@2x.png`: not enabled in this low-memory configuration

The tile renderer is configured with a single renderer per scale factor and no retina rendering to keep memory use modest on a small Render instance.

## iD editor

Use this custom background URL (Neon PNG cache proxy):

```text
https://openmap-raster-cache.onrender.com/styles/openmap/256/{zoom}/{x}/{y}.png
```

The TileServer GL origin remains at `https://openmap-raster.onrender.com`; iD should use the cache proxy so rendered PNGs are persisted in Neon Object Storage.

The iD custom background URL syntax supports `{zoom}` (or `{z}`), `{x}`, and `{y}`. Choose the custom background in the iD background panel after entering the template.

## Deployment

- Render service: `openmap-raster`
- Repository: `https://github.com/Hwi0228/openmap`
- Branch: `feat/openmap-raster`
- Docker context: `deployment/raster`
- Dockerfile: `deployment/raster/Dockerfile`
- Container port: `8080`

The service is independent of the Rails frontend and the MVT renderer. It does not need database credentials because all source-data and vector-tile caching remains in the existing renderer.
