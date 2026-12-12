import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from generate import World, dissolve_faces, ring_area

class TerrainTests(unittest.TestCase):
    def test_adjacent_mesh_faces_dissolve(self):
        faces=[
            (((0.,0.),(1.,0.),(1.,1.)),"grassland",{"elevation":1.}),
            (((0.,0.),(1.,1.),(0.,1.)),"grassland",{"elevation":3.}),
        ]
        merged=dissolve_faces(faces,min_area=0.)
        self.assertEqual(len(merged),1)
        self.assertEqual(len(set(merged[0][1])),4)
        self.assertAlmostEqual(abs(ring_area(merged[0][1])),1.0,places=6)

    def test_drainage_edges_join_into_connected_river_reaches(self):
        world=World(20261212); world.build(160)
        with tempfile.TemporaryDirectory() as folder:
            output=Path(folder)/"rivers.osm"
            world.export(output)
            root=ET.parse(output).getroot()
        rivers=[]
        for way in root.findall("way"):
            tags={t.attrib["k"]:t.attrib["v"] for t in way.findall("tag")}
            if tags.get("waterway")=="river":
                rivers.append([nd.attrib["ref"] for nd in way.findall("nd")])
        self.assertTrue(rivers)
        self.assertTrue(all(len(set(path))>=3 for path in rivers))

    def test_three_major_landmasses_and_environment(self):
        world=World(20261212); world.build(160)
        self.assertEqual(len(world.coasts),3)
        required={"temperature","humidity","elevation","continentalness","slope","erosion",
                  "peaks","valleys","water_distance","flow","sunlight","aspect","latitude",
                  "wind_speed","wind_direction","soil_fertility","bedrock"}
        for _,_,values in world.samples:
            self.assertTrue(all(required.issubset(v) for v in values))
            self.assertTrue(all(0<=v["humidity"]<=100 for v in values))

    def test_osm_exports_polygons_not_tin_triangles(self):
        world=World(20261212); world.build(160)
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/"terrain.osm"; world.export(path)
            root=ET.parse(path).getroot()
        nodes=root.findall("node"); ways=root.findall("way")
        node_ids={n.attrib["id"] for n in nodes}
        continents=0; biome_polygons=0
        self.assertTrue(nodes and ways)
        for node in nodes:
            lon,lat=float(node.attrib["lon"]),float(node.attrib["lat"])
            self.assertTrue(-180<=lon<=180 and -90<=lat<=90)
        for way in ways:
            refs=[nd.attrib["ref"] for nd in way.findall("nd")]
            tags={t.attrib["k"]:t.attrib["v"] for t in way.findall("tag")}
            self.assertTrue(refs and all(r in node_ids for r in refs))
            if tags.get("waterway")=="river":
                self.assertGreaterEqual(len(set(refs)),3)
            else:
                self.assertEqual(refs[0],refs[-1])
                self.assertGreaterEqual(len(set(refs[:-1])),4)
            if tags.get("openmap:terrain:type")=="continent": continents+=1
            if tags.get("openmap:terrain:type") in ("biome","mountain"): biome_polygons+=1
        self.assertEqual(continents,3)
        self.assertGreater(biome_polygons,5)
        self.assertLess(biome_polygons,world.triangles.__len__()/2)

if __name__=="__main__": unittest.main()
