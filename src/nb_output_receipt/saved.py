"""Strict notebook input, selection and comparable fingerprints."""

import base64
import binascii
import json
import re
from dataclasses import dataclass
from hashlib import sha256

CELL_ID = re.compile(r"[a-zA-Z0-9_-]{1,64}")


class InputError(ValueError):
    """A safe message that can be printed without echoing either document."""


class SelectionError(InputError):
    """The notebook is valid but the requested cells cannot be selected."""


def decode_document(raw: bytes, label: str) -> str:
    try:
        return raw.decode("utf-8").removeprefix("\ufeff")
    except UnicodeDecodeError as exc:
        raise InputError(
            f"Invalid UTF-8 in {label} at byte {exc.start + 1}. Check the file encoding."
        ) from exc


@dataclass(frozen=True)
class Fingerprint:
    mime: str
    sha256: str


@dataclass(frozen=True)
class Output:
    value: Fingerprint | None = None
    problem: str | None = None
    markers: tuple[str, ...] = ()


def text_output(text: str) -> Output:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    if not text.strip():
        return Output(problem="empty_text")
    if re.search(r"[\x00-\x08\x0b-\x0c\x0e-\x1f\x7f]", text):
        return Output(problem="control_characters")
    return Output(Fingerprint("text/plain", sha256(text.encode("utf-8")).hexdigest()))


def _png_envelope(data: bytes) -> bool:
    """Check chunk bounds and CRCs without decoding pixels or inflating data."""
    if not data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"):
        return False
    view = memoryview(data)
    offset = 8
    has_data = False
    while offset + 12 <= len(data):
        size = int.from_bytes(view[offset:offset + 4], "big")
        kind = data[offset + 4:offset + 8]
        end = offset + 8 + size
        if end + 4 > len(data):
            return False
        crc = int.from_bytes(view[end:end + 4], "big")
        if binascii.crc32(view[offset + 4:end]) != crc:
            return False
        if kind == b"IEND":
            return has_data and size == 0 and end + 4 == len(data)
        if kind == b"IDAT" and size:
            has_data = True
        offset = end + 4
    return False


def png_output(encoded: str) -> Output:
    try:
        compact = encoded.encode("ascii").translate(None, b" \t\r\n\f")
        data = base64.b64decode(compact, validate=True)
    except (ValueError, binascii.Error):
        return Output(problem="invalid_png")
    if not _png_envelope(data):
        return Output(problem="invalid_png")
    return Output(Fingerprint("image/png", sha256(data).hexdigest()))


def _joined(value: str | list[str]) -> str:
    return value if isinstance(value, str) else "".join(value)


def saved_output(output: dict) -> Output:
    kind = output["output_type"]
    if kind == "stream" and output["name"] == "stdout":
        return text_output(_joined(output["text"]))
    if kind in ("display_data", "execute_result"):
        data = output["data"]
        if data.keys() == {"text/plain"}:
            return text_output(_joined(data["text/plain"]))
        if "image/png" in data and data.keys() <= {"image/png", "text/plain"}:
            return png_output(_joined(data["image/png"]))
    return Output(problem="unsupported_saved_output")


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise InputError("Duplicate JSON key in notebook.")
        result[key] = value
    return result


def _invalid_number(_):
    raise InputError("Non-finite JSON number in notebook.")


def _schema_location(error) -> str:
    # Arbitrary metadata keys and error messages may contain private text.
    path = list(error.absolute_path)
    if len(path) < 2 or path[0] != "cells" or not isinstance(path[1], int):
        return ""
    location = f" at cell {path[1] + 1}"
    if len(path) >= 4 and path[2] == "outputs" and isinstance(path[3], int):
        location += f", output {path[3] + 1}"
    return location


def notebook(raw: bytes) -> list[dict]:
    try:
        doc = json.loads(decode_document(raw, "notebook"), object_pairs_hook=_unique_object,
                         parse_constant=_invalid_number)
    except json.JSONDecodeError as exc:
        raise InputError(
            f"Invalid notebook JSON at line {exc.lineno}, column {exc.colno}. "
            "Check the file for incomplete or damaged JSON."
        ) from exc
    if (not isinstance(doc, dict) or doc.get("nbformat") != 4
            or doc.get("nbformat_minor") != 5 or not isinstance(doc.get("cells"), list)):
        raise InputError("Expected an nbformat 4.5 notebook with cell IDs.")

    # Check before using nbformat. Some readers generate or repair IDs in memory.
    seen = set()
    for number, cell in enumerate(doc["cells"], 1):
        key = cell.get("id") if isinstance(cell, dict) else None
        if not isinstance(key, str) or not CELL_ID.fullmatch(key):
            raise InputError(f"Missing or invalid notebook ID at cell {number}.")
        if key in seen:
            raise InputError(f"Duplicate notebook ID at cell {number}.")
        seen.add(key)
    # The first-run guide and file diagnostics do not need the schema machinery.
    import nbformat

    try:
        nbformat.validate(doc)
    except nbformat.ValidationError as exc:
        raise InputError(
            f"Notebook does not satisfy the nbformat 4.5 schema{_schema_location(exc)}."
        ) from exc
    except (AttributeError, KeyError, TypeError) as exc:
        raise InputError("Notebook does not satisfy the nbformat 4.5 schema.") from exc
    return doc["cells"]


def selected_ids(cells: list[dict], tag: str, ids: list[str] | None) -> set[str]:
    if ids is None:
        selected = {c["id"] for c in cells if tag in c["metadata"].get("tags", [])}
        if not selected:
            if tag == "receipt":
                raise SelectionError("No cells have the default 'receipt' tag.")
            raise SelectionError("No cells have the requested tag.")
    else:
        selected = set(ids)
        if not selected:
            raise SelectionError("Select at least one cell.")
        if not selected <= {c["id"] for c in cells}:
            raise SelectionError("A requested --cell ID is absent from the notebook.")
    if any(c["id"] in selected and c["cell_type"] != "code" for c in cells):
        raise SelectionError("Selection includes a non-code cell.")
    return selected
