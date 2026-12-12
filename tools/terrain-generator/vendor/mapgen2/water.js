// Adapted from Red Blob Games Mapgen2.
// Copyright 2017 Red Blob Games <redblobgames@gmail.com>
// Licensed under the Apache License, Version 2.0.
// https://github.com/redblobgames/mapgen2
//
// OpenMap replaces the original single-island water mask with three broad
// connected continental masses. Mapgen2's elevation, drainage, moisture and
// biome pipeline remains upstream code.

const LAND_LOBES = [
    { x: 265, y: 285, rx: 165, ry: 205 },
    { x: 380, y: 465, rx: 92, ry: 150 },
    { x: 440, y: 675, rx: 112, ry: 238 },
    { x: 885, y: 260, rx: 180, ry: 150 },
    { x: 1190, y: 290, rx: 315, ry: 185 },
    { x: 930, y: 565, rx: 165, ry: 235 },
    { x: 1080, y: 445, rx: 170, ry: 155 },
    { x: 1250, y: 535, rx: 120, ry: 145 },
    { x: 1400, y: 520, rx: 145, ry: 115 },
    { x: 1780, y: 755, rx: 125, ry: 92 },
];

function landPotential(x, y, noise) {
    const wx = x + 20 * noise.noise2D(x / 230, y / 230)
        + 7 * noise.noise2D(x / 82 + 3.7, y / 82 - 1.4);
    const wy = y + 18 * noise.noise2D(x / 230 - 2.1, y / 230 + 4.2)
        + 6 * noise.noise2D(x / 82 - 1.8, y / 82 + 2.6);
    let score = 0;
    for (const lobe of LAND_LOBES) {
        const dx = (wx - lobe.x) / lobe.rx;
        const dy = (wy - lobe.y) / lobe.ry;
        score = Math.max(score, Math.exp(-0.5 * (dx * dx + dy * dy)));
    }
    score += 0.045 * noise.noise2D(x / 175 + 5.2, y / 175 - 3.4);
    score += 0.016 * noise.noise2D(x / 66 - 1.7, y / 66 + 2.9);
    return score;
}

function findLandComponents(mesh, land) {
    const visited = new Uint8Array(mesh.numRegions);
    const components = [];
    const neighbors = [];
    for (let start = 0; start < mesh.numSolidRegions; start++) {
        if (!land[start] || visited[start] || mesh.is_boundary_r(start)) continue;
        const stack = [start];
        const regions = [];
        visited[start] = 1;
        while (stack.length) {
            const r = stack.pop();
            regions.push(r);
            mesh.r_around_r(r, neighbors);
            for (const next of neighbors) {
                if (next < 0 || next >= mesh.numSolidRegions) continue;
                if (!land[next] || visited[next] || mesh.is_boundary_r(next)) continue;
                visited[next] = 1;
                stack.push(next);
            }
        }
        let centerX = 0;
        for (const r of regions) centerX += mesh.x_of_r(r);
        components.push({ regions, size: regions.length, centerX: centerX / regions.length });
    }
    return components.sort((a, b) => b.size - a.size);
}

export function assign_water_r(water_r, mesh, noise, _params) {
    water_r.length = mesh.numRegions;
    const land = new Uint8Array(mesh.numRegions);
    for (let r = 0; r < mesh.numSolidRegions; r++) {
        if (!mesh.is_boundary_r(r)) {
            land[r] = landPotential(mesh.x_of_r(r), mesh.y_of_r(r), noise) > 0.405 ? 1 : 0;
        }
    }
    const components = findLandComponents(mesh, land);
    if (components.length < 3) {
        throw new Error("Mapgen2 continental mask produced fewer than three connected landmasses");
    }
    const major = components.slice(0, 3).sort((a, b) => a.centerX - b.centerX);
    const names = ["americas", "afro_eurasia", "australia"];
    const landmass = new Int8Array(mesh.numRegions);
    landmass.fill(-1);
    for (let i = 0; i < major.length; i++) {
        for (const r of major[i].regions) landmass[r] = i;
    }
    for (let r = 0; r < mesh.numRegions; r++) water_r[r] = landmass[r] < 0;
    mesh._openmap_landmass_r = landmass;
    mesh._openmap_landmass_names = names;
    mesh._openmap_land_components = major.map((component, i) => ({
        name: names[i], size: component.size, centerX: component.centerX,
    }));
    return water_r;
}

// Original Mapgen2 ocean flood-fill: only water connected to the ghost region
// is ocean; inland water pockets remain lakes.
export function assign_ocean_r(ocean_r, mesh, water_r) {
    ocean_r.length = mesh.numRegions;
    ocean_r.fill(false);
    const stack = [mesh.r_ghost()];
    const neighbors = [];
    while (stack.length > 0) {
        const current = stack.pop();
        mesh.r_around_r(current, neighbors);
        for (const next of neighbors) {
            if (water_r[next] && !ocean_r[next]) {
                ocean_r[next] = true;
                stack.push(next);
            }
        }
    }
    return ocean_r;
}
