#!/usr/bin/env node
/**
 * OpenMap Voronoi-first world generator.
 *
 * The Voronoi cells are the world model: every cell is one tectonic plate.
 * No Delaunay/TIN terrain simulation, raster grid, simplex terrain field,
 * or inherited Mapgen2/landscape-evolution pipeline is used here.
 *
 * Cell graph growth creates continental crust, plate kinematics classify
 * shared edges, and cell-level elevation/climate/hydrology provide attributes.
 * OSM exports the cells and the exact shared Voronoi edges.
 */
import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import { fileURLToPath } from "node:url";
import assert from "node:assert/strict";
import Poisson from "poisson-disk-sampling";

const WIDTH = 3600;
const HEIGHT = 1700;
const LAT_MAX = 85;
const LAT_MIN = -85;
const EDGE_MARGIN = 80;
const DEFAULT_SPACING = 190;

const BIOME_NATURAL = {
  ice: "tundra",
  tundra: "tundra",
  boreal_forest: "wood",
  temperate_forest: "wood",
  temperate_grassland: "grassland",
  tropical_forest: "wood",
  tropical_savanna: "grassland",
  desert: "desert",
  mediterranean: "scrub",
  alpine: "bare_rock",
};

const CONTINENT_TARGETS = [
  { id: "australia", x: 0.835, y: 0.755, area: 0.030 },
  { id: "americas", x: 0.235, y: 0.405, area: 0.115 },
  { id: "afro_eurasia", x: 0.625, y: 0.390, area: 0.165 },
];

const clamp = (v, lo, hi) => Math.max(lo, Math.min(hi, v));
const sq = v => v * v;

