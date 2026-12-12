#!/usr/bin/env node
import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import { fileURLToPath } from "node:url";
import assert from "node:assert/strict";
import SimplexNoise from "simplex-noise";
import Delaunator from "delaunator";
import Poisson from "poisson-disk-sampling";
import { TriangleMesh } from "./vendor/mapgen2/dual-mesh/index.js";
import { generateInteriorBoundaryPoints } from "./vendor/mapgen2/dual-mesh/create.js";
import { WorldMap } from "./vendor/mapgen2/map.js";
import * as Biomes from "./vendor/mapgen2/biomes.js";

const WIDTH = 2000;
const HEIGHT = 1000;
const NORTH_LAT = 85;
const SOUTH_LAT = -85;
const NATURAL = {
    BEACH: "land", SNOW: "tundra", TUNDRA: "tundra", BARE: "bare_rock",
    SCORCHED: "bare_rock", TAIGA: "wood", SHRUBLAND: "scrub",
    TEMPERATE_DESERT: "desert", TEMPERATE_RAIN_FOREST: "wood",
    TEMPERATE_DECIDUOUS_FOREST: "wood", GRASSLAND: "grassland",
    TROPICAL_RAIN_FOREST: "wood", TROPICAL_SEASONAL_FOREST: "wood",
    SUBTROPICAL_DESERT: "desert", MARSH: "wetland", ICE: "tundra",
    LAKE: "water", OCEAN: "water",
};

function clamp(v, lo, hi) { return Math.max(lo, Math.min(hi, v)); }

function makeRandFloat(seed) {
    let state = (seed >>> 0) || 1;
    return function () {
        state = (state + 0x6D2B79F5) >>> 0;
        let t = state;
        t = Math.imul(t ^ (t >>> 15), t | 1);
        t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
        return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
    };
}

function makeRandInt(seed) {
    const random = makeRandFloat(seed);
    return n => Math.floor(random() * n);
}

export function buildWorld(seed = 20261212, spacing = 30) {
    const bounds = { left: 0, top: 0, width: WIDTH, height: HEIGHT };
    const boundaryPoints = generateInteriorBoundaryPoints(bounds, spacing * Math.SQRT2);
    const poisson = new Poisson(
        { shape: [WIDTH, HEIGHT], minDistance: spacing },
        makeRandFloat(seed + 11)
    );
    for (const point of boundaryPoints) poisson.addPoint(point);
    const points = poisson.fill();
    let init = {
        points,
        delaunator: Delaunator.from(points),
        numBoundaryPoints: boundaryPoints.length,
    };
    init = TriangleMesh.addGhostStructure(init);
    const mesh = new TriangleMesh(init);
    const map = new WorldMap(
        mesh,
        { amplitude: 0, length: 1000, seed: seed + 17 },
        makeRandInt
    );
    const noise = new SimplexNoise(makeRandFloat(seed + 23));

    // This is the upstream Mapgen2 pipeline. Only assign_water_r is replaced
    // with OpenMap's three-continent mask.
    map.calculate({
        noise,
        shape: { continents: true },
        numRivers: 55,
        drainageSeed: seed + 31,
        riverSeed: seed + 37,
        noisyEdge: { amplitude: 0, length: 1000, seed: seed + 41 },
        biomeBias: { north_temperature: 0, south_temperature: 0, moisture: 0 },
    });

    // Recalculate the latitude/elevation temperature field for a world map.
    for (let r = 0; r < mesh.numSolidRegions; r++) {
        const latitude = NORTH_LAT - (mesh.y_of_r(r) / HEIGHT) * (NORTH_LAT - SOUTH_LAT);
        const latitudeFactor = clamp(1 - Math.abs(latitude) / 96, 0, 1);
        map.temperature_r[r] = clamp(latitudeFactor - Math.max(0, map.elevation_r[r]) * 0.48, 0, 1);
    }
    Biomes.assign_biome_r(
        map.biome_r, mesh, map.ocean_r, map.water_r, map.coast_r,
        map.temperature_r, map.moisture_r
    );

    let maxCoastDistance = 1;
    for (const d of map.coastdistance_t) if (d !== null && d > maxCoastDistance) maxCoastDistance = d;
    let maxFlow = 1;
    for (const f of map.flow_s) if (f > maxFlow) maxFlow = f;
    return { seed, spacing, points, mesh, map, noise, maxCoastDistance, maxFlow };
}

