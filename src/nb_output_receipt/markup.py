"""Tokenize Lab HTML without building a tree of syntax-highlighted inputs."""

from collections import Counter
from html.parser import HTMLParser
from xml.etree.ElementTree import Element, TreeBuilder

from .saved import CELL_ID, InputError

# HTMLParser delivers a start event but no end event for these HTML elements.
_VOID = frozenset("area base br col embed hr img input link meta param source track wbr".split())
_OPTIONAL_END = frozenset(
    "p li dt dd rt rp optgroup option colgroup thead tbody tfoot tr td th".split()
)
_UNIQUE = {"id", "src", "class", "style", "data-mime-type", "aria-hidden"}


def classes(node: Element) -> set[str]:
    return set(node.get("class", "").split())


class LabMarkup(HTMLParser):
    """Keep document structure and output markup, counting IDs even in omitted input.

    HTMLParser handles quoting, comments, entities and script/style text. TreeBuilder
    only receives its events and never parses XML or resolves external resources.
    """

    def __init__(self):
        super().__init__()
        self.ids = Counter()
        self._builder = TreeBuilder()
        self._builder.start("document", {})
        self._tags = []
        self._input_depth = None
        self._output_depth = None

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if len(attributes) != len(attrs):
            names = Counter(name for name, _ in attrs)
            if any(names[key] > 1 for key in _UNIQUE):
                raise InputError("Duplicate structural HTML attribute.")
        anchor = attributes.get("id") or ""
        if anchor.startswith("cell-id=") and CELL_ID.fullmatch(anchor[8:]):
            self.ids[anchor[8:]] += 1

        self._tags.append(tag)
        if self._input_depth is None:
            # A bare HTML attribute has value None. Normalize it to the empty string.
            attrs = {k: v or "" for k, v in attributes.items()}
            node = self._builder.start(tag, attrs)
            if tag == "div" and self._output_depth is None:
                roles = classes(node)
                if "jp-Cell-outputWrapper" in roles:
                    self._output_depth = len(self._tags)
                elif "jp-Cell-inputWrapper" in roles:
                    self._input_depth = len(self._tags)
        if tag in _VOID:
            self._end()

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in _VOID:
            self._end()

    def handle_data(self, data):
        if self._output_depth is not None:
            self._builder.data(data)

    def _end(self):
        depth = len(self._tags)
        tag = self._tags.pop()
        if depth == self._input_depth:
            self._input_depth = None
        if depth == self._output_depth:
            self._output_depth = None
        if self._input_depth is None:
            self._builder.end(tag)

    def handle_endtag(self, tag):
        if tag in _VOID:
            return
        # Some Markdown and table renderers omit optional HTML end tags.
        while self._tags and self._tags[-1] != tag and self._tags[-1] in _OPTIONAL_END:
            self._end()
        if not self._tags or self._tags[-1] != tag:
            line, column = self.getpos()
            raise InputError(
                f"Unbalanced HTML at line {line}, column {column + 1}. "
                "Check that the Lab export is complete."
            )
        self._end()

    def parse(self, markup: str) -> Element:
        self.feed(markup)
        self.close()
        if self._tags:
            raise InputError("Incomplete HTML. Check for a truncated Lab export.")
        self._builder.end("document")
        return self._builder.close()
