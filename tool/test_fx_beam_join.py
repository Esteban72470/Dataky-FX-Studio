import unittest
import xml.etree.ElementTree as ET

from tool.fx_modules import compose
from tool.fx_rbxmx import export_rbxmx
from tool.fx_warnings import beam_join_warnings, validation_warnings


class BeamJoinTests(unittest.TestCase):
    def test_custom_cubic_exports_as_one_native_beam(self):
        control_points = [[-4, 0, 0], [-4, 5, 0], [1, -3, 0], [4, 0, 0]]
        project = compose({"blocks": [{"block": "arc", "control_points": control_points}]})
        xml = ET.fromstring(export_rbxmx(project))
        native_beams = list(xml.iterfind(".//Item[@class='Beam']"))
        self.assertEqual(len(native_beams), 1)
        beam = next(node["properties"] for node in project["nodes"] if node["class"] == "Beam")
        by_id = {node["id"]: node for node in project["nodes"]}
        for end, (point, control, direction) in enumerate(((0, 1, 1), (3, 2, -1))):
            attachment = by_id[beam[f"Attachment{end}"]]["properties"]
            self.assertEqual(attachment["Position"], control_points[point])
            for position, axis, target in zip(attachment["Position"], attachment["Axis"], control_points[control]):
                self.assertAlmostEqual(position + axis * beam[f"CurveSize{end}"] * direction, target, places=3)
        self.assertEqual(validation_warnings(project, assets={}), [])

    def test_adjacent_textured_beams_warn_without_rewriting(self):
        project = compose({"blocks": [{"block": "arc"}, {"block": "arc"}]})
        incoming, outgoing = [node for node in project["nodes"] if node["class"] == "Beam"]
        outgoing["properties"]["Attachment0"] = incoming["properties"]["Attachment1"]
        outgoing["properties"]["Width0"] = 0.1
        outgoing["properties"]["TextureLength"] = 1.5
        warnings = validation_warnings(project, assets={})
        self.assertEqual([warning["code"] for warning in warnings], ["beam_join"])
        self.assertIn("Width1/Width0", warnings[0]["message"])
        self.assertIn("texture", warnings[0]["message"])
        self.assertEqual(outgoing["properties"]["Width0"], 0.1)

    def test_integer_repeats_and_matching_endpoints_are_accepted(self):
        project = compose({"blocks": [{"block": "arc"}, {"block": "arc"}]})
        incoming, outgoing = [node for node in project["nodes"] if node["class"] == "Beam"]
        outgoing["properties"]["Attachment0"] = incoming["properties"]["Attachment1"]
        outgoing["properties"]["TextureLength"] = 2
        self.assertEqual(list(beam_join_warnings(project)), [])
