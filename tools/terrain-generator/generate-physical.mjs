#!/usr/bin/env node
/**
 * OpenMap physical TIN terrain generator.
 *
 * The simulation uses Poisson-distributed vertices and a Delaunay TIN.
 * It does not use a raster/grid and does not export mesh faces as map features.
 * Terrain evolution is an explicit, conservative approximation of:
 *   - plate-boundary convergence/divergence uplift,
 *   - stream-power incision (E = K A^m S^n),
 *   - hillslope diffusion,
 *   - priority-flood drainage and flow accumulation.
 *
 * This is a stylised, physically-informed model, not a calibrated geoscience solver.
 */
import fs from "node:fs";
import path from "node:path";
import os from "node:os";
import { fileURLToPath } from "node:url";
import assert from "node:assert/strict";
import Delaunator from "delaunator";
import Poisson from "poisson-disk-sampling";
import SimplexNoise from "simplex-noise";

const WIDTH = 2400;
const HEIGHT = 1200;
const LAT_MAX = 82;
const LAT_MIN = -82;
const M_PER_UNIT = 16_700;
const CONTINENTS = [
  { id: "americas", x: 0.225, y: 0.37, rx: 0.135, ry: 0.255, rotation: -0.12 },
  { id: "afro_eurasia", x: 0.635, y: 0.37, rx: 0.205, ry: 0.245, rotation: 0.08 },
  { id: "australia", x: 0.845, y: 0.765, rx: 0.072, ry: 0.092, rotation: 0.12 },
];
const PLATE_LAYOUT = [
  { id: "pacific_west", x: 0.025, y: 0.50, vx: 0.62, vy: 0.02 },
  { id: "north_american", x: 0.185, y: 0.205, vx: -0.10, vy: 0.025 },
  { id: "south_american", x: 0.235, y: 0.665, vx: -0.04, vy: -0.08 },
  { id: "cocos", x: 0.145, y: 0.425, vx: -0.32, vy: -0.06 },
  { id: "caribbean", x: 0.335, y: 0.405, vx: 0.035, vy: 0.025 },
  { id: "nazca", x: 0.365, y: 0.555, vx: -0.62, vy: 0.015 },
  { id: "juan_de_fuca", x: 0.115, y: 0.275, vx: -0.30, vy: 0.015 },
  { id: "eurasian", x: 0.555, y: 0.205, vx: 0.055, vy: -0.015 },
  { id: "african", x: 0.525, y: 0.535, vx: 0.025, vy: -0.065 },
  { id: "arabian", x: 0.625, y: 0.465, vx: 0.19, vy: -0.055 },
  { id: "indian", x: 0.685, y: 0.645, vx: 0.28, vy: -0.28 },
  { id: "australian", x: 0.835, y: 0.755, vx: 0.20, vy: 0.035 },
  { id: "philippine", x: 0.805, y: 0.405, vx: 0.23, vy: -0.025 },
  { id: "pacific_east", x: 0.975, y: 0.49, vx: 0.60, vy: 0.035 },
  { id: "antarctic", x: 0.505, y: 0.945, vx: 0.015, vy: 0.025 },
  { id: "scotia", x: 0.365, y: 0.845, vx: -0.075, vy: 0.025 },
  { id: "somali", x: 0.695, y: 0.435, vx: 0.16, vy: -0.045 },
  { id: "okhotsk", x: 0.765, y: 0.19, vx: 0.10, vy: -0.025 },
];

const BIOME = {
  ice: "glacier", tundra: "tundra", boreal_forest: "wood",
  temperate_forest: "wood", temperate_grassland: "grassland",
  tropical_forest: "wood", tropical_savanna: "grassland",
  desert: "desert", mediterranean: "scrub", alpine: "bare_rock",
};

const clamp = (v, a, b) => Math.max(a, Math.min(b, v));
const lerp = (a, b, t) => a + (b - a) * t;
function rng(seed) {
  let s = seed >>> 0;
  return () => {
    s = (s + 0x6D2B79F5) >>> 0;
    let t = s;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
function keyPoint(p) { return p[0].toFixed(5) + "," + p[1].toFixed(5); }
function area2(a, b, c) { return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0]); }
function distance(a,b) { return Math.hypot(a[0]-b[0],a[1]-b[1]); }

