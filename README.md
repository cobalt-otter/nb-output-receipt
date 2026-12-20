# nb-output-receipt

[中文快速开始](README.zh-CN.md) · [Prior work and format choice](PRIOR_ART.md) · [MITNC-1.0](LICENSE)

Check selected saved outputs in a local `.ipynb` against **the HTML file that was delivered**. Useful when a number changed after export, an export filter dropped a result, or a chart landed under another cell. Only nbconvert **Lab HTML** is supported.

No kernel, browser, conversion, network request or file modification is needed for a check. Keep a copy of the delivered HTML before regenerating anything.

## Quick start

Use Python 3.10+ in a virtual environment. From the source directory, run the following commands.

```sh
python -m pip install .
nb-output-receipt --list-cells examples/shop.ipynb
nb-output-receipt examples/shop.ipynb examples/match.html
nb-output-receipt examples/shop.ipynb examples/review.html
```

Start with `--list-cells`. It only needs the notebook. Each line shows the cell number, a reusable selector and the saved output count. A `[receipt]` mark indicates default selection. Source and output contents stay out of the listing.

```text
cell 2  --cell=north  1 output  [receipt]
```

If there are no tags, copy `--cell=north` into the comparison command. The equals sign also works for IDs beginning with a dash. Listing takes no report, selection options or `--json`.

The first check returns 0 with five matches. The second deliberately returns 1. The north and south totals appear under each other's IDs, the fill rate differs, the chart has a hidden wrapper, and the late count is absent. These are synthetic, compact examples. The integration tests also use complete nbconvert exports.

To check an existing report without changing either file, name one or more code cell IDs.

```sh
nb-output-receipt examples/shop.ipynb examples/review.html --cell north --cell south
nb-output-receipt examples/shop.ipynb examples/match.html --tag internal --json
```

For repeated checks, add the tag `receipt` to the key code cells in the notebook using its tag editor. To use a different exact tag, supply `--tag NAME`. Repeated `--cell ID` options replace tag selection. **All outputs of each selected cell** are checked in order. Selection comes from the notebook or command line. The report needs the matching cell IDs, even if its tags have changed.

An offline install needs a local wheel directory containing setuptools and the dependencies, for example `python -m pip install --no-index --find-links=/path/to/wheels .`. A normal install may access a package index. The checker itself works offline.

## Read the result

For example, the first finding in the review fixture is

```text
REVIEW  cell 2  #cell-id=north
        output 1  different
          saved text/plain 294255585323   html text/plain ff72e684b45e
          same digest at #cell-id=south output 1
```

Cell numbers include Markdown and start at 1. Output positions also start at 1. Search the delivered HTML for the exact ID, such as `id="cell-id=north"`. A location hint is shown only if the digest occurs once among supported saved outputs and once among comparable anchored HTML outputs, including unselected cells. Inspect both positions before attributing a cause.

| Exit | Meaning | What to check |
| --- | --- | --- |
| 0 | A successful listing, or all selected outputs match with no supported hiding indicators. | Keep the JSON receipt with the inspected files if useful. |
| 1 | At least one selected cell needs review. | Check the ID, output position, export filters and original file versions. |
| 2 | Invalid selection, unreadable input, invalid notebook or unrecognized report structure. | Check the paths, IDs and template. No empty selection passes. |
| 120 / 130 | Output pipe closed or check interrupted. | Discard partial output. |

`--json` prints versioned JSON with SHA-256 of both raw files, counts, cell-level issues and per-output evidence. A null digest means the output was absent or could not be compared. A parsing problem is attributed to its side in `saved_problem` or `html_problem`. Invalid files produce an error object. Command syntax errors use argparse's standard error stream. JSON syntax diagnostics give a line and column. Encoding errors give a byte position. Both start at 1. To preserve an existing receipt, write to a temporary file and replace the old one only after a complete JSON result and exit 0 or 1. The console abbreviates digests. Avoid sharing receipts for sensitive data. IDs and hashes of guessable values can reveal information.

| Finding | Interpretation |
| --- | --- |
| `missing_cell`, `missing_output`, `extra_output` | An anchor or output position is absent, or the report contains another output. |
| `different`, optional `same_digest_at` | Content differs at this position. Another unique match is a lead for review. |
| `hidden_hint`, `aria_hidden` | An explicit hiding indicator or a separate accessibility indicator was found. |
| `no_saved_output`, `empty_text`, `control_characters` | The selected baseline or text needs manual checking. |
| `ambiguous_anchor`, `invalid_anchor`, `invalid_output_structure` | The expected Lab structure does not give an unambiguous comparison. |
| `unsupported_saved_output`, `unsupported_html_output`, `non_embedded_png`, `invalid_png` | The output lies outside the supported payloads or failed preliminary validation. |

## What is compared

- **Identity.** The input must satisfy nbformat 4.5 and have unique cell IDs. The Lab page must have a `jp-Notebook` body and anchored cells directly under `main`. A truncated report or unbalanced markup can be rejected with exit 2. Only the code cell with the exact `cell-id=<ID>` is used. Cell order, execution counters, code, prompts and matching prose elsewhere never substitute for the anchor.
- **Text.** Compare stdout and plain-text results to a Lab text output's `pre`. Join notebook string fragments, decode HTML entities, normalize CRLF and CR to LF, then hash UTF-8. Spaces and final newlines count. Empty or whitespace-only text and ANSI escapes require review.
- **Figures.** Compare decoded inline PNG bytes, including metadata. A PNG may have a `text/plain` fallback. The checker tests the PNG envelope and chunk CRCs without decompressing pixels. Re-encoding can change the digest of an identical-looking image. No external resources are followed.
- **Boundaries.** Rich HTML, widgets, JavaScript, SVG, JPEG, stderr, error tracebacks and other MIME bundles require review. Prompts and source are ignored. Merging, splitting or inserting outputs can cause several positional differences.
- **Hiding.** Inspect the rendered output, its descendants and ancestors for `hidden`, the `lm-Widget lm-mod-hidden` pair, or simple inline `display:none`, `visibility:hidden/collapse`, `content-visibility:hidden` and zero opacity. An empty template value in `display:none; display:` leaves the hiding hint in place. A later `display:block` of equal priority clears it. `aria-hidden=true` is reported separately. Stylesheet rules, full CSS validation, layout, JavaScript and browser rendering are outside the check.

**Evidence limit.** The two files cannot establish that code ran, that the saved result is correct, which file is newer, why an output disappeared, or what a reader saw. Matching IDs can be reused or forged. This is a local comparison of selected payloads, with no provenance or authenticity guarantee. Files are parsed in memory. Use appropriately sized files.

## Test from the installed command

```sh
python -m pip install '.[test]'
python -m unittest discover -s tests -v
```

The suite invokes `nb-output-receipt` from temporary directories and runs `jupyter-nbconvert` on synthetic saved outputs with execution explicitly disabled. The checker does not require nbconvert at runtime. See [verification scope](VERIFICATION.md).

本分支中本项目有权授权的原创材料使用 [MITNC-1.0](LICENSE)。已发布的旧版、第三方组件和单独标注许可的快照，均保留各自的原许可。
