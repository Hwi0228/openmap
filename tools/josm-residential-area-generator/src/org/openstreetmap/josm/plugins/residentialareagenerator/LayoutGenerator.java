package org.openstreetmap.josm.plugins.residentialareagenerator;

import java.util.ArrayList;
import java.util.Collections;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Random;
import java.util.Set;

import org.openstreetmap.josm.command.AddCommand;
import org.openstreetmap.josm.command.Command;
import org.openstreetmap.josm.data.coor.LatLon;
import org.openstreetmap.josm.data.osm.DataSet;
import org.openstreetmap.josm.data.osm.Node;
import org.openstreetmap.josm.data.osm.Way;

/**
 * Candidate-based residential layout generator.
 *
 * The layout strategy is an independent adaptation of compound-planning
 * concepts: evaluate complete building groups, try mirrored/rotated variants,
 * preserve real building footprints, reject collisions and boundary escapes,
 * then infill remaining space. It does not copy ApartmentPlan source code.
 */
final class LayoutGenerator {
    static final class Result {
        final List<Command> commands = new ArrayList<>();
        final List<Way> createdWays = new ArrayList<>();
        int buildings, roads, footways, parking, green, playgrounds;
    }

    private record P(double x, double y) {
        P add(P p) { return new P(x + p.x, y + p.y); }
        P sub(P p) { return new P(x - p.x, y - p.y); }
        P mul(double n) { return new P(x * n, y * n); }
        double length() { return Math.hypot(x, y); }
    }

    private record Rect(double x, double y, double w, double h) {
        double right() { return x + w; }
        double top() { return y + h; }
        P center() { return new P(x + w / 2, y + h / 2); }
    }

    private record Frame(double mx, double my, double cos, double sin,
                         double originX, double originY) {
        P toLocal(double lon, double lat) {
            double wx = lon * mx - originX, wy = lat * my - originY;
            return new P(wx * cos + wy * sin, -wx * sin + wy * cos);
        }
        P toWorld(P p) {
            return new P(originX + p.x * cos - p.y * sin,
                         originY + p.x * sin + p.y * cos);
        }
        Node node(P p) {
            P w = toWorld(p);
            return new Node(new LatLon(w.y / my, w.x / mx));
        }
    }

    private static final class Layout {
        final Result result = new Result();
        final Way boundary;
        final Frame frame;
        final List<P> polygon = new ArrayList<>();
        final List<Rect> buildings = new ArrayList<>();
        final List<Rect> reserved = new ArrayList<>();
        final Random random;
        final DataSet data;
        final double minX, minY, maxX, maxY;
        final PlanType plan;
        final int gap;

        Layout(Way boundary, PlanType plan, int gap, DataSet data) {
            this.boundary = boundary;
            this.data = data;
            this.plan = plan;
            this.gap = gap;
            double lat0 = boundary.getNodes().stream().mapToDouble(Node::lat).average().orElse(0);
            double mx = 111320.0 * Math.max(0.01, Math.cos(Math.toRadians(lat0)));
            double my = 110540.0;
            double meanX = boundary.getNodes().stream().mapToDouble(n -> n.lon() * mx).average().orElse(0);
            double meanY = boundary.getNodes().stream().mapToDouble(n -> n.lat() * my).average().orElse(0);
            double xx = 0, yy = 0, xy = 0;
            for (Node n : boundary.getNodes()) {
                double x = n.lon() * mx - meanX, y = n.lat() * my - meanY;
                xx += x * x; yy += y * y; xy += x * y;
            }
            double angle = 0.5 * Math.atan2(2 * xy, xx - yy);
            double cos = Math.cos(angle), sin = Math.sin(angle);
            this.frame = new Frame(mx, my, cos, sin, meanX, meanY);
            for (Node n : boundary.getNodes()) polygon.add(frame.toLocal(n.lon(), n.lat()));
            minX = polygon.stream().mapToDouble(P::x).min().orElse(0);
            maxX = polygon.stream().mapToDouble(P::x).max().orElse(0);
            minY = polygon.stream().mapToDouble(P::y).min().orElse(0);
            maxY = polygon.stream().mapToDouble(P::y).max().orElse(0);
            long seed = Math.round((meanX * 31 + meanY * 17 + polygon.size()) * 1000);
            random = new Random(seed);
        }

