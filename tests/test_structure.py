"""Regression checks for incomplete reports and selective comparisons."""

import base64
from pathlib import Path
import unittest
from unittest.mock import patch

from nb_output_receipt.check import compare
from nb_output_receipt.saved import InputError

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
BOOK = (EXAMPLES / "shop.ipynb").read_bytes()
HTML = (EXAMPLES / "match.html").read_bytes()


class ReportStructureTests(unittest.TestCase):
    def test_incomplete_report_cannot_confirm_a_complete_looking_value(self):
        for end in (b"</pre>", b"</main>"):
            with self.subTest(stop_before=end), self.assertRaisesRegex(InputError, "ncomplete"):
                compare(BOOK, HTML.split(end, 1)[0], ids=["north"])

    def test_missing_pre_close_rejected_even_when_a_later_cell_is_intact(self):
        with self.assertRaisesRegex(InputError, "HTML"):
            compare(BOOK, HTML.replace(b"</pre>", b"", 1), ids=["north"])

    def test_markup_in_script_and_comment_is_not_an_anchor(self):
        fake = b'<div id="cell-id=north"></div>'
        page = HTML.replace(b"<main>", b"<main><!--" + fake + b"--><script>" + fake + b"</script>")
        self.assertEqual(compare(BOOK, page, ids=["north"])["status"], "ok")

    def test_duplicate_id_in_unselected_cell_input_is_still_ambiguous(self):
        extra = b'<div class="jp-Cell-inputWrapper"><pre><span id="cell-id=north">n</span></pre></div>'
        page = HTML.replace(b"<h2>South</h2>", extra)
        result = compare(BOOK, page, ids=["north"])
        self.assertEqual(result["cells"][0]["issues"], ["ambiguous_anchor"])

    def test_no_decoding_unselected_png_on_a_match(self):
        with patch("nb_output_receipt.saved.base64.b64decode", wraps=base64.b64decode) as decode:
            self.assertEqual(compare(BOOK, HTML, ids=["north"])["status"], "ok")
            decode.assert_not_called()

    def test_find_unique_value_in_an_unselected_cell_when_anchor_missing(self):
        page = HTML.replace(b'cell-id=north', b'cell-id=new-north')
        result = compare(BOOK, page, ids=["north"])
        self.assertEqual(result["cells"][0]["issues"], ["missing_cell"])
        self.assertEqual(result["cells"][0]["outputs"][0]["same_digest_at"],
                         {"cell_id": "new-north", "position": 1})

    def test_whitespace_only_text_and_malformed_output_are_distinct(self):
        page = HTML.replace(b"Orders: 42", b"  ", 1)
        slot = compare(BOOK, page, ids=["north"])["cells"][0]["outputs"][0]
        self.assertEqual(slot["issues"], ["empty_text"])
        self.assertNotIn("same_digest_at", slot)
