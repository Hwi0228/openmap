#!/usr/bin/env python3
"""Generate a structured synthetic world from a global elevation field.

The model is deliberately stylized rather than a geophysical simulation: fixed
continental cratons establish coherent geography, moving Voronoi plates create
convergent/divergent boundary signals, and climate/hydrology are derived from
that shared elevation field. No external map data or third-party packages.
"""
from __future__ import annotations

import argparse
import math
import random
import xml.etree.ElementTree as ET
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

@dataclass(frozen=True)
class Plate:
    x: float
    y: float
    vx: float
    vy: float
    oceanic: bool

# Authored tectonic craton silhouettes. These are synthetic control polygons,
# not traced from or imported from any real-world map dataset.
CRATONS = [
    [(-157,52),(-150,65),(-135,72),(-119,69),(-108,76),(-92,72),(-81,63),(-73,54),(-67,48),(-75,39),(-84,31),(-98,25),(-113,22),(-126,29),(-141,33),(-153,42)],
    [(-83,12),(-72,17),(-61,14),(-52,6),(-47,-7),(-51,-22),(-57,-36),(-66,-49),(-75,-43),(-79,-28),(-84,-13)],
    [(-9,34),(2,38),(14,36),(25,31),(35,22),(39,9),(34,-5),(28,-19),(17,-33),(7,-29),(0,-16),(-5,-2),(-11,14)],
    [(34,36),(43,48),(56,57),(70,64),(85,72),(103,75),(121,68),(139,60),(153,49),(148,40),(134,33),(119,25),(104,28),(91,22),(78,27),(64,24),(51,29),(41,31)],
    [(113,-14),(124,-10),(137,-13),(151,-22),(151,-32),(140,-42),(127,-45),(117,-36),(111,-24)],
]

def smoothstep(a: float, b: float, x: float) -> float:
    t = max(0.0, min(1.0, (x-a)/(b-a)))
    return t*t*(3.0-2.0*t)


class Noise:
    GRAD = ((1,1),(-1,1),(1,-1),(-1,-1),(1,0),(-1,0),(0,1),(0,-1))
    def __init__(self, seed: int):
        p = list(range(256)); random.Random(seed).shuffle(p); self.p = p*2
    def __call__(self, x: float, y: float) -> float:
        ix, iy = math.floor(x), math.floor(y); fx, fy = x-ix, y-iy
        def fade(t): return t*t*t*(t*(t*6-15)+10)
        def dot(dx,dy,cx,cy):
            gx,gy=self.GRAD[self.p[self.p[(ix+dx)&255]+((iy+dy)&255)]&7]
            return gx*(fx-cx)+gy*(fy-cy)
        u,v=fade(fx),fade(fy)
        a=dot(0,0,0,0); b=dot(1,0,1,0); c=dot(0,1,0,1); d=dot(1,1,1,1)
        return max(-1.0,min(1.0,math.sqrt(2)*((a+u*(b-a))+v*((c+u*(d-c))-(a+u*(b-a))))))
    def fbm(self,x,y,octaves=5,lacunarity=2.03,gain=.5):
        total=weight=0.0; amp=1.0; freq=1.0
        for _ in range(octaves):
            total += amp*self(x*freq,y*freq); weight += amp
            amp*=gain; freq*=lacunarity
        return total/weight


