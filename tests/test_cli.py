"""Exercise the installed command on local files from outside the source tree."""

import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from bs4 import BeautifulSoup

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
NOTEBOOK = EXAMPLES / "shop.ipynb"
MATCH = EXAMPLES / "match.html"
REVIEW = EXAMPLES / "review.html"


class InstalledCLI(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.cwd = Path(directory.name)
        self.program = shutil.which("nb-output-receipt")
        self.assertIsNotNone(self.program, "Install the package before testing.")

    def run_cli(self, *args, code=0):
        command = [self.program, *args]
        result = subprocess.run(command, cwd=self.cwd, text=True, encoding="utf-8",
                                capture_output=True, timeout=30)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout[:500])
        self.assertNotIn("Traceback", result.stderr)
        return result

    def receipt(self, *args, code=0):
        result = self.run_cli(*args, "--json", code=code)
        self.assertEqual(result.stderr, "")
        data = json.loads(result.stdout)
        self.assertEqual(data["schema_version"], 1)
        self.assertEqual(data["status"], ("ok", "review", "invalid")[code])
        return data


class CommandTests(InstalledCLI):
    def test_match_and_no_write(self):
        files = [NOTEBOOK, MATCH]
        before = [p.read_bytes() for p in files]
        result = self.receipt(*files)
        self.assertEqual(result["summary"], {"selected": 5, "ok": 5, "review": 0})
        self.assertEqual(result["notebook_sha256"], hashlib.sha256(before[0]).hexdigest())
        self.assertEqual(result["html_sha256"], hashlib.sha256(before[1]).hexdigest())
        self.assertEqual([p.read_bytes() for p in files], before)
        self.assertEqual(list(self.cwd.iterdir()), [])
        self.assertNotIn("Orders:", json.dumps(result))
        self.assertNotIn("iVBOR", json.dumps(result))
        data = json.loads(before[0])["cells"][4]["outputs"][0]["data"]["image/png"]
        digest = hashlib.sha256(base64.b64decode(data)).hexdigest()
        self.assertEqual(result["cells"][3]["outputs"][0]["html"]["sha256"], digest)

    def test_review_locates_two_swaps_one_difference_hidden_and_missing(self):
        data = self.receipt(NOTEBOOK, REVIEW, code=1)
        self.assertEqual(data["summary"]["review"], 5)
        north, south, rate, chart, late = [c["outputs"][0] for c in data["cells"]]
        self.assertEqual(north["same_digest_at"], {"cell_id": "south", "position": 1})
        self.assertEqual(south["same_digest_at"], {"cell_id": "north", "position": 1})
        self.assertEqual(rate["issues"], ["different"])
        self.assertNotIn("same_digest_at", rate)
        self.assertEqual(chart["issues"], ["hidden_hint"])
        self.assertEqual(chart["saved"], chart["html"])
        self.assertEqual(late["issues"], ["missing_output"])

    def test_human_report_and_help(self):
        self.assertIn("--tag", self.run_cli("--help").stdout)
        result = self.run_cli(NOTEBOOK, REVIEW, "--cell", "north", code=1)
        self.assertIn("cell 2  #cell-id=north", result.stdout)
        self.assertIn("same digest at #cell-id=south output 1", result.stdout)
        self.assertNotIn("Orders:", result.stdout)

    def test_selection_by_tag_and_id(self):
        late = self.receipt(NOTEBOOK, MATCH, "--tag", "internal")
        self.assertEqual([c["cell_id"] for c in late["cells"]], ["late"])
        selected = self.receipt(NOTEBOOK, MATCH, "--cell", "late", "--cell", "north")
        self.assertEqual([c["cell_number"] for c in selected["cells"]], [2, 6])
        missing = self.receipt(NOTEBOOK, MATCH, "--cell", "notes", code=1)
        self.assertEqual(missing["cells"][0]["issues"], ["missing_cell"])

    def test_selection_errors_never_pass(self):
        for args in (("--tag", "absent"), ("--cell", "unknown"), ("--cell", "intro")):
            with self.subTest(args=args):
                self.receipt(NOTEBOOK, MATCH, *args, code=2)
        self.run_cli(NOTEBOOK, MATCH, "--tag", "internal", "--cell", "late", code=2)

    def test_unreadable_and_wrong_format(self):
        self.receipt(NOTEBOOK, self.cwd / "missing", code=2)
        self.receipt(NOTEBOOK, self.cwd, code=2)
        self.receipt(MATCH, MATCH, code=2)
        classic = self.cwd / "classic.html"
        classic.write_text('<html><body><div id="notebook">Orders: 42</div></body></html>')
        self.receipt(NOTEBOOK, classic, code=2)

    def test_invalid_json_and_duplicate_keys_do_not_leak(self):
        path = self.cwd / "bad.ipynb"
        for raw in (b'{"private": "SENSITIVE", "private": null}', b'["SENSITIVE"', b'\xff'):
            path.write_bytes(raw)
            result = self.receipt(path, MATCH, code=2)
            self.assertNotIn("SENSITIVE", json.dumps(result))

    def test_invalid_notebook_ids_and_schema(self):
        path = self.cwd / "bad.ipynb"
        data = json.loads(NOTEBOOK.read_bytes())
        for key in [None, "bad id", "intro", "x" * 65]:
            doc = copy.deepcopy(data)
            if key is None:
                del doc["cells"][1]["id"]
            else:
                doc["cells"][1]["id"] = key
            path.write_text(json.dumps(doc))
            self.receipt(path, MATCH, code=2)
        data["cells"][2]["outputs"][0]["text"] = 42
        path.write_text(json.dumps(data))
        self.receipt(path, MATCH, code=2)


