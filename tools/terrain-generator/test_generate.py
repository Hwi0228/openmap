import tempfile
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

from generate import World


class TerrainGeneratorTests(unittest.TestCase):
    def test_elevation_is_deterministic(self):
        first = World(12345, 180)
        second = World(12345, 180)
        first.build_elevation()
        second.build_elevation()
        self.assertEqual(first.elevation, second.elevation)
        self.assertGreater(sum(map(sum, first.land)), 0)
        self.assertGreater(sum(map(sum, first.mountain)), 0)

    def test_osm_output_has_valid_references_and_closed_areas(self):
        world = World(20261208, 180)
        world.build_elevation()
        world.build_hydrology()
        world.build_climate()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "terrain.osm"
            world.export(output)
            root = ET.parse(output).getroot()

        nodes = {node.attrib["id"] for node in root.findall("node")}
        ways = root.findall("way")
        self.assertTrue(nodes)
        self.assertTrue(ways)
        for way in ways:
            refs = [nd.attrib["ref"] for nd in way.findall("nd")]
            self.assertTrue(refs)
            self.assertTrue(all(ref in nodes for ref in refs))
            is_river = way.find("tag[@k='waterway']") is not None
            if not is_river:
                self.assertGreaterEqual(len(refs), 4)
                self.assertEqual(refs[0], refs[-1])
            tags = {tag.attrib["k"] for tag in way.findall("tag")}
            self.assertIn("openmap:generated", tags)


if __name__ == "__main__":
    unittest.main()
