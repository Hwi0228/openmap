#!/usr/bin/env python3
"""Generate deterministic, Perlin-noise-based natural terrain as OSM XML.

No external packages are required. Output is intended for review and upload with
an OSM-compatible editor (for example JOSM); this script never writes to a DB.
"""
from __future__ import annotations

import argparse
import math
import random
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from pathlib import Path

GRADIENTS = ((1, 1), (-1, 1), (1, -1), (-1, -1),
             (1, 0), (-1, 0), (0, 1), (0, -1))


class Perlin2D:
    def __init__(self, seed: int):
        values = list(range(256))
        random.Random(seed).shuffle(values)
        self.perm = values * 2

    def noise(self, x: float, y: float) -> float:
        xi, yi = math.floor(x) & 255, math.floor(y) & 255
        xf, yf = x - math.floor(x), y - math.floor(y)

        def fade(t: float) -> float:
            return t * t * t * (t * (t * 6 - 15) + 10)

        def dot(ix: int, iy: int, dx: float, dy: float) -> float:
            h = self.perm[self.perm[ix & 255] + (iy & 255)] & 7
            gx, gy = GRADIENTS[h]
            return gx * dx + gy * dy

        u, v = fade(xf), fade(yf)
        a = dot(xi, yi, xf, yf)
        b = dot(xi + 1, yi, xf - 1, yf)
        c = dot(xi, yi + 1, xf, yf - 1)
        d = dot(xi + 1, yi + 1, xf - 1, yf - 1)
        return max(-1.0, min(1.0, math.sqrt(2) * (
            (a + u * (b - a)) + v * ((c + u * (d - c)) - (a + u * (b - a)))
        )))


def fbm(noise: Perlin2D, x: float, y: float, octaves: int = 5) -> float:
    total = amplitude_sum = 0.0
    amplitude, frequency = 0.55, 1.0
    for _ in range(octaves):
        total += amplitude * noise.noise(x * frequency, y * frequency)
        amplitude_sum += amplitude
        amplitude *= 0.5
        frequency *= 2.03
    return total / amplitude_sum


def ridged(noise: Perlin2D, x: float, y: float) -> float:
    value = fbm(noise, x, y, 5)
    return 1.0 - abs(value)


@dataclass
class Feature:
    points: list[tuple[float, float]]
    tags: dict[str, str]