class World:
    def __init__(self, seed: int, width: int):
        self.seed=seed; self.width=width; self.height=width//2
        self.dx=360.0/self.width; self.dy=180.0/self.height
        self.noise=Noise(seed); self.rng=random.Random(seed)
        self.plates=self._make_plates(30)
        self.elevation=[[0.0]*self.width for _ in range(self.height)]
        self.land=[[False]*self.width for _ in range(self.height)]
        self.mountain=[[False]*self.width for _ in range(self.height)]
        self.biome=[[""]*self.width for _ in range(self.height)]
        self.rivers=[]; self.lakes=[]
        self.lake_mask=[[False]*self.width for _ in range(self.height)]

    def _make_plates(self,count):
        # A jittered global lattice avoids accidental clusters of random plates.
        cols=6; rows=5; plates=[]
        for j in range(rows):
            for i in range(cols):
                x=-180+(i+.5+self.rng.uniform(-.24,.24))*360/cols
                y=-90+(j+.5+self.rng.uniform(-.22,.22))*180/rows
                angle=self.rng.uniform(0,2*math.pi); speed=self.rng.uniform(.25,1.0)
                plates.append(Plate(x,y,math.cos(angle)*speed,math.sin(angle)*speed,
                                    self.rng.random()<.62))
        return plates[:count]

    def _plate_signal(self,lon,lat):
        # Track the nearest two plates without sorting the entire plate set.
        first=second=None; d1=d2=float("inf")
        # Warp the Voronoi metric so plate boundaries curve instead of forming
        # visibly straight polygon edges across the ocean.
        sample_lon=lon+self.noise.fbm(lon*.025+5,lat*.025-3,2)*4.0
        sample_lat=lat+self.noise.fbm(lon*.025-11,lat*.025+7,2)*3.0
        coslat=math.cos(math.radians(lat))
        for plate in self.plates:
            px=(plate.x-sample_lon)*coslat; py=plate.y-sample_lat; dist=px*px+py*py
            if dist<d1:
                d2,second=d1,first; d1,first=dist,plate
            elif dist<d2:
                d2,second=dist,plate
        dx=(second.x-first.x)*coslat; dy=second.y-first.y
        norm=max(1e-6,math.hypot(dx,dy)); nx,ny=dx/norm,dy/norm
        convergence=(first.vx-second.vx)*nx+(first.vy-second.vy)*ny
        dist=max(1e-6,math.sqrt(d2)-math.sqrt(d1))
        return first.oceanic,convergence,math.exp(-dist/6.5)

    def _continent_field(self,lon,lat):
        # Shared domain warp and signed distance to authored craton silhouettes.
        wx=self.noise.fbm(lon*.022,lat*.022,4)
        wy=self.noise.fbm(lon*.022+17,lat*.022+9,4)
        sample_lon=lon+wx*4.2; sample_lat=lat+wy*3.2
        coslat=max(.18,math.cos(math.radians(lat)))
        best=-100.0
        for polygon in CRATONS:
            inside=False; minimum=float("inf")
            previous=polygon[-1]
            for current in polygon:
                x1,y1=previous; x2,y2=current
                # Ray casting determines the sign; segment distance gives the
                # smooth continental margin used by the elevation field.
                if ((y1>sample_lat)!=(y2>sample_lat)) and sample_lon < (x2-x1)*(sample_lat-y1)/(y2-y1)+x1:
                    inside=not inside
                ax=(x1-sample_lon)*coslat; ay=y1-sample_lat
                bx=(x2-sample_lon)*coslat; by=y2-sample_lat
                vx,vy=bx-ax,by-ay; denom=vx*vx+vy*vy
                t=0.0 if denom==0 else max(0.0,min(1.0,-(ax*vx+ay*vy)/denom))
                distance=math.hypot(ax+t*vx,ay+t*vy)
                minimum=min(minimum,distance)
                previous=current
            signed=minimum if inside else -minimum
            best=max(best,signed/12.0)
        return best

    def build_elevation(self):
        # Global elevation is a single coherent field, not independent objects.
        for y in range(self.height):
            lat=-90+(y+.5)*self.dy
            for x in range(self.width):
                lon=-180+(x+.5)*self.dx
                continental=self._continent_field(lon,lat)
                coast_detail=(self.noise.fbm(lon*.075+4,lat*.075-7,4)*.060
                              +self.noise.fbm(lon*.21-19,lat*.21+11,3)*.020
                              +self.noise.fbm(lon*.48+7,lat*.48-23,2)*.004)
                landness=continental+coast_detail
                oceanic,convergence,boundary=self._plate_signal(lon,lat)
                # Continents sit above sea level; oceanic crust is deep except
                # for broad volcanic rises near selected plate boundaries.
                base=-.62+1.18*smoothstep(-.08,.16,landness)
                base += .13*self.noise.fbm(lon*.035,lat*.035,4)
                base += .10*self.noise.fbm(lon*.11+23,lat*.11-8,3)
                # A few tectonic/intermontane depressions create inland basins.
                # They are part of the elevation field, not independently placed lakes.
                basin_strength=0.0
                for bx,by,br in ((-118.0,39.0,1.8),(24.0,7.0,1.45),(94.0,43.0,1.7)):
                    d2=((lon-bx)*math.cos(math.radians(lat)))**2+(lat-by)**2
                    basin_strength=max(basin_strength,math.exp(-d2/(2*br*br)))
                base -= .50*basin_strength
                uplift=max(0.0,convergence)*boundary
                if not oceanic and landness>-.06:
                    base += 1.05*min(1.0,uplift*1.8)*math.exp(-max(0.0,landness)*1.45)
                # Long ridges are modulated along the boundary by ridged noise.
                ridge=1.0-abs(self.noise.fbm(lon*.09+51,lat*.09-31,5))
                base += max(0.0,convergence)*boundary*ridge*.52
                if oceanic and landness<-.05:
                    base += .055*boundary*max(0.0,convergence)
                self.elevation[y][x]=base
                self.land[y][x]=base>0.0

        self._erode(iterations=5)
        for y in range(self.height):
            for x in range(self.width):
                h=self.elevation[y][x]
                self.land[y][x]=h>0.015
                lon=-180+(x+.5)*self.dx; lat=-90+(y+.5)*self.dy
                basin_strength=max(math.exp(-(((lon-bx)*math.cos(math.radians(lat)))**2+(lat-by)**2)/(2*br*br)) for bx,by,br in ((-118.0,39.0,1.8),(24.0,7.0,1.45),(94.0,43.0,1.7)))
                self.lake_mask[y][x]=self.land[y][x] and basin_strength>.48 and h<.62
                if self.lake_mask[y][x]: self.land[y][x]=False
                # High, rugged terrain is derived from elevation and local relief.
                neighbors=self._neighbors(x,y)
                relief=max((abs(h-self.elevation[yy][xx]) for xx,yy in neighbors),default=0.0)
                self.mountain[y][x]=self.land[y][x] and h>.48 and relief>.018

    def _neighbors(self,x,y):
        for dy in (-1,0,1):
            for dx in (-1,0,1):
                if dx==dy==0: continue
                xx=x+dx; yy=y+dy
                if 0<=xx<self.width and 0<=yy<self.height: yield xx,yy

    def _erode(self,iterations=5):
        # Conservative thermal relaxation: move only excess local slope, then
        # diffuse a small amount. It smooths spikes without flattening ranges.
        for _ in range(iterations):
            delta=[[0.0]*self.width for _ in range(self.height)]
            for y in range(1,self.height-1):
                for x in range(1,self.width-1):
                    h=self.elevation[y][x]
                    for xx,yy in ((x+1,y),(x-1,y),(x,y+1),(x,y-1)):
                        diff=h-self.elevation[yy][xx]
                        if diff>.075:
                            amount=(diff-.075)*.035
                            delta[y][x]-=amount; delta[yy][xx]+=amount
            for y in range(1,self.height-1):
                for x in range(1,self.width-1): self.elevation[y][x]+=delta[y][x]

    def build_hydrology(self):
        # D8 flow accumulation: every cell drains to its steepest lower neighbor.
        h=self.elevation; flow=[[1.0]*self.width for _ in range(self.height)]
        downstream=[[-1]*self.width for _ in range(self.height)]
        cells=sorted(((h[y][x],x,y) for y in range(self.height) for x in range(self.width)),reverse=True)
        for _,x,y in cells:
            best=None; best_h=h[y][x]
            for xx,yy in self._neighbors(x,y):
                if h[yy][xx]<best_h:
                    best_h=h[yy][xx]; best=(xx,yy)
            if best: downstream[y][x]=best[1]*self.width+best[0]
        for _,x,y in cells:
            target=downstream[y][x]
            if target>=0: flow[target//self.width][target%self.width]+=flow[y][x]
        threshold=max(14.0,self.width*.065)
        visited=set()
        for _,x,y in cells:
            if flow[y][x]<threshold or not self.land[y][x]: continue
            path=[]; cx,cy=x,y
            while (cx,cy) not in visited and len(path)<self.width*2:
                visited.add((cx,cy)); path.append((cx,cy))
                target=downstream[cy][cx]
                if target<0: break
                cx,cy=target%self.width,target//self.width
                if not self.land[cy][cx]:
                    path.append((cx,cy)); break
            if len(path)>=5:
                coords=[self.cell_center(px,py) for px,py in path[::max(1,len(path)//90)]]
                if len(coords)>=2: self.rivers.append(coords)
        self.lakes=[(x,y) for y in range(self.height) for x in range(self.width) if self.lake_mask[y][x]]

    def build_climate(self):
        for y in range(self.height):
            lat=-90+(y+.5)*self.dy
            for x in range(self.width):
                if not self.land[y][x]: continue
                lon=-180+(x+.5)*self.dx; elev=self.elevation[y][x]
                temp=1.0-abs(lat)/90.0-elev*.62
                moisture=.48+.25*self.noise.fbm(lon*.035+13,lat*.035-5,4)
                # Coastal humidity and a stylized rain-shadow term.
                coast=False
                for xx,yy in self._neighbors(x,y):
                    if not self.land[yy][xx]: coast=True; break
                if coast: moisture+=.12
                moisture-=max(0.0,elev-.25)*.24
                if temp<.12: kind="tundra"
                elif moisture<.30 and temp>.30: kind="desert"
                elif moisture<.43: kind="scrub"
                elif temp>.62: kind="tropical_forest"
                elif moisture>.48: kind="temperate_forest"
                else: kind="grassland"
                self.biome[y][x]=kind

    def cell_center(self,x,y):
        # Longitude is periodic on a global grid. Hydrology paths can cross the
        # antimeridian, so normalize unwrapped grid coordinates before OSM export.
        lon=-180+(x+.5)*self.dx
        lon=((lon+180.0)%360.0)-180.0
        lat=-90+(y+.5)*self.dy
        return lon,lat

    def _rings(self,mask):
        # Trace the union boundary of same-class raster cells into closed rings.
        edges=set()
        for y,row in enumerate(mask):
            for x,value in enumerate(row):
                if not value: continue
                if y==0 or not mask[y-1][x]: edges.add(((x,y),(x+1,y)))
                if x==self.width-1 or not mask[y][x+1]: edges.add(((x+1,y),(x+1,y+1)))
                if y==self.height-1 or not mask[y+1][x]: edges.add(((x+1,y+1),(x,y+1)))
                if x==0 or not mask[y][x-1]: edges.add(((x,y+1),(x,y)))
        outgoing=defaultdict(list)
        for a,b in edges: outgoing[a].append(b)
        rings=[]
        while edges:
            first=next(iter(edges)); start,current=first; ring=[start,current]; edges.remove(first)
            guard=0
            while current!=start and guard<len(edges)+self.width*8:
                guard+=1; choices=[b for b in outgoing[current] if (current,b) in edges]
                if not choices: break
                # Prefer the strongest left turn to keep diagonal-touching cells separate.
                prev=ring[-2]; vx=current[0]-prev[0]; vy=current[1]-prev[1]
                def turn(b):
                    wx=b[0]-current[0]; wy=b[1]-current[1]
                    return math.atan2(vx*wy-vy*wx,vx*wx+vy*wy)
                nxt=max(choices,key=turn); edges.remove((current,nxt)); ring.append(nxt); current=nxt
            if len(ring)>=5 and ring[-1]==start:
                smooth_ring=self._chaikin_closed(ring[:-1],iterations=2)
                points=[(-180+p[0]*self.dx,-90+p[1]*self.dy) for p in smooth_ring]
                points=self._simplify(points,max(self.dx,self.dy)*.16)
                if len(points)>=4: rings.append(points)
        return rings

    @staticmethod
    def _chaikin_closed(points,iterations=2):
        # Round raster-derived corners before projection to geographic coordinates.
        result=list(points)
        for _ in range(iterations):
            refined=[]
            for i,p in enumerate(result):
                q=result[(i+1)%len(result)]
                refined.append((.75*p[0]+.25*q[0],.75*p[1]+.25*q[1]))
                refined.append((.25*p[0]+.75*q[0],.25*p[1]+.75*q[1]))
            result=refined
        return result

    @staticmethod
    def _simplify(points,tolerance):
        # Iterative Douglas-Peucker simplification.
        if len(points)<5:return points
        keep={0,len(points)-1}; stack=[(0,len(points)-1)]
        while stack:
            a,b=stack.pop(); ax,ay=points[a]; bx,by=points[b]
            denom=(bx-ax)**2+(by-ay)**2; best=tolerance*tolerance; index=None
            for i in range(a+1,b):
                px,py=points[i]
                if denom==0: d=(px-ax)**2+(py-ay)**2
                else:
                    t=max(0,min(1,((px-ax)*(bx-ax)+(py-ay)*(by-ay))/denom))
                    qx,qy=ax+t*(bx-ax),ay+t*(by-ay); d=(px-qx)**2+(py-qy)**2
                if d>best:best=d;index=i
            if index is not None:keep.add(index);stack.extend(((a,index),(index,b)))
        result=[points[i] for i in sorted(keep)]
        return result if len(result)>=4 else points

    def export(self,path:Path):
        root=ET.Element("osm",version="0.6",generator="OpenMap Elevation-field Terrain Generator")
        node_id=way_id=-1
        def add_way(points,tags,closed):
            nonlocal node_id,way_id
            if len(points)<(4 if closed else 2):return
            refs=[]
            seq=points
            for lon,lat in seq:
                ET.SubElement(root,"node",id=str(node_id),lon=f"{lon:.5f}",lat=f"{max(-89.9,min(89.9,lat)):.5f}")
                refs.append(node_id);node_id-=1
            if closed: refs.append(refs[0])
            way=ET.SubElement(root,"way",id=str(way_id));way_id-=1
            for ref in refs:ET.SubElement(way,"nd",ref=str(ref))
            for k,v in tags.items():ET.SubElement(way,"tag",k=k,v=v)
        generated={"openmap:generated":"terrain","source":"OpenMap synthetic elevation model"}
        for ring in self._rings(self.land):
            add_way(ring,{**generated,"natural":"land","openmap:terrain:type":"continent"},True)
        for ring in self._rings(self.mountain):
            add_way(ring,{**generated,"natural":"bare_rock","openmap:terrain:type":"mountain"},True)
        for kind,natural in (("tropical_forest","wood"),("temperate_forest","wood"),("grassland","grassland"),("scrub","scrub"),("desert","sand"),("tundra","heath")):
            mask=[[self.biome[y][x]==kind for x in range(self.width)] for y in range(self.height)]
            for ring in self._rings(mask):
                add_way(ring,{**generated,"natural":natural,"openmap:terrain:type":"biome","openmap:biome":kind},True)
        for path_points in self.rivers:
            coords=[self.cell_center(x,y) for x,y in path_points]
            add_way(coords,{**generated,"waterway":"river","openmap:terrain:type":"river"},False)
        for ring in self._rings(self.lake_mask):
            add_way(ring,{**generated,"natural":"water","openmap:terrain:type":"lake"},True)
        ET.indent(root,space="  ");ET.ElementTree(root).write(path,encoding="utf-8",xml_declaration=True)


def main():
    parser=argparse.ArgumentParser(description="Build structured procedural terrain from a global elevation field.")
    parser.add_argument("--seed",type=int,default=20261208)
    parser.add_argument("--resolution",type=int,default=720,help="global grid width; height is half (default: 720)")
    parser.add_argument("--output",type=Path,default=Path("openmap-terrain.osm"))
    args=parser.parse_args()
    if args.resolution<180 or args.resolution>1440 or args.resolution%2:parser.error("resolution must be even and between 180 and 1440")
    world=World(args.seed,args.resolution)
    world.build_elevation();world.build_hydrology();world.build_climate();world.export(args.output)
    print(f"Wrote {args.output}; grid={world.width}x{world.height}, rivers={len(world.rivers)}, lakes={len(world.lakes)}, seed={args.seed}")

if __name__=="__main__":main()
