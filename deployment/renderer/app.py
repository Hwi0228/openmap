import os
import shutil
import threading
import time
from collections import deque
from datetime import datetime, timezone
from flask import Flask, Response, abort, jsonify
import psycopg2


app = Flask(__name__)
MAX_ZOOM = 22

DATABASE_URL = os.environ.get("DATABASE_URL", "")

# In-process telemetry. The renderer currently runs one instance and one
# Gunicorn worker; the lock keeps threaded request updates consistent.
_telemetry_lock = threading.Lock()
_active_generations = {}
_tile_events = deque(maxlen=5000)
_lifetime_counts = {"cache_hits": 0, "cache_misses": 0, "generation_errors": 0}
_cpu_sample = None


def _record_tile_event(kind):
    now = time.time()
    with _telemetry_lock:
        _tile_events.append((now, kind))
        if kind in _lifetime_counts:
            _lifetime_counts[kind] += 1


def _read_int(path):
    try:
        with open(path, "r", encoding="ascii") as handle:
            value = handle.read().strip()
        return None if value == "max" else int(value)
    except (OSError, ValueError):
        return None


def _runtime_stats():
    global _cpu_sample
    now = time.monotonic()
    cpu_usage = None
    cpu_quota = None
    try:
        with open("/sys/fs/cgroup/cpu.max", "r", encoding="ascii") as handle:
            quota, period = handle.read().split()
        if quota != "max":
            cpu_quota = int(quota) / int(period)
    except (OSError, ValueError, ZeroDivisionError):
        pass

    try:
        with open("/sys/fs/cgroup/cpu.stat", "r", encoding="ascii") as handle:
            cpu_values = dict(
                line.split() for line in handle if len(line.split()) == 2
            )
        usage_usec = int(cpu_values.get("usage_usec", "0"))
        with _telemetry_lock:
            previous = _cpu_sample
            _cpu_sample = (now, usage_usec)
        if previous and cpu_quota:
            elapsed = now - previous[0]
            if elapsed > 0:
                used_cores = (usage_usec - previous[1]) / 1_000_000 / elapsed
                cpu_usage = min(100.0, max(0.0, used_cores / cpu_quota * 100.0))
    except (OSError, ValueError):
        pass

    memory_used = _read_int("/sys/fs/cgroup/memory.current")
    memory_limit = _read_int("/sys/fs/cgroup/memory.max")
    try:
        disk = shutil.disk_usage("/")
        disk_stats = {"used_bytes": disk.used, "total_bytes": disk.total,
                      "free_bytes": disk.free,
                      "used_percent": round(disk.used / disk.total * 100, 2) if disk.total else None,
                      "kind": "container filesystem (ephemeral)"}
    except OSError:
        disk_stats = None

    cutoff = time.time() - 300
    with _telemetry_lock:
        recent = [kind for timestamp, kind in _tile_events if timestamp >= cutoff]
        active = list(_active_generations.values())
        lifetime = dict(_lifetime_counts)

    return {
        "cpu": {
            "usage_percent_of_limit": round(cpu_usage, 2) if cpu_usage is not None else None,
            "quota_cores": round(cpu_quota, 3) if cpu_quota is not None else None,
        },
        "memory": {
            "used_bytes": memory_used,
            "limit_bytes": memory_limit,
            "used_percent": round(memory_used / memory_limit * 100, 2)
                if memory_used is not None and memory_limit else None,
        },
        "filesystem": disk_stats,
        "active_generations": sorted(active, key=lambda item: item["started_at"]),
        "recent_5m": {
            "tile_requests": len(recent),
            "cache_hits": recent.count("cache_hits"),
            "cache_misses": recent.count("cache_misses"),
            "generation_errors": recent.count("generation_errors"),
        },
        "lifetime": lifetime,
        "sampled_at": datetime.now(timezone.utc).isoformat(),
    }

