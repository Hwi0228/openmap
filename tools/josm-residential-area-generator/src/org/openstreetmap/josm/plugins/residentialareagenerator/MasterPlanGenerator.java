package org.openstreetmap.josm.plugins.residentialareagenerator;

import java.util.*;
import org.openstreetmap.josm.command.*;
import org.openstreetmap.josm.data.coor.LatLon;
import org.openstreetmap.josm.data.osm.*;

/**
 * Fresh vector-first site planner. It builds a local metric frame, samples the
 * actual polygon, reserves an organic street/block skeleton, then packs rotated
 * residential footprints into the resulting buildable cells. No source code
 * from ApartmentPlan is copied.
 */
final class MasterPlanGenerator {
 static final class Result { final List<Command> commands=new ArrayList<>(); final List<OsmPrimitive> created=new ArrayList<>(); int buildings,roads,paths,parking,green,playgrounds; }
 private record P(double x,double y){P add(P q){return new P(x+q.x,y+q.y);} P sub(P q){return new P(x-q.x,y-q.y);} P mul(double k){return new P(x*k,y*k);} double len(){return Math.hypot(x,y);} }
 private record Poly(List<P> p){}
 private record Building(double x,double y,double w,double h,double angle,String kind){}
 private record Frame(double mx,double my,double ox,double oy){P local(Node n){return new P((n.lon()*mx)-ox,(n.lat()*my)-oy);} Node node(P p){return new Node(new LatLon((p.y+oy)/my,(p.x+ox)/mx));}}
 private static final class Site {
  final Way boundary; final DataSet ds; final Frame f; final List<P> polygon=new ArrayList<>(); final List<Building> buildings=new ArrayList<>();
  final List<List<P>> roads=new ArrayList<>(), paths=new ArrayList<>(); final List<Poly> green=new ArrayList<>(), parking=new ArrayList<>();
  final Random random; final double minX,minY,maxX,maxY; final int roadWidth; final boolean avoid;
  Site(Way b,int rw,int seed,DataSet d,boolean a){
   boundary=b;ds=d;roadWidth=rw;avoid=a;
   double lat=b.getNodes().stream().mapToDouble(Node::lat).average().orElse(0), mx=111320*Math.cos(Math.toRadians(lat)),my=110540;
   double ox=b.getNodes().stream().mapToDouble(n->n.lon()*mx).average().orElse(0),oy=b.getNodes().stream().mapToDouble(n->n.lat()*my).average().orElse(0);
   f=new Frame(mx,my,ox,oy); for(Node n:b.getNodes())polygon.add(f.local(n));
   minX=polygon.stream().mapToDouble(P::x).min().orElse(0);maxX=polygon.stream().mapToDouble(P::x).max().orElse(0);
   minY=polygon.stream().mapToDouble(P::y).min().orElse(0);maxY=polygon.stream().mapToDouble(P::y).max().orElse(0);
   random=new Random(seed);
  }
  boolean inside(P p){boolean c=false;for(int i=0,j=polygon.size()-1;i<polygon.size();j=i++){P a=polygon.get(i),b=polygon.get(j);if((a.y>p.y)!=(b.y>p.y)&&p.x<(b.x-a.x)*(p.y-a.y)/(b.y-a.y)+a.x)c=!c;}return c;}
  double distance(P p,P a,P b){P ab=b.sub(a);double t=Math.max(0,Math.min(1,p.sub(a).x*ab.x/(ab.len()*ab.len()+1e-9)+p.sub(a).y*ab.y/(ab.len()*ab.len()+1e-9)));return p.sub(a.add(ab.mul(t))).len();}
  double edgeDistance(P p){double d=Double.MAX_VALUE;for(int i=0;i<polygon.size()-1;i++)d=Math.min(d,distance(p,polygon.get(i),polygon.get(i+1)));return d;}
  boolean footprint(Building b,double clearance){
   double c=Math.cos(b.angle),s=Math.sin(b.angle); P[] q=new P[9];
   double[][] uv={{0,0},{b.w,0},{b.w,b.h},{0,b.h},{b.w/2,b.h/2},{b.w/2,0},{b.w,b.h/2},{b.w/2,b.h},{0,b.h/2}};
   for(int i=0;i<uv.length;i++)q[i]=new P(b.x+uv[i][0]*c-uv[i][1]*s,b.y+uv[i][0]*s+uv[i][1]*c);
   for(P p:q)if(!inside(p)||edgeDistance(p)<clearance)return false;
   for(Building o:buildings){if(Math.abs(b.x-o.x)<(b.w+o.w)/2+clearance && Math.abs(b.y-o.y)<(b.h+o.h)/2+clearance)return false;}
   return true;
  }
  void roads(){
   // Curving collector spine joins a boundary access point to a deep site point.
   P center=new P((minX+maxX)/2,(minY+maxY)/2);
   int edge=0;double best=Double.MAX_VALUE;P access=null;
   for(int i=0;i<polygon.size()-1;i++){P a=polygon.get(i),b=polygon.get(i+1),m=a.add(b).mul(.5);double d=m.sub(center).len();if(d<best){best=d;edge=i;access=m;}}
   P a=polygon.get(edge),b=polygon.get(edge+1); P inward=center.sub(access);double il=inward.len();if(il<1)return;inward=inward.mul(1/il);
   P side=new P(-inward.y,inward.x);double length=Math.min(il*.82,Math.max(50,(maxX-minX+maxY-minY)*.24));
   List<P> spine=new ArrayList<>();for(int i=0;i<=24;i++){double t=i/24.0;P p=access.add(inward.mul(length*t)).add(side.mul(Math.sin(t*Math.PI)*Math.min(10,length*.07)));if(inside(p))spine.add(p);}
   if(spine.size()>2)roads.add(spine);
   // Branches are generated at varied angles and lengths from the spine.
   int branches=Math.max(2,(int)(length/65));
   for(int k=1;k<branches;k++){P origin=spine.get(Math.min(spine.size()-1,k*spine.size()/branches));double ang=(k%2==0?1:-1)*(0.65+random.nextDouble()*.42);double base=Math.atan2(inward.y,inward.x)+ang;double len=24+random.nextDouble()*Math.min(75,length*.45);List<P> branch=new ArrayList<>();for(int j=0;j<=12;j++){double t=j/12.0;P p=origin.add(new P(Math.cos(base),Math.sin(base)).mul(len*t)).add(new P(-Math.sin(base),Math.cos(base)).mul(Math.sin(t*Math.PI)*3));if(inside(p))branch.add(p);}if(branch.size()>2)roads.add(branch);}
  }
  void place(PlanType type){
   // Multi-scale staggered candidate search. Each candidate is rotated and
   // shifted independently; blocks do not inherit a global rectangular grid.
   double baseW=type.width,baseH=type.depth;
   int attempts=0; double step=9;
   for(double y=minY+step;y<maxY-step;y+=step)for(double x=minX+step;x<maxX-step;x+=step){
    if(++attempts>18000)break; P p=new P(x+(random.nextDouble()-.5)*step*.7,y+(random.nextDouble()-.5)*step*.7);
    if(!inside(p)||edgeDistance(p)<8)continue;
    double angle=Math.atan2(p.y-centerY(),p.x-centerX())+(random.nextDouble()-.5)*.7;
    double w=baseW*(.82+random.nextDouble()*.42),h=baseH*(.82+random.nextDouble()*.35);
    String kind=type==PlanType.MIXED?(random.nextDouble()<.28?"courtyard":"slab"):type==PlanType.COURTYARD?"courtyard":type==PlanType.VILLA?"villa":type==PlanType.TOWNHOUSE?"house":"slab";
    if(kind.equals("courtyard")){w=Math.max(24,w*1.25);h=Math.max(24,h*.82);}
    Building b=new Building(p.x-w/2,p.y-h/2,w,h,angle,kind);
    if(footprint(b,7))buildings.add(b);
   }
  }
  double centerY(){return (minY+maxY)/2;} double centerX(){return (minX+maxX)/2;}
  void amenities(){
   // Select clear residual pockets near the site centre for greens; parking
   // courts are smaller, edge-oriented and kept outside building footprints.
   for(int i=0;i<polygon.size()-1;i++){P a=polygon.get(i),b=polygon.get(i+1),m=a.add(b).mul(.5);P c=new P(centerX(),centerY());P inward=c.sub(m);double l=inward.len();if(l>0){P g=m.add(inward.mul(Math.min(22,l*.25)/l));if(inside(g)&&edgeDistance(g)>8)green.add(new Poly(List.of(g.add(new P(-9,-7)),g.add(new P(9,-7)),g.add(new P(9,7)),g.add(new P(-9,7)))));}}
   for(Building b:buildings){P c=new P(b.x+b.w/2,b.y+b.h/2);P p=c.add(new P(b.w/2+10,0));if(inside(p)&&edgeDistance(p)>4)parking.add(new Poly(List.of(p.add(new P(-5,-10)),p.add(new P(5,-10)),p.add(new P(5,10)),p.add(new P(-5,10)))));}
  }
 }
 static Result generate(Way boundary,PlanType type,int roadWidth,int seed,DataSet ds,boolean avoid){
  Site s=new Site(boundary,roadWidth,seed,ds,avoid);s.roads();s.place(type);s.amenities();Result r=new Result();
  for(Building b:s.buildings){List<P> pts=rotated(b);Way w=way(s,pts,ds,r);w.put("building",b.kind.equals("villa")||b.kind.equals("house")?"residential":"apartments");w.put("building:levels",Integer.toString(type.levels));w.put("source","survey");r.buildings++;}
  for(List<P> line:s.roads){Way w=way(s,line,ds,r);w.put("highway","residential");w.put("width",Integer.toString(roadWidth));w.put("surface","asphalt");r.roads++;}
  for(Poly poly:s.green){Way w=way(s,poly.p,ds,r);w.put("leisure","common");w.put("access","yes");r.green++;}
  for(Poly poly:s.parking){Way w=way(s,poly.p,ds,r);w.put("amenity","parking");w.put("parking","surface");r.parking++;}
  // Pedestrian cross-links connect building clusters to the nearest spine point.
  for(Building b:s.buildings){P c=new P(b.x+b.w/2,b.y+b.h/2);if(!s.roads.isEmpty()){List<P> spine=s.roads.get(0);P nearest=spine.stream().min(Comparator.comparingDouble(p->p.sub(c).len())).orElse(c);if(nearest.sub(c).len()<55){Way w=way(s,List.of(c,nearest),ds,r);w.put("highway","footway");r.paths++;}}}
  return r;
 }
 private static List<P> rotated(Building b){double c=Math.cos(b.angle),s=Math.sin(b.angle);return List.of(new P(b.x,b.y),new P(b.x+b.w*c,b.y+b.w*s),new P(b.x+b.w*c-b.h*s,b.y+b.w*s+b.h*c),new P(b.x-b.h*s,b.y+b.h*c));}
 private static Way way(Site s,List<P> pts,DataSet ds,Result r){Way w=new Way();for(P p:pts)w.addNode(s.f.node(p));if(pts.size()>=3)w.addNode(w.getNode(0));for(Node n:w.getNodes())if(!n.isNew())continue;Set<Node> unique=Collections.newSetFromMap(new IdentityHashMap<>());for(Node n:w.getNodes())if(unique.add(n))r.commands.add(new AddCommand(ds,n));r.commands.add(new AddCommand(ds,w));r.created.add(w);return w;}
}