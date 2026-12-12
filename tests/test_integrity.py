"""Ambiguous Lab markup must not pass on a matching payload alone."""

from pathlib import Path
import unittest

from bs4 import BeautifulSoup

from nb_output_receipt.check import compare

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class IntegrityTests(unittest.TestCase):
    def setUp(self):
        self.notebook = (EXAMPLES / "shop.ipynb").read_bytes()
        self.page = BeautifulSoup((EXAMPLES / "match.html").read_text(encoding="utf-8"),
                                  "html.parser")
        self.north = self.page.find(id="cell-id=north")

    def result(self, key="north"):
        report = compare(self.notebook, str(self.page).encode("utf-8"), ids=[key])
        return report["cells"][0]

    def test_orphan_output_area_beside_valid_wrapper(self):
        area = self.page.new_tag("div", attrs={"class": "jp-OutputArea jp-Cell-outputArea"})
        area.append(self.page.new_tag("pre"))
        area.pre.string = "Extra result"
        self.north.append(area)
        self.assertEqual(self.result()["issues"], ["invalid_output_structure"])
        self.assertEqual(self.result("south")["status"], "ok")

    def test_output_cannot_double_as_prompt(self):
        output = self.north.find(class_="jp-OutputArea-output")
        output["class"].append("jp-OutputArea-prompt")
        self.assertEqual(self.result()["issues"], ["invalid_output_structure"])

    def test_conflicting_cell_types(self):
        self.north["class"].append("jp-MarkdownCell")
        self.assertEqual(self.result()["issues"], ["invalid_anchor"])

    def test_png_with_conflicting_mime_label(self):
        output = self.page.find(class_="jp-RenderedImage")
        output["data-mime-type"] = "image/jpeg"
        slot = self.result("weekly-chart")["outputs"][0]
        self.assertEqual(slot["issues"], ["unsupported_html_output"])
        self.assertIsNone(slot["html"])
        output["data-mime-type"] = "image/png"
        self.assertEqual(self.result("weekly-chart")["status"], "ok")