function buildMesh(seed, spacing) {
  const boundary = [];
  const edgeStep = spacing * Math.SQRT2;
  for (let x = edgeStep / 2; x < WIDTH; x += edgeStep) boundary.push([x, 0.01], [x, HEIGHT - 0.01]);
  for (let y = edgeStep / 2; y < HEIGHT; y += edgeStep) boundary.push([0.01, y], [WIDTH - 0.01, y]);
  const poisson = new Poisson({ shape: [WIDTH, HEIGHT], minDistance: spacing }, rng(seed + 101));
  for (const p of boundary) poisson.addPoint(p);
  const points = poisson.fill();
  const delaunay = Delaunator.from(points);
  const triangles = delaunay.triangles;
  const halfedges = delaunay.halfedges;
  const neighbors = Array.from({ length: points.length }, () => new Set());
  const area = new Float64Array(points.length);
  for (let t = 0; t < triangles.length; t += 3) {
    const a = triangles[t], b = triangles[t+1], c = triangles[t+2];
    const triArea = Math.abs(area2(points[a], points[b], points[c])) * 0.5;
    area[a] += triArea / 3; area[b] += triArea / 3; area[c] += triArea / 3;
    for (const [u,v] of [[a,b],[b,c],[c,a]]) { neighbors[u].add(v); neighbors[v].add(u); }
  }
  return { points, triangles, halfedges, neighbors: neighbors.map(s => [...s]), area, boundaryCount: boundary.length };
}

function continentDistance(x, y, c) {
  const dx = (x - c.x) / c.rx, dy = (y - c.y) / c.ry;
  const cs = Math.cos(c.rotation), sn = Math.sin(c.rotation);
  const u = dx * cs - dy * sn, v = dx * sn + dy * cs;
  return Math.sqrt(u*u + v*v);
}
function continentalField(p, noise) {
  const x = p[0] / WIDTH, y = p[1] / HEIGHT;
  let best = Infinity, id = -1;
  for (let i=0;i<CONTINENTS.length;i++) {
    const d = continentDistance(x,y,CONTINENTS[i]);
    if (d < best) { best=d; id=i; }
  }
  const warp = noise.noise2D(x*5.4+2.1,y*5.4-1.7)*0.055
    + noise.noise2D(x*12.5-4.2,y*12.5+8.3)*0.018;
  const land = best < 1.0 + warp;
  return { land, id: land ? id : -1, margin: best - (1.0 + warp) };
}

function clipParamRange(range, a, b) {
  const epsilon = 1e-10;
  if (Math.abs(a) < epsilon) return b >= -epsilon;
  const t = b / a;
  if (a > 0) range.max = Math.min(range.max, t);
  else range.min = Math.max(range.min, t);
  return range.min <= range.max + epsilon;
}

// Exact finite Voronoi edges: each seed-pair bisector is clipped against
// every other seed's nearer-site half-plane and the map rectangle.
function buildVoronoiBoundaries(plates) {
  const segments = [];
  for (let i = 0; i < plates.length; i++) {
    for (let j = i + 1; j < plates.length; j++) {
      const a = plates[i], b = plates[j];
      const dx = b.x - a.x, dy = b.y - a.y;
      const length = Math.hypot(dx, dy);
      if (length < 1e-8) continue;
      const p0 = [(a.x + b.x) * 0.5, (a.y + b.y) * 0.5];
      const dir = [-dy / length, dx / length];
      const range = { min: -Infinity, max: Infinity };

      // Clip to the rectangular world extent.
      if (!clipParamRange(range, -dir[0], p0[0])) continue;
      if (!clipParamRange(range,  dir[0], WIDTH - p0[0])) continue;
      if (!clipParamRange(range, -dir[1], p0[1])) continue;
      if (!clipParamRange(range,  dir[1], HEIGHT - p0[1])) continue;

      // A point on the edge must be no farther from i than from any k.
      let valid = true;
      for (let k = 0; k < plates.length; k++) {
        if (k === i || k === j) continue;
        const c = plates[k];
        const vx = c.x - a.x, vy = c.y - a.y;
        const aa = 2 * (dir[0] * vx + dir[1] * vy);
        const bb = c.x*c.x + c.y*c.y - a.x*a.x - a.y*a.y
          - 2 * (p0[0] * vx + p0[1] * vy);
        if (!clipParamRange(range, aa, bb)) { valid = false; break; }
      }
      if (!valid || !Number.isFinite(range.min) || !Number.isFinite(range.max)) continue;
      const p1 = [p0[0] + dir[0] * range.min, p0[1] + dir[1] * range.min];
      const p2 = [p0[0] + dir[0] * range.max, p0[1] + dir[1] * range.max];
      if (distance(p1, p2) < 24) continue;

      // Relative normal velocity: positive = convergent, negative = divergent.
      const nx = dx / length, ny = dy / length;
      const relative = (a.vx - b.vx) * nx + (a.vy - b.vy) * ny;
      const type = relative > 0.11 ? "convergent"
        : relative < -0.11 ? "divergent" : "transform";
      segments.push({
        a: p1, b: p2, left: a.id, right: b.id,
        type, relative_velocity: relative,
      });
    }
  }
  return segments;
}