class ExportTests(InstalledCLI):
    """The optional test dependency is required for this integration suite."""

    def export(self, *flags):
        converter = shutil.which("jupyter-nbconvert")
        self.assertIsNotNone(converter, "Install the test extra for nbconvert.")
        notebook = json.loads(NOTEBOOK.read_bytes())
        notebook["cells"][1]["source"] = 'raise RuntimeError("Never execute this notebook")'
        notebook["cells"][1]["outputs"][0]["text"] = [" \u5317 & <N>\n", " 42  \n"]
        path = self.cwd / "sample.ipynb"
        path.write_text(json.dumps(notebook), encoding="utf-8")
        env = dict(os.environ, JUPYTER_NO_CONFIG="1", JUPYTER_CONFIG_DIR=str(self.cwd / "config"),
                   JUPYTER_DATA_DIR=str(self.cwd / "data"),
                   JUPYTER_RUNTIME_DIR=str(self.cwd / "runtime"),
                   IPYTHONDIR=str(self.cwd / "ipython"))
        result = subprocess.run(
            [converter, "--to", "html", "--template", "lab", "--ExecutePreprocessor.enabled=False",
             *flags, path], cwd=self.cwd, env=env, capture_output=True, text=True, timeout=45,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return path, path.with_suffix(".html")

    def test_unmodified_lab_export(self):
        files = self.export()
        self.assertEqual(self.receipt(*files)["summary"]["ok"], 5)

    def test_real_tag_removal_leaves_cell(self):
        files = self.export("--no-input", "--TagRemovePreprocessor.enabled=True",
                            "--TagRemovePreprocessor.remove_all_outputs_tags=internal")
        data = self.receipt(*files, code=1)
        self.assertEqual(data["summary"]["review"], 1)
        self.assertEqual(data["cells"][-1]["issues"], [])
        self.assertEqual(data["cells"][-1]["outputs"][0]["issues"], ["missing_output"])

    def test_real_cell_removal(self):
        files = self.export("--TagRemovePreprocessor.enabled=True",
                            "--TagRemovePreprocessor.remove_cell_tags=internal")
        data = self.receipt(*files, code=1)
        self.assertEqual(data["cells"][-1]["issues"], ["missing_cell"])

    def test_edited_real_export(self):
        source, path = self.export("--no-input")
        page = BeautifulSoup(path.read_text(encoding="utf-8"), "html.parser")
        page.find(id="cell-id=weekly-chart").img["style"] = "display: none !important"
        page.find(id="cell-id=fill-rate").pre.string = "0.42"
        path.write_text(str(page), encoding="utf-8")
        data = self.receipt(source, path, code=1)
        self.assertEqual(data["summary"]["review"], 2)
        self.assertEqual(data["cells"][2]["outputs"][0]["issues"], ["different"])
        self.assertEqual(data["cells"][3]["outputs"][0]["markers"], ["display=none"])
