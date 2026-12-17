package org.openstreetmap.josm.plugins.residentialareagenerator;

import java.util.ArrayList;
import java.util.Collections;
import java.util.IdentityHashMap;
import java.util.List;
import java.util.Set;

import org.openstreetmap.josm.command.AddCommand;
import org.openstreetmap.josm.command.Command;
import org.openstreetmap.josm.data.coor.LatLon;
import org.openstreetmap.josm.data.osm.DataSet;
import org.openstreetmap.josm.data.osm.Node;
import org.openstreetmap.josm.data.osm.Way;

final class LayoutGenerator {
    static final class Result {
        final List<Command> commands = new ArrayList<>();
        final List<Way> createdWays = new ArrayList<>();
        int buildings, roads, footways, parking, green, playgrounds;
    }

    static Result generate(Way boundary, PlanType plan, int gap, DataSet data) {
        Result out = new Result();
        double lat0 = boundary.getNodes().stream().mapToDouble(Node::lat).average().orElse(0);
        double cos = Math.max(0.01, Math.cos(Math.toRadians(lat0)));
        double minLat = boundary.getNodes().stream().mapToDouble(Node::lat).min().orElse(0);
        double maxLat = boundary.getNodes().stream().mapToDouble(Node::lat).max().orElse(0);
        double minLon = boundary.getNodes().stream().mapToDouble(Node::lon).min().orElse(0);
        double maxLon = boundary.getNodes().stream().mapToDouble(Node::lon).max().orElse(0);
        double mx = 111320.0 * cos, my = 110540.0;
        double minX = minLon * mx, maxX = maxLon * mx;
        double minY = minLat * my, maxY = maxLat * my;
        double cellW = plan.width + gap + 8, cellH = plan.depth + gap + 18;
        int slot = 0;

        for (double y = minY + 5; y + plan.depth < maxY - 5; y += cellH) {
            for (double x = minX + 5; x + plan.width < maxX - 5; x += cellW) {
                if (!rectangleInside(boundary, x, y, plan.width, plan.depth, mx, my)) continue;
                int kind = slot++ % 15;
                if (kind == 0 && plan != PlanType.DETACHED) {
                    if (addArea(out, data, x, y, Math.min(plan.width, 12), Math.min(plan.depth, 16),
                            mx, my, boundary, "amenity", "parking", "parking", "surface")) out.parking++;
                } else if (kind == 7) {
                    if (addArea(out, data, x, y, plan.width, plan.depth, mx, my, boundary,
                            "leisure", "park", "landuse", "grass")) out.green++;
                } else if (kind == 11 && plan == PlanType.APARTMENTS) {
                    if (addArea(out, data, x, y, plan.width, plan.depth, mx, my, boundary,
                            "leisure", "playground", null, null)) out.playgrounds++;
                } else {
                    Way building = rectangle(x, y, plan.width, plan.depth, mx, my);
                    building.put("building", plan.building);
                    building.put("building:levels", Integer.toString(plan.levels));
                    add(out, data, building);
                    out.buildings++;
                }
            }
        }

        double roadY = minY + plan.depth + gap / 2.0 + 8;
        for (; roadY < maxY - 5; roadY += cellH) {
            int before = out.roads;
            addLine(out, data, boundary, minX + 3, maxX - 3, roadY, mx, my, "highway", "service");
            if (out.roads == before) continue;
            addLine(out, data, boundary, minX + 3, maxX - 3, roadY + 3.5, mx, my, "highway", "footway");
        }
        return out;
    }

    private static boolean addArea(Result out, DataSet data, double x, double y, double w, double h,
            double mx, double my, Way boundary, String k1, String v1, String k2, String v2) {
        if (!rectangleInside(boundary, x, y, w, h, mx, my)) return false;
        Way way = rectangle(x, y, w, h, mx, my);
        way.put(k1, v1);
        if (k2 != null) way.put(k2, v2);
        add(out, data, way);
        return true;
    }

    private static Way rectangle(double x, double y, double w, double h, double mx, double my) {
        Way way = new Way();
        way.addNode(node(x, y, mx, my));
        way.addNode(node(x + w, y, mx, my));
        way.addNode(node(x + w, y + h, mx, my));
        way.addNode(node(x, y + h, mx, my));
        way.addNode(way.getNode(0));
        return way;
    }

    private static Node node(double x, double y, double mx, double my) {
        return new Node(new LatLon(y / my, x / mx));
    }

    private static void addLine(Result out, DataSet data, Way boundary, double x1, double x2,
            double y, double mx, double my, String key, String value) {
        List<Node> nodes = new ArrayList<>();
        int samples = Math.max(2, (int) Math.ceil((x2 - x1) / 8));
        for (int i = 0; i <= samples; i++) {
            double x = x1 + (x2 - x1) * i / samples;
            if (inside(boundary, x / mx, y / my)) {
                nodes.add(node(x, y, mx, my));
            } else {
                flushLine(out, data, nodes, key, value);
                nodes = new ArrayList<>();
            }
        }
        flushLine(out, data, nodes, key, value);
    }

    private static void flushLine(Result out, DataSet data, List<Node> nodes, String key, String value) {
        if (nodes.size() < 2) return;
        Way line = new Way();
        nodes.forEach(line::addNode);
        line.put(key, value);
        add(out, data, line);
        if ("service".equals(value)) out.roads++;
        if ("footway".equals(value)) out.footways++;
    }

    private static void add(Result out, DataSet data, Way way) {
        // Closed ways repeat their first node as the final node. Add each
        // Node primitive only once, otherwise JOSM rejects the command sequence.
        Set<Node> addedNodes = Collections.newSetFromMap(new IdentityHashMap<>());
        for (Node n : way.getNodes()) {
            if (addedNodes.add(n)) {
                out.commands.add(new AddCommand(data, n));
            }
        }
        out.commands.add(new AddCommand(data, way));
        out.createdWays.add(way);
    }

    private static boolean rectangleInside(Way polygon, double x, double y, double w, double h,
            double mx, double my) {
        return inside(polygon, x / mx, y / my)
            && inside(polygon, (x + w) / mx, y / my)
            && inside(polygon, (x + w) / mx, (y + h) / my)
            && inside(polygon, x / mx, (y + h) / my)
            && inside(polygon, (x + w / 2) / mx, (y + h / 2) / my);
    }

    private static boolean inside(Way polygon, double lon, double lat) {
        boolean result = false;
        List<Node> nodes = polygon.getNodes();
        for (int i = 0, j = nodes.size() - 1; i < nodes.size(); j = i++) {
            double xi = nodes.get(i).lon(), yi = nodes.get(i).lat();
            double xj = nodes.get(j).lon(), yj = nodes.get(j).lat();
            if (((yi > lat) != (yj > lat)) &&
                (lon < (xj - xi) * (lat - yi) / ((yj - yi) == 0 ? 1e-12 : yj - yi) + xi)) result = !result;
        }
        return result;
    }
}
