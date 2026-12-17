package org.openstreetmap.josm.plugins.residentialareagenerator;

public enum PlanType {
    APARTMENTS("아파트 단지", "apartments", 14, 24, 8),
    VILLA("빌라 단지", "apartments", 9, 14, 4),
    TOWNHOUSE("타운하우스", "house", 8, 12, 2),
    DETACHED("단독주택 단지", "house", 10, 12, 2);

    public final String label;
    public final String building;
    public final double width;
    public final double depth;
    public final int levels;

    PlanType(String label, String building, double width, double depth, int levels) {
        this.label = label;
        this.building = building;
        this.width = width;
        this.depth = depth;
        this.levels = levels;
    }

    @Override public String toString() { return label; }
}