        boolean inside(P p) {
            boolean in = false;
            for (int i = 0, j = polygon.size() - 1; i < polygon.size(); j = i++) {
                P a = polygon.get(i), b = polygon.get(j);
                if ((a.y > p.y) != (b.y > p.y)
                    && p.x < (b.x - a.x) * (p.y - a.y) / (b.y - a.y) + a.x) in = !in;
            }
            return in;
        }

        boolean inside(Rect r, double margin) {
            // Check corners, edge midpoints and center; this is deliberately
            // conservative for concave and angled site boundaries.
            P[] samples = {
                new P(r.x + margin, r.y + margin),
                new P(r.right() - margin, r.y + margin),
                new P(r.right() - margin, r.top() - margin),
                new P(r.x + margin, r.top() - margin),
                new P(r.center().x, r.y + margin),
                new P(r.center().x, r.top() - margin),
                new P(r.x + margin, r.center().y),
                new P(r.right() - margin, r.center().y),
                r.center()
            };
            for (P p : samples) if (!inside(p)) return false;
            return true;
        }

        boolean overlaps(Rect a, Rect b, double clearance) {
            return a.x < b.right() + clearance && a.right() + clearance > b.x
                && a.y < b.top() + clearance && a.top() + clearance > b.y;
        }

        boolean clear(Rect candidate, List<Rect> against, double clearance) {
            for (Rect other : against) if (overlaps(candidate, other, clearance)) return false;
            return true;
        }

        Rect transform(Rect r, double ox, double oy, boolean mirror, boolean rotate) {
            double x = mirror ? -r.x - r.w : r.x;
            double y = r.y, w = r.w, h = r.h;
            if (rotate) return new Rect(ox + y, oy + x, h, w);
            return new Rect(ox + x, oy + y, w, h);
        }

        List<Rect> court(double x, double y, boolean mirror, boolean rotate, int variant) {
            double longSide = Math.max(plan.width, plan.depth);
            double shortSide = Math.min(plan.width, plan.depth);
            double separation = Math.max(gap, 18);
            double endGap = Math.max(6, gap / 2.0);
            double stagger = variant % 2 == 0 ? 4 : 8;

            // Three independent buildings form an open courtyard. The end bar
            // is rotated; the two frontage bars are staggered rather than aligned.
            Rect cap = new Rect(0, 0, shortSide, longSide);
            Rect upper = new Rect(shortSide + endGap, 0, longSide, shortSide);
            Rect lower = new Rect(shortSide + endGap + stagger,
                    longSide + endGap, longSide, shortSide);
            List<Rect> source = List.of(cap, upper, lower);
            List<Rect> out = new ArrayList<>();
            double width = shortSide + endGap + stagger + longSide;
            for (Rect r : source) {
                double rx = mirror ? width - r.x - r.w : r.x;
                Rect q = rotate
                    ? new Rect(x + r.y, y + rx, r.h, r.w)
                    : new Rect(x + rx, y + r.y, r.w, r.h);
                out.add(q);
            }
            return out;
        }

        boolean placeGroup(List<Rect> group) {
            List<Rect> all = new ArrayList<>(buildings);
            all.addAll(reserved);
            for (Rect r : group) {
                if (!inside(r, 1.5) || !clear(r, all, 5.0)) return false;
                all.add(r);
            }
            buildings.addAll(group);
            return true;
        }

        void placeCourts() {
            double longSide = Math.max(plan.width, plan.depth);
            double shortSide = Math.min(plan.width, plan.depth);
            double pitchX = longSide + shortSide + gap + 30;
            double pitchY = longSide * 2 + shortSide + gap * 2 + 24;
            int row = 0;
            for (double y = minY + 8; y + pitchY < maxY - 5; y += pitchY * 0.82) {
                double offset = (row++ % 2 == 0 ? 0 : pitchX * 0.43) + random.nextDouble() * 5;
                for (double x = minX + 8 + offset; x + pitchX < maxX - 5; x += pitchX) {
                    List<int[]> variants = new ArrayList<>();
                    variants.add(new int[]{0, 0, random.nextInt(2)});
                    variants.add(new int[]{1, 0, random.nextInt(2)});
                    variants.add(new int[]{0, 1, random.nextInt(2)});
                    variants.add(new int[]{1, 1, random.nextInt(2)});
                    Collections.shuffle(variants, random);
                    for (int[] v : variants) {
                        List<Rect> group = court(x + random.nextDouble() * 3,
                            y + random.nextDouble() * 3, v[0] == 1, v[1] == 1, v[2]);
                        if (placeGroup(group)) break;
                    }
                }
            }
        }