function makeRandom(seed) {
  let state = seed >>> 0;
  return () => {
    state = (state + 0x6D2B79F5) >>> 0;
    let t = state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

function distance(a, b) {
  return Math.hypot(a[0] - b[0], a[1] - b[1]);
}

function polygonArea(poly) {
  let sum = 0;
  for (let i = 0; i < poly.length; i++) {
    const a = poly[i], b = poly[(i + 1) % poly.length];
    sum += a[0] * b[1] - b[0] * a[1];
  }
  return Math.abs(sum) * 0.5;
}

function polygonCentroid(poly) {
  let area2 = 0, cx = 0, cy = 0;
  for (let i = 0; i < poly.length; i++) {
    const a = poly[i], b = poly[(i + 1) % poly.length];
    const cross = a[0] * b[1] - b[0] * a[1];
    area2 += cross;
    cx += (a[0] + b[0]) * cross;
    cy += (a[1] + b[1]) * cross;
  }
  if (Math.abs(area2) < 1e-9) {
    return [
      poly.reduce((s, p) => s + p[0], 0) / poly.length,
      poly.reduce((s, p) => s + p[1], 0) / poly.length,
    ];
  }
  return [cx / (3 * area2), cy / (3 * area2)];
}

function clipHalfPlane(poly, a, b, c) {
  const result = [];
  if (!poly.length) return result;
  const value = p => a * p[0] + b * p[1] - c;
  for (let i = 0; i < poly.length; i++) {
    const current = poly[i];
    const previous = poly[(i + poly.length - 1) % poly.length];
    const vc = value(current), vp = value(previous);
    const currentInside = vc <= 1e-8;
    const previousInside = vp <= 1e-8;
    if (currentInside) {
      if (!previousInside) {
        const t = vp / (vp - vc);
        result.push([
          previous[0] + (current[0] - previous[0]) * t,
          previous[1] + (current[1] - previous[1]) * t,
        ]);
      }
      result.push(current);
    } else if (previousInside) {
      const t = vp / (vp - vc);
      result.push([
        previous[0] + (current[0] - previous[0]) * t,
        previous[1] + (current[1] - previous[1]) * t,
      ]);
    }
  }
  return result;
}

function createSites(seed, spacing) {
  const random = makeRandom(seed);
  const shape = [WIDTH - EDGE_MARGIN * 2, HEIGHT - EDGE_MARGIN * 2];
  const sampler = new Poisson({ shape, minDistance: spacing }, random);
  const points = sampler.fill().map(p => [
    p[0] + EDGE_MARGIN,
    p[1] + EDGE_MARGIN,
  ]);
  if (points.length < 45) {
    throw new Error(
      "Too few Voronoi sites (" + points.length + "); reduce --spacing."
    );
  }
  if (points.length > 180) {
    throw new Error(
      "Too many Voronoi sites (" + points.length + "); increase --spacing."
    );
  }
  return points;
}

function createVoronoiCells(sites) {
  const cells = [];
  const rectangle = [[0, 0], [WIDTH, 0], [WIDTH, HEIGHT], [0, HEIGHT]];
  for (let i = 0; i < sites.length; i++) {
    const site = sites[i];
    let polygon = rectangle.map(p => [...p]);
    for (let j = 0; j < sites.length && polygon.length; j++) {
      if (j === i) continue;
      const other = sites[j];
      const a = 2 * (other[0] - site[0]);
      const b = 2 * (other[1] - site[1]);
      const c = sq(other[0]) + sq(other[1]) - sq(site[0]) - sq(site[1]);
      polygon = clipHalfPlane(polygon, a, b, c);
    }
    if (polygon.length < 3) continue;
    // Remove duplicate consecutive vertices caused by coincident clipping.
    const clean = [];
    for (const p of polygon) {
      const q = [Number(p[0].toFixed(5)), Number(p[1].toFixed(5))];
      const last = clean.at(-1);
      if (!last || distance(last, q) > 0.001) clean.push(q);
    }
    if (clean.length > 2 && distance(clean[0], clean.at(-1)) < 0.001) clean.pop();
    if (clean.length < 3) continue;
    const area = polygonArea(clean);
    if (area < 1) continue;
    cells.push({
      id: cells.length,
      site,
      polygon: clean,
      area,
      center: polygonCentroid(clean),
      neighbors: new Set(),
      continent: null,
      crust: "oceanic",
      vx: 0,
      vy: 0,
      boundaryTypes: [],
    });
  }
  return cells;
}

function pointKey(p) {
  return p[0].toFixed(2) + "," + p[1].toFixed(2);
}

function edgeKey(a, b) {
  const ka = pointKey(a), kb = pointKey(b);
  return ka < kb ? ka + "|" + kb : kb + "|" + ka;
}

function createSharedEdges(cells) {
  const map = new Map();
  for (const cell of cells) {
    for (let i = 0; i < cell.polygon.length; i++) {
      const a = cell.polygon[i];
      const b = cell.polygon[(i + 1) % cell.polygon.length];
      const key = edgeKey(a, b);
      let edge = map.get(key);
      if (!edge) {
        edge = { key, a, b, owners: [] };
        map.set(key, edge);
      }
      edge.owners.push(cell.id);
    }
  }

  const boundaries = [];
  for (const edge of map.values()) {
    if (edge.owners.length !== 2) continue; // outer map frame
    const [leftId, rightId] = edge.owners;
    if (leftId === rightId) continue;
    cells[leftId].neighbors.add(rightId);
    cells[rightId].neighbors.add(leftId);
    boundaries.push({
      a: edge.a,
      b: edge.b,
      left: leftId,
      right: rightId,
    });
  }
  return boundaries;
}

function growContinent(cells, target) {
  const anchor = [target.x * WIDTH, target.y * HEIGHT];
  const available = cells.filter(c => c.continent === null);
  if (!available.length) return 0;
  let start = available[0];
  for (const cell of available) {
    if (distance(cell.center, anchor) < distance(start.center, anchor)) start = cell;
  }

  const claimed = new Set([start.id]);
  start.continent = target.id;
  start.crust = "continental";
  let area = start.area;
  const goal = WIDTH * HEIGHT * target.area;
  const frontier = new Set([...start.neighbors]);

  while (area < goal && frontier.size) {
    let best = null, bestScore = Infinity;
    for (const id of frontier) {
      const cell = cells[id];
      if (cell.continent !== null) continue;
      const d = distance(cell.center, anchor);
      // Mild area penalty avoids swallowing one huge cell too early.
      const score = d + Math.sqrt(cell.area) * 0.055;
      if (score < bestScore) { bestScore = score; best = cell; }
    }
    if (!best) break;
    frontier.delete(best.id);
    best.continent = target.id;
    best.crust = "continental";
    claimed.add(best.id);
    area += best.area;
    for (const id of best.neighbors) {
      if (!claimed.has(id) && cells[id].continent === null) frontier.add(id);
    }
  }
  return area;
}

function assignContinentalCrust(cells) {
  const targets = [];
  for (const target of CONTINENT_TARGETS) {
    targets.push({ id: target.id, area: growContinent(cells, target) });
  }
  return targets;
}

function assignTectonicPlates(cells, seed, plateCount = 12) {
  const random = makeRandom(seed ^ 0x5f3759df);
  const seeds = [Math.floor(random() * cells.length)];
  const nearest = cells.map(cell => distance(cell.center, cells[seeds[0]].center));
  while (seeds.length < Math.min(plateCount, cells.length)) {
    let best = -1, farthest = -1;
    for (let i = 0; i < cells.length; i++) {
      if (!seeds.includes(i) && nearest[i] > farthest) {
        best = i; farthest = nearest[i];
      }
    }
    seeds.push(best);
    for (let i = 0; i < cells.length; i++) {
      nearest[i] = Math.min(nearest[i], distance(cells[i].center, cells[best].center));
    }
  }

  // Multi-source Dijkstra makes every tectonic plate a connected region of Voronoi cells.
  const bestDistance = Array(cells.length).fill(Infinity);
  const queue = seeds.map((cellId, plateIndex) => {
    bestDistance[cellId] = 0;
    return { cellId, plateIndex, cost: 0 };
  });
  while (queue.length) {
    queue.sort((a, b) => a.cost - b.cost || a.plateIndex - b.plateIndex);
    const current = queue.shift();
    if (current.cost !== bestDistance[current.cellId]) continue;
    const cell = cells[current.cellId];
    cell.plateIndex = current.plateIndex;
    for (const neighborId of cell.neighbors) {
      const step = distance(cell.center, cells[neighborId].center);
      const candidate = current.cost + step;
      if (candidate < bestDistance[neighborId]) {
        bestDistance[neighborId] = candidate;
        queue.push({ cellId: neighborId, plateIndex: current.plateIndex, cost: candidate });
      }
    }
  }

  const plates = seeds.map((seedCell, index) => {
    const angle = random() * Math.PI * 2;
    const speed = 0.16 + random() * 0.34;
    return {
      id: "plate-" + String(index + 1).padStart(2, "0"),
      seedCell, vx: Math.cos(angle) * speed, vy: Math.sin(angle) * speed, cells: [],
    };
  });
  for (const cell of cells) {
    const plate = plates[cell.plateIndex];
    cell.plateId = plate.id;
    cell.vx = plate.vx; cell.vy = plate.vy;
    plate.cells.push(cell.id);
  }
  return plates;
}

function classifyBoundaries(cells, boundaries) {
  const result = [];
  for (const edge of boundaries) {
    const a = cells[edge.left], b = cells[edge.right];
    if (a.plateIndex === b.plateIndex) continue;
    const dx = b.center[0] - a.center[0], dy = b.center[1] - a.center[1];
    const length = Math.max(1, Math.hypot(dx, dy));
    const nx = dx / length, ny = dy / length;
    const relative = (a.vx - b.vx) * nx + (a.vy - b.vy) * ny;
    const type = relative > 0.055 ? "convergent"
      : relative < -0.055 ? "divergent" : "transform";
    const boundary = { ...edge, type, relativeVelocity: relative,
      leftPlate: a.plateId, rightPlate: b.plateId };
    a.boundaryTypes.push(type); b.boundaryTypes.push(type);
    result.push(boundary);
  }
  return result;
}

function hashString(value) {
  let hash = 2166136261;
  for (const char of value) {
    hash ^= char.charCodeAt(0);
    hash = Math.imul(hash, 16777619);
  }
  return hash >>> 0;
}

function roughenBoundary(points, seed) {
  const random = makeRandom(seed);
  const result = [points[0]];
  function subdivide(a, b, depth, amplitude) {
    if (depth === 0) return [b];
    const dx = b[0] - a[0], dy = b[1] - a[1];
    const length = Math.hypot(dx, dy);
    const offset = (random() * 2 - 1) * amplitude;
    const middle = [
      (a[0] + b[0]) * 0.5 - dy / Math.max(1, length) * offset,
      (a[1] + b[1]) * 0.5 + dx / Math.max(1, length) * offset,
    ];
    return [
      ...subdivide(a, middle, depth - 1, amplitude * 0.52),
      ...subdivide(middle, b, depth - 1, amplitude * 0.52),
    ];
  }
  for (let i = 0; i < points.length - 1; i++) {
    const a = points[i], b = points[i + 1];
    const length = distance(a, b);
    result.push(...subdivide(a, b, 2, length * 0.075));
  }
  return result;
}

function chainBoundaries(boundaries, seed) {
  const groups = new Map();
  for (const edge of boundaries) {
    const pair = [edge.leftPlate, edge.rightPlate].sort();
    const key = pair.join("|") + "|" + edge.type;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(edge);
  }
  const lines = [];
  const keyOf = p => pointKey(p);
  for (const edges of groups.values()) {
    const at = new Map();
    edges.forEach((edge, index) => {
      for (const p of [edge.a, edge.b]) {
        const key = keyOf(p);
        if (!at.has(key)) at.set(key, []);
        at.get(key).push(index);
      }
    });
    const unused = new Set(edges.map((_, i) => i));
    while (unused.size) {
      const degree = p => (at.get(keyOf(p)) || []).filter(i => unused.has(i)).length;
      let index = [...unused].find(i => degree(edges[i].a) === 1 || degree(edges[i].b) === 1);
      if (index === undefined) index = unused.values().next().value;
      const first = edges[index];
      let point = degree(first.a) === 1 ? first.a : first.b;
      const points = [point];
      while (unused.has(index)) {
        unused.delete(index);
        const edge = edges[index];
        point = keyOf(edge.a) === keyOf(point) ? edge.b : edge.a;
        points.push(point);
        const next = (at.get(keyOf(point)) || []).filter(i => unused.has(i));
        if (next.length !== 1) break;
        index = next[0];
      }
      const sourceSegments = points.length - 1;
      const traceSeed = seed ^ hashString(
        [first.leftPlate, first.rightPlate].sort().join("|") + "|" + first.type
      ) ^ lines.length;
      const tracePoints = roughenBoundary(points, traceSeed >>> 0);
      lines.push({ points: tracePoints, type: first.type, leftPlate: first.leftPlate,
        rightPlate: first.rightPlate, relativeVelocity: first.relativeVelocity,
        sourceSegments, segments: tracePoints.length - 1 });
    }
  }
  return lines;
}

function applyBoundaryRelief(cells, boundaries, seed) {
  const random = makeRandom(seed ^ 0x1a2b3c4d);
  for (const cell of cells) {
    const jitter = (random() - 0.5) * 500;
    cell.elevation = cell.crust === "continental" ? 550 + jitter : -4050 + jitter;
  }
  for (const edge of boundaries) {
    const a = cells[edge.left], b = cells[edge.right];
    if (edge.type === "convergent") {
      if (a.crust === "continental") a.elevation += b.crust === "continental" ? 850 : 1250;
      if (b.crust === "continental") b.elevation += a.crust === "continental" ? 850 : 1250;
      if (a.crust === "oceanic") a.elevation -= 350;
      if (b.crust === "oceanic") b.elevation -= 350;
    } else if (edge.type === "divergent") {
      if (a.crust === "continental") a.elevation -= 300;
      if (b.crust === "continental") b.elevation -= 300;
      if (a.crust === "oceanic") a.elevation += 950;
      if (b.crust === "oceanic") b.elevation += 950;
    }
  }
}

function createHydrology(cells, seed) {
  const random = makeRandom(seed ^ 0x31415926);
  const ocean = cells.filter(c => c.crust === "oceanic");
  for (const cell of cells) {
    const latitude = LAT_MAX - cell.center[1] / HEIGHT * (LAT_MAX - LAT_MIN);
    const absLat = Math.abs(latitude);
    const tropical = Math.exp(-sq(latitude / 25));
    const mid = Math.exp(-sq((absLat - 47) / 22));
    cell.temperature = clamp(
      29 - absLat * 0.58 - Math.max(0, cell.elevation) * 0.0065,
      -35, 32
    );
    const coastalOcean = ocean.length
      ? Math.min(...ocean.map(o => distance(cell.center, o.center)))
      : WIDTH;
    cell.waterDistance = cell.crust === "oceanic" ? 0 : coastalOcean * 16.7;
    const maritime = Math.exp(-coastalOcean / 950);
    cell.precipitation = clamp(
      170 + 930 * tropical + 520 * mid + 520 * maritime
        + random() * 90,
      80, 2100
    );
    cell.humidity = clamp(cell.precipitation / 1900, 0.03, 1);
    cell.sunlight = clamp(Math.cos(latitude * Math.PI / 180), 0, 1);
    let maxSlope = 0, aspect = 0, neighborElevation = 0;
    for (const id of cell.neighbors) {
      const neighbor = cells[id];
      neighborElevation += neighbor.elevation;
      const run = Math.max(0.1, distance(cell.center, neighbor.center) * 16.7);
      const rise = cell.elevation - neighbor.elevation;
      const slope = Math.abs(rise) / run;
      if (slope > maxSlope) {
        maxSlope = slope;
        aspect = (Math.atan2(
          neighbor.center[0] - cell.center[0],
          cell.center[1] - neighbor.center[1]
        ) * 180 / Math.PI + 360) % 360;
      }
    }
    neighborElevation /= Math.max(1, cell.neighbors.size);
    cell.slope = Math.atan(maxSlope) * 180 / Math.PI;
    cell.aspect = aspect;
    const topographicPosition = cell.elevation - neighborElevation;
    cell.peaks = Math.max(0, topographicPosition);
    cell.valleys = Math.max(0, -topographicPosition);
    cell.windSpeed = 5 + 9 * Math.abs(Math.sin(latitude * Math.PI / 180));
    cell.windDirection = absLat < 28 ? 90 : absLat < 60 ? 270 : 90;
    cell.soilFertility = clamp(
      cell.humidity * (1 - Math.max(0, cell.elevation - 1200) / 5000),
      0, 1
    );

    if (cell.crust === "oceanic") {
      cell.biome = "ocean";
    } else if (cell.elevation > 3000) {
      cell.biome = "alpine";
    } else if (cell.temperature < -12) {
      cell.biome = "ice";
    } else if (cell.temperature < 2) {
      cell.biome = "tundra";
    } else if (cell.temperature < 9) {
      cell.biome = cell.humidity > 0.42 ? "boreal_forest" : "tundra";
    } else if (cell.temperature < 20) {
      cell.biome = cell.humidity > 0.54 ? "temperate_forest"
        : cell.humidity > 0.24 ? "temperate_grassland" : "desert";
    } else {
      cell.biome = cell.humidity > 0.60 ? "tropical_forest"
        : cell.humidity > 0.28 ? "tropical_savanna" : "desert";
    }
    if (absLat > 29 && absLat < 45 && cell.humidity > 0.28 && cell.humidity < 0.52) {
      cell.biome = "mediterranean";
    }
    cell.flow = 0;
    cell.erosion = clamp(
      cell.precipitation / 2600 * (0.35 + cell.slope / 75),
      0, 1
    );
    cell.bedrock = cell.elevation > 2800 ? "igneous"
      : cell.elevation < 200 ? "sedimentary" : "metamorphic";
  }
}

function buildVoronoiWorld(seed = 20261212, spacing = DEFAULT_SPACING) {
  const sites = createSites(seed, spacing);
  const cells = createVoronoiCells(sites);
  if (cells.length !== sites.length) {
    throw new Error("Voronoi clipping lost one or more cells.");
  }
  const cellArea = cells.reduce((sum, cell) => sum + cell.area, 0);
  const areaError = Math.abs(cellArea - WIDTH * HEIGHT) / (WIDTH * HEIGHT);
  if (areaError > 0.0005) {
    throw new Error("Voronoi cells do not cover the map extent: " + areaError);
  }

  const rawBoundaries = createSharedEdges(cells);
  if (rawBoundaries.length < cells.length) {
    throw new Error("Voronoi adjacency graph is incomplete.");
  }

  const continents = assignContinentalCrust(cells);
  const plates = assignTectonicPlates(cells, seed, 12);
  const boundaries = classifyBoundaries(cells, rawBoundaries);
  const boundaryLines = chainBoundaries(boundaries, seed);
  applyBoundaryRelief(cells, boundaries, seed);
  createHydrology(cells, seed);

  // A simple cell-graph priority flood. Every land plate drains toward an
  // ocean-adjacent plate; contributing rainfall is accumulated upstream.
  const outlets = cells.filter(c => c.crust === "continental"
    && [...c.neighbors].some(id => cells[id].crust === "oceanic"));
  const visited = new Set();
  const queue = [];
  for (const cell of outlets) {
    const oceanNeighbor = [...cell.neighbors]
      .filter(id => cells[id].crust === "oceanic")
      .sort((a, b) => cells[a].elevation - cells[b].elevation)[0];
    cell.receiver = oceanNeighbor ?? -1;
    cell.filledElevation = cell.elevation;
    visited.add(cell.id);
    queue.push(cell);
  }
  while (queue.length) {
    queue.sort((a, b) => b.filledElevation - a.filledElevation);
    const current = queue.pop();
    for (const id of current.neighbors) {
      const next = cells[id];
      if (next.crust !== "continental" || visited.has(id)) continue;
      visited.add(id);
      next.receiver = current.id;
      next.filledElevation = Math.max(next.elevation, current.filledElevation + 0.01);
      queue.push(next);
    }
  }
  for (const cell of cells) {
    if (cell.receiver === undefined) cell.receiver = -1;
    if (cell.filledElevation === undefined) cell.filledElevation = cell.elevation;
    cell.flow = cell.precipitation * cell.area / 1e6;
  }
  const descending = [...cells].filter(c => c.crust === "continental")
    .sort((a, b) => b.filledElevation - a.filledElevation);
  for (const cell of descending) {
    if (cell.receiver >= 0) cells[cell.receiver].flow += cell.flow;
  }

  const rivers = [];
  const used = new Set();
  const totalFlow = descending.reduce((sum, cell) => sum + cell.flow, 0);
  const sources = descending
    .filter(c => c.receiver >= 0 && c.flow > totalFlow * 0.055)
    .sort((a, b) => b.flow - a.flow);
  for (const source of sources) {
    if (used.has(source.id)) continue;
    const chain = [source.id];
    let current = source;
    let guard = 0;
    while (current.receiver >= 0 && guard++ < cells.length) {
      const next = cells[current.receiver];
      chain.push(next.id);
      if (next.crust === "oceanic") break;
      current = next;
    }
    if (chain.length < 3) continue;
    for (const id of chain) used.add(id);
    rivers.push({
      cells: chain,
      flow: source.flow,
    });
    if (rivers.length >= 24) break;
  }

  return { seed, spacing, sites, cells, plates, voronoiEdges: rawBoundaries.length, boundaries, boundaryLines, continents, rivers, areaError };
}

function coordinate(point) {
  return {
    lon: -180 + point[0] / WIDTH * 360,
    lat: LAT_MAX - point[1] / HEIGHT * (LAT_MAX - LAT_MIN),
  };
}

function xmlEscape(value) {
  return String(value).replaceAll("&", "&amp;").replaceAll('"', "&quot;")
    .replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}

function exportOsm(world, outputPath) {
  const nodes = [], ways = [], nodeIds = new Map();
  let nextId = -1;

  function node(point) {
    const c = coordinate(point);
    const lat = Number(c.lat.toFixed(7)), lon = Number(c.lon.toFixed(7));
    const key = lon.toFixed(7) + "," + lat.toFixed(7);
    if (nodeIds.has(key)) return nodeIds.get(key);
    const id = nextId--;
    nodeIds.set(key, id);
    nodes.push(
      '<node id="' + id + '" lat="' + lat.toFixed(7)
      + '" lon="' + lon.toFixed(7) + '" version="1"/>'
    );
    return id;
  }

  function addWay(points, tags, closed) {
    const refs = [];
    for (const point of points) {
      const id = node(point);
      if (refs.at(-1) !== id) refs.push(id);
    }
    if (closed && refs.length && refs[0] !== refs.at(-1)) refs.push(refs[0]);
    if (closed ? new Set(refs).size < 3 : refs.length < 2) return false;
    let body = '<way id="' + nextId-- + '" version="1">';
    for (const ref of refs) body += '<nd ref="' + ref + '"/>';
    for (const [key, value] of Object.entries(tags)) {
      if (value !== null && value !== undefined && value !== "") {
        body += '<tag k="' + xmlEscape(key) + '" v="' + xmlEscape(value) + '"/>';
      }
    }
    ways.push(body + "</way>");
    return true;
  }

  let polygonCount = 0;
  for (const cell of world.cells) {
    const natural = cell.crust === "oceanic"
      ? "water" : (BIOME_NATURAL[cell.biome] || "grassland");
    const continent = cell.continent || "ocean";
    const tags = {
      natural,
      ...(cell.crust === "oceanic" ? { water: "sea" } : {}),
      geological: "tectonic_plate",
      "openmap:generated": "terrain",
      "openmap:terrain:algorithm": "voronoi-tectonic-plates-v2",
      "openmap:terrain:type": "plate_cell",
      "openmap:plate:id": cell.plateId,
      "openmap:plate:crust": cell.crust,
      "openmap:continent": continent,
      "openmap:terrain:biome": cell.biome,
      "openmap:env:elevation": cell.elevation.toFixed(1),
      "openmap:env:temperature": cell.temperature.toFixed(2),
      "openmap:env:humidity": cell.humidity.toFixed(3),
      "openmap:env:continentalness": clamp(cell.waterDistance / 4500, 0, 1).toFixed(3),
      "openmap:env:slope": cell.slope.toFixed(2),
      "openmap:env:erosion": cell.erosion.toFixed(3),
      "openmap:env:peaks": cell.peaks.toFixed(1),
      "openmap:env:valleys": cell.valleys.toFixed(1),
      "openmap:env:water_distance": cell.waterDistance.toFixed(1),
      "openmap:env:flow": cell.flow.toFixed(2),
      "openmap:env:sunlight": cell.sunlight.toFixed(3),
      "openmap:env:aspect": cell.aspect.toFixed(1),
      "openmap:env:latitude": (
        LAT_MAX - cell.center[1] / HEIGHT * (LAT_MAX - LAT_MIN)
      ).toFixed(3),
      "openmap:env:wind_speed": cell.windSpeed.toFixed(2),
      "openmap:env:wind_direction": cell.windDirection.toFixed(1),
      "openmap:env:soil_fertility": cell.soilFertility.toFixed(3),
      "openmap:env:bedrock": cell.bedrock,
    };
    if (addWay(cell.polygon, tags, true)) polygonCount++;
  }

  let boundaryCount = 0;
  for (const boundary of world.boundaryLines) {
    addWay(boundary.points, {
      geological: "plate_boundary",
      boundary: "tectonic",
      "openmap:generated": "terrain",
      "openmap:terrain:algorithm": "voronoi-tectonic-plates-v2",
      "openmap:terrain:type": "plate_boundary",
      "openmap:plate:boundary": boundary.type,
      "openmap:plate:left": boundary.leftPlate,
      "openmap:plate:right": boundary.rightPlate,
      "openmap:plate:relative_velocity": boundary.relativeVelocity.toFixed(3),
      "openmap:plate:boundary_segments": String(boundary.segments),
    }, false);
    boundaryCount++;
  }

  let riverCount = 0;
  for (const river of world.rivers) {
    const points = river.cells.map(id => world.cells[id].center);
    if (addWay(points, {
      waterway: "river",
      "openmap:generated": "terrain",
      "openmap:terrain:algorithm": "voronoi-tectonic-plates-v2",
      "openmap:terrain:type": "river",
      "openmap:env:flow": river.flow.toFixed(2),
    }, false)) riverCount++;
  }

  const xml = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<osm version="0.6" generator="OpenMap Voronoi World Generator">',
    '<bounds minlat="-85" minlon="-180" maxlat="85" maxlon="180"/>',
    ...nodes,
    ...ways,
    "</osm>",
    "",
  ].join("\n");

  fs.mkdirSync(path.dirname(path.resolve(outputPath)), { recursive: true });
  fs.writeFileSync(outputPath, xml, "utf8");
  return {
    nodes: nodes.length,
    ways: ways.length,
    plateCells: polygonCount,
    plateBoundaries: boundaryCount,
    boundarySegments: world.boundaries.length,
    tectonicPlates: world.plates.length,
    rivers: riverCount,
    bytes: Buffer.byteLength(xml),
  };
}

export function selfTest() {
  const world = buildVoronoiWorld(20261212, 190);
  assert.ok(world.cells.length >= 45 && world.cells.length <= 180);
  assert.ok(world.boundaries.length >= world.plates.length - 1);
  assert.equal(world.plates.length, 12);
  assert.ok(world.boundaries.length > world.boundaryLines.length);
  assert.ok(world.areaError < 0.0005);
  assert.ok(world.continents.every(c => c.area > 0));
  assert.equal(world.continents.length, CONTINENT_TARGETS.length);

  const adjacencyEdges = world.cells.reduce((sum, c) => sum + c.neighbors.size, 0) / 2;
  assert.equal(adjacencyEdges, world.voronoiEdges);
  assert.ok(world.boundaries.every(b =>
    ["convergent", "divergent", "transform"].includes(b.type)
  ));
  assert.ok(world.cells.every(c => c.plateId));
  assert.ok(world.plates.every(p => p.cells.length > 0));
  assert.ok(world.boundaryLines.every(line =>
    line.points.length >= 2 && line.segments === line.points.length - 1
  ));

  for (const target of CONTINENT_TARGETS) {
    const members = world.cells.filter(c => c.continent === target.id);
    assert.ok(members.length >= 2, "continent has too few cells: " + target.id);
    const seen = new Set([members[0].id]), stack = [members[0].id];
    while (stack.length) {
      const current = stack.pop();
      for (const next of world.cells[current].neighbors) {
        if (world.cells[next].continent === target.id && !seen.has(next)) {
          seen.add(next);
          stack.push(next);
        }
      }
    }
    assert.equal(seen.size, members.length, "continent graph must be connected");
  }

  const dir = fs.mkdtempSync(path.join(os.tmpdir(), "openmap-voronoi-"));
  const file = path.join(dir, "world.osm");
  const stats = exportOsm(world, file);
  const xml = fs.readFileSync(file, "utf8");
  const nodeLines = xml.split("\n").filter(line => line.startsWith("<node "));
  const wayBlocks = xml.split("<way id=").slice(1).map(s => s.split("</way>")[0]);
  const nodeIds = new Set(nodeLines.map(line =>
    Number(line.match(/id="(-?\d+)"/)?.[1])
  ));
  assert.equal(nodeLines.length, stats.nodes);
  assert.equal(wayBlocks.length, stats.ways);
  assert.equal(stats.plateCells, world.cells.length);
  assert.equal(stats.plateBoundaries, world.boundaryLines.length);
  assert.equal(stats.boundarySegments, world.boundaries.length);
  assert.equal(stats.tectonicPlates, world.plates.length);
  assert.ok(stats.rivers > 0);

  let seenCells = 0, seenBoundaries = 0;
  for (const line of nodeLines) {
    const id = Number(line.match(/id="(-?\d+)"/)?.[1]);
    const lat = Number(line.match(/lat="([^"]+)"/)?.[1]);
    const lon = Number(line.match(/lon="([^"]+)"/)?.[1]);
    assert.notEqual(id, 0);
    assert.ok(Number.isFinite(lat) && lat >= -90 && lat <= 90);
    assert.ok(Number.isFinite(lon) && lon >= -180 && lon <= 180);
  }
  for (const body of wayBlocks) {
    const refs = [...body.matchAll(/<nd ref="(-?\d+)"\/>/g)]
      .map(match => Number(match[1]));
    assert.ok(refs.length >= 2);
    assert.ok(refs.every(id => nodeIds.has(id)));
    if (body.includes('openmap:terrain:type" v="plate_cell"')) {
      seenCells++;
      assert.ok(refs.length >= 4);
      assert.equal(refs[0], refs.at(-1));
    } else if (body.includes('openmap:terrain:type" v="plate_boundary"')) {
      seenBoundaries++;
      assert.ok(refs.length >= 2);
    }
  }
  assert.equal(seenCells, world.cells.length);
  assert.equal(seenBoundaries, world.boundaryLines.length);
  assert.ok(!xml.includes("tin-lem"));
  assert.ok(!xml.includes("mapgen2"));
  fs.rmSync(dir, { recursive: true, force: true });
  console.log("Voronoi-first world test passed", JSON.stringify({
    cells: world.cells.length,
    plates: world.plates.length,
    boundarySegments: world.boundaries.length,
    boundaryLines: world.boundaryLines.length,
    continents: world.continents,
    stats,
  }));
}

function parseArgs(argv) {
  const args = {
    seed: 20261212,
    spacing: DEFAULT_SPACING,
    output: "openmap-voronoi-world.osm",
    test: false,
  };
  for (let i = 0; i < argv.length; i++) {
    const key = argv[i];
    if (key === "--seed") args.seed = Number(argv[++i]);
    else if (key === "--spacing") args.spacing = Number(argv[++i]);
    else if (key === "--output") args.output = argv[++i];
    else if (key === "--self-test") args.test = true;
    else throw new Error("Unknown argument: " + key);
  }
  if (!Number.isInteger(args.seed)) throw new Error("--seed must be an integer");
  if (!Number.isFinite(args.spacing) || args.spacing < 130 || args.spacing > 300) {
    throw new Error("--spacing must be between 130 and 300");
  }
  return args;
}

function main() {
  const args = parseArgs(process.argv.slice(2));
  if (args.test) { selfTest(); return; }
  const world = buildVoronoiWorld(args.seed, args.spacing);
  const stats = exportOsm(world, args.output);
  const types = Object.groupBy(world.boundaries, edge => edge.type);
  console.log(JSON.stringify({
    output: args.output,
    seed: args.seed,
    spacing: args.spacing,
    cells: world.cells.length,
    boundaryTypes: Object.fromEntries(
      Object.entries(types).map(([type, edges]) => [type, edges.length])
    ),
    continents: world.continents,
    stats,
  }, null, 2));
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  main();
}
