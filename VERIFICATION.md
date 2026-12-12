# Verification for 0.2.0

The local baseline is `e064e8ad4dde5341a5be18d1e14eaae08b56750d` (0.1.0). Its 32 tests passed again before changes. **All 55 updated tests passed** in 106.279 seconds. The updated suite uses the same macOS arm64 environment, CPython 3.15.2, nbformat 5.11.1, nbconvert 7.17.2, tinycss2 1.5.1 and Beautiful Soup 4.15.0 for test fixtures.

Run `python -m pip install '.[test]'` in a virtual environment and then `python -m unittest discover -s tests -v`. For this local comparison we used the existing console executable with `PYTHONPATH` pointing to each revision's source. Notebook execution was disabled during all four export tests. All inputs were synthetic.

## Regression evidence

- The previous checker accepted a report cut off immediately after a selected value. The new regression requires an input error even if the text itself matches.
- An extra output area, a prompt doubling as output, contradictory cell types and a JPEG label on a PNG previously passed. The updated tests require a review on each malformed cell.
- First-use checks cover listing IDs, untagged files, invalid file paths, private content in errors, interrupted input and closed output pipes. JSON errors include line and column. UTF-8 errors include a one-based byte position.
- A matching text selection skips decoding unrelated PNGs. The parser still counts IDs inside omitted inputs. A mismatched output can still be found in an unselected cell.

## Paired measurements

Both versions ran the same CLI with `--json` on the same local Lab exports. Each case selected two cells. Each pair produced byte-identical JSON. These are single observations on a heavily loaded shared host. They do not predict speed on another machine.

| Synthetic report | 0.1.0 wall time | 0.2.0 wall time | 0.1.0 CPU time | 0.2.0 CPU time |
| --- | ---: | ---: | ---: | ---: |
| 120 cells, 30,960 syntax highlighting spans | 8.126 s | 3.453 s | 1.420 s | 0.595 s |
| 48 cells, 46 unselected PNGs | 3.896 s | 2.296 s | 0.645 s | 0.393 s |

The updated distribution was not tested in a fresh installation. Other platforms, Python versions, templates, production files, browser rendering and pixel equivalence remain unverified. This CLI has no graphical interface. A strict structure check can reject customized or unbalanced exports.

## 本次验证边界

新版 55 项测试全部通过。在 macOS arm64 上从真实命令入口核对合成报告，未执行 Notebook。两个规模样例的新旧 JSON 逐字节一致。耗时各测一次，机器负载很高，仅供本次对照。未验证新版独立安装包、其他系统、其他 Python 版本、实际业务报告或浏览器显示效果。

## Historical verification for 0.1.0

The reference run used synthetic files on macOS arm64 with CPython 3.15.2, nbconvert 7.17.2, nbformat 5.11.1, Beautiful Soup 4.15.0 and tinycss2 1.5.1. Dependencies were installed from a local package cache. **32 tests passed** using the installed package.

## Reproduce

From a source checkout or unpacked source distribution in an activated virtual environment, run

```sh
python -m pip install '.[test]'
python -m unittest discover -s tests -v
nb-output-receipt examples/shop.ipynb examples/match.html
nb-output-receipt examples/shop.ipynb examples/review.html --json
```

The last command intentionally returns 1. Inspect its JSON on standard output. To repeat the offline installation with uv and the necessary packages already cached, use `uv pip install --offline '.[test]'` in the active environment.

| Coverage | Observed result |
| --- | --- |
| 8 command tests | Ran the installed executable from temporary working directories. Checked both output formats, selections, malformed input, exit codes and unchanged sample files. |
| 4 export tests | Ran `jupyter-nbconvert --to html --template lab --ExecutePreprocessor.enabled=False` against synthetic files. Full export matched. Tag-based removal of outputs and of cells yielded distinct findings. A modified export gave a changed number and a hidden image. |
| 20 comparison tests | Checked identity and order, missing and repeated values, malformed structures, duplicate IDs, explicit hiding markers, Unicode, line endings, whitespace, unsupported payloads, PNG checks and metadata-only differences. |

The integration fixture includes code that would raise an error if run. It uses manually supplied saved outputs. No kernels or notebook cells were run. The small HTML examples in the source tree were authored for these tests. The full exporter files are built in temporary directories.

In a separate smoke check, the installed CLI handled both local examples while a Python audit hook blocked common socket and child-process operations. This was a limited observation of those two runs.

## Limits

No customer data, live websites or production artifacts were tested. There was no browser rendering, pixel comparison, code execution, template compatibility matrix, performance benchmark or check on other Python versions or operating systems. The Python version range in package metadata is a compatibility target. A matching result covers only the supported saved payloads and explicit indicators described in the [README](README.md).

## 中文摘要

在 macOS arm64、Python 3.15.2 和 nbconvert 7.17.2 环境中，32 项测试通过，包括 8 项命令行测试、4 项真实导出测试和 20 项比对逻辑测试。全部使用合成数据，导出时明确禁用执行。没有核验用户实际报告、线上页面、像素显示、其他模板、其他操作系统或其他 Python 版本。