function polygonArea(ring) {
    let area = 0;
    for (let i = 0; i < ring.length; i++) {
        const a = ring[i], b = ring[(i + 1) % ring.length];
        area += a[0] * b[1] - b[0] * a[1];
    }
    return area / 2;
}

function clipAgainst(poly, inside, intersection) {
    const out = [];
    if (!poly.length) return out;
    for (let i = 0; i < poly.length; i++) {
        const current = poly[i], previous = poly[(i + poly.length - 1) % poly.length];
        const ci = inside(current), pi = inside(previous);
        if (ci) {
            if (!pi) out.push(intersection(previous, current));
            out.push(current);
        } else if (pi) out.push(intersection(previous, current));
    }
    return out;
}

function clipPolygon(ring) {
    let p = ring.filter(v => Number.isFinite(v[0]) && Number.isFinite(v[1]));
    p = clipAgainst(p, v => v[0] >= 0,
        (a, b) => [0, a[1] + (b[1] - a[1]) * (0 - a[0]) / (b[0] - a[0])]);
    p = clipAgainst(p, v => v[0] <= WIDTH,
        (a, b) => [WIDTH, a[1] + (b[1] - a[1]) * (WIDTH - a[0]) / (b[0] - a[0])]);
    p = clipAgainst(p, v => v[1] >= 0,
        (a, b) => [a[0] + (b[0] - a[0]) * (0 - a[1]) / (b[1] - a[1]), 0]);
    p = clipAgainst(p, v => v[1] <= HEIGHT,
        (a, b) => [a[0] + (b[0] - a[0]) * (HEIGHT - a[1]) / (b[1] - a[1]), HEIGHT]);
    const clean = [];
    for (const v of p) {
        const q = [Number(v[0].toFixed(6)), Number(v[1].toFixed(6))];
        const last = clean[clean.length - 1];
        if (!last || last[0] !== q[0] || last[1] !== q[1]) clean.push(q);
    }
    if (clean.length > 2 && clean[0][0] === clean.at(-1)[0] && clean[0][1] === clean.at(-1)[1]) clean.pop();
    if (clean.length < 3 || Math.abs(polygonArea(clean)) < 2) return [];
    if (polygonArea(clean) < 0) clean.reverse();
    return clean;
}

function mapCoordinate(p) {
    return {
        lon: Number((-180 + p[0] / WIDTH * 360).toFixed(7)),
        lat: Number((NORTH_LAT - p[1] / HEIGHT * (NORTH_LAT - SOUTH_LAT)).toFixed(7)),
    };
}

function xmlEscape(v) {
    return String(v).replaceAll("&", "&amp;").replaceAll('"', "&quot;")
        .replaceAll("<", "&lt;").replaceAll(">", "&gt;");
}