STYLE = {
    "version": 8,
    "name": "OpenMap",
    "glyphs": "https://demotiles.maplibre.org/font/{fontstack}/{range}.pbf",
    "sources": {
        "openmap": {
            "type": "vector",
            "tiles": [
                "https://openmap-renderer.onrender.com/tiles/{z}/{x}/{y}.mvt"
            ],
            "minzoom": 0,
            "maxzoom": MAX_ZOOM,
            "attribution": "© OpenMap contributors"
        }
    },
    "layers": [
        {
            "id": "background",
            "type": "background",
            "paint": {"background-color": "#edf0e8"}
        },
        {
            "id": "ocean",
            "type": "fill",
            "source": "openmap",
            "source-layer": "areas",
            "filter": ["any",
                ["==", ["get", "plate_crust"], "oceanic"],
                ["all",
                    ["==", ["get", "natural"], "water"],
                    ["==", ["get", "water"], "sea"]
                ]
            ],
            "paint": {
                "fill-color": "#8ec5e5",
                "fill-outline-color": "#78b5d9",
                "fill-opacity": 1
            }
        },
        {
            "id": "landuse",
            "type": "fill",
            "source": "openmap",
            "source-layer": "areas",
            "filter": ["has", "landuse"],
            "paint": {
                "fill-color": [
                    "match", ["get", "landuse"],
                    "residential", "#e9e5d8",
                    "industrial", "#e6e0d8",
                    "commercial", "#eee5d7",
                    "forest", "#dce8d3",
                    "grass", "#e7eddc",
                    "#e9e5d8"
                ],
                "fill-opacity": 0.85
            }
        },
        {
            "id": "natural-areas",
            "type": "fill",
            "source": "openmap",
            "source-layer": "areas",
            "filter": ["has", "natural"],
            "paint": {
                "fill-color": [
                    "match", ["get", "natural"],
                    "water", "#8ec5e5",
                    "coastline", "#e5e2d4",
                    "wood", "#8fac79",
                    "forest", "#8fac79",
                    "grassland", "#cbd7a7",
                    "scrub", "#b9bd88",
                    "desert", "#e3c58c",
                    "tundra", "#d7ddd5",
                    "wetland", "#9fbeaa",
                    "bare_rock", "#b1a596",
                    "#e9e3d4"
                ],
                "fill-outline-color": "#a9b9a7",
                "fill-opacity": 1
            }
        },
        {
            "id": "parks",
            "type": "fill",
            "source": "openmap",
            "source-layer": "areas",
            "filter": ["==", ["get", "leisure"], "park"],
            "paint": {"fill-color": "#dcebd4"}
        },
        {
            "id": "buildings",
            "type": "fill",
            "source": "openmap",
            "source-layer": "areas",
            "filter": ["has", "building"],
            "paint": {
                "fill-color": "#d8d2c8",
                "fill-outline-color": "#c8c0b5"
            }
        },
        {
            "id": "waterways",
            "type": "line",
            "source": "openmap",
            "source-layer": "lines",
            "filter": ["has", "waterway"],
            "paint": {
                "line-color": "#347fae",
                "line-width": [
                    "interpolate", ["linear"], ["zoom"],
                    0, 1.8,
                    5, 2.4,
                    14, 3.8
                ]
            }
        },
        {
            "id": "tectonic-boundaries",
            "type": "line",
            "source": "openmap",
            "source-layer": "lines",
            "filter": ["==", ["get", "terrain_type"], "plate_boundary"],
            "paint": {
                "line-color": [
                    "match", ["get", "plate_boundary"],
                    "convergent", "#d95d50",
                    "divergent", "#55a9e8",
                    "transform", "#e5bd58",
                    "#56616b"
                ],
                "line-width": [
                    "interpolate", ["linear"], ["zoom"],
                    1, 1.2,
                    8, 2.6
                ]
            }
        },
        {
            "id": "road-casing",
            "type": "line",
            "source": "openmap",
            "source-layer": "lines",
            "filter": ["has", "highway"],
            "layout": {
                "line-cap": "round",
                "line-join": "round"
            },
            "paint": {
                "line-color": "#ffffff",
                "line-width": [
                    "interpolate", ["linear"], ["zoom"],
                    5, 1.1,
                    10, 3.2,
                    15, 7.5
                ]
            }
        },
        {
            "id": "roads",
            "type": "line",
            "source": "openmap",
            "source-layer": "lines",
            "filter": ["has", "highway"],
            "layout": {
                "line-cap": "round",
                "line-join": "round"
            },
            "paint": {
                "line-color": [
                    "match", ["get", "highway"],
                    "motorway", "#e7a47e",
                    "trunk", "#e9c18a",
                    "primary", "#f0c78e",
                    "#ffffff"
                ],
                "line-width": [
                    "interpolate", ["linear"], ["zoom"],
                    5, 0.45,
                    10, 1.5,
                    15, 4.0
                ]
            }
        },
        {
            "id": "feature-labels",
            "type": "symbol",
            "source": "openmap",
            "source-layer": "lines",
            "filter": ["all", ["has", "name"], ["!=", ["get", "name"], ""]],
            "layout": {
                "symbol-placement": "line",
                "text-field": ["get", "name"],
                "text-font": ["Open Sans Regular"],
                "text-size": [
                    "interpolate", ["linear"], ["zoom"],
                    10, 10,
                    16, 13
                ],
                "text-max-angle": 35
            },
            "paint": {
                "text-color": "#59636b",
                "text-halo-color": "#ffffff",
                "text-halo-width": 1.2
            }
        }
    ]
}

