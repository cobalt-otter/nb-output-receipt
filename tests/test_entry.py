"""First use, selection recovery and interruptions at the command line."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest
from unittest.mock import patch

from nb_output_receipt.cli import main
from test_cli import EXAMPLES, InstalledCLI, MATCH, NOTEBOOK


class EntryTests(InstalledCLI):
    def test_no_arguments_show_how_to_find_and_use_ids(self):
        result = self.run_cli(code=2)
        self.assertEqual(result.stdout, "")
        commands = [line.split()[1:] for line in result.stderr.splitlines()
                    if line.strip().startswith("nb-output-receipt ") and ".ipynb" in line]
        self.assertEqual(len(commands), 2)
        shutil.copytree(EXAMPLES, self.cwd / "examples")
        listing = self.run_cli(*commands[0]).stdout
        option = next(arg for arg in commands[1] if arg.startswith("--cell="))
        self.assertIn(option, listing)
        self.assertEqual(self.receipt(*commands[1])["summary"]["selected"], 1)

    def test_list_code_cells_marks_default_selection_and_omits_contents(self):
        doc = json.loads(NOTEBOOK.read_bytes())
        doc["cells"][-1]["outputs"] = []
        path = self.cwd / "shop.ipynb"
        path.write_text(json.dumps(doc))
        result = self.run_cli("--list-cells", path)
        self.assertEqual(result.stderr, "")
        rows = [row for row in result.stdout.splitlines() if "--cell=" in row]
        self.assertEqual(len(rows), 6)
        self.assertIn("cell 2 ", rows[0])
        self.assertIn("--cell=north", rows[0])
        self.assertIn("1 output", rows[0])
        self.assertIn("receipt", rows[0])
        self.assertIn("--cell=notes", rows[-1])
        self.assertIn("0 outputs", rows[-1])
        self.assertNotIn("receipt", rows[-1])
        for private in ("intro", "Orders:", "print(", "internal", "iVBOR"):
            self.assertNotIn(private, result.stdout)

    def test_missing_tag_recovery_without_editing_notebook(self):
        doc = json.loads(NOTEBOOK.read_bytes())
        doc["cells"][1]["id"] = "-north"
        for cell in doc["cells"]:
            cell["metadata"]["tags"] = ["PRIVATE"]
        path = self.cwd / "untagged.ipynb"
        path.write_text(json.dumps(doc))
        page = self.cwd / "match.html"
        page.write_bytes(MATCH.read_bytes().replace(b"cell-id=north", b"cell-id=-north"))
        before = [p.read_bytes() for p in (path, page)]
        self.assertIn("--list-cells", self.run_cli(path, page, code=2).stderr)
        error = self.receipt(path, page, "--cell", "PRIVATE-ID", code=2)["error"]
        self.assertIn("--list-cells", error)
        self.assertNotIn("PRIVATE", error)
        listing = self.run_cli("--list-cells", path).stdout
        self.assertNotIn("PRIVATE", listing)
        option = next(word for word in listing.split() if word.startswith("--cell="))
        self.assertEqual(option, "--cell=-north")
        self.assertEqual(self.receipt(path, page, option)["summary"]["selected"], 1)
        self.assertEqual([p.read_bytes() for p in (path, page)], before)

    def test_list_cannot_silently_replace_a_comparison(self):
        self.run_cli("--list-cells", NOTEBOOK)
        for args in ((MATCH,), ("--tag", "receipt"), ("--cell", "north"), ("--json",)):
            with self.subTest(args=args):
                self.assertEqual(self.run_cli("--list-cells", NOTEBOOK, *args, code=2).stdout, "")

    def test_notebook_with_no_code_cells_explains_empty_list(self):
        doc = json.loads(NOTEBOOK.read_bytes())
        doc["cells"] = doc["cells"][:1]
        path = self.cwd / "markdown.ipynb"
        path.write_text(json.dumps(doc))
        result = self.run_cli("--list-cells", path, code=2)
        self.assertEqual(result.stdout, "")
        self.assertIn("no code cells", result.stderr.lower())

    def test_file_errors_distinguish_path_problems_without_paths_or_contents(self):
        missing = self.cwd / "PRIVATE-missing"
        directory = self.cwd / "PRIVATE-directory"
        directory.mkdir()
        empty = self.cwd / "PRIVATE-empty"
        empty.write_bytes(b"")
        for book, page, side, problem in (
            (missing, MATCH, "notebook", "not found"),
            (NOTEBOOK, directory, "html report", "directory"),
            (NOTEBOOK, empty, "html report", "empty"),
        ):
            with self.subTest(side=side, problem=problem):
                error = self.receipt(book, page, code=2)["error"]
                self.assertIn(side, error.lower())
                self.assertIn(problem, error.lower())
                self.assertNotIn("PRIVATE", error)

    def test_interrupt_while_reading_does_not_emit_a_receipt(self):
        out, err = StringIO(), StringIO()
        with patch.object(Path, "read_bytes", side_effect=KeyboardInterrupt):
            with redirect_stdout(out), redirect_stderr(err):
                status = main([str(NOTEBOOK), str(MATCH), "--json"])
        self.assertEqual(status, 130)
        self.assertEqual(out.getvalue(), "")
        self.assertIn("interrupt", err.getvalue().lower())
        self.assertNotIn("Traceback", err.getvalue())

    @unittest.skipUnless(os.name == "posix", "POSIX closed pipe")
    def test_closed_output_pipe_reports_an_incomplete_write(self):
        read_fd, write_fd = os.pipe()
        os.close(read_fd)
        with os.fdopen(write_fd, "wb") as output:
            result = subprocess.run([self.program, NOTEBOOK, MATCH, "--json"], cwd=self.cwd,
                                    stdout=output, stderr=subprocess.PIPE, text=True, timeout=30)
        self.assertEqual(result.returncode, 120)
        self.assertIn("pipe", result.stderr.lower())
        self.assertNotIn("BrokenPipeError", result.stderr)
        self.assertNotIn("Traceback", result.stderr)