function createPlates(points) {
  const plates = PLATE_LAYOUT.map(p => ({
    ...p, x: p.x * WIDTH, y: p.y * HEIGHT,
  }));
  const first = new Int16Array(points.length), second = new Int16Array(points.length);
  const boundaryDistance = new Float64Array(points.length);
  const convergence = new Float64Array(points.length);

  for (let i = 0; i < points.length; i++) {
    const p = points[i];
    let d1 = Infinity, d2 = Infinity, a = -1, b = -1;
    for (let j = 0; j < plates.length; j++) {
      const d = (p[0]-plates[j].x)**2 + (p[1]-plates[j].y)**2;
      if (d < d1) { d2=d1; b=a; d1=d; a=j; }
      else if (d < d2) { d2=d; b=j; }
    }
    first[i] = a; second[i] = b;
    const p1 = plates[a], p2 = plates[b];
    const dx = p2.x-p1.x, dy = p2.y-p1.y, len = Math.max(1,Math.hypot(dx,dy));
    convergence[i] = (p1.vx-p2.vx)*(dx/len) + (p1.vy-p2.vy)*(dy/len);
    boundaryDistance[i] = Math.max(0,(Math.sqrt(d2)-Math.sqrt(d1))*0.5);
  }
  const boundaries = buildVoronoiBoundaries(plates);
  return { plates, first, second, boundaryDistance, convergence, boundaries };
}

// Binary min-heap for Priority-Flood.
class MinHeap {
  constructor(){this.a=[];}
  push(item){const a=this.a;a.push(item);let i=a.length-1;while(i){const p=(i-1)>>1;if(a[p].v<=item.v)break;a[i]=a[p];i=p;}a[i]=item;}
  pop(){const a=this.a;if(!a.length)return null;const root=a[0],last=a.pop();if(a.length){let i=0;while(true){let l=i*2+1,r=l+1;if(l>=a.length)break;let c=r<a.length&&a[r].v<a[l].v?r:l;if(a[c].v>=last.v)break;a[i]=a[c];i=c;}a[i]=last;}return root;}
  get length(){return this.a.length;}
}

function distanceToOcean(mesh, land) {
  const d = new Float64Array(mesh.points.length).fill(Infinity), heap = new MinHeap();
  for (let i=0;i<land.length;i++) if (!land[i]) { d[i]=0; heap.push({i,v:0}); }
  while(heap.length){const cur=heap.pop();if(cur.v!==d[cur.i])continue;for(const j of mesh.neighbors[cur.i]){const nd=cur.v+distance(mesh.points[cur.i],mesh.points[j])*M_PER_UNIT/1000;if(nd<d[j]){d[j]=nd;heap.push({i:j,v:nd});}}}
  return d;
}

function drainage(mesh, z, rainfall) {
  const n=z.length, filled=new Float64Array(n), receiver=new Int32Array(n).fill(-1);
  const visited=new Uint8Array(n), heap=new MinHeap();
  // The map boundary and ocean are outlets; closed depressions are filled to spill level.
  for(let i=0;i<n;i++){
    if(i<mesh.boundaryCount || z[i] <= 0){
      visited[i]=1;filled[i]=z[i];heap.push({i,v:filled[i]});
    }
  }
  while(heap.length){
    const cur=heap.pop(),i=cur.i;
    if(cur.v!==filled[i])continue;
    for(const j of mesh.neighbors[i]){
      if(visited[j])continue;
      visited[j]=1;
      filled[j]=Math.max(z[j],cur.v+0.025);
      receiver[j]=i;
      heap.push({i:j,v:filled[j]});
    }
  }
  const order=Array.from({length:n},(_,i)=>i).sort((a,b)=>filled[b]-filled[a]);
  const flow=new Float64Array(n);
  for(let i=0;i<n;i++)flow[i]=rainfall[i]*mesh.area[i];
  for(const i of order){const r=receiver[i];if(r>=0)flow[r]+=flow[i];}
  return {filled,receiver,flow};
}