MVT_SQL = """
WITH tile_bounds AS (
    SELECT ST_TileEnvelope(%s, %s, %s) AS geom
),
expanded_bounds AS (
    SELECT ST_Expand(
        geom,
        (ST_XMax(Box2D(geom)) - ST_XMin(Box2D(geom))) * 64.0 / 4096.0
    ) AS geom
    FROM tile_bounds
),
bounds_4326 AS (
    SELECT
        ST_XMin(Box2D(projected.geom)) AS min_lon,
        ST_XMax(Box2D(projected.geom)) AS max_lon,
        ST_YMin(Box2D(projected.geom)) AS min_lat,
        ST_YMax(Box2D(projected.geom)) AS max_lat
    FROM (
        SELECT ST_Envelope(ST_Transform(geom, 4326)) AS geom
        FROM expanded_bounds
    ) AS projected
),
candidate_ways AS (
    SELECT wn.way_id
    FROM current_way_nodes AS wn
    JOIN current_nodes AS n
      ON n.id = wn.node_id
     AND n.visible = TRUE
    CROSS JOIN bounds_4326 AS b
    GROUP BY wn.way_id, b.min_lon, b.max_lon, b.min_lat, b.max_lat
    HAVING MAX(n.longitude) >= b.min_lon * 10000000.0
       AND MIN(n.longitude) <= b.max_lon * 10000000.0
       AND MAX(n.latitude) >= b.min_lat * 10000000.0
       AND MIN(n.latitude) <= b.max_lat * 10000000.0
),
way_lines AS (
    SELECT
        w.id,
        ST_MakeLine(
            ST_Transform(
                ST_SetSRID(
                    ST_MakePoint(n.longitude / 10000000.0, n.latitude / 10000000.0),
                    4326
                ),
                3857
            )
            ORDER BY wn.sequence_id
        ) AS geom
    FROM current_ways AS w
    JOIN candidate_ways AS candidate ON candidate.way_id = w.id
    JOIN current_way_nodes AS wn ON wn.way_id = w.id
    JOIN current_nodes AS n
      ON n.id = wn.node_id
     AND n.visible = TRUE
    WHERE w.visible = TRUE
    GROUP BY w.id
),
way_tags AS (
    SELECT way_id, jsonb_object_agg(k, v) AS tags
    FROM current_way_tags
    GROUP BY way_id
),
features AS (
    SELECT
        lines.id,
        lines.geom,
        COALESCE(tags.tags, '{}'::jsonb) AS tags
    FROM way_lines AS lines
    LEFT JOIN way_tags AS tags ON tags.way_id = lines.id
),
areas AS (
    SELECT
        f.id,
        ST_AsMVTGeom(ST_MakePolygon(f.geom), tile.geom, 4096, 64, TRUE) AS geom,
        f.tags ->> 'natural' AS natural,
        f.tags ->> 'water' AS water,
        f.tags ->> 'openmap:plate:crust' AS plate_crust,
        f.tags ->> 'landuse' AS landuse,
        f.tags ->> 'building' AS building,
        f.tags ->> 'leisure' AS leisure,
        f.tags ->> 'name' AS name,
        NULLIF(f.tags ->> 'openmap:env:elevation', '')::double precision AS elevation,
        f.tags ->> 'openmap:terrain:type' AS terrain_type
    FROM features AS f
    CROSS JOIN tile_bounds AS tile
    WHERE ST_IsClosed(f.geom)
      AND ST_NPoints(f.geom) >= 4
      AND (
          f.tags ? 'natural'
          OR f.tags ? 'landuse'
          OR f.tags ? 'building'
          OR f.tags ? 'leisure'
      )
),
lines AS (
    SELECT
        f.id,
        ST_AsMVTGeom(f.geom, tile.geom, 4096, 64, TRUE) AS geom,
        f.tags ->> 'highway' AS highway,
        f.tags ->> 'waterway' AS waterway,
        f.tags ->> 'name' AS name,
        f.tags ->> 'openmap:terrain:type' AS terrain_type,
        f.tags ->> 'openmap:plate:boundary' AS plate_boundary
    FROM features AS f
    CROSS JOIN tile_bounds AS tile
    WHERE NOT ST_IsClosed(f.geom)
      AND (
          f.tags ? 'highway'
          OR f.tags ? 'waterway'
          OR f.tags ->> 'openmap:terrain:type' = 'plate_boundary'
      )
)
SELECT
    COALESCE(
        (SELECT ST_AsMVT(areas, 'areas', 4096, 'geom') FROM areas),
        ''::bytea
    )
    ||
    COALESCE(
        (SELECT ST_AsMVT(lines, 'lines', 4096, 'geom') FROM lines),
        ''::bytea
    ) AS tile
"""


