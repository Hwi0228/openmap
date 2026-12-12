import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from generate import World


class TerrainGeneratorTests(unittest.TestCase):
    def test_vector_geometry_is_seeded_and_not_grid_based(self):
        first = World(12345)
        second = World(12345)
        first.build_terrain()
        second.build_terrain()
        self.assertEqual(first.continents, second.continents)
        self.assertEqual(first.mountains, second.mountains)
        self.assertEqual(first.rivers, second.rivers)
        self.assertEqual(first.lakes, second.lakes)
        self.assertEqual(len(first.continents), 5)
        # Boundary coordinates are evaluated from continuous parametric curves,
        # not constrained to a regular longitude/latitude cell lattice.
        self.assertTrue(any(abs(lon * 2 - round(lon * 2)) > 1e-5
                            for polygon in first.continents for lon, _ in polygon))

    def test_osm_output_has_valid_vector_geometry(self):
        world = World(20261208)
        world.build_terrain()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "terrain.osm"
            world.export(output)
            root = ET.parse(output).getroot()

        node_elements = root.findall("node")
        nodes = {node.attrib["id"] for node in node_elements}
        ways = root.findall("way")
        self.assertTrue(nodes)
        self.assertEqual(len(ways), 5 + 5 + 3 + 5)
        for node in node_elements:
            self.assertTrue(-180 <= float(node.attrib["lon"]) <= 180)
            self.assertTrue(-90 <= float(node.attrib["lat"]) <= 90)
        for way in ways:
            refs = [nd.attrib["ref"] for nd in way.findall("nd")]
            self.assertTrue(refs)
            self.assertTrue(all(ref in nodes for ref in refs))
            tags = {tag.attrib["k"]: tag.attrib["v"] for tag in way.findall("tag")}
            self.assertEqual(tags["openmap:generated"], "terrain")
            if tags["openmap:terrain:type"] != "river":
                self.assertEqual(refs[0], refs[-1])
            else:
                self.assertNotEqual(refs[0], refs[-1])


if __name__ == "__main__":
    unittest.main()
