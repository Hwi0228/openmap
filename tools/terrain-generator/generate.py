#!/usr/bin/env python3
"""Continuous vector coastlines with an irregular triangulated environmental model."""
from __future__ import annotations
import argparse, math, random, xml.etree.ElementTree as ET
from pathlib import Path
from collections import defaultdict

CONTINENTS=[
("americas",-103,17,65,62,-.10,1.12,.8),
("afro_eurasia",70,20,83,58,-.04,1.12,2.1),
("australia",135,-27,23,16,-.12,1.12,2.8),
]
def clamp(v,a,b): return max(a,min(b,v))
def wave(x,y,s=0):
    return (.46*math.sin(x*.071+s*1.31)*math.cos(y*.083-s*.73)
           +.27*math.sin(x*.19+y*.11+s)
           +.17*math.cos(x*.31-y*.27+s*1.7)
           +.10*math.sin(x*.73+y*.61-s*.9))
def coast_point(c,t,phase):
    name,cx,cy,rx,ry,rot,exp,ph=c
    r=1+.105*math.sin(3*t+ph+phase)+.062*math.sin(5*t-1.4*ph)+.035*math.cos(7*t+.7*ph)+.025*math.sin(13*t+2*ph)+.014*math.cos(19*t-1.3*ph+phase)+.009*math.sin(27*t+.6*ph)
    x=math.copysign(abs(math.cos(t))**exp,math.cos(t))*rx*r
    y=math.copysign(abs(math.sin(t))**exp,math.sin(t))*ry*r
    cr,sr=math.cos(rot),math.sin(rot)
    return cx+x*cr-y*sr,cy+x*sr+y*cr
def make_coast(c,phase,n=260): return [coast_point(c,2*math.pi*i/n,phase) for i in range(n)]
def inside(p,poly):
    x,y=p; hit=False
    for i,a in enumerate(poly):
        b=poly[(i+1)%len(poly)]
        if (a[1]>y)!=(b[1]>y) and x<(b[0]-a[0])*(y-a[1])/(b[1]-a[1])+a[0]: hit=not hit
    return hit
def segdist(p,a,b):
    dx,dy=b[0]-a[0],b[1]-a[1]; q=clamp(((p[0]-a[0])*dx+(p[1]-a[1])*dy)/max(1e-12,dx*dx+dy*dy),0,1)
    return math.hypot(p[0]-a[0]-q*dx,p[1]-a[1]-q*dy)
def coastdist(p,poly): return min(segdist(p,poly[i],poly[(i+1)%len(poly)]) for i in range(len(poly)))
def in_circle(p,a,b,c):
    ax,ay=a[0]-p[0],a[1]-p[1]; bx,by=b[0]-p[0],b[1]-p[1]; cx,cy=c[0]-p[0],c[1]-p[1]
    det=(ax*ax+ay*ay)*(bx*cy-by*cx)-(bx*bx+by*by)*(ax*cy-ay*cx)+(cx*cx+cy*cy)*(ax*by-ay*bx)
    ori=(b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    return det*ori>1e-8
def delaunay(points):
    pts=list(points); mnx=min(p[0] for p in pts); mxx=max(p[0] for p in pts); mny=min(p[1] for p in pts); mxy=max(p[1] for p in pts)
    d=max(mxx-mnx,mxy-mny)*20+1; cx=(mnx+mxx)/2; cy=(mny+mxy)/2; base=len(pts)
    pts += [(cx-2*d,cy-d),(cx,cy+2*d),(cx+2*d,cy-d)]; tris=[(base,base+1,base+2)]
    for pi in range(base):
        bad=[t for t in tris if in_circle(pts[pi],pts[t[0]],pts[t[1]],pts[t[2]])]
        edges={}
        for t in bad:
            for e in ((t[0],t[1]),(t[1],t[2]),(t[2],t[0])):
                k=tuple(sorted(e)); edges[k]=edges.get(k,0)+1
        tris=[t for t in tris if t not in bad]
        for (a,b),n in edges.items():
            if n==1: tris.append((a,b,pi))
    return [t for t in tris if all(i<base for i in t)]

def orient(a,b,c):
    return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])


def ring_area(ring):
    return 0.5*sum(ring[i][0]*ring[(i+1)%len(ring)][1]-ring[(i+1)%len(ring)][0]*ring[i][1] for i in range(len(ring)))

