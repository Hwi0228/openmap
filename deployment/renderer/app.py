import math
import os
from functools import lru_cache
from urllib.parse import parse_qs, unquote, urlparse

import mapnik
import psycopg2
from flask import Flask, Response, abort, jsonify


app = Flask(__name__)
WORLD = 20037508.342789244
TILE_SIZE = 256
MAX_ZOOM = 22

DATABASE_URL = os.environ.get("DATABASE_URL", "")
WEBSITE_ORIGIN = os.environ.get(
    "OPENMAP_WEBSITE_ORIGIN",
    "https://openmap-website-hrzf.onrender.com",
)


def database_parameters():
    if not DATABASE_URL:
        raise RuntimeError("DATABASE_URL is required")
    parsed = urlparse(DATABASE_URL)
    query = parse_qs(parsed.query)
    params = {
        "dbname": unquote(parsed.path.lstrip("/")),
        "host": parsed.hostname or "",
        "port": str(parsed.port or 5432),
        "user": unquote(parsed.username or ""),
        "password": unquote(parsed.password or ""),
        "sslmode": query.get("sslmode", ["require"])[0],
        "connect_timeout": "8",
    }
    if "options" in query:
        params["options"] = query["options"][0]
    return params


def way_sql(geometry_kind):
    polygon = geometry_kind == "polygon"
    geometry = "ST_MakePolygon(line)" if polygon else "line"
    predicate = "ST_IsClosed(line)" if polygon else "NOT ST_IsClosed(line)"
    return f"""
    (
      WITH way_lines AS (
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
          ) AS line
        FROM current_ways AS w
        JOIN current_way_nodes AS wn ON wn.way_id = w.id
        JOIN current_nodes AS n ON n.id = wn.node_id AND n.visible = TRUE
        WHERE w.visible = TRUE
        GROUP BY w.id
      ),
      way_tags AS (
        SELECT way_id, jsonb_object_agg(k, v) AS tags
        FROM current_way_tags
        GROUP BY way_id
      ),
      way_base AS (
        SELECT
          lines.id,
          lines.line,
          COALESCE(tags.tags, '{{}}'::jsonb) AS tags
        FROM way_lines AS lines
        LEFT JOIN way_tags AS tags ON tags.way_id = lines.id
      )
      SELECT
        id,
        {geometry} AS geom,
        tags ->> 'highway' AS highway,
        tags ->> 'landuse' AS landuse,
        tags ->> 'natural' AS natural,
        tags ->> 'openmap:terrain:type' AS terrain_type,
        tags ->> 'openmap:plate:boundary' AS plate_boundary,
        NULLIF(tags ->> 'openmap:env:elevation', '')::double precision AS elevation,
        tags ->> 'waterway' AS waterway,
        tags ->> 'building' AS building,
        tags ->> 'leisure' AS leisure
      FROM way_base
      WHERE line IS NOT NULL
        AND ST_NPoints(line) >= 2
        AND {predicate}
        AND line && !bbox!
    ) AS openmap_features
    """
def style_xml(name, rules):
    parts = [f'<Style name="{name}">']
    for filter_expression, symbolizer in rules:
        parts.append("<Rule>")
        if filter_expression:
            parts.append(f"<Filter>{filter_expression}</Filter>")
        parts.append(symbolizer)
        parts.append("</Rule>")
    parts.append("</Style>")
    return "".join(parts)