@app.after_request
def add_public_tile_headers(response):
    # Public map features are read cross-origin by the Rails website.
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Methods"] = "GET, OPTIONS"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    return response


@app.get("/")
def index():
    return jsonify({
        "service": "openmap-renderer",
        "engine": "PostGIS MVT",
        "status": "ok",
        "style_url": "/style.json",
        "tile_url": "/tiles/{z}/{x}/{y}.mvt",
    })


@app.get("/style.json")
def map_style():
    return jsonify(STYLE)


@app.get("/health")
def health():
    return jsonify({
        "status": "ok",
        "renderer": "PostGIS MVT",
        "client_renderer": "MapLibre GL JS",
        "data_source": "OpenMap Rails database",
    })


@app.get("/health/db")
def database_health():
    try:
        with psycopg2.connect(DATABASE_URL, connect_timeout=8) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SELECT PostGIS_Version()")
                version = cursor.fetchone()[0]
                cursor.execute("SELECT count(*) FROM current_nodes WHERE visible = TRUE")
                node_count = cursor.fetchone()[0]
                cursor.execute("SELECT count(*) FROM current_ways WHERE visible = TRUE")
                way_count = cursor.fetchone()[0]
        return jsonify({
            "status": "ok",
            "postgis": version,
            "visible_nodes": node_count,
            "visible_ways": way_count,
        })
    except Exception:
        app.logger.exception("Renderer database health check failed")
        return jsonify({"status": "unavailable"}), 503


