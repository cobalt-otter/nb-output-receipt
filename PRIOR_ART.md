# Prior work and scope

The question is whether **one existing delivered HTML file** still carries the selected output payloads saved in **one existing notebook**, under the intended IDs. A re-export could replace the evidence. A clean rerun would answer a different question.

## Three close workflows

| First-party source | Steps already covered | Remaining step for this check |
| --- | --- | --- |
| [nbconvert Lab HTML](https://nbconvert.readthedocs.io/en/stable/usage.html#html) and [tag removal](https://nbconvert.readthedocs.io/en/latest/removing_cells.html) | Export saved notebook content to HTML. Include or remove inputs, outputs or cells with tag filters. | Read back the exact file that was delivered, preserving omissions as evidence. |
| [nbdime command reference](https://nbdime.readthedocs.io/en/latest/cli.html#diffing) | Compare notebook revisions with `nbdiff --outputs` and inspect images or text in `nbdiff-web`. | Treat the second artifact as rendered Lab HTML and use its anchored output areas. |
| [nbval documentation](https://nbval.readthedocs.io/en/latest/) | Opt in to output checks with `--nbval-lax` and `# NBVAL_CHECK_OUTPUT`. Compare fresh execution with saved outputs. | Compare two already saved artifacts when no kernel may run. |

Other related approaches were considered. [Quarto embedding](https://quarto.org/docs/authoring/notebook-embed.html) selects notebook output by identifier while authoring a report. [Jupytext](https://jupytext.readthedocs.io/en/latest/) pairs notebooks with editable text while retaining outputs in the notebook. [notebook-report](https://github.com/Wamikmk/notebook-report/blob/main/README.md) describes a source hash cache, review file and report renderer. These are documented workflows, not evaluations of those projects' reliability. Only nbconvert was run in this comparison.

The reviewed sources did not document an equivalent command for this exact two-file check. This is a bounded finding. If both inputs are notebooks, use nbdime. If the goal is reproducing computation, the check here cannot do that.

## Why Lab HTML

[nbformat 4.5](https://nbformat.readthedocs.io/en/latest/format_description.html#cell-ids) requires a unique ID per cell within a notebook. The [Lab template](https://github.com/jupyter/nbconvert/blob/main/share/templates/lab/base.html.j2) calls the [anchor macro](https://github.com/jupyter/nbconvert/blob/main/share/templates/base/cell_id_anchor.j2) and separates output blocks from input prompts. This makes `cell-id=<ID>` a checkable key as long as the ID survives. HTML generated with a different template, PDF, Markdown and Quarto pages are outside the contract.

A synthetic run of nbconvert 7.17.2 with output removal on one tag preserved the code cell ID but removed the output wrapper. Removing the whole cell removed its ID. The integration tests reproduce both cases with execution disabled. This supplies a concrete reason to distinguish a missing cell from a missing output.

## 中文摘要

核对场景是保留两份文件原样，检查交付件中指定单元的输出。上表中，nbconvert 负责导出和筛选，nbdime 可以比较两个 Notebook 的输出，nbval 可以重跑 Notebook 并核对指定单元的输出。在已查资料中，未发现直接覆盖这两个现有文件的等价命令。这个判断只适用于本次检索范围。

实测 nbconvert 7.17.2 的 Lab 模板在移除输出后仍保留单元 ID，移除整个单元则不再保留该锚点。因此分别报告两类缺失。即使发现另一处相同摘要，也不能证明有人把结果放错了位置。文件本身无法证明执行历史、报告新旧、来源真实性或浏览器最终可见性。
