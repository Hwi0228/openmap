import asyncio
import logging
import os
import time
from collections import defaultdict

import boto3
import httpx
from botocore.config import Config
from botocore.exceptions import ClientError
from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware
from starlette.concurrency import run_in_threadpool

logging.basicConfig(level=os.getenv("LOG_LEVEL", "INFO"))
logger = logging.getLogger("openmap-raster-cache")

S3_ENDPOINT = os.getenv("NEON_S3_ENDPOINT", "")
S3_REGION = os.getenv("NEON_S3_REGION", "ap-southeast-1")
S3_ACCESS_KEY = os.getenv("NEON_S3_ACCESS_KEY_ID", "")
S3_SECRET_KEY = os.getenv("NEON_S3_SECRET_ACCESS_KEY", "")
S3_BUCKET = os.getenv("NEON_S3_BUCKET", "openmap-png-tiles")
ORIGIN = os.getenv("OPENMAP_RASTER_ORIGIN", "https://openmap-raster.onrender.com").rstrip("/")
REVISION_URL = os.getenv(
    "OPENMAP_REVISION_URL", "https://openmap-renderer.onrender.com/stats/tiles"
)
STYLE_REVISION = os.getenv("OPENMAP_STYLE_REVISION", "1")
REVISION_TTL = max(2, int(os.getenv("OPENMAP_REVISION_TTL_SECONDS", "10")))
MAX_ZOOM = int(os.getenv("MAX_ZOOM", "22"))

s3 = None
if S3_ENDPOINT and S3_ACCESS_KEY and S3_SECRET_KEY:
    s3 = boto3.client(
        "s3",
        endpoint_url=S3_ENDPOINT,
        region_name=S3_REGION,
        aws_access_key_id=S3_ACCESS_KEY,
        aws_secret_access_key=S3_SECRET_KEY,
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            retries={"max_attempts": 2, "mode": "standard"},
            connect_timeout=5,
            read_timeout=15,
        ),
    )

app = FastAPI(title="OpenMap PNG Tile Cache", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["GET", "HEAD", "OPTIONS"],
    allow_headers=["*"],
    expose_headers=["X-Cache", "X-Map-Revision", "ETag"],
)

http: httpx.AsyncClient | None = None
revision_lock = asyncio.Lock()
tile_locks: dict[str, asyncio.Lock] = {}
tile_locks_guard = asyncio.Lock()
revision_value: str | None = None
revision_checked_at = 0.0
counters = defaultdict(int)
started_at = time.time()


@app.on_event("startup")
async def startup():
    global http
    http = httpx.AsyncClient(
        timeout=httpx.Timeout(45.0, connect=10.0),
        limits=httpx.Limits(max_connections=24, max_keepalive_connections=8),
        follow_redirects=True,
    )


@app.on_event("shutdown")
async def shutdown():
    if http is not None:
        await http.aclose()


async def current_revision() -> str:
    global revision_value, revision_checked_at
    now = time.monotonic()
    if revision_value is not None and now - revision_checked_at < REVISION_TTL:
        return revision_value

    async with revision_lock:
        now = time.monotonic()
        if revision_value is not None and now - revision_checked_at < REVISION_TTL:
            return revision_value
        try:
            response = await http.get(REVISION_URL)
            response.raise_for_status()
            payload = response.json()
            revision = payload.get("revision")
            if revision is None:
                raise ValueError("revision field missing from MVT renderer stats")
            revision_value = str(revision)
            revision_checked_at = now
            return revision_value
        except Exception as exc:
            logger.exception("Unable to read OpenMap data revision")
            if revision_value is not None and now - revision_checked_at <= REVISION_TTL * 3:
                return revision_value
            raise HTTPException(status_code=503, detail="Map revision temporarily unavailable") from exc


def cache_get(key: str):
    if s3 is None:
        return None, None
    try:
        result = s3.get_object(Bucket=S3_BUCKET, Key=key)
        return result["Body"].read(), result.get("ETag")
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        status = exc.response.get("ResponseMetadata", {}).get("HTTPStatusCode")
        if code in ("NoSuchKey", "NotFound", "404") or status == 404:
            return None, None
        raise