def make_map():
    params = database_parameters()
    map_xml = [
        '<Map srs="EPSG:3857" background-color="#dceaf0">',
        style_xml("terrain", [
            ("[natural] = 'land'", '<PolygonSymbolizer fill="#e9e3d4"/>'),
            ("[natural] = 'grassland'", '<PolygonSymbolizer fill="#cbd7a7"/>'),
            ("[natural] = 'scrub'", '<PolygonSymbolizer fill="#b9bd88"/>'),
            ("[natural] = 'desert'", '<PolygonSymbolizer fill="#e3c58c"/>'),
            ("[natural] = 'tundra'", '<PolygonSymbolizer fill="#d7ddd5"/>'),
            ("[natural] = 'wood'", '<PolygonSymbolizer fill="#8fac79"/>'),
            ("[natural] = 'wetland'", '<PolygonSymbolizer fill="#9fbeaa"/>'),
            ("[natural] = 'bare_rock' and [elevation] >= 4200", '<PolygonSymbolizer fill="#77736f"/>'),
            ("[natural] = 'bare_rock' and [elevation] >= 2700", '<PolygonSymbolizer fill="#938b7f"/>'),
            ("[natural] = 'bare_rock'", '<PolygonSymbolizer fill="#b1a596"/>'),
            ("[natural] = 'water'", '<PolygonSymbolizer fill="#9dc9df"/>'),
        ]),
        style_xml("landuse", [
            ("[landuse] = 'residential'", '<PolygonSymbolizer fill="#e9e5d8"/>'),
            ("[landuse] = 'industrial'", '<PolygonSymbolizer fill="#e6e0d8"/>'),
            ("[landuse] = 'commercial'", '<PolygonSymbolizer fill="#eee5d7"/>'),
            ("[landuse] = 'forest'", '<PolygonSymbolizer fill="#dce8d3"/>'),
            ("[landuse] = 'grass'", '<PolygonSymbolizer fill="#e7eddc"/>'),
            ("[leisure] = 'park'", '<PolygonSymbolizer fill="#dcebd4"/>'),
        ]),
        style_xml("water", [
            ("[natural] = 'water'", '<PolygonSymbolizer fill="#b8d8e8"/>'),
            ("[waterway] = 'riverbank'", '<PolygonSymbolizer fill="#b8d8e8"/>'),
        ]),
        style_xml("buildings", [
            ("[building] != ''", '<PolygonSymbolizer fill="#d8d2c8"></PolygonSymbolizer>'),
        ]),
        style_xml("roads-casing", [
            ("[highway] = 'motorway' or [highway] = 'trunk'", '<LineSymbolizer stroke="#ffffff" stroke-width="5.0" stroke-linecap="round" stroke-linejoin="round"/>'),
            ("[highway] = 'primary'", '<LineSymbolizer stroke="#ffffff" stroke-width="4.2" stroke-linecap="round" stroke-linejoin="round"/>'),
            ("[highway] = 'secondary' or [highway] = 'tertiary'", '<LineSymbolizer stroke="#ffffff" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/>'),
            ("[highway] != ''", '<LineSymbolizer stroke="#ffffff" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>'),
        ]),
        style_xml("roads", [
            ("[highway] = 'motorway'", '<LineSymbolizer stroke="#e7a47e" stroke-width="3.0" stroke-linecap="round" stroke-linejoin="round"/>'),
            ("[highway] = 'trunk'", '<LineSymbolizer stroke="#e9c18a" stroke-width="2.8" stroke-linecap="round" stroke-linejoin="round"/>'),
            ("[highway] = 'primary'", '<LineSymbolizer stroke="#f0c78e" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round"/>'),
            ("[highway] = 'secondary'", '<LineSymbolizer stroke="#ffffff" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'),
            ("[highway] = 'tertiary'", '<LineSymbolizer stroke="#ffffff" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round"/>'),
            ("[highway] != ''", '<LineSymbolizer stroke="#ffffff" stroke-width="1.1" stroke-linecap="round" stroke-linejoin="round"/>'),
        ]),
        style_xml("waterways", [
            ("[waterway] != ''", '<LineSymbolizer stroke="#9dc9df" stroke-width="1.4" stroke-linecap="round"/>'),
        ]),
        style_xml("tectonic-boundaries", [
            ("[terrain_type] = 'plate_boundary' and [plate_boundary] = 'convergent'", '<LineSymbolizer stroke="#202a34" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/><LineSymbolizer stroke="#d95d50" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'),
            ("[terrain_type] = 'plate_boundary' and [plate_boundary] = 'divergent'", '<LineSymbolizer stroke="#202a34" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/><LineSymbolizer stroke="#55a9e8" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'),
            ("[terrain_type] = 'plate_boundary' and [plate_boundary] = 'transform'", '<LineSymbolizer stroke="#202a34" stroke-width="3.2" stroke-linecap="round" stroke-linejoin="round"/><LineSymbolizer stroke="#e5bd58" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"/>'),
        ]),
    ]

    def add_layer(name, style, table):
        map_xml.append(f'<Layer name="{name}" srs="EPSG:3857">')
        map_xml.append(f"<StyleName>{style}</StyleName><Datasource>")
        values = {
            "type": "postgis",
            "dbname": params["dbname"],
            "host": params["host"],
            "port": params["port"],
            "user": params["user"],
            "password": params["password"],
            "sslmode": params["sslmode"],
            "geometry_field": "geom",
            "srid": "3857",
            "estimate_extent": "false",
            "extent": f"{-WORLD},{-WORLD},{WORLD},{WORLD}",
            "persist_connection": "false",
            "max_size": "2",
            "table": table,
        }
        for key, value in values.items():
            import xml.sax.saxutils
            map_xml.append(
                f'<Parameter name="{xml.sax.saxutils.escape(key)}">'
                f'{xml.sax.saxutils.escape(str(value))}</Parameter>'
            )
        map_xml.append("</Datasource></Layer>")

    map_xml.append("</Map>")
    # Insert layers before the closing Map tag, preserving paint order.
    map_xml.pop()
    add_layer("terrain", "terrain", way_sql("polygon"))
    add_layer("landuse", "landuse", way_sql("polygon"))
    add_layer("water", "water", way_sql("polygon"))
    add_layer("buildings", "buildings", way_sql("polygon"))
    add_layer("road-casing", "roads-casing", way_sql("line"))
    add_layer("roads", "roads", way_sql("line"))
    add_layer("waterways", "waterways", way_sql("line"))
    add_layer("tectonic-boundaries", "tectonic-boundaries", way_sql("line"))
    map_xml.append("</Map>")

    result = mapnik.Map(TILE_SIZE, TILE_SIZE)
    mapnik.load_map_from_string(result, "".join(map_xml))
    return result


