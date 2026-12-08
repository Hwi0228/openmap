from contextlib import asynccontextmanager
import os

import asyncpg
from fastapi import FastAPI, HTTPException, Response
from fastapi.middleware.cors import CORSMiddleware


DATABASE_URL = os.getenv("DATABASE_URL")
CORS_ORIGINS = [
    origin.strip()
    for origin in os.getenv(
        "CORS_ORIGINS",
        "http://localhost:5173",
    ).split(",")
    if origin.strip()
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.db_pool = None
    if DATABASE_URL:
        app.state.db_pool = await asyncpg.create_pool(
            DATABASE_URL,
            min_size=1,
            max_size=5,
            command_timeout=15,
        )
    try:
        yield
    finally:
        if app.state.db_pool is not None:
            await app.state.db_pool.close()


app = FastAPI(
    title="OpenMap API",
    version="0.1.0",
    description="API for a collaborative fictional-world map.",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.get("/api/health")
async def health():
    return {"status": "ok", "service": "openmap-api"}


@app.get("/api/health/db")
async def database_health():
    pool = app.state.db_pool
    if pool is None:
        raise HTTPException(status_code=503, detail="DATABASE_URL is not configured")
    try:
        async with pool.acquire() as connection:
            result = await connection.fetchval("SELECT PostGIS_Version()")
        return {"status": "ok", "postgis": result}
    except Exception as exc:
        raise HTTPException(status_code=503, detail="Database unavailable") from exc


@app.get("/api/v1/tiles/{z}/{x}/{y}.mvt")
async def vector_tile(z: int, x: int, y: int):
    if not 0 <= z <= 22:
        raise HTTPException(status_code=400, detail="Invalid zoom level")
    tile_count = 1 << z
    if not (0 <= x < tile_count and 0 <= y < tile_count):
        raise HTTPException(status_code=400, detail="Invalid tile coordinate")

    pool = app.state.db_pool
    if pool is None:
        raise HTTPException(status_code=503, detail="Database is not configured")

    query = """
    WITH bounds AS (
        SELECT ST_TileEnvelope($1, $2, $3) AS geom
    ),
    way_features AS (
        SELECT
            w.id,
            ST_AsMVTGeom(w.geom, b.geom, 4096, 64, true) AS geom,
            COALESCE((
                SELECT jsonb_object_agg(t.key, t.value)
                FROM object_tags AS t
                WHERE t.object_type = 'way' AND t.object_id = w.id
            ), '{}'::jsonb) AS tags
        FROM ways AS w
        CROSS JOIN bounds AS b
        WHERE w.visible AND w.geom && b.geom
    ),
    node_features AS (
        SELECT
            n.id,
            ST_AsMVTGeom(n.geom, b.geom, 4096, 64, true) AS geom,
            COALESCE((
                SELECT jsonb_object_agg(t.key, t.value)
                FROM object_tags AS t
                WHERE t.object_type = 'node' AND t.object_id = n.id
            ), '{}'::jsonb) AS tags
        FROM nodes AS n
        CROSS JOIN bounds AS b
        WHERE n.visible AND n.geom && b.geom
    )
    SELECT
        COALESCE((SELECT ST_AsMVT(f, 'ways', 4096, 'geom') FROM way_features AS f), ''::bytea)
        ||
        COALESCE((SELECT ST_AsMVT(f, 'nodes', 4096, 'geom') FROM node_features AS f), ''::bytea)
    """
    async with pool.acquire() as connection:
        tile = await connection.fetchval(query, z, x, y)

    return Response(
        content=tile or b"",
        media_type="application/vnd.mapbox-vector-tile",
        headers={"Cache-Control": "public, max-age=30"},
    )