function calculateWorld(seed=20261212,spacing=25,iterations=48){
  const mesh=buildMesh(seed,spacing);
  const random=rng(seed+307);
  const noise=new SimplexNoise(rng(seed+401));
  const plates=createPlates(mesh.points);
  const n=mesh.points.length;
  const z=new Float64Array(n),uplift=new Float64Array(n),erodibility=new Float64Array(n),erosionAmount=new Float64Array(n);
  const land=new Uint8Array(n),continent=new Int8Array(n);
  const temperature=new Float64Array(n),precip=new Float64Array(n),wind=new Float64Array(n),aspect=new Float64Array(n);
  const coastDistance=new Float64Array(n);
  for(let i=0;i<n;i++){
    const p=mesh.points[i],x=p[0]/WIDTH,y=p[1]/HEIGHT;
    const cf=continentalField(p,noise);
    land[i]=cf.land?1:0;continent[i]=cf.id;
    const lat=LAT_MAX-y*(LAT_MAX-LAT_MIN);
    const plate=plates.plates[plates.first[i]];
    const bd=plates.boundaryDistance[i];
    const conv=plates.convergence[i];
    const belt=Math.exp(-((bd/105)**2));
    const collision=Math.max(0,conv);
    const rift=Math.max(0,-conv);
    const broadUplift=collision*belt*1700*plate.strength;
    const volcanic=collision*belt*450;
    uplift[i]=broadUplift;
    const craton=noise.noise2D(x*2.0+17,y*2.0-8);
    const rough=noise.noise2D(x*7.0,y*7.0)*90+noise.noise2D(x*17,y*17)*24;
    const continentalBase=cf.land?(450+craton*170+rough):(-4100+noise.noise2D(x*3,y*3)*120);
    const riftBasin=rift*belt*350;
    const coastalShelf=cf.land?Math.max(0,1-Math.abs(cf.margin)*5)*(-160):0;
    z[i]=continentalBase+broadUplift+volcanic-riftBasin+coastalShelf;
    erodibility[i]=clamp(0.85+noise.noise2D(x*4+9,y*4-3)*0.22,0.45,1.3);
    const absLat=Math.abs(lat);
    temperature[i]=clamp(29-absLat*0.62-Math.max(0,z[i])*0.006, -35, 31);
    // Broad Hadley / Ferrel / polar precipitation bands, with maritime supply.
    const tropical=Math.exp(-((lat/24)**2));
    const midlatitude=Math.exp(-(((absLat-48)/22)**2));
    const polar=Math.exp(-(((absLat-72)/13)**2));
    precip[i]=180+1250*tropical+620*midlatitude+120*polar;
    wind[i]=absLat<28?70:absLat<62?250:90;
    aspect[i]=0;
  }

  // Repeated graph-based landscape evolution: stream-power incision + hillslope diffusion.
  let hydro=drainage(mesh,z,precip);
  for(let iter=0;iter<iterations;iter++){
    hydro=drainage(mesh,z,precip);
    const next=Float64Array.from(z);
    for(let i=0;i<n;i++){
      if(!land[i])continue;
      const nbr=mesh.neighbors[i];if(!nbr.length)continue;
      let mean=0,steepest=0,down=-1,low=Infinity,high=-Infinity;
      for(const j of nbr){
        mean+=z[j];
        if(z[j]<low){low=z[j];}
        if(z[j]>high){high=z[j];}
        const d=distance(mesh.points[i],mesh.points[j])*M_PER_UNIT/1000;
        const slope=(z[i]-z[j])/Math.max(0.05,d);
        if(slope>steepest){steepest=slope;down=j;}
      }
      mean/=nbr.length;
      const areaKm2=Math.max(0.1,hydro.flow[i]*0.001);
      const streamPower=down>=0?0.16*erodibility[i]*Math.pow(areaKm2,0.42)*Math.pow(Math.max(0,steepest),1.0):0;
      const diffusion=clamp((mean-z[i])*0.045,-22,22);
      const tectonic=clamp(uplift[i]*0.0008,0,2.2);
      erosionAmount[i]+=streamPower;
      next[i]=Math.max(5,z[i]+tectonic+diffusion-streamPower);
    }
    z.set(next);
  }
  hydro=drainage(mesh,z,precip);

  // Orographic rainfall: west-to-east prevailing flow, moisture loss on windward slopes.
  for(let i=0;i<n;i++){
    if(!land[i])continue;
    const p=mesh.points[i];let upwind=0,weight=0;
    for(const j of mesh.neighbors[i]){
      const q=mesh.points[j],dx=p[0]-q[0];
      if(dx>0 && dx<180){const w=1/(dx+1);upwind+=Math.max(0,z[j]-z[i])*w;weight+=w;}
    }
    const lift=weight?upwind/weight:0;
    const rainShadow=clamp(lift/2200,0,0.58);
    const coastal=clamp(1-Math.abs(continentalField(p,noise).margin)*0.9,0,1);
    precip[i]=clamp(precip[i]*(0.72+coastal*0.34+Math.min(0.6,lift/3000))*(1-rainShadow),40,2600);
  }
  hydro=drainage(mesh,z,precip);
  const waterDistance=distanceToOcean(mesh,land);

  const moisture=new Float64Array(n),biome=new Array(n);
  for(let i=0;i<n;i++){
    const p=mesh.points[i],lat=LAT_MAX-p[1]/HEIGHT*(LAT_MAX-LAT_MIN);
    moisture[i]=clamp(precip[i]/2200,0,1);
    if(!land[i]){biome[i]="ocean";continue;}
    const t=temperature[i],m=moisture[i],slope=slopeAt(mesh,z,i);
    if(t<-12)biome[i]="ice";
    else if(z[i]>3600||slope>38)biome[i]="alpine";
    else if(t<2)biome[i]="tundra";
    else if(t<9)biome[i]=m>0.48?"boreal_forest":"tundra";
    else if(t<20)biome[i]=m>0.48?"temperate_forest":m>0.22?"temperate_grassland":"desert";
    else biome[i]=m>0.58?"tropical_forest":m>0.25?"tropical_savanna":"desert";
    if(Math.abs(lat)>30&&Math.abs(lat)<45&&m>0.25&&m<0.48)biome[i]="mediterranean";
  }
  const env={temperature,precip,moisture,wind,aspect,uplift,erodibility,erosionAmount,waterDistance};
  return {seed,spacing,iterations,mesh,plates,z,land,continent,hydro,env,biome};
}

