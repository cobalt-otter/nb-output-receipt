"""Point to the bad location without printing arbitrary input or schema keys."""

import json
from pathlib import Path
import unittest

from nb_output_receipt import saved
from nb_output_receipt.lab import lab_document

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"


class DiagnosticsTests(unittest.TestCase):
    def test_invalid_json_reports_line_and_column(self):
        with self.assertRaisesRegex(saved.InputError, "line 3, column 1") as caught:
            saved.notebook(b'{\n "SENSITIVE": [\n')
        self.assertNotIn("SENSITIVE", str(caught.exception))

    def test_invalid_utf8_reports_file_byte_including_bom(self):
        for parser, label in ((saved.notebook, "notebook"), (lab_document, "HTML")):
            for bom in (b"", b"\xef\xbb\xbf"):
                with self.subTest(parser=label, bom=bool(bom)):
                    prefix = bom + b"SENSITIVE"
                    with self.assertRaises(saved.InputError) as caught:
                        parser(prefix + b"\xff")
                    message = str(caught.exception)
                    self.assertIn(label, message)
                    self.assertIn(f"byte {len(prefix) + 1}", message)
                    self.assertNotIn("SENSITIVE", message)

    def test_schema_error_has_cell_and_output_number(self):
        data = json.loads((EXAMPLES / "shop.ipynb").read_bytes())
        data["cells"][4]["outputs"][0]["data"]["image/png"] = {"SENSITIVE": 4}
        with self.assertRaisesRegex(saved.InputError, "cell 5, output 1") as caught:
            saved.notebook(json.dumps(data).encode())
        self.assertNotIn("SENSITIVE", str(caught.exception))

    def test_selection_errors_have_a_distinct_type(self):
        cells = saved.notebook((EXAMPLES / "shop.ipynb").read_bytes())
        for ids in (None, [], ["SENSITIVE"], ["intro"]):
            with self.subTest(ids=ids):
                with self.assertRaises(saved.InputError) as caught:
                    saved.selected_ids(cells, "absent", ids)
                self.assertEqual(type(caught.exception).__name__, "SelectionError")
                self.assertNotIn("SENSITIVE", str(caught.exception))
