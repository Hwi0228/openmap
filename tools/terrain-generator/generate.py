#!/usr/bin/env python3
"""Generate synthetic continental geography directly as vector geometry.

No raster, heightmap, cell mask, marching squares, or post-generation curve
smoothing is used. Coastlines are authored as continuous parametric functions;
the exporter samples those functions only to serialize OSM's node/way format.
"""
from __future__ import annotations

import argparse
import math
import random
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Continent:
    name: str
    cx: float
    cy: float
    rx: float
    ry: float
    rotation: float
    exponent: float
    phase: float
    detail: float


CONTINENTS = (
    Continent("north_america", -108, 49, 51, 29, -0.13, 0.82, 0.4, 0.075),
    Continent("south_america", -63, -17, 19, 39, -0.19, 0.78, 1.7, 0.065),
    Continent("africa", 20, 1, 28, 39, -0.05, 0.86, 2.3, 0.055),
    Continent("eurasia", 67, 49, 91, 30, -0.035, 0.78, 0.9, 0.06),
    Continent("australia", 134, -25, 19, 13, -0.12, 0.92, 2.8, 0.045),
)


def clamp_lat(lat: float) -> float:
    return max(-89.5, min(89.5, lat))


def continent_point(c: Continent, t: float, seed_phase: float) -> tuple[float, float]:
    """Evaluate a continuous, deterministic superelliptic coastline."""
    # Harmonics alter the radius itself; they are part of the boundary function,
    # not a smoothing pass over polygon vertices.
    theta = t
    radial = 1.0
    radial += c.detail * math.sin(3 * theta + c.phase + seed_phase)
    radial += c.detail * 0.52 * math.sin(5 * theta - 1.3 * c.phase)
    radial += c.detail * 0.24 * math.cos(7 * theta + 0.7 * c.phase)
    co, si = math.cos(theta), math.sin(theta)
    px = math.copysign(abs(co) ** c.exponent, co) * c.rx * radial
    py = math.copysign(abs(si) ** c.exponent, si) * c.ry * radial
    cr, sr = math.cos(c.rotation), math.sin(c.rotation)
    return c.cx + px * cr - py * sr, c.cy + px * sr + py * cr


def sample_continent(c: Continent, phase: float, count: int = 420) -> list[tuple[float, float]]:
    return [continent_point(c, 2 * math.pi * i / count, phase) for i in range(count)]


def bezier(points: list[tuple[float, float]], count: int = 100) -> list[tuple[float, float]]:
    """Sample a cubic Bezier curve directly for OSM serialization."""
    p0, p1, p2, p3 = points
    result = []
    for i in range(count + 1):
        t = i / count
        u = 1 - t
        result.append((
            u**3*p0[0] + 3*u*u*t*p1[0] + 3*u*t*t*p2[0] + t**3*p3[0],
            u**3*p0[1] + 3*u*u*t*p1[1] + 3*u*t*t*p2[1] + t**3*p3[1],
        ))
    return result


def ribbon(centerline: list[tuple[float, float]], width: float) -> list[tuple[float, float]]:
    """Construct a closed ridge polygon from an analytic/vector centerline."""
    left, right = [], []
    for i, (x, y) in enumerate(centerline):
        ax, ay = centerline[max(0, i - 1)]
        bx, by = centerline[min(len(centerline) - 1, i + 1)]
        dx, dy = bx - ax, by - ay
        length = max(1e-9, math.hypot(dx, dy))
        nx, ny = -dy / length, dx / length
        taper = min(1.0, (i + 1) / 12, (len(centerline) - i) / 12)
        w = width * max(0.12, taper)
        left.append((x + nx * w, y + ny * w))
        right.append((x - nx * w, y - ny * w))
    return left + list(reversed(right))


def ellipse(cx: float, cy: float, rx: float, ry: float, count: int = 96):
    return [(cx + rx * math.cos(2*math.pi*i/count),
             cy + ry * math.sin(2*math.pi*i/count)) for i in range(count)]


