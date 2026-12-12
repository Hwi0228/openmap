import os
from flask import Flask, Response, abort, jsonify
import psycopg2


app = Flask(__name__)
MAX_ZOOM = 22

DATABASE_URL = os.environ.get("DATABASE_URL", "")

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
    # Public map features are read cross-origin by the Pages viewer.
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
        "tile_url": "/tiles/{z}/{x}/{y}.mvt",
    })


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
                cursor.execute(MVT_SQL, (z, x, y))
                row = cursor.fetchone()
                content = bytes(row[0]) if row and row[0] else b""
    except Exception:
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