def tile_bounds(z, x, y):
    span = (2 * WORLD) / (1 << z)
    min_x = -WORLD + x * span
    max_x = min_x + span
    max_y = WORLD - y * span
    min_y = max_y - span
    return min_x, min_y, max_x, max_y


@lru_cache(maxsize=384)
def render_tile(z, x, y):
    map_object = make_map()
    min_x, min_y, max_x, max_y = tile_bounds(z, x, y)
    map_object.zoom_to_box(mapnik.Box2d(min_x, min_y, max_x, max_y))
    image = mapnik.Image(TILE_SIZE, TILE_SIZE)
    mapnik.render(map_object, image)
    return image.tostring("png")


@app.get("/")
def index():
    return jsonify({"service": "openmap-renderer", "engine": "Mapnik", "status": "ok"})


@app.get("/health")
def health():
    return jsonify({"status": "ok", "renderer": "Mapnik", "data_source": "OpenMap Rails API database"})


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


@app.get("/tiles/<int:z>/<int:x>/<int:y>.png")
def tile(z, x, y):
    if z < 0 or z > MAX_ZOOM:
        abort(400, "zoom out of range")
    dimension = 1 << z
    if x < 0 or y < 0 or x >= dimension or y >= dimension:
        abort(400, "tile coordinate out of range")
    try:
        content = render_tile(z, x, y)
    except Exception:
        app.logger.exception("Tile render failed at z=%s x=%s y=%s", z, x, y)
        return Response("Tile rendering temporarily unavailable", status=503, mimetype="text/plain")

    response = Response(content, mimetype="image/png")
    response.headers["Cache-Control"] = "public, max-age=60, stale-while-revalidate=300"
    response.headers["Access-Control-Allow-Origin"] = WEBSITE_ORIGIN
    response.headers["Vary"] = "Origin"
    return response


@app.errorhandler(400)
def bad_request(error):
    return jsonify({"error": str(error.description)}), 400


@app.errorhandler(404)
def not_found(_error):
    return jsonify({"error": "not found"}), 404
