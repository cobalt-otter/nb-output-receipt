"""Command line interface. No report contents are echoed on input errors."""

import argparse
from contextlib import suppress
import json
import stat
import sys
from pathlib import Path

from .saved import InputError, SelectionError, notebook


def _read(path: Path, kind: str) -> bytes:
    try:
        mode = path.stat().st_mode
        if stat.S_ISDIR(mode):
            raise InputError(f"The {kind} path is a directory. Supply a file.")
        if not stat.S_ISREG(mode):
            raise InputError(f"Expected a local regular file for the {kind}.")
        raw = path.read_bytes()
    except (FileNotFoundError, NotADirectoryError) as exc:
        raise InputError(f"The {kind} file was not found. Check the path.") from exc
    except PermissionError as exc:
        raise InputError(f"Cannot read the {kind}. Check file permissions.") from exc
    except OSError as exc:
        raise InputError(f"Cannot read the {kind}. Check the local file.") from exc
    if not raw:
        raise InputError(f"The {kind} file is empty. Check that the file is complete.")
    return raw


def _list_cells(raw: bytes):
    found = False
    for number, cell in enumerate(notebook(raw), 1):
        if cell["cell_type"] != "code":
            continue
        found = True
        count = len(cell["outputs"])
        label = "output" if count == 1 else "outputs"
        tag = "  [receipt]" if "receipt" in cell["metadata"].get("tags", []) else ""
        print(f"cell {number}  --cell={cell['id']}  {count} {label}{tag}")
    if not found:
        raise InputError("The notebook contains no code cells to compare.")


def _short(value):
    if not value:
        return "-"
    return f"{value['mime']} {value['sha256'][:12]}"


def _print_report(report):
    for cell in report["cells"]:
        title = f"{cell['status'].upper():6}  cell {cell['cell_number']}  #cell-id={cell['cell_id']}"
        print(title, *cell["issues"])
        for slot in cell["outputs"]:
            if not slot["issues"]:
                continue
            print(f"        output {slot['position']}  {', '.join(slot['issues'])}")
            print(f"          saved {_short(slot['saved'])}   html {_short(slot['html'])}")
            if slot.get("markers"):
                print("          markers  " + ", ".join(slot["markers"]))
            match = slot.get("same_digest_at")
            if match:
                print(f"          same digest at #cell-id={match['cell_id']} output {match['position']}")
    counts = report["summary"]
    print(f"{counts['selected']} selected, {counts['ok']} OK, {counts['review']} for review.")
    print("Static output check only. Execution, freshness and browser visibility are unverified.")


def _run(argv):
    parser = argparse.ArgumentParser(
        prog="nb-output-receipt", allow_abbrev=False,
        usage=("%(prog)s notebook report [--tag TAG | --cell ID] [--json]\n"
               "       %(prog)s --list-cells notebook"),
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description="Compare saved outputs with local nbconvert Lab HTML without running the notebook.",
        epilog="""Try both steps from the source directory.
  nb-output-receipt --list-cells examples/shop.ipynb
  nb-output-receipt examples/shop.ipynb examples/match.html --cell=north

Copy a --cell option from the list to check that cell.
Exit 0 = match or list, 1 = review, 2 = invalid input,
120 = closed output pipe, 130 = interrupted.""",
    )
    parser.add_argument("notebook", type=Path, help="local nbformat 4.5 .ipynb")
    parser.add_argument("report", type=Path, nargs="?", help="local nbconvert Lab HTML")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--tag", default="receipt", help="select by exact notebook tag (default: receipt)")
    group.add_argument("--cell", metavar="ID", action="append",
                       help="select this notebook cell ID instead of tags (repeatable)")
    group.add_argument("--list-cells", action="store_true",
                       help="list code cell IDs, output counts and [receipt] tags without a report")
    parser.add_argument("--json", action="store_true", help="emit JSON with full SHA-256 digests")
    if not argv:
        parser.print_help(sys.stderr)
        return 2
    args = parser.parse_intermixed_args(argv)
    if args.list_cells:
        if args.report is not None or args.json:
            parser.error("--list-cells takes only a notebook, without a report or --json")
    elif args.report is None:
        parser.error("supply an HTML report to compare, or use --list-cells with a notebook")
    try:
        raw = _read(args.notebook, "notebook")
        if args.list_cells:
            _list_cells(raw)
            return 0
        from .check import compare
        report = compare(raw, _read(args.report, "HTML report"), tag=args.tag, ids=args.cell)
    except (ValueError, RecursionError, AssertionError) as exc:
        message = str(exc) if isinstance(exc, InputError) else "Malformed or deeply nested input."
        if isinstance(exc, SelectionError):
            message += " Run nb-output-receipt --list-cells NOTEBOOK and retry with --cell=ID."
        if args.json:
            print(json.dumps({"schema_version": 1, "status": "invalid", "error": message}))
        else:
            print(f"error: {message}", file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        _print_report(report)
    return int(report["status"] == "review")


def main(argv=None):
    try:
        code = _run(sys.argv[1:] if argv is None else argv)
        sys.stdout.flush()
        return code
    except KeyboardInterrupt:
        print("Interrupted. Discard any partial output.", file=sys.stderr)
        return 130
    except BrokenPipeError:
        if argv is None:
            # Avoid flushing the failed pipe again at interpreter shutdown.
            with suppress(BrokenPipeError):
                sys.stdout.close()
        print("Output pipe closed. Discard any partial output.", file=sys.stderr)
        return 120
