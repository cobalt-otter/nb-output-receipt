"""Read only the output subtree of a directly anchored Lab code cell."""

from collections.abc import Mapping
from dataclasses import dataclass, replace

from xml.etree.ElementTree import Element

import tinycss2

from .markup import LabMarkup, classes
from .saved import InputError, Output, decode_document, png_output, text_output


@dataclass(frozen=True)
class LabCell:
    outputs: tuple[Output, ...] = ()
    problem: str | None = None


def _inline_markers(style: str):
    # Only consider simple declarations in the style attribute, never fetch URLs.
    winners = {}
    for declaration in tinycss2.parse_blocks_contents(style, skip_comments=True):
        if declaration.type != "declaration":
            continue
        # An empty template value cannot override an earlier declaration.
        # tinycss2 already separates !important and skips comments.
        if not any(token.type != "whitespace" for token in declaration.value):
            continue
        name = declaration.lower_name
        if name in winners and winners[name].important and not declaration.important:
            continue
        winners[name] = declaration
    for name, declaration in winners.items():
        tokens = [t for t in declaration.value if t.type != "whitespace"]
        if len(tokens) != 1:
            continue
        token = tokens[0]
        if token.type == "ident" and (name, token.lower_value) in {
            ("display", "none"), ("visibility", "hidden"),
            ("visibility", "collapse"), ("content-visibility", "hidden"),
        }:
            yield f"{name}={token.lower_value}"
        if name == "opacity" and token.type in ("number", "percentage") and token.value <= 0:
            yield "opacity=0"


def _markers(tags) -> tuple[str, ...]:
    found = set()
    for tag in tags:
        if {"lm-Widget", "lm-mod-hidden"} <= classes(tag):
            found.add("lm-mod-hidden")
        if "hidden" in tag.attrib:
            found.add("hidden")
        if tag.get("aria-hidden", "").strip().lower() == "true":
            found.add("aria-hidden")
        if tag.get("style"):
            found.update(_inline_markers(tag.get("style")))
    return tuple(sorted(found))


def _extra_text(parent: Element) -> bool:
    return bool((parent.text or "").strip() or any((c.tail or "").strip() for c in parent))


def _payload(node: Element) -> Output:
    roles = classes(node)
    mime = node.get("data-mime-type")
    if len(node) != 1 or _extra_text(node) or {"jp-RenderedImage", "jp-RenderedText"} <= roles:
        return Output(problem="unsupported_html_output")
    child = node[0]
    if "jp-RenderedText" in roles and mime == "text/plain":
        if child.tag == "pre" and all(t.tag == "span" for t in child.iter() if t is not child):
            return text_output("".join(child.itertext()))
    if "jp-RenderedImage" in roles and mime in (None, "image/png"):
        if child.tag == "img" and "srcset" not in child.attrib:
            prefix = "data:image/png;base64,"
            source = child.get("src", "")
            if source[:len(prefix)].lower() == prefix:
                return png_output(source[len(prefix):])
            return Output(problem="non_embedded_png")
    return Output(problem="unsupported_html_output")


_WRAPPER = "jp-Cell-outputWrapper"
_AREA = "jp-OutputArea"
_BLOCK = "jp-OutputArea-child"
_RENDERED = "jp-OutputArea-output"
_PROMPT = "jp-OutputArea-prompt"
_COLLAPSER = "jp-Cell-outputCollapser"
_OUTPUT_ROLES = {_WRAPPER, _AREA, _BLOCK, _RENDERED, _PROMPT, _COLLAPSER}
_INVALID = LabCell(problem="invalid_output_structure")


def _blocks(parent: Element, expected: str, optional: str | None = None):
    """Reject ambiguous roles, duplicate decorations and unexpected output markup."""
    if _extra_text(parent):
        return None
    result = []
    for child in parent:
        roles = classes(child) & _OUTPUT_ROLES
        if child.tag != "div":
            return None
        if roles == {expected}:
            result.append(child)
        elif optional and roles == {optional}:
            optional = None
        else:
            return None
    return result


def _read_cell(cell: Element, ancestors: tuple[Element, ...]) -> LabCell:
    wrappers = [c for c in cell if _WRAPPER in classes(c)]
    # Count roles across the entire cell, so stray or nested output blocks cannot
    # be hidden by a single valid wrapper.
    structural = [c for c in cell.iter() if classes(c) & {_WRAPPER, _AREA, _BLOCK, _RENDERED}]
    if not structural:
        return LabCell()
    if len(wrappers) != 1 or wrappers[0].tag != "div":
        return _INVALID
    wrapper = wrappers[0]
    if classes(wrapper) & _OUTPUT_ROLES != {_WRAPPER}:
        return _INVALID
    areas = _blocks(wrapper, _AREA, _COLLAPSER)
    if not areas or len(areas) != 1:
        return _INVALID
    area = areas[0]
    blocks = _blocks(area, _BLOCK)
    if blocks is None or len(structural) != 2 + 2 * len(blocks):
        return _INVALID
    outputs = []
    for block in blocks:
        rendered = _blocks(block, _RENDERED, _PROMPT)
        if not rendered or len(rendered) != 1:
            return _INVALID
        node = rendered[0]
        markers = _markers((*ancestors, cell, wrapper, area, block, *node.iter()))
        outputs.append(replace(_payload(node), markers=markers))
    return LabCell(tuple(outputs))


class LabDocument(Mapping):
    """Index anchors up front. Decode outputs only when the comparison needs them."""

    def __init__(self, root, counts):
        bodies = list(root.iter("body"))
        if len(bodies) != 1 or "jp-Notebook" not in classes(bodies[0]):
            raise InputError("Expected nbconvert Lab HTML with a jp-Notebook body.")
        body = bodies[0]
        mains = body.findall("main")
        if len(mains) != 1:
            raise InputError("Expected a single Lab main element.")
        main = mains[0]
        self._ancestors = (*root.findall("html"), body, main)
        self._counts = counts
        self._cells = {}
        self._cache = {}
        for node in main.findall("div"):
            if "jp-Cell" in classes(node) and node.get("id", "").startswith("cell-id="):
                key = node.get("id")[8:]
                if key in counts:
                    self._cells[key] = node
        if not self._cells:
            raise InputError("No stable Lab cell-id anchors found.")

    def __len__(self):
        return len(self._counts)

    def __iter__(self):
        return iter(self._counts)

    def __getitem__(self, key):
        if key not in self._counts:
            raise KeyError(key)
        if key not in self._cache:
            cell = self._cells.get(key)
            roles = classes(cell) if cell is not None else set()
            if self._counts[key] != 1:
                result = LabCell(problem="ambiguous_anchor")
            elif "jp-CodeCell" not in roles or roles & {"jp-MarkdownCell", "jp-RawCell"}:
                result = LabCell(problem="invalid_anchor")
            else:
                result = _read_cell(cell, self._ancestors)
            self._cache[key] = result
        return self._cache[key]


def lab_document(raw: bytes) -> LabDocument:
    parser = LabMarkup()
    root = parser.parse(decode_document(raw, "HTML"))
    return LabDocument(root, parser.ids)
