"""Pair by ID and output position, using other matches only as evidence."""

from collections import Counter, defaultdict
from dataclasses import asdict
from hashlib import sha256
from itertools import zip_longest

from .lab import LabCell, lab_document
from .saved import Output, notebook, saved_output, selected_ids


def _digest(output: Output | None):
    return asdict(output.value) if output and output.value else None


def _compare_slot(position, saved, rendered, lookups):
    issues = []
    result = {"position": position, "saved": _digest(saved), "html": _digest(rendered),
              "issues": issues}
    if saved is None:
        issues.append("extra_output")
    elif saved.problem:
        result["saved_problem"] = saved.problem
        issues.append(saved.problem)
    if rendered is None:
        issues.append("missing_output")
    else:
        if rendered.problem:
            result["html_problem"] = rendered.problem
            if rendered.problem not in issues:
                issues.append(rendered.problem)
        if rendered.markers:
            result["markers"] = list(rendered.markers)
            if "aria-hidden" in rendered.markers:
                issues.append("aria_hidden")
            if any(m != "aria-hidden" for m in rendered.markers):
                issues.append("hidden_hint")
    if saved and saved.value and (not rendered or saved.value != rendered.value):
        if rendered and rendered.value:
            issues.append("different")
        lookups[saved.value] = result
    return result


def _add_location_hints(lookups, cells, saved, report):
    """Only mismatches need a global search. Never hint for a repeated value."""
    counts = Counter()
    for cell in cells:
        if cell["cell_type"] != "code":
            continue
        outputs = saved.get(cell["id"])
        if outputs is None:
            outputs = map(saved_output, cell["outputs"])
        counts.update(o.value for o in outputs if o.value in lookups)
    positions = defaultdict(list)
    for key, cell in report.items():
        for position, item in enumerate(cell.outputs, 1):
            if counts[item.value] == 1:
                positions[item.value].append({"cell_id": key, "position": position})
    for value, hits in positions.items():
        if len(hits) == 1:
            lookups[value]["same_digest_at"] = hits[0]


def compare(ipynb: bytes, html: bytes, tag="receipt", ids=None) -> dict:
    cells = notebook(ipynb)
    selected = selected_ids(cells, tag, ids)
    report = lab_document(html)
    saved = {}
    lookups = {}
    results = []
    for number, cell in enumerate(cells, 1):
        key = cell["id"]
        if key not in selected:
            continue
        saved[key] = [saved_output(o) for o in cell["outputs"]]
        lab = report.get(key, LabCell(problem="missing_cell"))
        issues = [lab.problem] if lab.problem else []
        if not saved[key]:
            issues.append("no_saved_output")
        slots = []
        if lab.problem in (None, "missing_cell"):
            for index, (before, after) in enumerate(zip_longest(saved[key], lab.outputs), 1):
                slots.append(_compare_slot(index, before, after, lookups))
        status = "review" if issues or any(s["issues"] for s in slots) else "ok"
        results.append({"cell_id": key, "cell_number": number, "status": status,
                        "issues": issues, "outputs": slots})
    if lookups:
        _add_location_hints(lookups, cells, saved, report)
    review = sum(r["status"] == "review" for r in results)
    return {
        "schema_version": 1,
        "status": "review" if review else "ok",
        "notebook_sha256": sha256(ipynb).hexdigest(),
        "html_sha256": sha256(html).hexdigest(),
        "summary": {"selected": len(results), "review": review, "ok": len(results) - review},
        "cells": results,
    }