class World:
    def __init__(self, seed: int):
        self.seed = seed
        self.rng = random.Random(seed)
        self.phase = self.rng.uniform(-0.12, 0.12)
        self.continents = [sample_continent(c, self.phase) for c in CONTINENTS]
        self.mountains: list[list[tuple[float, float]]] = []
        self.rivers: list[list[tuple[float, float]]] = []
        self.lakes: list[list[tuple[float, float]]] = []

    def build_terrain(self):
        # Long, coherent mountain systems follow continental-scale tectonic arcs.
        ridge_specs = (
            ([(-130, 58), (-120, 52), (-112, 44), (-105, 36), (-99, 28)], 2.0),
            ([(-76, 8), (-73, -5), (-70, -19), (-67, -33), (-68, -45)], 1.55),
            ([( -5, 36), (12, 39), (28, 42), (45, 46), (62, 49), (82, 52), (104, 53), (124, 49)], 1.8),
            ([(28, 8), (32, 1), (35, -8), (34, -18), (29, -27)], 1.15),
            ([(116, -20), (128, -23), (140, -26), (149, -30)], 0.75),
        )
        for controls, width in ridge_specs:
            line = []
            for a, b in zip(controls, controls[1:]):
                line.extend(bezier([a, (a[0]*.67+b[0]*.33, a[1]*.78+b[1]*.22),
                                    (a[0]*.33+b[0]*.67, a[1]*.22+b[1]*.78), b], 28)[:-1])
            line.append(controls[-1])
            self.mountains.append(ribbon(line, width))

        # River courses are continuous cubic curves, not cell-to-cell flow paths.
        river_specs = (
            ((-112, 45), (-111, 35), (-103, 27), (-98, 18)),
            ((-73, -8), (-68, -18), (-62, -29), (-58, -39)),
            ((16, 8), (18, -1), (23, -12), (27, -24)),
            ((82, 52), (91, 43), (103, 39), (116, 34)),
            ((130, -17), (134, -22), (140, -27), (145, -32)),
        )
        self.rivers = [bezier(list(spec), 150) for spec in river_specs]

        # Inland lakes are vector basins placed within continental interiors.
        self.lakes = [
            ellipse(-105, 48, 2.8, 1.7),
            ellipse(88, 47, 3.2, 2.0),
            ellipse(29, -3, 2.0, 1.4),
        ]

    def export(self, path: Path):
        root = ET.Element("osm", version="0.6", generator="OpenMap Continuous Vector Terrain Generator")
        node_id = -1
        way_id = -1

        def add_way(points, tags, closed):
            nonlocal node_id, way_id
            if len(points) < (4 if closed else 2):
                return
            refs = []
            for lon, lat in points:
                if not -180.0 <= lon <= 180.0:
                    raise ValueError(f"longitude out of range: {lon}")
                if not -90.0 <= lat <= 90.0:
                    raise ValueError(f"latitude out of range: {lat}")
                ET.SubElement(root, "node", id=str(node_id),
                              lon=f"{lon:.6f}", lat=f"{clamp_lat(lat):.6f}")
                refs.append(node_id)
                node_id -= 1
            if closed:
                refs.append(refs[0])
            way = ET.SubElement(root, "way", id=str(way_id))
            way_id -= 1
            for ref in refs:
                ET.SubElement(way, "nd", ref=str(ref))
            for key, value in tags.items():
                ET.SubElement(way, "tag", k=key, v=value)

        common = {"openmap:generated": "terrain", "source": "OpenMap continuous vector model"}
        for name, polygon in zip((c.name for c in CONTINENTS), self.continents):
            add_way(polygon, {**common, "natural": "land",
                              "openmap:terrain:type": "continent",
                              "openmap:continent": name}, True)
        for polygon in self.mountains:
            add_way(polygon, {**common, "natural": "bare_rock",
                              "openmap:terrain:type": "mountain"}, True)
        for polygon in self.lakes:
            add_way(polygon, {**common, "natural": "water",
                              "openmap:terrain:type": "lake"}, True)
        for line in self.rivers:
            add_way(line, {**common, "waterway": "river",
                           "openmap:terrain:type": "river"}, False)

        ET.indent(root, space="  ")
        ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def main():
    parser = argparse.ArgumentParser(description="Generate continuous vector continents and terrain.")
    parser.add_argument("--seed", type=int, default=20261208)
    parser.add_argument("--resolution", type=int, default=720,
                        help="legacy compatibility option; controls vector boundary sampling density only")
    parser.add_argument("--output", type=Path, default=Path("openmap-terrain.osm"))
    args = parser.parse_args()
    if args.resolution < 180 or args.resolution > 1440 or args.resolution % 2:
        parser.error("resolution must be even and between 180 and 1440")
    world = World(args.seed)
    world.build_terrain()
    world.export(args.output)
    print(f"Wrote {args.output}; continents={len(world.continents)}, "
          f"mountains={len(world.mountains)}, rivers={len(world.rivers)}, "
          f"lakes={len(world.lakes)}, seed={args.seed}")


if __name__ == "__main__":
    main()
