# OpenMap PNG tile cache

A small HTTP cache proxy in front of the TileServer GL renderer. PNG tile bytes are persisted in **Neon Object Storage** on the isolated `openmap-rails` branch.

## Request flow

1. iD requests `/styles/openmap/256/{z}/{x}/{y}.png` from this service.
2. The proxy reads the current OpenMap data revision from the MVT renderer's `/stats/tiles` endpoint (cached in process for 10 seconds).
3. It looks up the PNG object in the private Neon bucket `openmap-png-tiles`.
4. On a cache miss, it requests the same tile from the TileServer GL origin (`openmap-raster`), validates the PNG signature, stores it in Neon, and returns it.
5. Subsequent requests return the stored PNG without invoking TileServer GL.

## Cache key and invalidation

Object key format:

```text
openmap/{style_revision}/data-{mvt_revision}/{z}/{x}/{y}.png
```

The MVT revision comes from the existing Postgres trigger-backed revision counter. When map objects are edited, the revision changes and the proxy uses a new object-key namespace. Style changes are invalidated by incrementing `OPENMAP_STYLE_REVISION` when deploying a new style.

Old revision objects are retained in Neon Object Storage so rollback remains possible. They can be pruned later with an explicit retention policy; no background deletion is performed automatically.

The proxy coalesces simultaneous requests for the same tile within one process. Neon S3 requests use a private bucket and scoped storage-only credentials. No Postgres database password is exposed to this service.

## Endpoints

- `GET /healthz`: health and storage identity
- `GET /stats`: in-process hit/miss/write/error counters
- `GET /styles/openmap/256/{z}/{x}/{y}.png`: cached XYZ PNG tile

Responses include `X-Cache: HIT|MISS|BYPASS` and `X-Map-Revision`.

## Environment

- `NEON_S3_ENDPOINT`
- `NEON_S3_REGION`
- `NEON_S3_ACCESS_KEY_ID`
- `NEON_S3_SECRET_ACCESS_KEY`
- `NEON_S3_BUCKET`
- `OPENMAP_RASTER_ORIGIN`
- `OPENMAP_REVISION_URL`
- `OPENMAP_STYLE_REVISION`

## Deployment

- Render service: `openmap-raster-cache`
- Region: Singapore
- Runtime: Python 3.12
- Docker context: `deployment/raster-cache`
- Port: `8080`

The existing MVT and TileServer GL services remain separate and unchanged.