def dissolve_faces(records,min_area=0.55):
    grouped=defaultdict(list)
    for coords,kind,env in records:
        if orient(*coords)<0: coords=(coords[0],coords[2],coords[1])
        grouped[kind].append((coords,env))
    output=[]
    for kind,items in grouped.items():
        edges=defaultdict(list)
        for fi,(tri,_) in enumerate(items):
            for a,b in ((tri[0],tri[1]),(tri[1],tri[2]),(tri[2],tri[0])):
                edges[tuple(sorted((a,b)))].append((fi,a,b))
        boundary=[entry[0][1:] for entry in edges.values() if len(entry)==1]
        outgoing=defaultdict(set)
        for a,b in boundary: outgoing[a].add(b)
        remaining=set(boundary)
        while remaining:
            first=min(remaining); start,current=first; previous=start
            ring=[start,current]; remaining.remove(first); guard=0
            while current!=start and guard<=len(boundary)+2:
                guard+=1
                candidates=[q for q in outgoing[current] if (current,q) in remaining]
                if not candidates: break
                vx,vy=current[0]-previous[0],current[1]-previous[1]
                def turn(q):
                    wx,wy=q[0]-current[0],q[1]-current[1]
                    return math.atan2(vx*wy-vy*wx,vx*wx+vy*wy)
                nxt=max(candidates,key=turn)
                remaining.remove((current,nxt)); previous,current=current,nxt
                if current!=start: ring.append(current)
            if current==start and len(set(ring))>=4 and abs(ring_area(ring))>=min_area:
                envs=[e for _,e in items]
                mean={k:sum(e[k] for e in envs)/len(envs) for k in envs[0]}
                output.append((kind,ring,mean))
    return output

