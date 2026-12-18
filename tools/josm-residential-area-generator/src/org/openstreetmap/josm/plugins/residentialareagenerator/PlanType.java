package org.openstreetmap.josm.plugins.residentialareagenerator;
public enum PlanType {
 MIXED("혼합형 신도시", 18, 34, 5),
 APARTMENT("판상형 아파트", 16, 42, 8),
 COURTYARD("중정형 주거", 30, 34, 7),
 VILLA("빌라 주거지", 10, 16, 4),
 TOWNHOUSE("타운하우스", 9, 15, 2);
 final String label; final double width, depth; final int levels;
 PlanType(String label,double width,double depth,int levels){this.label=label;this.width=width;this.depth=depth;this.levels=levels;}
 public String toString(){return label;}
}