function slopeAt(mesh,z,i){
  let s=0;for(const j of mesh.neighbors[i]){const d=distance(mesh.points[i],mesh.points[j])*M_PER_UNIT/1000;s=Math.max(s,Math.abs(z[i]-z[j])/Math.max(0.05,d));}
  return Math.atan(s)*180/Math.PI;
}
function climateTags(world, ids) {
  const avg=k=>ids.reduce((s,i)=>s+world.env[k][i],0)/ids.length;
  const z=ids.reduce((s,i)=>s+world.z[i],0)/ids.length;
  const p=ids.reduce((s,i)=>s+world.mesh.points[i][1],0)/ids.length;
  const latitude=LAT_MAX-p/HEIGHT*(LAT_MAX-LAT_MIN);
  const slope=ids.reduce((s,i)=>s+slopeAt(world.mesh,world.z,i),0)/ids.length;
  const flow=ids.reduce((s,i)=>s+world.hydro.flow[i],0)/ids.length;
  const erosion=ids.reduce((s,i)=>s+world.env.erosionAmount[i],0)/ids.length;
  const waterDistance=ids.reduce((s,i)=>s+world.env.waterDistance[i],0)/ids.length;
  const temp=avg("temperature"),humidity=avg("moisture");
  const sunlight=clamp(Math.cos(latitude*Math.PI/180)*(1-0.12*slope/90),0,1);
  const fertility=clamp(humidity*(1-slope/80)*(1-Math.min(0.55,erosion/1800)),0,1);
  const i=ids[0],neighbors=world.mesh.neighbors[i]||[];
  const mean=neighbors.reduce((s,j)=>s+world.z[j],0)/Math.max(1,neighbors.length);
  const tpi=z-mean;
  const aspect=(Math.atan2(world.mesh.points[i][0]-world.mesh.points[neighbors[0]??i][0],world.mesh.points[i][1]-world.mesh.points[neighbors[0]??i][1])*180/Math.PI+360)%360;
  const bedrock=z>3200?"igneous":z<500&&slope<8?"sedimentary":"metamorphic";
  return {
    elevation:Math.round(z),temperature:temp.toFixed(2),humidity:humidity.toFixed(3),
    continentalness:clamp(waterDistance/2400,0,1).toFixed(3),slope:slope.toFixed(2),
    erosion:clamp(erosion/5000,0,1).toFixed(3),flow:flow.toFixed(2),
    peaks:Math.max(0,tpi).toFixed(1),valleys:Math.max(0,-tpi).toFixed(1),
    water_distance:waterDistance.toFixed(1),sunlight:sunlight.toFixed(3),
    aspect:aspect.toFixed(1),latitude:latitude.toFixed(3),
    wind_speed:(5+8*Math.abs(Math.sin(latitude*Math.PI/180))).toFixed(2),
    wind_direction:"250",fertility:fertility.toFixed(3),bedrock,
  };
}