function envForRegion(world, r) {
    const { mesh, map, noise, maxCoastDistance, maxFlow } = world;
    const x = mesh.x_of_r(r), y = mesh.y_of_r(r);
    const latitude = NORTH_LAT - y / HEIGHT * (NORTH_LAT - SOUTH_LAT);
    const elevation01 = Math.max(0, map.elevation_r[r] || 0);
    const elevation = Math.round(Math.pow(elevation01, 1.55) * 5600);
    const neighbors = mesh.r_around_r(r, []).filter(n => n >= 0 && n < mesh.numSolidRegions);
    const sides = mesh.s_around_r(r, []);
    const triangles = mesh.t_around_r(r, []);
    let slope = 0, aspect = 0, lowest = Infinity, peak = 1, valley = 1;
    for (const n of neighbors) {
        const dz = ((map.elevation_r[n] || 0) - (map.elevation_r[r] || 0)) * 5600;
        const dx = mesh.x_of_r(n) - x, dy = mesh.y_of_r(n) - y;
        const distanceKm = Math.max(0.1, Math.hypot(dx, dy) * 20);
        slope = Math.max(slope, Math.atan2(Math.abs(dz), distanceKm) * 180 / Math.PI);
        if (map.elevation_r[n] > map.elevation_r[r]) peak = 0;
        if (map.elevation_r[n] < map.elevation_r[r]) valley = 0;
        if (map.elevation_r[n] < lowest) {
            lowest = map.elevation_r[n];
            aspect = (Math.atan2(dx, -dy) * 180 / Math.PI + 360) % 360;
        }
    }
    let flow = 0, coastDistance = 0;
    for (const s of sides) flow = Math.max(flow, map.flow_s[s] || 0);
    for (const t of triangles) coastDistance += map.coastdistance_t[t] || 0;
    coastDistance /= Math.max(1, triangles.length);
    const temperature = clamp(map.temperature_r[r] || 0, 0, 1);
    const humidity = clamp(map.moisture_r[r] || 0, 0, 1);
    const continentalness = clamp(coastDistance / maxCoastDistance, 0, 1);
    const erosion = clamp(Math.log1p(flow) / Math.log1p(maxFlow) * slope / 48, 0, 1);
    const sunlight = clamp(Math.cos(latitude * Math.PI / 180)
        * (0.85 + 0.15 * Math.cos(aspect * Math.PI / 180)), 0, 1);
    const windSpeed = 4 + 7 * Math.abs(Math.sin(latitude * Math.PI / 180))
        + 1.2 * noise.noise2D(x / 150, y / 150);
    const windDirection = Math.abs(latitude) < 28 ? 90 : 270;
    const soilFertility = clamp(humidity * (1 - slope / 75) * (1 - erosion * 0.3), 0, 1);
    const bedrock = elevation > 3600 || slope > 34 ? "igneous"
        : elevation < 900 && slope < 9 ? "sedimentary" : "metamorphic";
    const waterDistance = map.waterdistance_r[r] == null ? 0 : map.waterdistance_r[r];
    return {
        latitude, elevation, temperature, humidity, continentalness, slope,
        erosion, peaks: peak, valleys: valley, waterDistance, flow, sunlight,
        aspect, windSpeed, windDirection, soilFertility, bedrock,
    };
}