class World:
    def __init__(self,seed):
        self.seed=seed; self.rng=random.Random(seed); self.phase=self.rng.uniform(-.4,.4)
        self.coasts=[make_coast(c,self.phase) for c in CONTINENTS]; self.samples=[]; self.triangles=[]
    def elev(self,x,y,continental):
        base=180+continental*1150
        tect=0.0
        chains=[
            ([(-151,62),(-139,56),(-129,51),(-120,45),(-114,38),(-108,31),(-101,24)],4.8,3000),
            ([(-80,10),(-77,-4),(-75,-19),(-73,-34),(-70,-49)],3.4,3900),
            ([(-8,44),(7,47),(22,43),(37,39),(52,35),(67,32),(83,31),(98,36),(115,43),(133,48)],5.5,4100),
            ([(31,14),(35,3),(34,-9),(30,-20),(27,-30)],3.5,2100),
            ([(146,-13),(150,-22),(149,-31),(145,-39)],2.8,1700),
        ]
        for chain,width,amp in chains:
            d=min(segdist((x,y),chain[i],chain[i+1]) for i in range(len(chain)-1))
            ridge=0.30+0.70*(1-abs(wave(x*2.3,y*2.3,5)))**1.8
            tect+=amp*math.exp(-((d/width)**1.55))*ridge
        broad=430*wave(x*.55,y*.55,2)
        medium=570*wave(x*2.1,y*2.1,7)
        fine=360*wave(x*5.4,y*5.4,13)
        ridges=610*(1-abs(wave(x*3.8,y*3.8,19)))**2
        incised=-310*(1-abs(wave(x*7.2,y*7.2,23)))
        fault=420*abs(wave(x*.9+y*.2,y*.9-x*.2,29))
        return base+tect+broad+medium+fine+ridges+incised+fault
    def environment(self,p,cd):
        x,y=p; cont=clamp(cd/24,0,1); z=self.elev(x,y,cont); eps=.08
        gx=(self.elev(x+eps,y,cont)-self.elev(x-eps,y,cont))/(2*eps)
        gy=(self.elev(x,y+eps,cont)-self.elev(x,y-eps,cont))/(2*eps)
        slope=math.degrees(math.atan(math.hypot(gx,gy)/111000)); aspect=(math.degrees(math.atan2(-gx,-gy))+360)%360
        winddir=(250+18*math.sin(math.radians(y*2.4))+12*wave(x*.7,y*.7,3))%360
        windspeed=clamp(7+3*math.cos(math.radians(y*3))+2*wave(x*.4,y*.4,7),0,30)
        up=wave(x-math.cos(math.radians(winddir))*5,y-math.sin(math.radians(winddir))*5,11)
        lee=wave(x+math.cos(math.radians(winddir))*5,y+math.sin(math.radians(winddir))*5,11)
        humidity=clamp(58-abs(y)*.31+25*(1-cont)+12*(up-lee)+12*wave(x,y,17),2,100)
        temp=clamp(29-abs(y)*.57-z/1000*.62+5*wave(x*.5,y*.5,23),-35,38)
        erosion=clamp(slope/35*(.35+humidity/100*.65)*(1+max(0,z)/9000),0,1)
        peaks=clamp((z-450)/3600+.22*wave(x*1.8,y*1.8,31),0,1)
        valleys=clamp((.45-cont)*.45+humidity/230+max(0,slope-8)/80,0,1)
        flow=clamp(humidity/100*(.35+erosion)*(.35+valleys),0,1)
        sunlight=clamp(math.cos(math.radians(abs(y)))*(.78+.22*math.cos(math.radians(aspect-180))),0,1)
        bedrock=clamp(.52+.27*wave(x*.13,y*.13,41)+z/14000,.05,.98)
        fertility=clamp(.12+.58*humidity/100+.25*valleys-.3*erosion-.2*bedrock,0,1)
        return {"temperature":temp,"humidity":humidity,"elevation":z,"continentalness":cont,"slope":slope,
        "erosion":erosion,"peaks":peaks,"valleys":valleys,"water_distance":cd,"flow":flow,"sunlight":sunlight,
        "aspect":aspect,"latitude":y,"wind_speed":windspeed,"wind_direction":winddir,"soil_fertility":fertility,"bedrock":bedrock}
    def biome(self,e):
        if e["elevation"]>2150 or e["peaks"]>.64: return "bare_rock"
        if e["temperature"]< -5: return "tundra"
        if e["humidity"]<18 or e["temperature"]>27: return "desert"
        if e["humidity"]<34: return "scrub"
        if e["humidity"]>66 and e["temperature"]>4: return "wood"
        return "grassland"
    def build(self,count=420):
        self.samples=[]; self.triangles=[]
        for ci,(c,coast) in enumerate(zip(CONTINENTS,self.coasts)):
            xs=[p[0] for p in coast]; ys=[p[1] for p in coast]; pts=list(coast[::2]); tries=0
            while len(pts)<count and tries<count*120:
                tries+=1; p=(self.rng.uniform(min(xs),max(xs)),self.rng.uniform(min(ys),max(ys)))
                if inside(p,coast) and all(math.dist(p,q)>1.1 for q in pts[-min(len(pts),70):]): pts.append(p)
            vals=[self.environment(p,coastdist(p,coast)) for p in pts]
            for tri in delaunay(pts):
                center=tuple(sum(pts[i][k] for i in tri)/3 for k in (0,1))
                if inside(center,coast) and all(inside(pts[i],coast) for i in tri): self.triangles.append((ci,tri,center))
            self.samples.append((c[0],pts,vals))
    def export(self,path):
        root=ET.Element("osm",version="0.6",generator="OpenMap Environmental Irregular TIN")
        nid=-1; wid=-1; refs={}; node_elements={}
        def node(p,tags=None):
            nonlocal nid
            key=(round(p[0],6),round(p[1],6))
            if key in refs:
                el=node_elements[key]
                if tags:
                    existing={tag.attrib["k"] for tag in el.findall("tag")}
                    for k,v in tags.items():
                        if k not in existing: ET.SubElement(el,"tag",k=k,v=str(v))
                return refs[key]
            if not -180<=p[0]<=180 or not -90<=p[1]<=90: raise ValueError(f"Bad coordinate {p}")
            el=ET.SubElement(root,"node",id=str(nid),lon=f"{p[0]:.6f}",lat=f"{p[1]:.6f}")
            if tags:
                for k,v in tags.items(): ET.SubElement(el,"tag",k=k,v=str(v))
            refs[key]=nid; node_elements[key]=el; nid-=1; return refs[key]
        def way(points,tags,closed=True):
            nonlocal wid
            rr=[node(p) for p in points]
            if closed and rr[0]!=rr[-1]: rr.append(rr[0])
            el=ET.SubElement(root,"way",id=str(wid)); wid-=1
            for ref in rr: ET.SubElement(el,"nd",ref=str(ref))
            for k,v in tags.items(): ET.SubElement(el,"tag",k=k,v=str(v))
        common={"openmap:generated":"terrain","source":"OpenMap synthetic environmental model"}
        for c,poly in zip(CONTINENTS,self.coasts):
            way(poly,{**common,"natural":"land","openmap:terrain:type":"continent","openmap:continent":c[0]})
        # TIN is an internal analysis mesh only. Dissolve adjacent faces of
        # the same environmental class and export only exterior polygon rings.
        for ci,(name,pts,vals) in enumerate(self.samples):
            records=[]
            for tci,tri,center in self.triangles:
                if tci!=ci: continue
                env=self.environment(center,coastdist(center,self.coasts[ci]))
                records.append((tuple(pts[i] for i in tri),self.biome(env),env))
            for biome,ring,env in dissolve_faces(records):
                tags={**common,"natural":biome,
                      "openmap:terrain:type":"mountain" if biome=="bare_rock" else "biome",
                      "openmap:continent":name}
                tags.update({"openmap:env:"+k:f"{v:.2f}" for k,v in env.items()})
                way(ring,tags)
        # Irregular sample nodes preserve the full environment vector for later simulation/rendering.
        for name,pts,vals in self.samples:
            for p,e in zip(pts,vals):
                node(p,{"openmap:generated":"terrain_sample","openmap:continent":name,
                         **{"openmap:env:"+k:f"{v:.3f}" for k,v in e.items()}})
        # Lakes are placed at low, humid interior samples; their outlines are
        # continuous polar curves, not raster masks or post-smoothed polygons.
        for ci,(name,pts,vals) in enumerate(self.samples):
            candidates=sorted(range(len(pts)),key=lambda i:vals[i]["elevation"])
            chosen=[]
            for idx in candidates:
                p=pts[idx]; e=vals[idx]
                if e["humidity"]<32 or e["valleys"]<.22: continue
                if any(math.dist(p,pts[j])<5.0 for j in chosen): continue
                chosen.append(idx)
                if len(chosen)>=2: break
            for lake_no,idx in enumerate(chosen):
                x,y=pts[idx]; e=vals[idx]
                rx=clamp(.45+e["humidity"]*.012,.55,1.45)
                ry=rx*clamp(.55+e["valleys"]*.35,.55,.95)
                ring=[]
                for k in range(64):
                    ang=2*math.pi*k/64
                    ripple=1+.12*math.sin(3*ang+ci)+.055*math.cos(5*ang+lake_no)
                    ring.append((x+rx*math.cos(ang)*ripple,y+ry*math.sin(ang)*ripple))
                way(ring,{**common,"natural":"water","openmap:terrain:type":"lake",
                     "openmap:continent":name,"openmap:env:water_distance":f'{e["water_distance"]:.2f}',
                     "openmap:env:humidity":f'{e["humidity"]:.2f}'})
        # Flow accumulation on the TIN adjacency graph.
        for ci,(name,pts,vals) in enumerate(self.samples):
            adj=[set() for _ in pts]
            for tci,tri,_ in self.triangles:
                if tci==ci:
                    for a,b in ((tri[0],tri[1]),(tri[1],tri[2]),(tri[2],tri[0])): adj[a].add(b); adj[b].add(a)
            down={}
            for i,neigh in enumerate(adj):
                lower=[j for j in neigh if vals[j]["elevation"]<vals[i]["elevation"]]
                if lower: down[i]=min(lower,key=lambda j:vals[j]["elevation"])
            accum=[1.0]*len(pts)
            for i in sorted(range(len(pts)),key=lambda j:vals[j]["elevation"],reverse=True):
                if i in down: accum[down[i]]+=accum[i]
            # Select channel-bearing TIN edges, then join them into connected
            # multi-node reaches. Split only at headwaters and confluences.
            threshold=max(3.0,len(pts)/100.0)
            channels={i:j for i,j in down.items()
                      if accum[i]>=threshold and vals[i]["flow"]>.005}
            upstream=defaultdict(list)
            for i,j in channels.items():
                if j in channels: upstream[j].append(i)
            starts=sorted(i for i in channels if len(upstream[i])!=1)
            visited=set()
            paths=[]
            for start in starts:
                current=start
                river_path=[start]
                while current in channels:
                    nxt=channels[current]
                    edge=(current,nxt)
                    if edge in visited: break
                    visited.add(edge)
                    river_path.append(nxt)
                    current=nxt
                    if current not in channels or len(upstream[current])!=1: break
                if len(river_path)>=3: paths.append(river_path)
            # Drainage is acyclic because every edge descends in elevation, but
            # retain a deterministic fallback for any unvisited channel edge.
            for start in sorted(channels):
                if (start,channels[start]) in visited: continue
                current=start
                river_path=[start]
                while current in channels and (current,channels[current]) not in visited:
                    nxt=channels[current]
                    visited.add((current,nxt))
                    river_path.append(nxt)
                    current=nxt
                if len(river_path)>=3: paths.append(river_path)
            for river_path in paths:
                flow_value=max(accum[i] for i in river_path[:-1])
                way([pts[i] for i in river_path],
                    {**common,"waterway":"river","openmap:terrain:type":"river",
                     "openmap:continent":name,"openmap:env:flow":f"{flow_value:.1f}"},False)
        ET.indent(root,space="  "); ET.ElementTree(root).write(path,encoding="utf-8",xml_declaration=True)
def main():
    p=argparse.ArgumentParser(description="Continuous vector continents with dissolved rugged TIN terrain")
    p.add_argument("--seed",type=int,default=20261208)
    p.add_argument("--resolution",type=int,default=720,help="legacy option; ignored, no raster grid")
    p.add_argument("--points-per-continent",type=int,default=420)
    p.add_argument("--output",type=Path,default=Path("openmap-terrain.osm")); a=p.parse_args()
    if not 80<=a.points_per_continent<=500: p.error("points-per-continent must be 80..500")
    w=World(a.seed); w.build(a.points_per_continent); w.export(a.output)
    print(f"Wrote {a.output}: continents={len(w.coasts)}, TIN triangles={len(w.triangles)}, samples={sum(len(x[1]) for x in w.samples)}")
if __name__=="__main__": main()
