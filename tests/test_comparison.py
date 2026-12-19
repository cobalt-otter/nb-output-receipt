"""Boundary cases on compact synthetic fixtures, without an exporter or kernel."""

import base64
import binascii
import copy
import json
from pathlib import Path
import unittest

from bs4 import BeautifulSoup

from nb_output_receipt.check import compare
from nb_output_receipt.saved import InputError, png_output

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class ComparisonTests(unittest.TestCase):
    def setUp(self):
        self.nb = json.loads((EXAMPLES / "shop.ipynb").read_bytes())
        self.page = BeautifulSoup((EXAMPLES / "match.html").read_text(encoding="utf-8"), "html.parser")
        self.north = self.page.find(id="cell-id=north")
        self.area = self.north.find(class_="jp-OutputArea")
        self.saved = self.nb["cells"][1]["outputs"]

    def compare(self, *ids):
        return compare(json.dumps(self.nb).encode(), str(self.page).encode(), ids=list(ids))

    def first(self, key="north"):
        return self.compare(key)["cells"][0]

    def slot(self, key="north"):
        return self.first(key)["outputs"][0]

    def test_negative_inline_opacity_is_clamped_to_zero(self):
        for value in ("-0.1", "-5%"):
            with self.subTest(value=value):
                self.north.pre["style"] = f"opacity: {value}"
                self.assertIn("hidden_hint", self.slot()["issues"])
                self.assertEqual(self.slot()["markers"], ["opacity=0"])
        self.north.pre["style"] = "opacity: -1; opacity: 1%"
        self.assertEqual(self.first()["status"], "ok")

    def test_empty_inline_values_do_not_clear_hiding_hints(self):
        for style, marker in (
            ("display:none; display: ", "display=none"),
            ("display:none; display: /**/ !important", "display=none"),
            ("display: !important; display:none", "display=none"),
            ("visibility:hidden; visibility: /**/", "visibility=hidden"),
            ("content-visibility:hidden; content-visibility:", "content-visibility=hidden"),
            ("opacity:0%; opacity:;", "opacity=0"),
        ):
            with self.subTest(style=style):
                self.area["style"] = style
                slot = self.slot()
                self.assertEqual(slot["issues"], ["hidden_hint"])
                self.assertEqual(slot["markers"], [marker])

    def test_nonempty_inline_overrides_still_apply(self):
        for style in ("display: ", "display:none; display: inline flex",
                      "display:none !important; display:block !important",
                      "opacity:0; opacity: !important; opacity:1"):
            with self.subTest(style=style):
                self.north.pre["style"] = style
                self.assertEqual(self.first()["status"], "ok")

    def test_reordering_cells_and_renumbering_do_not_change_results(self):
        self.page.main.append(self.north.extract())
        self.nb["cells"][1]["execution_count"] = 901
        self.assertEqual(self.compare("north", "south")["status"], "ok")

    def test_repeated_output_values_are_not_evidence_of_a_swap(self):
        self.north.pre.string = "different"
        self.page.find(id="cell-id=south").pre.string = "Orders: 42\n"
        self.page.find(id="cell-id=late").pre.string = "Orders: 42\n"
        self.assertNotIn("same_digest_at", self.slot())
        self.page.find(id="cell-id=late").decompose()
        self.nb["cells"][-1]["outputs"][0]["text"] = "Orders: 42\n"
        self.assertNotIn("same_digest_at", self.slot())

    def test_multiple_outputs_use_ordered_positions(self):
        self.saved.append({"output_type": "stream", "name": "stdout", "text": "second"})
        self.assertEqual(self.first()["outputs"][1]["issues"], ["missing_output"])
        second = copy.copy(self.area.find(class_="jp-OutputArea-child"))
        second.pre.string = "second"
        self.area.insert(0, second)
        output = self.first()["outputs"][0]
        self.assertEqual(output["same_digest_at"], {"cell_id": "north", "position": 2})
        self.saved.pop()
        self.assertEqual(self.first()["outputs"][1]["issues"], ["extra_output"])

    def test_empty_outputs_are_not_a_success(self):
        self.saved.clear()
        self.north.find(class_="jp-Cell-outputWrapper").decompose()
        self.assertIn("no_saved_output", self.first()["issues"])

    def test_empty_selection_is_invalid(self):
        with self.assertRaises(InputError):
            self.compare()

    def test_no_anchor_is_invalid(self):
        for cell in self.page.find_all(class_="jp-Cell"):
            del cell["id"]
        with self.assertRaises(InputError):
            self.first()

    def test_duplicate_or_wrong_anchor(self):
        extra = self.page.new_tag("p", id="cell-id=north")
        self.page.main.append(extra)
        self.assertEqual(self.first()["issues"], ["ambiguous_anchor"])
        self.north.decompose()
        self.assertEqual(self.first()["issues"], ["invalid_anchor"])

    def test_code_and_prompts_cannot_replace_missing_output(self):
        self.north.find(class_="jp-Cell-outputWrapper").decompose()
        pre = self.page.new_tag("pre")
        pre.string = "Orders: 42\n"
        self.north.append(pre)
        self.assertEqual(self.slot()["issues"], ["missing_output"])

    def test_unknown_blocks_do_not_silently_pass(self):
        element = self.page.new_tag("div")
        element.string = "unexpected output"
        self.area.append(element)
        self.assertEqual(self.first()["issues"], ["invalid_output_structure"])
        element.decompose()
        self.area.append("unexpected text")
        self.assertEqual(self.first()["issues"], ["invalid_output_structure"])

    def test_unrelated_hidden_input_ignored(self):
        self.north.h2["hidden"] = ""
        self.assertEqual(self.first()["status"], "ok")

    def test_explicit_hiding_and_accessibility(self):
        self.page.body["hidden"] = "false"  # boolean HTML attribute
        self.area["aria-hidden"] = "true"
        self.north.pre["style"] = "display: NONE !important; display: grid; opacity: 0%"
        slot = self.slot()
        self.assertEqual(slot["markers"], ["aria-hidden", "display=none", "hidden", "opacity=0"])
        self.assertEqual(slot["issues"], ["aria_hidden", "hidden_hint"])
        del self.page.body["hidden"]
        self.north.pre["style"] = "display:none; display: block"
        self.assertEqual(self.slot()["issues"], ["aria_hidden"])

    def test_lumino_hidden_widget(self):
        self.north["class"].extend(["lm-Widget", "lm-mod-hidden"])
        self.assertIn("hidden_hint", self.slot()["issues"])

    def test_style_sheets_are_out_of_scope(self):
        self.page.style.string = "pre { display: none }"
        self.assertEqual(self.first()["status"], "ok")

    def test_nested_annotation_and_text_normalization(self):
        self.saved[0]["text"] = ["  \u5317<", "&\r\n"]
        span = self.page.new_tag("span", style="visibility: hidden")
        span.string = "  \u5317<&\n"
        self.north.pre.clear()
        self.north.pre.append(span)
        self.assertEqual(self.slot()["issues"], ["hidden_hint"])
        self.assertEqual(self.slot()["markers"], ["visibility=hidden"])
        self.north.pre.string = "  \u5317<&"
        self.assertEqual(self.slot()["issues"], ["different"])

    def test_unsupported_mime_bundles_and_controls(self):
        self.saved[0] = {"output_type": "display_data", "metadata": {},
                         "data": {"text/html": "<b>42</b>", "text/plain": "Orders: 42\n"}}
        self.assertIn("unsupported_saved_output", self.slot()["issues"])
        self.saved[0] = {"output_type": "stream", "name": "stdout", "text": "\x1b[31mred"}
        self.assertIn("control_characters", self.slot()["issues"])
        self.saved[0]["text"] = "   "
        self.assertIn("empty_text", self.slot()["issues"])
        self.north.pre.string = "   "
        self.assertEqual(self.slot()["issues"], ["empty_text"])
        self.assertEqual(self.slot()["saved_problem"], "empty_text")
        self.assertEqual(self.slot()["html_problem"], "empty_text")

    def test_external_image_and_untrusted_markup(self):
        self.page.img["src"] = "https://example.invalid/chart.png"
        self.assertEqual(self.slot("weekly-chart")["issues"], ["non_embedded_png"])
        self.north.pre.append(self.page.new_tag("script"))
        self.assertIn("unsupported_html_output", self.slot()["issues"])

    def test_malformed_png(self):
        self.page.img["src"] = "data:image/png;base64,@@@@"
        self.assertEqual(self.slot("weekly-chart")["issues"], ["invalid_png"])
        png = base64.b64decode(self.nb["cells"][4]["outputs"][0]["data"]["image/png"])
        truncated = base64.b64encode(png[:16] + png[-12:]).decode()
        self.assertEqual(png_output(truncated).problem, "invalid_png")

    def test_png_metadata_change_is_a_byte_difference(self):
        source = self.page.img["src"]
        prefix, payload = source.split(",", 1)
        png = base64.b64decode(payload)
        content = b"tEXtComment\0different encoding"
        chunk = ((len(content) - 4).to_bytes(4, "big") + content
                 + binascii.crc32(content).to_bytes(4, "big"))
        altered = png[:-12] + chunk + png[-12:]
        self.page.img["src"] = prefix + "," + base64.b64encode(altered).decode("ascii")
        self.assertEqual(self.slot("weekly-chart")["issues"], ["different"])

    def test_duplicate_html_attribute_is_invalid(self):
        original = str(self.page)
        bad = original.replace('id="cell-id=north"', 'id="cell-id=north" id="cell-id=other"')
        with self.assertRaises(InputError):
            compare(json.dumps(self.nb).encode(), bad.encode())

    def test_wrapped_base64_and_rejected_srcset(self):
        image = self.page.img
        image["src"] = image["src"][:72] + "\n" + image["src"][72:]
        self.assertEqual(self.first("weekly-chart")["status"], "ok")
        image["srcset"] = "file:///unused.png 2x"
        self.assertIn("unsupported_html_output", self.slot("weekly-chart")["issues"])
