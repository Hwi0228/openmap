import os
import shutil
import threading
import time
from collections import deque
from datetime import datetime, timezone
from flask import Flask, Response, abort, jsonify, request
import psycopg2
from psycopg2.extras import RealDictCursor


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
            "paint": {"background-color": "#a8d5eb"}
        },
        {
            "id": "landmasses",
            "type": "fill",
            "source": "openmap",
            "source-layer": "landmasses",
            "paint": {
                "fill-color": "#e9e5d8",
                "fill-outline-color": "#d4cdbd",
                "fill-opacity": 1
            }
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
                "fill-color": "#72b9e2",
                "fill-outline-color": "#5ea7d4",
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
                    "water", "#72b9e2",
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
            "id": "landmass-borders",
            "type": "line",
            "source": "openmap",
            "source-layer": "landmass_boundaries",
            "layout": {"line-cap": "round", "line-join": "round"},
            "paint": {
                "line-color": "#b4a58c",
                "line-opacity": 0.95,
                "line-width": [
                    "interpolate", ["linear"], ["zoom"],
                    0, 0.45,
                    4, 0.8,
                    8, 1.15,
                    12, 1.6,
                    16, 2.2
                ]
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
        },
        {
            "id": "admin-boundary-major-casing",
            "type": "line",
            "source": "openmap",
            "source-layer": "admin_boundaries",
            "minzoom": 4,
            "filter": ["in", ["get", "admin_level"], ["literal", ["2", "3", "4"]]],
            "layout": {"line-cap": "round", "line-join": "bevel"},
            "paint": {
                "line-color": "#ffffff",
                "line-opacity": 0.5,
                "line-width": ["interpolate", ["linear"], ["zoom"], 4, 2.2, 8, 4, 10, 5.5, 12, 7, 14, 9]
            }
        },
        {
            "id": "admin-boundaries-major",
            "type": "line",
            "source": "openmap",
            "source-layer": "admin_boundaries",
            "minzoom": 4,
            "filter": ["in", ["get", "admin_level"], ["literal", ["2", "3", "4"]]],
            "layout": {"line-cap": "round", "line-join": "bevel"},
            "paint": {
                "line-color": ["interpolate", ["linear"], ["zoom"], 4, "#8d618b", 10, "#a37da1"],
                "line-opacity": 0.5,
                "line-width": ["interpolate", ["linear"], ["zoom"], 4, 0.8, 5, 1, 6, 1.2, 7, 1.6, 8, 2, 9, 3, 10, 4, 11, 5.6, 12, 6, 13, 7, 14, 8]
            }
        },
        {
            "id": "admin-boundaries-major-detail",
            "type": "line",
            "source": "openmap",
            "source-layer": "admin_boundaries",
            "minzoom": 8,
            "filter": ["==", ["get", "admin_level"], "2"],
            "layout": {"line-cap": "round", "line-join": "bevel"},
            "paint": {
                "line-color": "#845283",
                "line-opacity": 0.6,
                "line-width": ["interpolate", ["linear"], ["zoom"], 8, 0.6, 9, 0.8, 10, 1, 11, 1.2, 12, 1.4, 13, 1.6, 14, 1.8],
                "line-dasharray": [18, 1, 4, 1]
            }
        },
        {
            "id": "admin-boundaries-mid-detail",
            "type": "line",
            "source": "openmap",
            "source-layer": "admin_boundaries",
            "minzoom": 10,
            "filter": ["in", ["get", "admin_level"], ["literal", ["3", "4"]]],
            "layout": {"line-cap": "round", "line-join": "bevel"},
            "paint": {
                "line-color": "#845283",
                "line-opacity": 0.6,
                "line-width": ["interpolate", ["linear"], ["zoom"], 10, 0.75, 11, 1, 12, 1.25, 13, 1.5, 14, 1.75],
                "line-dasharray": [8, 2, 1.5, 2]
            }
        },
        {
            "id": "admin-boundaries-minor-casing",
            "type": "line",
            "source": "openmap",
            "source-layer": "admin_boundaries",
            "minzoom": 8,
            "filter": ["in", ["get", "admin_level"], ["literal", ["5", "6", "7", "8", "9", "10", "11"]]],
            "layout": {"line-cap": "round", "line-join": "bevel"},
            "paint": {
                "line-color": "#ffffff",
                "line-opacity": 0.5,
                "line-width": ["interpolate", ["linear"], ["zoom"], 8, 1.2, 10, 1.8, 12, 2.3, 14, 2.8, 16, 3.2]
            }
        },
        {
            "id": "admin-boundaries-level-5",
            "type": "line",
            "source": "openmap",
            "source-layer": "admin_boundaries",
            "minzoom": 8,
            "filter": ["==", ["get", "admin_level"], "5"],
            "layout": {"line-cap": "round", "line-join": "bevel"},
            "paint": {
                "line-color": "#8d618b",
                "line-opacity": 0.5,
                "line-width": ["interpolate", ["linear"], ["zoom"], 8, 0.6, 9, 0.8, 10, 1.2, 11, 1.7, 12, 2.1, 14, 2.4],
                "line-dasharray": [4, 0.6, 2, 0.6]
            }
        },
        {
            "id": "admin-boundaries-level-6",
            "type": "line",
            "source": "openmap",
            "source-layer": "admin_boundaries",
            "minzoom": 10,
            "filter": ["==", ["get", "admin_level"], "6"],
            "layout": {"line-cap": "round", "line-join": "bevel"},
            "paint": {
                "line-color": "#8d618b",
                "line-opacity": 0.5,
                "line-width": ["interpolate", ["linear"], ["zoom"], 10, 1, 11, 1.4, 12, 1.8, 14, 2.1],
                "line-dasharray": [8, 1.5, 1.5, 1.5]
            }
        },
        {
            "id": "admin-boundaries-level-7",
            "type": "line",
            "source": "openmap",
            "source-layer": "admin_boundaries",
            "minzoom": 11,
            "filter": ["==", ["get", "admin_level"], "7"],
            "layout": {"line-cap": "round", "line-join": "bevel"},
            "paint": {
                "line-color": "#8d618b",
                "line-opacity": 0.5,
                "line-width": ["interpolate", ["linear"], ["zoom"], 11, 1.2, 12, 1.5, 14, 1.8],
                "line-dasharray": [6, 1.5, 1.5, 1.5, 1.5, 1.5]
            }
        },
        {
            "id": "admin-boundaries-level-8",
            "type": "line",
            "source": "openmap",
            "source-layer": "admin_boundaries",
            "minzoom": 12,
            "filter": ["==", ["get", "admin_level"], "8"],
            "layout": {"line-cap": "round", "line-join": "bevel"},
            "paint": {
                "line-color": "#8d618b",
                "line-opacity": 0.5,
                "line-width": ["interpolate", ["linear"], ["zoom"], 12, 1.4, 14, 1.6],
                "line-dasharray": [8, 2, 2, 2, 2.5, 2, 2, 2]
            }
        },
        {
            "id": "admin-boundaries-level-9",
            "type": "line",
            "source": "openmap",
            "source-layer": "admin_boundaries",
            "minzoom": 13,
            "filter": ["==", ["get", "admin_level"], "9"],
            "layout": {"line-cap": "round", "line-join": "bevel"},
            "paint": {
                "line-color": "#8d618b",
                "line-opacity": 0.5,
                "line-width": ["interpolate", ["linear"], ["zoom"], 13, 1.2, 14, 1.4],
                "line-dasharray": [0, 3, 2, 2, 2, 2, 2, 3]
            }
        },
        {
            "id": "admin-boundaries-level-10",
            "type": "line",
            "source": "openmap",
            "source-layer": "admin_boundaries",
            "minzoom": 14,
            "filter": ["==", ["get", "admin_level"], "10"],
            "layout": {"line-cap": "round", "line-join": "bevel"},
            "paint": {
                "line-color": "#8d618b",
                "line-opacity": 0.5,
                "line-width": 1.2,
                "line-dasharray": [0, 3, 2, 2, 2, 3]
            }
        },
        {
            "id": "admin-boundaries-other-levels",
            "type": "line",
            "source": "openmap",
            "source-layer": "admin_boundaries",
            "minzoom": 4,
            "filter": ["in", ["get", "admin_level"], ["literal", ["1", "11"]]],
            "layout": {"line-cap": "round", "line-join": "bevel"},
            "paint": {
                "line-color": "#8d618b",
                "line-opacity": 0.5,
                "line-width": ["interpolate", ["linear"], ["zoom"], 4, 0.5, 10, 1.1, 16, 1.8]
            }
        },
        {
            "id": "admin-boundary-label-points",
            "type": "symbol",
            "source": "openmap",
            "source-layer": "admin_labels",
            "minzoom": 2,
            "maxzoom": 8,
            "layout": {
                "text-field": ["coalesce", ["get", "name:ko"], ["get", "name"], ["get", "name:en"], ["get", "ref"]],
                "text-font": ["Open Sans Regular"],
                "text-size": ["interpolate", ["linear"], ["zoom"], 2, 9, 5, 11, 8, 12],
                "text-max-width": 10,
                "text-allow-overlap": False
            },
            "paint": {
                "text-color": "#6b596b",
                "text-halo-color": "#ffffff",
                "text-halo-width": 1.2
            }
        },
        {
            "id": "admin-boundary-names-level-2-5",
            "type": "symbol",
            "source": "openmap",
            "source-layer": "admin_boundaries",
            "minzoom": 11,
            "filter": ["in", ["get", "admin_level"], ["literal", ["1", "2", "3", "4", "5"]]],
            "layout": {
                "symbol-placement": "line",
                "symbol-spacing": 250,
                "text-field": ["coalesce", ["get", "name:ko"], ["get", "name"], ["get", "name:en"], ["get", "ref"]],
                "text-font": ["Open Sans Regular"],
                "text-size": 10,
                "text-max-angle": 35,
                "text-max-width": 10,
                "text-keep-upright": True
            },
            "paint": {
                "text-color": "#6b596b",
                "text-halo-color": "#ffffff",
                "text-halo-width": 1.2
            }
        },
        {
            "id": "admin-boundary-names-level-6",
            "type": "symbol",
            "source": "openmap",
            "source-layer": "admin_boundaries",
            "minzoom": 12,
            "filter": ["==", ["get", "admin_level"], "6"],
            "layout": {
                "symbol-placement": "line",
                "symbol-spacing": 250,
                "text-field": ["coalesce", ["get", "name:ko"], ["get", "name"], ["get", "name:en"], ["get", "ref"]],
                "text-font": ["Open Sans Regular"],
                "text-size": 10,
                "text-max-angle": 35,
                "text-max-width": 10,
                "text-keep-upright": True
            },
            "paint": {
                "text-color": "#6b596b",
                "text-halo-color": "#ffffff",
                "text-halo-width": 1.2
            }
        },
        {
            "id": "admin-boundary-names-level-7",
            "type": "symbol",
            "source": "openmap",
            "source-layer": "admin_boundaries",
            "minzoom": 13,
            "filter": ["==", ["get", "admin_level"], "7"],
            "layout": {
                "symbol-placement": "line",
                "symbol-spacing": 250,
                "text-field": ["coalesce", ["get", "name:ko"], ["get", "name"], ["get", "name:en"], ["get", "ref"]],
                "text-font": ["Open Sans Regular"],
                "text-size": 10,
                "text-max-angle": 35,
                "text-max-width": 10,
                "text-keep-upright": True
            },
            "paint": {
                "text-color": "#6b596b",
                "text-halo-color": "#ffffff",
                "text-halo-width": 1.2
            }
        },
        {
            "id": "admin-boundary-names-level-8",
            "type": "symbol",
            "source": "openmap",
            "source-layer": "admin_boundaries",
            "minzoom": 14,
            "filter": ["==", ["get", "admin_level"], "8"],
            "layout": {
                "symbol-placement": "line",
                "symbol-spacing": 250,
                "text-field": ["coalesce", ["get", "name:ko"], ["get", "name"], ["get", "name:en"], ["get", "ref"]],
                "text-font": ["Open Sans Regular"],
                "text-size": 10,
                "text-max-angle": 35,
                "text-max-width": 10,
                "text-keep-upright": True
            },
            "paint": {
                "text-color": "#6b596b",
                "text-halo-color": "#ffffff",
                "text-halo-width": 1.2
            }
        },
        {
            "id": "admin-boundary-names-level-9",
            "type": "symbol",
            "source": "openmap",
            "source-layer": "admin_boundaries",
            "minzoom": 15,
            "filter": ["==", ["get", "admin_level"], "9"],
            "layout": {
                "symbol-placement": "line",
                "symbol-spacing": 250,
                "text-field": ["coalesce", ["get", "name:ko"], ["get", "name"], ["get", "name:en"], ["get", "ref"]],
                "text-font": ["Open Sans Regular"],
                "text-size": 10,
                "text-max-angle": 35,
                "text-max-width": 10,
                "text-keep-upright": True
            },
            "paint": {
                "text-color": "#6b596b",
                "text-halo-color": "#ffffff",
                "text-halo-width": 1.2
            }
        },
        {
            "id": "admin-boundary-names-level-10",
            "type": "symbol",
            "source": "openmap",
            "source-layer": "admin_boundaries",
            "minzoom": 16,
            "filter": ["==", ["get", "admin_level"], "10"],
            "layout": {
                "symbol-placement": "line",
                "symbol-spacing": 250,
                "text-field": ["coalesce", ["get", "name:ko"], ["get", "name"], ["get", "name:en"], ["get", "ref"]],
                "text-font": ["Open Sans Regular"],
                "text-size": 10,
                "text-max-angle": 35,
                "text-max-width": 10,
                "text-keep-upright": True
            },
            "paint": {
                "text-color": "#6b596b",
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
landmass_relation_tags AS (
    SELECT
        relation_id,
        MAX(v) FILTER (WHERE k = 'type') AS relation_type,
        MAX(v) FILTER (WHERE k = 'eri:kind') AS eri_kind,
        MAX(v) FILTER (WHERE k = 'natural') AS natural,
        MAX(v) FILTER (WHERE k = 'place') AS place,
        MAX(v) FILTER (WHERE k = 'name') AS name
    FROM current_relation_tags
    GROUP BY relation_id
),
landmass_relations AS (
    SELECT r.id, t.name
    FROM current_relations AS r
    JOIN landmass_relation_tags AS t ON t.relation_id = r.id
    WHERE r.visible = TRUE
      AND t.relation_type = 'multipolygon'
      AND (
          t.eri_kind = 'landmass'
          OR t.natural = 'land'
          OR t.place IN ('continent', 'island')
      )
),
-- Landmasses are multipolygon relations whose member ways may be open
-- coastline segments. Assemble every member before clipping to a tile.
landmass_member_lines AS (
    SELECT
        r.id AS relation_id,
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
    FROM landmass_relations AS r
    JOIN current_relation_members AS m
      ON m.relation_id = r.id
     AND m.member_type = 'Way'
     AND m.member_role IN ('outer', 'inner', '')
    JOIN current_way_nodes AS wn ON wn.way_id = m.member_id
    JOIN current_nodes AS n
      ON n.id = wn.node_id
     AND n.visible = TRUE
    GROUP BY r.id, m.member_id
),
landmass_polygons AS (
    SELECT
        relation_id,
        ST_CollectionExtract(
            ST_BuildArea(ST_UnaryUnion(ST_Collect(geom))),
            3
        ) AS geom
    FROM landmass_member_lines
    GROUP BY relation_id
),
landmasses AS (
    SELECT
        r.id,
        ST_AsMVTGeom(p.geom, tile.geom, 4096, 64, TRUE) AS geom,
        r.name
    FROM landmass_polygons AS p
    JOIN landmass_relations AS r ON r.id = p.relation_id
    CROSS JOIN tile_bounds AS tile
    WHERE p.geom IS NOT NULL
      AND NOT ST_IsEmpty(p.geom)
      AND p.geom && tile.geom
      AND ST_Intersects(p.geom, tile.geom)
),
-- Emit only the true coastline boundary, not the polygon edges introduced
-- by per-tile clipping. This prevents artificial grid lines between tiles.
landmass_boundaries AS (
    SELECT
        r.id,
        ST_AsMVTGeom(
            ST_Boundary(p.geom),
            tile.geom,
            4096,
            64,
            TRUE
        ) AS geom,
        r.name
    FROM landmass_polygons AS p
    JOIN landmass_relations AS r ON r.id = p.relation_id
    CROSS JOIN tile_bounds AS tile
    WHERE p.geom IS NOT NULL
      AND NOT ST_IsEmpty(p.geom)
      AND ST_Boundary(p.geom) && ST_Expand(
          tile.geom,
          (ST_XMax(Box2D(tile.geom)) - ST_XMin(Box2D(tile.geom))) * 64.0 / 4096.0
      )
      AND ST_Intersects(
          ST_Boundary(p.geom),
          ST_Expand(
              tile.geom,
              (ST_XMax(Box2D(tile.geom)) - ST_XMin(Box2D(tile.geom))) * 64.0 / 4096.0
          )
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
),
-- OSM administrative areas are relation-based. Keep relation tags separate
-- from their member ways so shared borders can belong to several jurisdictions.
admin_relation_tags AS (
    SELECT
        relation_id,
        MAX(v) FILTER (WHERE k = 'type') AS relation_type,
        MAX(v) FILTER (WHERE k = 'boundary') AS boundary,
        MAX(v) FILTER (WHERE k = 'admin_level') AS admin_level,
        MAX(v) FILTER (WHERE k = 'name') AS name,
        MAX(v) FILTER (WHERE k = 'name:ko') AS name_ko,
        MAX(v) FILTER (WHERE k = 'name:en') AS name_en,
        MAX(v) FILTER (WHERE k = 'ref') AS ref,
        MAX(v) FILTER (WHERE k = 'place') AS place,
        MAX(v) FILTER (WHERE k = 'disputed') AS disputed,
        MAX(v) FILTER (WHERE k = 'maritime') AS maritime,
        MAX(v) FILTER (WHERE k = 'border_type') AS border_type,
        MAX(v) FILTER (WHERE k = 'claimed_by') AS claimed_by,
        MAX(v) FILTER (WHERE k = 'wikidata') AS wikidata
    FROM current_relation_tags
    GROUP BY relation_id
    HAVING MAX(v) FILTER (WHERE k = 'boundary') = 'administrative'
),
admin_relations AS (
    SELECT
        r.id,
        t.relation_type,
        t.boundary,
        t.admin_level,
        t.name,
        t.name_ko,
        t.name_en,
        t.ref,
        t.place,
        t.disputed,
        t.maritime,
        t.border_type,
        t.claimed_by,
        t.wikidata
    FROM current_relations AS r
    JOIN admin_relation_tags AS t ON t.relation_id = r.id
    WHERE r.visible = TRUE
      AND t.relation_type IN ('boundary', 'multipolygon')
),
-- A boundary way is intentionally emitted once for every administrative
-- relation that references it. OSM uses shared ways for adjacent jurisdictions.
admin_boundary_members AS (
    SELECT DISTINCT
        r.id AS relation_id,
        m.member_id AS way_id,
        CASE WHEN m.member_role = '' THEN 'outer' ELSE m.member_role END AS member_role,
        wl.geom
    FROM admin_relations AS r
    JOIN current_relation_members AS m
      ON m.relation_id = r.id
     AND m.member_type = 'Way'
     AND m.member_role IN ('outer', 'inner', '')
    JOIN way_lines AS wl ON wl.id = m.member_id
),
admin_relation_lines AS (
    SELECT
        m.relation_id,
        m.way_id,
        ST_AsMVTGeom(m.geom, tile.geom, 4096, 64, TRUE) AS geom,
        r.boundary,
        r.admin_level,
        r.name,
        r.name_ko AS "name:ko",
        r.name_en AS "name:en",
        r.ref,
        r.place,
        r.disputed,
        r.maritime,
        r.border_type,
        r.claimed_by,
        r.wikidata,
        m.member_role,
        'relation'::text AS source_kind
    FROM admin_boundary_members AS m
    JOIN admin_relations AS r ON r.id = m.relation_id
    CROSS JOIN tile_bounds AS tile
    WHERE m.geom && tile.geom
      AND ST_Intersects(m.geom, tile.geom)
),
-- Also accept the legacy OSM form where a closed/open way carries
-- boundary=administrative directly, provided it is not already supplied by
-- an administrative boundary relation.
admin_direct_ways AS (
    SELECT
        NULL::bigint AS relation_id,
        f.id AS way_id,
        ST_AsMVTGeom(f.geom, tile.geom, 4096, 64, TRUE) AS geom,
        f.tags ->> 'boundary' AS boundary,
        f.tags ->> 'admin_level' AS admin_level,
        f.tags ->> 'name' AS name,
        f.tags ->> 'name:ko' AS "name:ko",
        f.tags ->> 'name:en' AS "name:en",
        f.tags ->> 'ref' AS ref,
        f.tags ->> 'place' AS place,
        f.tags ->> 'disputed' AS disputed,
        f.tags ->> 'maritime' AS maritime,
        f.tags ->> 'border_type' AS border_type,
        f.tags ->> 'claimed_by' AS claimed_by,
        f.tags ->> 'wikidata' AS wikidata,
        'outer'::text AS member_role,
        'way'::text AS source_kind
    FROM features AS f
    CROSS JOIN tile_bounds AS tile
    WHERE f.tags ->> 'boundary' = 'administrative'
      AND f.geom && tile.geom
      AND ST_Intersects(f.geom, tile.geom)
      AND NOT EXISTS (
          SELECT 1
          FROM current_relation_members AS m
          JOIN admin_relations AS r ON r.id = m.relation_id
          WHERE m.member_type = 'Way'
            AND m.member_id = f.id
            AND m.member_role IN ('outer', 'inner', '')
      )
),
admin_boundaries AS (
    SELECT * FROM admin_relation_lines
    UNION ALL
    SELECT * FROM admin_direct_ways
),
admin_node_names AS (
    SELECT
        node_id,
        MAX(v) FILTER (WHERE k = 'name') AS name,
        MAX(v) FILTER (WHERE k = 'name:ko') AS name_ko,
        MAX(v) FILTER (WHERE k = 'name:en') AS name_en
    FROM current_node_tags
    WHERE k IN ('name', 'name:ko', 'name:en')
    GROUP BY node_id
),
-- OSM boundary relation label/admin_centre node roles are preserved and
-- rendered as point labels. Prefer label over admin_centre to avoid duplicates.
admin_label_members AS (
    SELECT
        r.id AS relation_id,
        m.member_id AS node_id,
        ST_Transform(
            ST_SetSRID(
                ST_MakePoint(n.longitude / 10000000.0, n.latitude / 10000000.0),
                4326
            ),
            3857
        ) AS point_geom,
        r.admin_level,
        COALESCE(NULLIF(r.name_ko, ''), NULLIF(r.name, ''), NULLIF(r.name_en, ''),
                 NULLIF(r.ref, ''), NULLIF(nn.name_ko, ''), NULLIF(nn.name, ''),
                 NULLIF(nn.name_en, '')) AS label,
        r.name,
        r.name_ko,
        r.name_en,
        r.ref,
        r.place,
        m.member_role AS label_role
    FROM admin_relations AS r
    JOIN current_relation_members AS m
      ON m.relation_id = r.id
     AND m.member_type = 'Node'
     AND m.member_role IN ('label', 'admin_centre')
    JOIN current_nodes AS n
      ON n.id = m.member_id
     AND n.visible = TRUE
    LEFT JOIN admin_node_names AS nn ON nn.node_id = n.id
    WHERE m.member_role = 'label'
       OR (
            m.member_role = 'admin_centre'
            AND NOT EXISTS (
                SELECT 1
                FROM current_relation_members AS label_member
                WHERE label_member.relation_id = r.id
                  AND label_member.member_type = 'Node'
                  AND label_member.member_role = 'label'
            )
       )
),
admin_labels AS (
    SELECT
        l.relation_id,
        l.node_id,
        ST_AsMVTGeom(l.point_geom, tile.geom, 4096, 64, TRUE) AS geom,
        l.admin_level,
        l.label AS name,
        l.name_ko AS "name:ko",
        l.name_en AS "name:en",
        l.ref,
        l.place,
        l.label_role
    FROM admin_label_members AS l
    CROSS JOIN tile_bounds AS tile
    WHERE l.point_geom && tile.geom
      AND ST_Intersects(l.point_geom, tile.geom)
)
SELECT
    COALESCE(
        (SELECT ST_AsMVT(areas, 'areas', 4096, 'geom') FROM areas),
        ''::bytea
    )
    ||
    COALESCE(
        (SELECT ST_AsMVT(landmasses, 'landmasses', 4096, 'geom') FROM landmasses),
        ''::bytea
    )
    ||
    COALESCE(
        (SELECT ST_AsMVT(landmass_boundaries, 'landmass_boundaries', 4096, 'geom')
         FROM landmass_boundaries),
        ''::bytea
    )
    ||
    COALESCE(
        (SELECT ST_AsMVT(lines, 'lines', 4096, 'geom') FROM lines),
        ''::bytea
    )
    ||
    COALESCE(
        (SELECT ST_AsMVT(admin_boundaries, 'admin_boundaries', 4096, 'geom')
         FROM admin_boundaries),
        ''::bytea
    )
    ||
    COALESCE(
        (SELECT ST_AsMVT(admin_labels, 'admin_labels', 4096, 'geom')
         FROM admin_labels),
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


ROAD_SEARCH_SQL = """
WITH named_ways AS (
    SELECT
        w.id,
        w.version,
        COALESCE(
            MAX(t.v) FILTER (WHERE t.k = 'name:ko'),
            MAX(t.v) FILTER (WHERE t.k = 'name'),
            MAX(t.v) FILTER (WHERE t.k = 'name:en')
        ) AS road_name,
        COALESCE(
            jsonb_object_agg(t.k, t.v) FILTER (WHERE t.k IS NOT NULL),
            '{}'::jsonb
        ) AS tags
    FROM current_ways AS w
    LEFT JOIN current_way_tags AS t ON t.way_id = w.id
    WHERE w.visible = TRUE
      AND EXISTS (
          SELECT 1
          FROM current_way_tags AS match_tag
          WHERE match_tag.way_id = w.id
            AND match_tag.k IN ('name', 'name:ko', 'name:en')
            AND (
                (%s = 'exact' AND lower(match_tag.v) = lower(%s))
                OR (%s = 'prefix' AND strpos(lower(match_tag.v), lower(%s)) = 1)
                OR (%s = 'contains' AND strpos(lower(match_tag.v), lower(%s)) > 0)
            )
      )
    GROUP BY w.id, w.version
),
limited_names AS (
    SELECT DISTINCT road_name
    FROM named_ways
    WHERE road_name IS NOT NULL AND road_name <> ''
    ORDER BY road_name
    LIMIT %s
),
matched_ways AS (
    SELECT nw.*
    FROM named_ways AS nw
    JOIN limited_names AS ln ON ln.road_name = nw.road_name
),
way_geometries AS (
    SELECT
        mw.id,
        mw.version,
        mw.road_name,
        mw.tags,
        COUNT(n.id)::integer AS node_count,
        ST_MakeLine(
            ST_SetSRID(
                ST_MakePoint(n.longitude / 10000000.0, n.latitude / 10000000.0),
                4326
            )
            ORDER BY wn.sequence_id
        ) AS geom
    FROM matched_ways AS mw
    JOIN current_way_nodes AS wn ON wn.way_id = mw.id
    JOIN current_nodes AS n
      ON n.id = wn.node_id
     AND n.visible = TRUE
    GROUP BY mw.id, mw.version, mw.road_name, mw.tags
    HAVING COUNT(n.id) >= 2
)
SELECT
    id,
    version,
    road_name,
    tags,
    node_count,
    ST_Length(geom::geography) AS length_m,
    ST_X(ST_StartPoint(geom)) AS start_lon,
    ST_Y(ST_StartPoint(geom)) AS start_lat,
    ST_X(ST_EndPoint(geom)) AS end_lon,
    ST_Y(ST_EndPoint(geom)) AS end_lat,
    ST_XMin(Box2D(geom)) AS west,
    ST_YMin(Box2D(geom)) AS south,
    ST_XMax(Box2D(geom)) AS east,
    ST_YMax(Box2D(geom)) AS north,
    CASE WHEN %s THEN ST_AsGeoJSON(geom)::jsonb ELSE NULL END AS geometry
FROM way_geometries
ORDER BY road_name, id
"""


def _tag_values(segments, key):
    values = {
        str(segment["tags"][key]).strip()
        for segment in segments
        if segment["tags"].get(key) not in (None, "")
    }
    return sorted(values)


def _road_summary(name, segments, include_segments):
    total_length_m = sum(segment["length_m"] for segment in segments)
    west = min(segment["bbox"]["west"] for segment in segments)
    south = min(segment["bbox"]["south"] for segment in segments)
    east = max(segment["bbox"]["east"] for segment in segments)
    north = max(segment["bbox"]["north"] for segment in segments)

    result = {
        "name": name,
        "segment_count": len(segments),
        "total_length_m": round(total_length_m, 1),
        "total_length_km": round(total_length_m / 1000.0, 3),
        "road_classes": _tag_values(segments, "highway"),
        "lanes": _tag_values(segments, "lanes"),
        "maxspeeds": _tag_values(segments, "maxspeed"),
        "surfaces": _tag_values(segments, "surface"),
        "oneway_values": _tag_values(segments, "oneway"),
        "lit_values": _tag_values(segments, "lit"),
        "widths": _tag_values(segments, "width"),
        "bridge_segments": sum(
            1 for segment in segments if segment["tags"].get("bridge") not in (None, "", "no")
        ),
        "tunnel_segments": sum(
            1 for segment in segments if segment["tags"].get("tunnel") not in (None, "", "no")
        ),
        "bbox": {
            "west": round(west, 7),
            "south": round(south, 7),
            "east": round(east, 7),
            "north": round(north, 7),
        },
    }

    if include_segments:
        result["segments"] = segments
    return result


@app.get("/roads/search")
def search_roads():
    """Find named roads and calculate their lengths from the authoritative way geometry."""
    name = request.args.get("name", "").strip()
    if not name:
        return jsonify({
            "error": "missing_parameter",
            "message": "The name query parameter is required.",
        }), 400
    if len(name) > 120:
        return jsonify({
            "error": "invalid_parameter",
            "message": "Road names must be 120 characters or fewer.",
        }), 400

    match = request.args.get("match", "exact").strip().lower()
    if match not in {"exact", "prefix", "contains"}:
        return jsonify({
            "error": "invalid_parameter",
            "message": "match must be one of: exact, prefix, contains.",
        }), 400

    try:
        limit = int(request.args.get("limit", "20"))
    except ValueError:
        return jsonify({
            "error": "invalid_parameter",
            "message": "limit must be an integer between 1 and 100.",
        }), 400
    if not 1 <= limit <= 100:
        return jsonify({
            "error": "invalid_parameter",
            "message": "limit must be between 1 and 100.",
        }), 400

    include_segments = request.args.get("include_segments", "true").lower() in {
        "1", "true", "yes"
    }
    include_geometry = request.args.get("include_geometry", "false").lower() in {
        "1", "true", "yes"
    }
    if include_geometry and not include_segments:
        return jsonify({
            "error": "invalid_parameter",
            "message": "include_geometry requires include_segments=true.",
        }), 400

    try:
        with psycopg2.connect(DATABASE_URL, connect_timeout=8) as connection:
            with connection.cursor(cursor_factory=RealDictCursor) as cursor:
                cursor.execute("SET LOCAL statement_timeout = '20000ms'")
                cursor.execute(
                    ROAD_SEARCH_SQL,
                    (
                        match, name, match, name, match, name,
                        limit, include_geometry,
                    ),
                )
                rows = cursor.fetchall()
    except Exception:
        app.logger.exception("Road search failed for query=%r", name)
        return jsonify({
            "error": "database_unavailable",
            "message": "Road information is temporarily unavailable.",
        }), 503

    grouped = {}
    for row in rows:
        tags = dict(row["tags"] or {})
        length_m = float(row["length_m"] or 0)
        segment = {
            "way_id": int(row["id"]),
            "version": int(row["version"]),
            "length_m": round(length_m, 1),
            "node_count": int(row["node_count"]),
            "highway": tags.get("highway"),
            "lanes": tags.get("lanes"),
            "maxspeed": tags.get("maxspeed"),
            "surface": tags.get("surface"),
            "oneway": tags.get("oneway"),
            "lit": tags.get("lit"),
            "width": tags.get("width"),
            "bridge": tags.get("bridge"),
            "tunnel": tags.get("tunnel"),
            "ref": tags.get("ref"),
            "start": {
                "longitude": round(float(row["start_lon"]), 7),
                "latitude": round(float(row["start_lat"]), 7),
            },
            "end": {
                "longitude": round(float(row["end_lon"]), 7),
                "latitude": round(float(row["end_lat"]), 7),
            },
            "bbox": {
                "west": round(float(row["west"]), 7),
                "south": round(float(row["south"]), 7),
                "east": round(float(row["east"]), 7),
                "north": round(float(row["north"]), 7),
            },
            "tags": tags,
        }
        if include_geometry and row["geometry"] is not None:
            segment["geometry"] = row["geometry"]
        grouped.setdefault(row["road_name"], []).append({
            "length_m": length_m,
            "bbox": segment["bbox"],
            "tags": tags,
            "segment": segment,
        })

    roads = []
    for road_name, entries in grouped.items():
        summary_segments = [
            {
                "length_m": entry["length_m"],
                "bbox": entry["bbox"],
                "tags": entry["tags"],
            }
            for entry in entries
        ]
        detailed_segments = [entry["segment"] for entry in entries]
        roads.append(_road_summary(
            road_name,
            detailed_segments if include_segments else summary_segments,
            include_segments,
        ))

    roads.sort(key=lambda road: road["name"].casefold())
    return jsonify({
        "query": name,
        "match": match,
        "result_count": len(roads),
        "units": {
            "length": "metres",
            "coordinates": "WGS84 (EPSG:4326)",
        },
        "length_method": "PostGIS ST_Length(geometry::geography)",
        "roads": roads,
    })