        void infill() {
            double w = plan.width, h = plan.depth;
            double pitchX = w + gap + 12, pitchY = h + gap + 14;
            int row = 0;
            for (double y = minY + 4; y + h < maxY - 4; y += pitchY * 0.78) {
                double stagger = (row++ % 2 == 0 ? 0 : pitchX * 0.48)
                    + (random.nextDouble() - 0.5) * 5;
                for (double x = minX + 4 + stagger; x + w < maxX - 4; x += pitchX) {
                    Rect candidate = new Rect(x + (random.nextDouble() - 0.5) * 3,
                        y + (random.nextDouble() - 0.5) * 3, w, h);
                    if (!inside(candidate, 1.5) || !clear(candidate, buildings, gap + 3)) continue;
                    if (!clear(candidate, reserved, 3)) continue;
                    buildings.add(candidate);
                }
            }
        }

        void addBuildings() {
            for (Rect r : buildings) {
                Way way = rectangle(r);
                way.put("building", plan.building);
                way.put("building:levels", Integer.toString(plan.levels));
                way.put("building:material", "concrete");
                add(result, data, way);
                result.buildings++;
            }
        }

        Way rectangle(Rect r) {
            Way way = new Way();
            way.addNode(frame.node(new P(r.x, r.y)));
            way.addNode(frame.node(new P(r.right(), r.y)));
            way.addNode(frame.node(new P(r.right(), r.top())));
            way.addNode(frame.node(new P(r.x, r.top())));
            way.addNode(way.getNode(0));
            return way;
        }

        void addInternalRoads() {
            // Irregular access lanes are fitted into the residual corridors.
            // Segments stop before buildings and at the actual site boundary.
            double spacing = Math.max(38, plan.depth * 2 + gap + 18);
            int line = 0;
            for (double y = minY + spacing * 0.55; y < maxY - 5; y += spacing * 0.83) {
                double bend = (line++ % 2 == 0 ? 1 : -1) * (3 + random.nextDouble() * 5);
                List<P> run = new ArrayList<>();
                int samples = Math.max(2, (int) ((maxX - minX) / 5));
                for (int i = 0; i <= samples; i++) {
                    double t = i / (double) samples;
                    P p = new P(minX + 4 + t * (maxX - minX - 8),
                        y + Math.sin(t * Math.PI) * bend);
                    boolean valid = inside(p);
                    if (valid) for (Rect b : buildings) {
                        if (p.x >= b.x - 7 && p.x <= b.right() + 7
                            && p.y >= b.y - 7 && p.y <= b.top() + 7) {
                            valid = false; break;
                        }
                    }
                    if (valid) run.add(p);
                    else {
                        flushRoad(run, "service", 1);
                        run = new ArrayList<>();
                    }
                }
                flushRoad(run, "service", 1);
            }
        }

        void flushRoad(List<P> points, String type, int ignored) {
            if (points.size() < 3 || points.get(0).sub(points.get(points.size() - 1)).length() < 12) return;
            Way way = new Way();
            for (P p : points) way.addNode(frame.node(p));
            way.put("highway", type);
            way.put("service", "driveway");
            add(result, null, way);
            result.roads++;
        }

        void addFootways() {
            // Short pedestrian links are placed only in clear residual space.
            for (Rect b : buildings) {
                P c = b.center();
                P[] candidates = {
                    new P(c.x, b.y - 4), new P(c.x, b.top() + 4)
                };
                for (P p : candidates) {
                    if (!inside(p)) continue;
                    Way way = new Way();
                    way.addNode(frame.node(new P(p.x - 2, p.y)));
                    way.addNode(frame.node(new P(p.x + 2, p.y)));
                    way.put("highway", "footway");
                    add(result, null, way);
                    result.footways++;
                }
            }
        }
    }

    static Result generate(Way boundary, PlanType plan, int gap, DataSet data) {
        Layout layout = new Layout(boundary, plan, gap, data);
        if (plan == PlanType.APARTMENTS || plan == PlanType.VILLA) layout.placeCourts();
        layout.infill();
        layout.addBuildings();
        layout.addInternalRoads();
        layout.addFootways();
        return layout.result;
    }

    private static void add(Result out, DataSet data, Way way) {
        Set<Node> addedNodes = Collections.newSetFromMap(new IdentityHashMap<>());
        for (Node n : way.getNodes()) {
            if (addedNodes.add(n)) out.commands.add(new AddCommand(data, n));
        }
        out.commands.add(new AddCommand(data, way));
        out.createdWays.add(way);
    }
}