def cache_put(key: str, body: bytes):
    if s3 is None:
        raise RuntimeError("Neon Object Storage credentials are not configured")
    s3.put_object(
        Bucket=S3_BUCKET,
        Key=key,
        Body=body,
        ContentType="image/png",
        CacheControl="public, max-age=31536000, immutable",
        Metadata={"style-revision": STYLE_REVISION},
    )


async def lock_for(key: str) -> asyncio.Lock:
    async with tile_locks_guard:
        lock = tile_locks.get(key)
        if lock is None:
            lock = asyncio.Lock()
            tile_locks[key] = lock
        return lock


@app.get("/healthz")
async def health():
    return {
        "status": "ok" if s3 is not None else "degraded",
        "service": "openmap-raster-cache",
        "storage": "neon-object-storage",
        "storage_configured": s3 is not None,
        "bucket": S3_BUCKET,
    }


@app.get("/stats")
async def stats():
    return {
        "status": "ok",
        "data_revision": revision_value,
        "style_revision": STYLE_REVISION,
        "revision_ttl_seconds": REVISION_TTL,
        "cache": dict(counters),
        "uptime_seconds": round(time.time() - started_at, 1),
    }


@app.api_route("/styles/openmap/256/{z}/{x}/{y}.png", methods=["GET", "HEAD"])
async def png_tile(z: int, x: int, y: int):
    if z < 0 or z > MAX_ZOOM:
        raise HTTPException(status_code=400, detail="zoom out of range")
    dimension = 1 << z
    if x < 0 or y < 0 or x >= dimension or y >= dimension:
        raise HTTPException(status_code=400, detail="tile coordinate out of range")

    data_revision = await current_revision()
    key = f"openmap/{STYLE_REVISION}/data-{data_revision}/{z}/{x}/{y}.png"

    cached, etag = await run_in_threadpool(cache_get, key)
    if cached is not None and len(cached) >= 8 and cached[:8] == b"\x89PNG\r\n\x1a\n":
        counters["hits"] += 1
        headers = {
            "Cache-Control": "public, max-age=31536000, immutable",
            "X-Cache": "HIT",
            "X-Map-Revision": data_revision,
        }
        if etag:
            headers["ETag"] = etag
        return Response(content=cached, media_type="image/png", headers=headers)
    if cached is not None:
        counters["corrupt_entries"] += 1
        logger.error("Invalid PNG payload in Neon cache: %s", key)

    lock = await lock_for(key)
    async with lock:
        # Another request may have filled the cache while this request waited.
        if cached is None:
            cached, etag = await run_in_threadpool(cache_get, key)
        if cached is not None and len(cached) >= 8 and cached[:8] == b"\x89PNG\r\n\x1a\n":
            counters["hits"] += 1
            headers = {
                "Cache-Control": "public, max-age=31536000, immutable",
                "X-Cache": "HIT",
                "X-Map-Revision": data_revision,
            }
            if etag:
                headers["ETag"] = etag
            return Response(content=cached, media_type="image/png", headers=headers)

        upstream_url = f"{ORIGIN}/styles/openmap/256/{z}/{x}/{y}.png"
        try:
            upstream = await http.get(upstream_url)
        except httpx.HTTPError as exc:
            counters["upstream_errors"] += 1
            logger.exception("Raster origin request failed: %s", upstream_url)
            raise HTTPException(status_code=502, detail="Raster origin unavailable") from exc

        if upstream.status_code != 200:
            counters["upstream_errors"] += 1
            raise HTTPException(
                status_code=upstream.status_code,
                detail="Raster origin returned an error",
            )
        body = upstream.content
        if len(body) < 8 or body[:8] != b"\x89PNG\r\n\x1a\n":
            counters["upstream_errors"] += 1
            logger.error("Raster origin did not return a PNG: %s", upstream_url)
            raise HTTPException(status_code=502, detail="Raster origin returned invalid PNG")

        counters["misses"] += 1
        try:
            await run_in_threadpool(cache_put, key, body)
            counters["writes"] += 1
            cache_status = "MISS"
        except Exception:
            counters["write_errors"] += 1
            logger.exception("Could not persist PNG tile to Neon Object Storage: %s", key)
            cache_status = "BYPASS"

        return Response(
            content=body,
            media_type="image/png",
            headers={
                "Cache-Control": "public, max-age=31536000, immutable",
                "X-Cache": cache_status,
                "X-Map-Revision": data_revision,
            },
        )