function writeOsm(world, outputPath) {
    const { mesh, map } = world;
    let nextId = -1;
    const nodes = [], ways = [], nodeIds = new Map();
    function nodeFor(p) {
        const c = mapCoordinate(p);
        const key = c.lon.toFixed(7) + "," + c.lat.toFixed(7);
        if (nodeIds.has(key)) return nodeIds.get(key);
        const id = nextId--;
        nodeIds.set(key, id);
        nodes.push('<node id="' + id + '" lat="' + c.lat.toFixed(7)
            + '" lon="' + c.lon.toFixed(7) + '" version="1"/>');
        return id;
    }
    function addWay(points, tags, closed) {
        const refs = [];
        for (const p of points) {
            if (p[0] < 0 || p[0] > WIDTH || p[1] < 0 || p[1] > HEIGHT) continue;
            const id = nodeFor(p);
            if (refs.at(-1) !== id) refs.push(id);
        }
        if (closed && refs.length > 2 && refs[0] !== refs.at(-1)) refs.push(refs[0]);
        if (closed ? new Set(refs).size < 3 : refs.length < 2) return false;
        let body = '<way id="' + nextId-- + '" version="1">';
        for (const ref of refs) body += '<nd ref="' + ref + '"/>';
        for (const [k, v] of Object.entries(tags)) {
            if (v !== undefined && v !== null && v !== "") {
                body += '<tag k="' + xmlEscape(k) + '" v="' + xmlEscape(v) + '"/>';
            }
        }
        ways.push(body + "</way>");
        return true;
    }

    let polygonCount = 0;
    for (let r = 0; r < mesh.numSolidRegions; r++) {
        if (mesh.is_boundary_r(r) || map.ocean_r[r]) continue;
        const ring = mesh.t_around_r(r, []).map(t => mesh.pos_of_t(t, []));
        const polygon = clipPolygon(ring);
        if (polygon.length < 3) continue;
        const natural = map.water_r[r] ? "water" : (NATURAL[map.biome_r[r]] || "land");
        const env = envForRegion(world, r);
        const continentId = mesh._openmap_landmass_r[r];
        const continent = continentId >= 0 ? mesh._openmap_landmass_names[continentId] : "";
        const tags = {
            natural,
            "openmap:terrain:type": natural === "water" ? "lake" : "biome",
            "openmap:terrain:algorithm": "mapgen2",
            "openmap:terrain:biome": String(map.biome_r[r] || "LAND").toLowerCase(),
            "openmap:continent": continent,
            "openmap:env:elevation": env.elevation,
            "openmap:env:temperature": env.temperature.toFixed(3),
            "openmap:env:humidity": env.humidity.toFixed(3),
            "openmap:env:continentalness": env.continentalness.toFixed(3),
            "openmap:env:slope": env.slope.toFixed(2),
            "openmap:env:erosion": env.erosion.toFixed(3),
            "openmap:env:peaks": env.peaks,
            "openmap:env:valleys": env.valleys,
            "openmap:env:water_distance": env.waterDistance,
            "openmap:env:flow": env.flow,
            "openmap:env:sunlight": env.sunlight.toFixed(3),
            "openmap:env:aspect": env.aspect.toFixed(1),
            "openmap:env:latitude": env.latitude.toFixed(3),
            "openmap:env:wind_speed": env.windSpeed.toFixed(2),
            "openmap:env:wind_direction": env.windDirection,
            "openmap:env:soil_fertility": env.soilFertility.toFixed(3),
            "openmap:env:bedrock": env.bedrock,
        };
        if (natural === "water") tags.water = "lake";
        if (addWay(polygon, tags, true)) polygonCount++;
    }

    let riverCount = 0;
    const seen = new Set();
    for (const spring of map.t_river) {
        let current = spring, maxRiverFlow = 1;
        const pathPoints = [mesh.pos_of_t(current, [])];
        const visited = new Set([current]);
        for (let step = 0; step < mesh.numSolidTriangles; step++) {
            const side = map.s_downslope_t[current];
            if (side == null || side < 0) break;
            maxRiverFlow = Math.max(maxRiverFlow, map.flow_s[side] || 0);
            const next = mesh.t_outer_s(side);
            if (next < 0 || next >= mesh.numSolidTriangles || visited.has(next)) break;
            visited.add(next);
            current = next;
            pathPoints.push(mesh.pos_of_t(current, []));
            const around = mesh.r_around_t(current, []);
            if (around.some(r => map.ocean_r[r] || map.water_r[r])) break;
        }
        const valid = pathPoints.filter(p => p[0] >= 0 && p[0] <= WIDTH && p[1] >= 0 && p[1] <= HEIGHT);
        if (valid.length < 3) continue;
        const signature = valid.map(p => p[0].toFixed(3) + "," + p[1].toFixed(3)).join(";");
        if (seen.has(signature)) continue;
        seen.add(signature);
        if (addWay(valid, {
            waterway: "river",
            "openmap:terrain:type": "river",
            "openmap:terrain:algorithm": "mapgen2",
            "openmap:env:flow": maxRiverFlow.toFixed(1),
        }, false)) riverCount++;
    }

    const xml = [
        '<?xml version="1.0" encoding="UTF-8"?>',
        '<osm version="0.6" generator="OpenMap Mapgen2">',
        '<bounds minlat="-85" minlon="-180" maxlat="85" maxlon="180"/>',
        ...nodes, ...ways, "</osm>", "",
    ].join("\n");
    fs.mkdirSync(path.dirname(path.resolve(outputPath)), { recursive: true });
    fs.writeFileSync(outputPath, xml, "utf8");
    return { nodes: nodes.length, ways: ways.length, polygons: polygonCount,
        rivers: riverCount, bytes: Buffer.byteLength(xml) };
}