function clipLandTriangle(ids, world) {
  const poly=ids.map(i=>({p:world.mesh.points[i],z:world.z[i],id:i}));
  const out=[];
  for(let i=0;i<poly.length;i++){
    const a=poly[i],b=poly[(i+1)%poly.length],ia=a.z>0,ib=b.z>0;
    if(ia)out.push(a);
    if(ia!==ib){
      const t=a.z/(a.z-b.z);
      out.push({p:[lerp(a.p[0],b.p[0],t),lerp(a.p[1],b.p[1],t)],z:0,id:-1});
    }
  }
  if(out.length<3)return [];
  let area=0;for(let i=0;i<out.length;i++){const a=out[i].p,b=out[(i+1)%out.length].p;area+=a[0]*b[1]-b[0]*a[1];}
  if(area<0)out.reverse();
  return out;
}

function mergePolygons(world) {
  const {mesh,triangles}=world.mesh;
  const groups=new Map();
  for(let t=0;t<triangles.length;t+=3){
    const ids=[triangles[t],triangles[t+1],triangles[t+2]];
    const poly=clipLandTriangle(ids,world);if(poly.length<3)continue;
    const center=ids.reduce((s,i)=>s+world.z[i],0)/3;
    const b=ids.map(i=>world.biome[i]).sort();
    const biome=b[1]||"grassland";
    const cont=world.continent[ids.reduce((best,i)=>world.z[i]>world.z[best]?i:best,ids[0])];
    const continent=cont>=0?CONTINENTS[cont].id:"unknown";
    const groupKey=biome+"|"+continent;
    if(!groups.has(groupKey))groups.set(groupKey,{biome,continent,polys:[]});
    groups.get(groupKey).polys.push(poly);
  }
  const merged=[];
  for(const group of groups.values()){
    const edges=new Map();
    const add=(a,b)=>{
      const ka=keyPoint(a.p),kb=keyPoint(b.p),key=ka+"|"+kb,rev=kb+"|"+ka;
      if(edges.has(rev))edges.delete(rev);
      else edges.set(key,{a:a.p,b:b.p,ka,kb});
    };
    for(const poly of group.polys)for(let i=0;i<poly.length;i++)add(poly[i],poly[(i+1)%poly.length]);
    const outgoing=new Map();
    for(const e of edges.values()){if(!outgoing.has(e.ka))outgoing.set(e.ka,[]);outgoing.get(e.ka).push(e);}
    const used=new Set();
    for(const first of edges.values()){
      const firstKey=first.ka+"|"+first.kb;if(used.has(firstKey))continue;
      const ring=[first.a];let e=first,guard=0;
      while(guard++<100000){
        const k=e.ka+"|"+e.kb;if(used.has(k))break;used.add(k);ring.push(e.b);
        if(e.kb===first.ka)break;
        const candidates=(outgoing.get(e.kb)||[]).filter(c=>!used.has(c.ka+"|"+c.kb));
        if(!candidates.length)break;
        e=candidates[0];
      }
      if(ring.length>=4&&keyPoint(ring[0])===keyPoint(ring.at(-1))){
        const area=ring.reduce((s,p,i)=>{const q=ring[(i+1)%ring.length];return s+p[0]*q[1]-q[0]*p[1];},0);
        if(Math.abs(area)>1200)merged.push({...group,ring});
      }
    }
  }
  return merged;
}

