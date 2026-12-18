package org.openstreetmap.josm.plugins.residentialareagenerator;

import java.util.*;
import org.openstreetmap.josm.command.*;
import org.openstreetmap.josm.data.coor.LatLon;
import org.openstreetmap.josm.data.osm.*;

/**
 * Metric, polygon-constrained concept planner. Generated objects share nodes
 * at road junctions and are explicitly marked as proposals, never as survey.
 */
final class MasterPlanGenerator {
 static final class Result {
  final List<Command> commands=new ArrayList<>();
  final List<OsmPrimitive> created=new ArrayList<>();
  int buildings,roads,paths,parking,green;
 }
 private record P(double x,double y) {
  P add(P p){return new P(x+p.x,y+p.y);}
  P sub(P p){return new P(x-p.x,y-p.y);}
  P mul(double k){return new P(x*k,y*k);}
  double len(){return Math.hypot(x,y);}
 }
 private record Building(double x,double y,double w,double h,double angle,String kind) {
  P center(){return new P(x+w/2,y+h/2);}
  List<P> corners(){double c=Math.cos(angle),s=Math.sin(angle);return List.of(
   new P(x,y),new P(x+w*c,y+w*s),new P(x+w*c-h*s,y+w*s+h*c),new P(x-h*s,y+h*c));}
 }
 private record Frame(double mx,double my,double ox,double oy) {
  P local(Node n){return new P(n.lon()*mx-ox,n.lat()*my-oy);}
  Node node(P p){return new Node(new LatLon((p.y+oy)/my,(p.x+ox)/mx));}
 }
 private static final class Site {
  final DataSet ds; final Frame frame; final List<P> boundary=new ArrayList<>();
  final List<List<P>> roads=new ArrayList<>(); final List<Building> buildings=new ArrayList<>();
  final List<List<P>> obstacles=new ArrayList<>(); final Map<String,Node> nodes=new HashMap<>();
  final Random random; final double minX,minY,maxX,maxY; final int roadWidth; final boolean avoid;
  Site(Way way,int width,int seed,DataSet data,boolean avoidExisting) {
   ds=data;roadWidth=width;avoid=avoidExisting;
   double lat=way.getNodes().stream().mapToDouble(Node::lat).average().orElse(0);
   double mx=111320*Math.cos(Math.toRadians(lat)),my=110540;
   double ox=way.getNodes().stream().mapToDouble(n->n.lon()*mx).average().orElse(0);
   double oy=way.getNodes().stream().mapToDouble(n->n.lat()*my).average().orElse(0);
   frame=new Frame(mx,my,ox,oy);
   for(Node n:way.getNodes())boundary.add(frame.local(n));
   minX=boundary.stream().mapToDouble(P::x).min().orElse(0);
   maxX=boundary.stream().mapToDouble(P::x).max().orElse(0);
   minY=boundary.stream().mapToDouble(P::y).min().orElse(0);
   maxY=boundary.stream().mapToDouble(P::y).max().orElse(0);
   random=new Random(seed);
   if(avoid) collectBuildingObstacles(way);
  }
  void collectBuildingObstacles(Way siteWay) {
   for(Way w:ds.getWays()) {
    if(w==siteWay||!w.isClosed()||!w.hasKey("building")||w.getNodesCount()<4)continue;
    List<P> ring=new ArrayList<>();for(Node n:w.getNodes())ring.add(frame.local(n));
    P c=centroid(ring);
    if(c.x>=minX-100&&c.x<=maxX+100&&c.y>=minY-100&&c.y<=maxY+100)obstacles.add(ring);
   }
  }
  boolean inside(P p) {
   boolean c=false;
   for(int i=0,j=boundary.size()-1;i<boundary.size();j=i++) {
    P a=boundary.get(i),b=boundary.get(j);
    if((a.y>p.y)!=(b.y>p.y)&&p.x<(b.x-a.x)*(p.y-a.y)/(b.y-a.y)+a.x)c=!c;
   }
   return c;
  }
  double segmentDistance(P p,P a,P b) {
   P ab=b.sub(a);double den=ab.x*ab.x+ab.y*ab.y;
   double t=den<1e-9?0:Math.max(0,Math.min(1,((p.x-a.x)*ab.x+(p.y-a.y)*ab.y)/den));
   return p.sub(a.add(ab.mul(t))).len();
  }
  double edgeDistance(P p) {
   double d=Double.MAX_VALUE;
   for(int i=0;i<boundary.size()-1;i++)d=Math.min(d,segmentDistance(p,boundary.get(i),boundary.get(i+1)));
   return d;
  }
  boolean intersects(List<P> a,List<P> b) {
   for(int i=0;i<a.size();i++)for(int j=0;j<b.size();j++)
    if(segmentsIntersect(a.get(i),a.get((i+1)%a.size()),b.get(j),b.get((j+1)%b.size())))return true;
   return pointInRing(a.get(0),b)||pointInRing(b.get(0),a);
  }
  boolean clearBuilding(Building candidate) {
   List<P> corners=candidate.corners();
   for(P p:corners)if(!inside(p)||edgeDistance(p)<5)return false;
   for(Building old:buildings)if(intersects(corners,old.corners()))return false;
   if(avoid)for(List<P> ring:obstacles)if(intersects(corners,ring))return false;
   double radius=Math.hypot(candidate.w,candidate.h)/2+roadWidth/2+5;
   for(List<P> road:roads)for(int i=1;i<road.size();i++)
    if(segmentDistance(candidate.center(),road.get(i-1),road.get(i))<radius)return false;
   return true;
  }
  void buildRoadNetwork() {
   P center=new P((minX+maxX)/2,(minY+maxY)/2);
   int edge=0;double best=Double.MAX_VALUE;P access=null;
   for(int i=0;i<boundary.size()-1;i++) {
    P m=boundary.get(i).add(boundary.get(i+1)).mul(.5);double d=m.sub(center).len();
    if(d<best){best=d;edge=i;access=m;}
   }
   P inward=center.sub(access);double len=inward.len();if(len<1)return;
   inward=inward.mul(1/len);P side=new P(-inward.y,inward.x);
   double spineLength=Math.min(len*.84,Math.max(55,(maxX-minX+maxY-minY)*.23));
   List<P> spine=new ArrayList<>();
   for(int i=0;i<=32;i++){double t=i/32.0;P p=access.add(inward.mul(spineLength*t)).add(side.mul(Math.sin(Math.PI*t)*Math.min(9,spineLength*.055)));if(inside(p))spine.add(p);}
   if(spine.size()>1)roads.add(spine);
   int branches=Math.max(2,(int)(spineLength/75));
   for(int k=1;k<branches;k++) {
    P origin=spine.get(Math.min(spine.size()-1,k*spine.size()/branches));
    double sign=k%2==0?1:-1;
    double angle=Math.atan2(inward.y,inward.x)+sign*(.68+random.nextDouble()*.24);
    double length=25+random.nextDouble()*Math.min(65,spineLength*.35);
    List<P> branch=new ArrayList<>();
    for(int j=0;j<=16;j++){double t=j/16.0;P p=origin.add(new P(Math.cos(angle),Math.sin(angle)).mul(length*t)).add(new P(-Math.sin(angle),Math.cos(angle)).mul(Math.sin(Math.PI*t)*2));if(inside(p))branch.add(p);}
    if(branch.size()>1)roads.add(branch);
   }
  }
  void placeBuildings(PlanType type) {
   double step=Math.max(7,Math.min(12,Math.min(maxX-minX,maxY-minY)/45));
   int attempts=0;
   outer: for(double y=minY+step;y<maxY-step;y+=step) {
    for(double x=minX+step;x<maxX-step;x+=step) {
     if(++attempts>24000)break outer;
     P p=new P(x+(random.nextDouble()-.5)*step*.5,y+(random.nextDouble()-.5)*step*.5);
     if(!inside(p)||edgeDistance(p)<8)continue;
     double angle=(random.nextDouble()-.5)*.55;
     double w=type.width*(.88+random.nextDouble()*.24);
     double h=type.depth*(.88+random.nextDouble()*.22);
     String kind=type==PlanType.VILLA?"detached":type==PlanType.TOWNHOUSE?"terrace":
      type==PlanType.COURTYARD?"courtyard":type==PlanType.MIXED&&random.nextDouble()<.25?"detached":"block";
     if(kind.equals("courtyard")){w*=1.18;h*=.9;}
     Building b=new Building(p.x-w/2,p.y-h/2,w,h,angle,kind);
     if(clearBuilding(b))buildings.add(b);
    }
   }
  }
  void addGreenPockets() {
   // Small public-space candidates are emitted only when the complete polygon
   // is inside the site and does not overlap a building or planned road.
   for(int i=0;i<boundary.size()-1;i++) {
    P a=boundary.get(i),b=boundary.get(i+1),mid=a.add(b).mul(.5);
    P inward=new P((minX+maxX)/2-mid.x,(minY+maxY)/2-mid.y);double l=inward.len();if(l<1)continue;
    P c=mid.add(inward.mul(Math.min(18,l*.22)/l));
    List<P> ring=List.of(c.add(new P(-7,-6)),c.add(new P(7,-6)),c.add(new P(7,6)),c.add(new P(-7,6)));
    if(ring.stream().anyMatch(p->!inside(p)))continue;
    if(buildings.stream().anyMatch(bu->intersects(ring,bu.corners())))continue;
    boolean roadHit=false;for(List<P> road:roads)for(int j=1;j<road.size();j++)if(segmentDistance(c,road.get(j-1),road.get(j))<10)roadHit=true;
    if(!roadHit)greenCandidates.add(ring);
   }
  }
  final List<List<P>> greenCandidates=new ArrayList<>();
  Node node(P p) {
   String key=Math.round(p.x*100)+":"+Math.round(p.y*100);
   return nodes.computeIfAbsent(key,k->frame.node(p));
  }
 }
 static Result generate(Way boundary,PlanType type,int roadWidth,int seed,DataSet ds,boolean avoid) {
  Site s=new Site(boundary,roadWidth,seed,ds,avoid);
  s.buildRoadNetwork();s.placeBuildings(type);s.addGreenPockets();
  Result out=new Result();
  for(List<P> line:s.roads) {
   Way w=makeWay(s,line,ds,out,false);w.put("highway","residential");w.put("width",Integer.toString(roadWidth));w.put("surface","asphalt");w.put("fixme","Proposed layout; verify before upload");out.roads++;
  }
  for(Building b:s.buildings) {
   Way w=makeWay(s,b.corners(),ds,out,true);
   w.put("building",b.kind.equals("detached")?"house":b.kind.equals("terrace")?"terrace":"apartments");
   w.put("building:levels",Integer.toString(type.levels));
   w.put("fixme","Proposed building; verify before upload");out.buildings++;
  }
  for(List<P> ring:s.greenCandidates) {
   Way w=makeWay(s,ring,ds,out,true);w.put("landuse","grass");w.put("fixme","Proposed green space; verify before upload");out.green++;
  }
  // Connect each building to the nearest point on the collector network using
  // a short footway, starting just outside its footprint rather than its centre.
  for(Building b:s.buildings) {
   P c=b.center(),nearest=null;double best=Double.MAX_VALUE;
   for(List<P> road:s.roads)for(int i=1;i<road.size();i++) {
    P a=road.get(i-1),z=road.get(i);double d=s.segmentDistance(c,a,z);
    if(d<best){best=d;P v=z.sub(a);double t=Math.max(0,Math.min(1,((c.x-a.x)*v.x+(c.y-a.y)*v.y)/(v.x*v.x+v.y*v.y+1e-9)));nearest=a.add(v.mul(t));}
   }
   if(nearest!=null&&best<48) {
    P direction=nearest.sub(c);double dl=direction.len();if(dl>0) {
     P start=c.add(direction.mul((Math.min(b.w,b.h)/2+2)/dl));
     if(s.inside(start)&&s.inside(nearest)){Way w=makeWay(s,List.of(start,nearest),ds,out,false);w.put("highway","footway");w.put("footway","access");out.paths++;}
    }
   }
  }
  return out;
 }
 private static Way makeWay(Site s,List<P> points,DataSet ds,Result out,boolean closed) {
  Way w=new Way();for(P p:points)w.addNode(s.node(p));if(closed)w.addNode(w.getNode(0));
  Set<Node> added=Collections.newSetFromMap(new IdentityHashMap<>());
  for(Node n:w.getNodes())if(added.add(n)&&n.isNew())out.commands.add(new AddCommand(ds,n));
  out.commands.add(new AddCommand(ds,w));out.created.add(w);return w;
 }
 private static P centroid(List<P> p){double x=0,y=0;for(P q:p){x+=q.x;y+=q.y;}return new P(x/p.size(),y/p.size());}
 private static boolean pointInRing(P p,List<P> ring){boolean c=false;for(int i=0,j=ring.size()-1;i<ring.size();j=i++){P a=ring.get(i),b=ring.get(j);if((a.y>p.y)!=(b.y>p.y)&&p.x<(b.x-a.x)*(p.y-a.y)/(b.y-a.y)+a.x)c=!c;}return c;}
 private static boolean segmentsIntersect(P a,P b,P c,P d){
  double o1=orient(a,b,c),o2=orient(a,b,d),o3=orient(c,d,a),o4=orient(c,d,b);
  return ((o1>0&&o2<0)||(o1<0&&o2>0))&&((o3>0&&o4<0)||(o3<0&&o4>0));
 }
 private static double orient(P a,P b,P c){return (b.x-a.x)*(c.y-a.y)-(b.y-a.y)*(c.x-a.x);}
 private static boolean sat(List<P> a,List<P> b){
  return !separated(a,b)&&!separated(b,a);
 }
 private static boolean separated(List<P> axes,List<P> other){
  for(int i=0;i<axes.size();i++){P p=axes.get(i),q=axes.get((i+1)%axes.size()),edge=q.sub(p),axis=new P(-edge.y,edge.x);double amin=Double.MAX_VALUE,amax=-Double.MAX_VALUE,bmin=Double.MAX_VALUE,bmax=-Double.MAX_VALUE;
   for(P v:axes){double d=v.x*axis.x+v.y*axis.y;amin=Math.min(amin,d);amax=Math.max(amax,d);}
   for(P v:other){double d=v.x*axis.x+v.y*axis.y;bmin=Math.min(bmin,d);bmax=Math.max(bmax,d);}
   if(amax<=bmin||bmax<=amin)return true;
  }return false;
 }
}