class TerrainGenerator:
    def __init__(self, seed: int):
        self.seed = seed
        self.rng = random.Random(seed)
        self.noise = Perlin2D(seed)
        self.features: list[Feature] = []
        self.next_node_id = -1
        self.next_way_id = -1

    def warped_shape(self, lon: float, lat: float, rx: float, ry: float,
                     count: int, salt: int, elongation: float = 1.0,
                     ridged_detail: bool = False) -> list[tuple[float, float]]:
        # Domain warping bends the sampling coordinates before FBM is evaluated.
        angle_offset = (salt % 997) * 0.017
        points = []
        for i in range(count):
            angle = 2 * math.pi * i / count
            ca, sa = math.cos(angle), math.sin(angle)
            ux, uy = ca * elongation, sa / elongation
            wx = ux + 0.28 * self.noise.noise(ux * 1.8 + angle_offset, uy * 1.8)
            wy = uy + 0.28 * self.noise.noise(ux * 1.8, uy * 1.8 + angle_offset)
            detail = (
                (ridged(self.noise, wx * 2.7 + salt, wy * 2.7 - salt) - 0.65) * 1.5
                if ridged_detail else fbm(self.noise, wx * 2.7 + salt, wy * 2.7 - salt, 5)
            )
            broad = self.noise.noise(wx * 0.85 + salt * 0.01, wy * 0.85)
            radius = 1.0 + 0.22 * detail + 0.11 * broad
            points.append((lon + rx * wx * radius, lat + ry * wy * radius))
        return points

    def add_polygon(self, points: list[tuple[float, float]], tags: dict[str, str]):
        if len(points) < 3:
            return
        self.features.append(Feature(points, tags))

    def make_continent(self, lon: float, lat: float, rx: float, ry: float, index: int):
        coast = self.warped_shape(lon, lat, rx, ry, 112, self.seed + index * 101)
        self.add_polygon(coast, {"natural": "land", "openmap:generated": "terrain",
                                 "openmap:terrain:type": "continent"})

        # Broad mountain belts: elongated, ridged-noise polygons.
        for j in range(self.rng.randint(2, 4)):
            cx = lon + self.rng.uniform(-0.38, 0.38) * rx
            cy = lat + self.rng.uniform(-0.34, 0.34) * ry
            mx, my = rx * self.rng.uniform(0.20, 0.34), ry * self.rng.uniform(0.10, 0.19)
            angle = self.rng.uniform(-0.9, 0.9)
            # Rotate the centerline while retaining a long, irregular ridge shape.
            ca, sa = math.cos(angle), math.sin(angle)
            rotated = self.warped_shape(
                0, 0, mx, my, 64, self.seed + index * 503 + j,
                elongation=2.5, ridged_detail=True
            )
            ridge = [(cx + x * ca - y * sa, cy + x * sa + y * ca) for x, y in rotated]
            self.add_polygon(ridge, {"natural": "bare_rock", "openmap:generated": "terrain",
                                     "openmap:terrain:type": "mountain"})

        # Forest and scrub patches are distributed away from the coastline.
        for j in range(self.rng.randint(3, 6)):
            cx = lon + self.rng.uniform(-0.48, 0.48) * rx
            cy = lat + self.rng.uniform(-0.42, 0.42) * ry
            px, py = rx * self.rng.uniform(0.07, 0.15), ry * self.rng.uniform(0.06, 0.13)
            kind = self.rng.choice(("wood", "scrub", "grassland"))
            patch = self.warped_shape(cx, cy, px, py, 48, self.seed + index * 701 + j)
            self.add_polygon(patch, {"natural": kind, "openmap:generated": "terrain",
                                     "openmap:terrain:type": "biome"})

        # Closed water polygons; no river/road/city objects are generated.
        for j in range(self.rng.randint(1, 3)):
            cx = lon + self.rng.uniform(-0.35, 0.35) * rx
            cy = lat + self.rng.uniform(-0.30, 0.30) * ry
            lx, ly = rx * self.rng.uniform(0.035, 0.075), ry * self.rng.uniform(0.025, 0.065)
            lake = self.warped_shape(cx, cy, lx, ly, 40, self.seed + index * 907 + j)
            self.add_polygon(lake, {"natural": "water", "openmap:generated": "terrain",
                                    "openmap:terrain:type": "lake"})

    def make_island(self, lon: float, lat: float, rx: float, ry: float, index: int):
        island = self.warped_shape(lon, lat, rx, ry, 56, self.seed + 10000 + index)
        self.add_polygon(island, {"natural": "land", "openmap:generated": "terrain",
                                  "openmap:terrain:type": "island"})

    def generate(self, continents: int, islands: int):
        # Spread landmasses across the world; avoid polar latitudes and the date line.
        anchors = [(-112, 24), (-34, -18), (57, 32), (139, -22),
                   (-165, 8), (12, 53), (92, -48), (-65, 52)]
        for i in range(continents):
            lon, lat = anchors[i % len(anchors)]
            if i >= len(anchors):
                lon += self.rng.uniform(-12, 12)
                lat += self.rng.uniform(-8, 8)
            rx = self.rng.uniform(17, 25)
            ry = self.rng.uniform(9, 15)
            self.make_continent(lon, lat, rx, ry, i)

        for i in range(islands):
            parent = i % max(1, continents)
            lon, lat = anchors[parent % len(anchors)]
            lon += self.rng.uniform(-31, 31)
            lat += self.rng.uniform(-19, 19)
            lon = max(-175, min(175, lon))
            lat = max(-70, min(70, lat))
            rx = self.rng.uniform(1.2, 4.0)
            ry = self.rng.uniform(0.8, 2.8)
            self.make_island(lon, lat, rx, ry, i)
        return self.features

    def write_osm(self, path: Path):
        root = ET.Element("osm", version="0.6", generator="OpenMap Terrain Generator")
        for feature in self.features:
            refs = []
            closed = feature.points + [feature.points[0]]
            for lon, lat in closed:
                node_id = self.next_node_id
                self.next_node_id -= 1
                ET.SubElement(root, "node", id=str(node_id), lon=f"{lon:.7f}",
                              lat=f"{max(-85.0, min(85.0, lat)):.7f}")
                refs.append(node_id)
            way_id = self.next_way_id
            self.next_way_id -= 1
            way = ET.SubElement(root, "way", id=str(way_id))
            for ref in refs:
                ET.SubElement(way, "nd", ref=str(ref))
            for key, value in feature.tags.items():
                ET.SubElement(way, "tag", k=key, v=value)
        ET.indent(root, space="  ")
        ET.ElementTree(root).write(path, encoding="utf-8", xml_declaration=True)


def main():
    parser = argparse.ArgumentParser(description="Generate Perlin-noise natural terrain as OSM XML.")
    parser.add_argument("--seed", type=int, default=20261208)
    parser.add_argument("--continents", type=int, default=4)
    parser.add_argument("--islands", type=int, default=12)
    parser.add_argument("--output", type=Path, default=Path("openmap-terrain.osm"))
    args = parser.parse_args()
    if not 1 <= args.continents <= 8 or not 0 <= args.islands <= 100:
        parser.error("continents must be 1..8 and islands must be 0..100")
    generator = TerrainGenerator(args.seed)
    features = generator.generate(args.continents, args.islands)
    generator.write_osm(args.output)
    print(f"Wrote {args.output}: {len(features)} closed terrain ways "
          f"(seed={args.seed}, continents={args.continents}, islands={args.islands})")


if __name__ == "__main__":
    main()