function coord(p){return {lon:Number((-180+p[0]/WIDTH*360).toFixed(7)),lat:Number((LAT_MAX-p[1]/HEIGHT*(LAT_MAX-LAT_MIN)).toFixed(7))};}
function esc(v){return String(v).replaceAll("&","&amp;").replaceAll('"',"&quot;").replaceAll("<","&lt;").replaceAll(">","&gt;");}
function exportOsm(world,outPath){
  const nodes=[],ways=[],nodeIds=new Map();let next=-1;
  function node(p){const c=coord(p),k=c.lon+","+c.lat;if(nodeIds.has(k))return nodeIds.get(k);const id=next--;nodeIds.set(k,id);nodes.push('<node id="'+id+'" lat="'+c.lat+'" lon="'+c.lon+'" version="1"/>');return id;}
  function way(points,tags,closed=true){
    const refs=points.map(node);if(closed&&refs[0]!==refs.at(-1))refs.push(refs[0]);
    if(new Set(refs).size<(closed?3:2))return;
    let s='<way id="'+next--+'" version="1">'+refs.map(id=>'<nd ref="'+id+'"/>').join("");
    for(const [k,v] of Object.entries(tags))s+='<tag k="'+esc(k)+'" v="'+esc(v)+'"/>';
    ways.push(s+"</way>");
  }
  const polygons=mergePolygons(world);
  for(const feature of polygons){
    const center=feature.ring.reduce((s,p)=>[s[0]+p[0]/feature.ring.length,s[1]+p[1]/feature.ring.length],[0,0]);
    let nearest=0,nearestDistance=Infinity;
    for(let i=0;i<world.mesh.points.length;i++){const q=world.mesh.points[i],d=(q[0]-center[0])**2+(q[1]-center[1])**2;if(d<nearestDistance){nearestDistance=d;nearest=i;}}
    const env=climateTags(world,[nearest]);
    const nat=BIOME[feature.biome]||"grassland";
    way(feature.ring,{
      natural:nat,"openmap:generated":"terrain","openmap:terrain:algorithm":"tin-lem-v1",
      "openmap:terrain:type":"biome","openmap:terrain:biome":feature.biome,
      "openmap:continent":feature.continent,
      "openmap:env:elevation":env.elevation,"openmap:env:temperature":env.temperature,
      "openmap:env:humidity":env.humidity,"openmap:env:continentalness":env.continentalness,
      "openmap:env:slope":env.slope,"openmap:env:erosion":env.erosion,
      "openmap:env:peaks":env.peaks,"openmap:env:valleys":env.valleys,
      "openmap:env:water_distance":env.water_distance,"openmap:env:flow":env.flow,
      "openmap:env:sunlight":env.sunlight,"openmap:env:aspect":env.aspect,
      "openmap:env:latitude":env.latitude,"openmap:env:wind_speed":env.wind_speed,
      "openmap:env:wind_direction":env.wind_direction,"openmap:env:soil_fertility":env.fertility,
      "openmap:env:bedrock":env.bedrock,
    });
  }
  // Export each shared Voronoi plate edge exactly once as a line feature.
  let plateBoundaryCount = 0;
  for (const boundary of world.plates.boundaries) {
    way([boundary.a, boundary.b], {
      geological: "plate_boundary",
      "openmap:generated": "terrain",
      "openmap:terrain:algorithm": "tin-lem-v2-voronoi",
      "openmap:terrain:type": "plate_boundary",
      "openmap:plate:boundary": boundary.type,
      "openmap:plate:left": boundary.left,
      "openmap:plate:right": boundary.right,
      "openmap:plate:relative_velocity": boundary.relative_velocity.toFixed(3),
    }, false);
    plateBoundaryCount++;
  }

  // Export a sparse, non-crossing subset of the drainage graph as rivers.
  const {receiver,flow}=world.hydro;
  const sources=[];
  for(let i=0;i<flow.length;i++)if(world.land[i]&&flow[i]>8.0e6)sources.push(i);
  sources.sort((a,b)=>flow[b]-flow[a]);
  const occupied=new Set();let riverCount=0;
  for(const source of sources){
    if(occupied.has(source))continue;
    const chain=[source];let cur=source,guard=0;
    while(receiver[cur]>=0&&guard++<world.mesh.points.length){
      cur=receiver[cur];chain.push(cur);if(!world.land[cur])break;
    }
    if(chain.length<5)continue;
    for(const i of chain)occupied.add(i);
    way(chain.map(i=>world.mesh.points[i]),{waterway:"river","openmap:generated":"terrain","openmap:terrain:algorithm":"tin-lem-v1","openmap:terrain:type":"river","openmap:env:flow":flow[source].toFixed(2)},false);
    riverCount++;
    if(riverCount>=90)break;
  }
  const xml=['<?xml version="1.0" encoding="UTF-8"?>','<osm version="0.6" generator="OpenMap TIN Landscape Evolution Model">','<bounds minlat="-82" minlon="-180" maxlat="82" maxlon="180"/>',...nodes,...ways,"</osm>",""].join("\n");
  fs.mkdirSync(path.dirname(path.resolve(outPath)),{recursive:true});fs.writeFileSync(outPath,xml);
  return {nodes:nodes.length,ways:ways.length,polygons:polygons.length,plateBoundaries:plateBoundaryCount,rivers:riverCount,bytes:Buffer.byteLength(xml)};
}