export function selfTest() {
    const world = buildWorld(20261212, 68);
    assert.equal(world.mesh._openmap_land_components.length, 3);
    assert.deepEqual(world.mesh._openmap_landmass_names, ["americas", "afro_eurasia", "australia"]);
    const landCount = world.mesh._openmap_land_components.reduce((sum, c) => sum + c.size, 0);
    assert.ok(landCount > 100);
    assert.ok(landCount / world.mesh.numSolidRegions > 0.12);
    assert.ok(landCount / world.mesh.numSolidRegions < 0.65);
    assert.ok(world.map.t_river.length > 0);

    const dir = fs.mkdtempSync(path.join(os.tmpdir(), "openmap-mapgen2-"));
    const output = path.join(dir, "test.osm");
    const stats = writeOsm(world, output);
    const xml = fs.readFileSync(output, "utf8");
    const nodes = [...xml.matchAll(/<node id="(-?\d+)" lat="([^"]+)" lon="([^"]+)" version="1"\/>/g)];
    const ways = [...xml.matchAll(/<way id="(-?\d+)" version="1">([\s\S]*?)<\/way>/g)];
    assert.ok(nodes.length > 100);
    assert.ok(ways.length > 100);
    for (const n of nodes) {
        const lat = Number(n[2]), lon = Number(n[3]);
        assert.ok(Number.isFinite(lat) && lat >= -85 && lat <= 85);
        assert.ok(Number.isFinite(lon) && lon >= -180 && lon <= 180);
        assert.notEqual(Number(n[1]), 0);
    }
    const required = [
        "temperature", "humidity", "elevation", "continentalness", "slope",
        "erosion", "peaks", "valleys", "water_distance", "flow", "sunlight",
        "aspect", "latitude", "wind_speed", "wind_direction", "soil_fertility", "bedrock",
    ];
    const found = new Set();
    let polygons = 0, rivers = 0, trianglePolygons = 0;
    for (const match of ways) {
        const body = match[2];
        const refs = [...body.matchAll(/<nd ref="(-?\d+)"\/>/g)].map(m => m[1]);
        if (/<tag k="waterway" v="river"\/>/.test(body)) {
            rivers++;
            assert.ok(refs.length >= 3);
            continue;
        }
        polygons++;
        assert.ok(refs.length >= 4);
        assert.equal(refs[0], refs.at(-1));
        if (refs.length === 4) trianglePolygons++;
        for (const key of required) if (body.includes('k="openmap:env:' + key + '"')) found.add(key);
    }
    assert.ok(polygons > 100);
    assert.ok(rivers > 0);
    assert.ok(trianglePolygons / polygons < 0.18);
    for (const key of required) assert.ok(found.has(key), "missing env field " + key);
    assert.equal(stats.polygons, polygons);
    assert.equal(stats.rivers, rivers);
    fs.rmSync(dir, { recursive: true, force: true });
    console.log("Mapgen2 self-test passed", JSON.stringify({
        points: world.points.length, components: world.mesh._openmap_land_components, stats,
    }));
}

function parseArgs(argv) {
    const args = { seed: 20261212, spacing: 30, output: "openmap-terrain.osm", selfTest: false };
    for (let i = 0; i < argv.length; i++) {
        const a = argv[i];
        if (a === "--seed") args.seed = Number(argv[++i]);
        else if (a === "--spacing") args.spacing = Number(argv[++i]);
        else if (a === "--output") args.output = argv[++i];
        else if (a === "--self-test") args.selfTest = true;
        else throw new Error("Unknown argument: " + a);
    }
    if (!Number.isInteger(args.seed)) throw new Error("--seed must be an integer");
    if (!Number.isFinite(args.spacing) || args.spacing < 20 || args.spacing > 100) {
        throw new Error("--spacing must be between 20 and 100");
    }
    return args;
}

function generate(seed, spacing, output) {
    const world = buildWorld(seed, spacing);
    const stats = writeOsm(world, output);
    console.log(JSON.stringify({
        output, seed, spacing, regions: world.mesh.numSolidRegions, points: world.points.length,
        continents: world.mesh._openmap_land_components, stats,
    }, null, 2));
}

const isMain = process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url);
if (isMain) {
    const args = parseArgs(process.argv.slice(2));
    if (args.selfTest) selfTest();
    else generate(args.seed, args.spacing, args.output);
}
