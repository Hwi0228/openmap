#!/usr/bin/env python3
"""Continuous vector coastlines with an irregular triangulated environmental model."""
from __future__ import annotations
import argparse, math, random, xml.etree.ElementTree as ET
from pathlib import Path

CONTINENTS=[
("north_america",-103,48,48,29,-.18,1.18,.3),
("south_america",-62,-16,20,39,-.20,1.12,1.7),
("africa",20,1,29,38,-.04,1.12,2.3),
("eurasia",67,49,91,31,-.035,1.16,.9),
("australia",134,-25,20,13,-.12,1.12,2.8)]
def clamp(v,a,b): return max(a,min(b,v))
def wave(x,y,s=0):
    return (.46*math.sin(x*.071+s*1.31)*math.cos(y*.083-s*.73)
           +.27*math.sin(x*.19+y*.11+s)
           +.17*math.cos(x*.31-y*.27+s*1.7)
           +.10*math.sin(x*.73+y*.61-s*.9))
def coast_point(c,t,phase):
    name,cx,cy,rx,ry,rot,exp,ph=c
    r=1+.105*math.sin(3*t+ph+phase)+.062*math.sin(5*t-1.4*ph)+.035*math.cos(7*t+.7*ph)+.018*math.sin(11*t-2*ph+phase)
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
class World:
    def __init__(self,seed):
        self.seed=seed; self.rng=random.Random(seed); self.phase=self.rng.uniform(-.4,.4)
        self.coasts=[make_coast(c,self.phase) for c in CONTINENTS]; self.samples=[]; self.triangles=[]
    def elev(self,x,y,continental):
        base=-4200+continental*5900; tect=0
        for cx,cy,sx,sy,amp in [(-115,42,15,23,2700),(-72,-18,8,28,3100),(78,39,28,9,2600),(34,1,10,20,1700),(137,-25,12,8,900)]:
            tect+=amp*math.exp(-1.35*(((x-cx)/sx)**2+((y-cy)/sy)**2))
        return base+tect+wave(x,y,self.seed%997)*620+190*math.sin(math.radians(x*2.1+y*1.3))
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
    def build(self,count=190):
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
        # Irregular Delaunay triangles are terrain regions; values are continuous fields sampled at centroids.
        for ci,tri,center in self.triangles:
            name,pts,_=self.samples[ci]; e=self.environment(center,coastdist(center,self.coasts[ci])); biome=self.biome(e)
            tags={**common,"natural":biome,"openmap:terrain:type":("mountain" if biome=="bare_rock" else "biome"),"openmap:continent":name}
            tags.update({"openmap:env:"+k:f"{v:.3f}" for k,v in e.items()})
            way([pts[i] for i in tri],tags)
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
            for i,j in down.items():
                if accum[i]>=max(7,len(pts)/24) and vals[i]["flow"]>.12:
                    way([pts[i],pts[j]],{**common,"waterway":"river","openmap:terrain:type":"river",
                         "openmap:continent":name,"openmap:env:flow":f"{accum[i]:.1f}"},False)
        ET.indent(root,space="  "); ET.ElementTree(root).write(path,encoding="utf-8",xml_declaration=True)
def main():
    p=argparse.ArgumentParser(description="Continuous vector + irregular TIN environment generator")
    p.add_argument("--seed",type=int,default=20261208)
    p.add_argument("--resolution",type=int,default=720,help="legacy option; ignored, no raster grid")
    p.add_argument("--points-per-continent",type=int,default=190)
    p.add_argument("--output",type=Path,default=Path("openmap-terrain.osm")); a=p.parse_args()
    if not 80<=a.points_per_continent<=500: p.error("points-per-continent must be 80..500")
    w=World(a.seed); w.build(a.points_per_continent); w.export(a.output)
    print(f"Wrote {a.output}: continents={len(w.coasts)}, TIN triangles={len(w.triangles)}, samples={sum(len(x[1]) for x in w.samples)}")
if __name__=="__main__": main()