export function selfTest(){
  const world=calculateWorld(20261212,42,16);
  assert.ok(world.mesh.points.length>500);
  assert.ok(world.mesh.points.length<10000);
  assert.ok(world.mesh.points.some((p,i)=>world.land[i]));
  assert.ok(world.mesh.points.some((p,i)=>!world.land[i]));
  assert.ok(world.z.every(Number.isFinite));
  assert.ok(world.hydro.flow.every(Number.isFinite));
  assert.equal(world.plates.plates.length, PLATE_LAYOUT.length);
  assert.ok(world.plates.boundaries.length >= 15);
  assert.ok(world.plates.boundaries.some(b => b.type === "convergent"));
  assert.ok(world.plates.boundaries.some(b => b.type === "divergent"));
  assert.ok(world.plates.boundaries.some(b => b.type === "transform"));
  const components=new Int32Array(world.mesh.points.length).fill(-1);let count=0;
  for(let i=0;i<components.length;i++)if(world.land[i]&&components[i]<0){
    const stack=[i];components[i]=count;
    while(stack.length){const u=stack.pop();for(const v of world.mesh.neighbors[u])if(world.land[v]&&components[v]<0){components[v]=count;stack.push(v);}}
    count++;
  }
  assert.ok(count>=2&&count<=8,"expected a small number of continental landmasses, got "+count);
  const dir=fs.mkdtempSync(path.join(os.tmpdir(),"openmap-tin-"));
  const file=path.join(dir,"terrain.osm"),stats=exportOsm(world,file),xml=fs.readFileSync(file,"utf8");
  assert.ok(stats.polygons>=3);
  assert.ok(stats.rivers>0);
  assert.ok(stats.plateBoundaries >= 15);
  const plateWays = xml.split("<way id=").slice(1).filter(body =>
    body.includes('<tag k="openmap:terrain:type" v="plate_boundary"/>'));
  assert.equal(plateWays.length, world.plates.boundaries.length);
  assert.ok(plateWays.every(body => body.includes('<tag k="openmap:plate:boundary"')));
  assert.ok(plateWays.every(body => body.split("<nd ref=").length === 3));
  assert.ok(!xml.includes('openmap:terrain:algorithm" v="mapgen2"'));
  assert.ok(stats.polygons < world.mesh.points.length / 8,"mesh-cell polygons were exported instead of merged regions");
  for(const m of xml.matchAll(/<node id="(-?\d+)" lat="([^"]+)" lon="([^"]+)" version="1"\/>/g)){
    assert.notEqual(Number(m[1]),0);assert.ok(Number(m[2])>=-90&&Number(m[2])<=90);assert.ok(Number(m[3])>=-180&&Number(m[3])<=180);
  }
  assert.ok(!xml.includes('lon="-249.'));
  fs.rmSync(dir,{recursive:true,force:true});
  console.log("TIN-LEM self-test passed",JSON.stringify({points:world.mesh.points.length,landComponents:count,stats}));
}

function args(argv){
  const a={seed:20261212,spacing:25,iterations:48,output:"openmap-terrain.osm",test:false};
  for(let i=0;i<argv.length;i++){const k=argv[i];if(k==="--seed")a.seed=Number(argv[++i]);else if(k==="--spacing")a.spacing=Number(argv[++i]);else if(k==="--iterations")a.iterations=Number(argv[++i]);else if(k==="--output")a.output=argv[++i];else if(k==="--self-test")a.test=true;else throw Error("Unknown option "+k);}
  if(!Number.isInteger(a.seed)||!Number.isFinite(a.spacing)||a.spacing<6||a.spacing>80||!Number.isInteger(a.iterations)||a.iterations<1||a.iterations>100)throw Error("Invalid seed, spacing or iteration count");
  return a;
}
function main(){
  const a=args(process.argv.slice(2));
  if(a.test){selfTest();return;}
  const world=calculateWorld(a.seed,a.spacing,a.iterations);
  const stats=exportOsm(world,a.output);
  console.log(JSON.stringify({output:a.output,seed:a.seed,spacing:a.spacing,iterations:a.iterations,points:world.mesh.points.length,plates:world.plates.plates.length,plateBoundaries:world.plates.boundaries.length,stats},null,2));
}
if(process.argv[1]&&path.resolve(process.argv[1])===fileURLToPath(import.meta.url))main();
