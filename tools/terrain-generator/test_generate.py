import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from generate import World

class EnvironmentalTerrainTests(unittest.TestCase):
    def test_seeded_irregular_tin_and_environment_fields(self):
        a=World(42); b=World(42)
        a.build(90); b.build(90)
        self.assertEqual(a.coasts,b.coasts)
        self.assertEqual(a.samples,b.samples)
        self.assertEqual(a.triangles,b.triangles)
        self.assertGreater(len(a.triangles),100)
        required={"temperature","humidity","elevation","continentalness","slope","erosion",
                  "peaks","valleys","water_distance","flow","sunlight","aspect","latitude",
                  "wind_speed","wind_direction","soil_fertility","bedrock"}
        for _,_,values in a.samples:
            self.assertTrue(all(required.issubset(v) for v in values))
            self.assertTrue(all(0<=v["humidity"]<=100 for v in values))
            self.assertTrue(all(0<=v["soil_fertility"]<=1 for v in values))

    def test_osm_integrity_and_environment_tags(self):
        world=World(20261208); world.build(90)
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/"terrain.osm"; world.export(path); root=ET.parse(path).getroot()
        nodes=root.findall("node"); ways=root.findall("way")
        ids={n.attrib["id"] for n in nodes}
        self.assertTrue(nodes and ways)
        self.assertTrue(all(-180<=float(n.attrib["lon"])<=180 and -90<=float(n.attrib["lat"])<=90 for n in nodes))
        tagged=[n for n in nodes if any(t.attrib["k"]=="openmap:env:temperature" for t in n.findall("tag"))]
        self.assertGreater(len(tagged),100)
        biome=[w for w in ways if any(t.attrib["k"]=="openmap:terrain:type" and t.attrib["v"]=="biome" for t in w.findall("tag"))]
        self.assertGreater(len(biome),100)
        for w in ways:
            refs=[n.attrib["ref"] for n in w.findall("nd")]
            self.assertTrue(refs and all(x in ids for x in refs))
            tags={t.attrib["k"]:t.attrib["v"] for t in w.findall("tag")}
            self.assertEqual(tags["openmap:generated"],"terrain")
            if tags.get("waterway")!="river": self.assertEqual(refs[0],refs[-1])

if __name__=="__main__": unittest.main()