@app.get("/tiles/<int:z>/<int:x>/<int:y>.mvt")
def vector_tile(z, x, y):
    if z < 0 or z > MAX_ZOOM:
        abort(400, "zoom out of range")
    dimension = 1 << z
    if x < 0 or y < 0 or x >= dimension or y >= dimension:
        abort(400, "tile coordinate out of range")

    try:
        with psycopg2.connect(DATABASE_URL, connect_timeout=8) as connection:
            with connection.cursor() as cursor:
                cursor.execute("SET LOCAL statement_timeout = '45000ms'")

                # The revision changes once per SQL statement that edits map data.
                cursor.execute(
                    "SELECT revision FROM openmap_vector_tile_cache_state WHERE id = 1"
                )
                state = cursor.fetchone()
                if state is None:
                    raise RuntimeError("Vector tile cache schema is not installed")
                revision = state[0]

                cursor.execute(
                    """
                    SELECT tile
                    FROM openmap_vector_tile_cache
                    WHERE z = %s AND x = %s AND y = %s AND revision = %s
                    """,
                    (z, x, y, revision),
                )
                cached = cursor.fetchone()
                if cached is not None:
                    content = bytes(cached[0])
                    _record_tile_event("cache_hits")
                else:
                    _record_tile_event("cache_misses")
                    generation_id = "%s/%s/%s:%s" % (z, x, y, time.monotonic_ns())
                    with _telemetry_lock:
                        _active_generations[generation_id] = {
                            "z": z, "x": x, "y": y, "revision": revision,
                            "started_at": datetime.now(timezone.utc).isoformat(),
                            "started_monotonic": time.monotonic(),
                        }
                    try:
                        cursor.execute(MVT_SQL, (z, x, y))
                        row = cursor.fetchone()
                        content = bytes(row[0]) if row and row[0] else b""

                        cursor.execute(
                            """
                            INSERT INTO openmap_vector_tile_cache (z, x, y, revision, tile)
                            VALUES (%s, %s, %s, %s, %s)
                            ON CONFLICT (z, x, y, revision) DO NOTHING
                            """,
                            (z, x, y, revision, psycopg2.Binary(content)),
                        )
                        # Opportunistically discard stale generations without making
                        # cache reads depend on a background cleanup service.
                        cursor.execute(
                            "DELETE FROM openmap_vector_tile_cache WHERE revision < %s",
                            (revision,),
                        )
                    finally:
                        with _telemetry_lock:
                            _active_generations.pop(generation_id, None)
    except Exception:
        _record_tile_event("generation_errors")
        app.logger.exception("Vector tile generation failed at z=%s x=%s y=%s", z, x, y)
        return Response(
            "Vector tile temporarily unavailable",
            status=503,
            mimetype="text/plain",
        )

    response = Response(content, mimetype="application/vnd.mapbox-vector-tile")
    response.headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=300"
    response.headers["Vary"] = "Origin"
    return response


@app.errorhandler(400)
def bad_request(error):
    return jsonify({"error": str(error.description)}), 400


@app.errorhandler(404)
def not_found(_error):
    return jsonify({"error": "not found"}), 404



@app.get("/stats/tiles")
def tile_cache_stats():
    """Read-only operational summary for the public GitHub Pages dashboard."""
    try:
        with psycopg2.connect(DATABASE_URL, connect_timeout=8) as connection:
            with connection.cursor() as cursor:
                cursor.execute(
                    """
                    SELECT
                        state.revision,
                        COUNT(cache.z),
                        COALESCE(SUM(octet_length(cache.tile)), 0),
                        MIN(cache.created_at),
                        MAX(cache.created_at)
                    FROM openmap_vector_tile_cache_state AS state
                    LEFT JOIN openmap_vector_tile_cache AS cache
                      ON cache.revision = state.revision
                    WHERE state.id = 1
                    GROUP BY state.revision
                    """
                )
                summary = cursor.fetchone()
                if summary is None:
                    raise RuntimeError("Vector tile cache state is missing")

                cursor.execute(
                    """
                    SELECT z, COUNT(*), COALESCE(SUM(octet_length(tile)), 0)
                    FROM openmap_vector_tile_cache
                    WHERE revision = %s
                    GROUP BY z
                    ORDER BY z
                    """,
                    (summary[0],),
                )
                zoom_levels = [
                    {"z": row[0], "tiles": row[1], "bytes": row[2]}
                    for row in cursor.fetchall()
                ]

                cursor.execute(
                    """
                    SELECT z, x, y, octet_length(tile), created_at
                    FROM openmap_vector_tile_cache
                    WHERE revision = %s
                    ORDER BY created_at DESC
                    LIMIT 100
                    """,
                    (summary[0],),
                )
                recent_tiles = [
                    {
                        "z": row[0],
                        "x": row[1],
                        "y": row[2],
                        "bytes": row[3],
                        "created_at": row[4].isoformat() if row[4] else None,
                    }
                    for row in cursor.fetchall()
                ]

        response = jsonify({
            "status": "ok",
            "revision": summary[0],
            "cached_tiles": summary[1],
            "storage_bytes": summary[2],
            "first_generated_at": summary[3].isoformat() if summary[3] else None,
            "last_generated_at": summary[4].isoformat() if summary[4] else None,
            "zoom_levels": zoom_levels,
            "recent_tiles": recent_tiles,
            "runtime": _runtime_stats(),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        })
        response.headers["Cache-Control"] = "no-store"
        return response
    except Exception:
        app.logger.exception("Vector tile cache statistics failed")
        return jsonify({"status": "unavailable", "error": "Tile cache statistics unavailable"}), 503
