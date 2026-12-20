# nb-output-receipt

[English](README.md) · [同类项目和选型](PRIOR_ART.md) · [MITNC-1.0 许可证](LICENSE)

交付报告后，想知道某个数值或图表是否与 Notebook 中保存的结果一致，可以直接比对本地的 `.ipynb` 和**当时实际交付的 HTML 文件**。请先保留交付件，再考虑重新导出。只支持 nbconvert 的 **Lab HTML**。

核对过程离线进行，不执行 Notebook，不启动浏览器，也不改写两个输入文件。

## 快速开始

在 Python 3.10 或以上版本的虚拟环境中，进入源码目录运行以下命令。

```sh
python -m pip install .
nb-output-receipt --list-cells examples/shop.ipynb
nb-output-receipt examples/shop.ipynb examples/match.html
nb-output-receipt examples/shop.ipynb examples/review.html
```

先用 `--list-cells` 查看代码单元。它只需要 Notebook，不显示源码和输出内容。例如下面这行表示第 2 个单元保存了 1 项输出，默认标签已选中它。

```text
cell 2  --cell=north  1 output  [receipt]
```

没有标签时，可直接复制 `--cell=north` 加到核对命令末尾。ID 以短横线开头时也请用等号。列表不能同时指定报告、标签、ID 或 `--json`。

第一条核对命令有 5 个匹配项，退出码为 0。第二条故意返回 1。南北两个单元的订单数互换，履约率不同，图表外层带有隐藏属性，延迟订单数被移除。示例为精简的合成数据，另有集成测试使用真实的完整导出。

已有交付件时，可直接指定 Notebook 中的单元 ID，无需修改文件。

```sh
nb-output-receipt examples/shop.ipynb examples/review.html --cell north --cell south
nb-output-receipt examples/shop.ipynb examples/match.html --tag internal --json
```

日常检查可在 Notebook 中给关键代码单元加上 `receipt` 标签。也可用 `--tag 名称` 精确选择其他标签。使用一个或多个 `--cell ID` 时，只检查指定的单元。选中单元的所有输出按位置逐一核对。HTML 只需保留对应的单元 ID，无需补标签。

普通安装可能连接软件包索引。已有包含 setuptools 和依赖的本地轮包目录时，可用 `python -m pip install --no-index --find-links=/path/to/wheels .` 离线安装。

## 如何定位

若提示 `cell 2  #cell-id=north` 和 `output 1`，请在交付件中查找 `id="cell-id=north"` 并查看第一项输出。单元编号从 1 开始，包含 Markdown 单元。定位采用 ID，单元序号和执行计数不会用于猜测匹配。

| 退出码 | 含义 |
| --- | --- |
| 0 | 核对时所选输出均匹配，未发现支持的隐藏提示。列表模式下表示列出成功。 |
| 1 | 需要复核。包括内容不同、缺失、多出、隐藏提示、基准为空、锚点歧义或内容无法比较。 |
| 2 | 输入、选择或报告格式无效。未选中任何单元也会报错。 |
| 120 / 130 | 输出管道已关闭或用户中断。请丢弃不完整的输出。 |

- `missing_cell` 表示找不到对应锚点，`missing_output` 表示相应位置缺少输出。可检查导出过滤规则。
- `different` 表示对应位置内容不同。只有在两边可比较的输出中各自仅出现一次时，才会用 `same_digest_at` 提供相同摘要的位置。该搜索包括未选中的单元。应回看两处内容再判断原因。
- `hidden_hint` 表示发现明确隐藏标记。检查输出、其子元素和祖先上的 `hidden`、`lm-Widget lm-mod-hidden` 组合及常见内联隐藏样式。例如模板生成 `display:none; display:` 时，末尾的空值不会清除隐藏提示。若后面写了同等优先级的 `display:block`，则不再提示。`aria_hidden` 单列，表示辅助技术可能读不到内容。
- `--json` 提供两个文件和各输出的完整 SHA-256、单元位置与问题列表。终端显示短摘要。结果不回显输出原文，但单元 ID 和容易猜测的数值摘要仍可能泄露信息，请谨慎分享。

## 核验边界

只接受含唯一 ID 的 nbformat 4.5 文件和结构完整的 Lab HTML。请保留原始交付件。截断、标签不平衡或模板不兼容时可能返回 2。JSON 语法错误会提示行列，编码错误会提示字节位置，均从 1 开始。若要保留旧收据，请将新结果写到临时文件，确认退出码为 0 或 1 且 JSON 完整后再替换。

文本支持标准输出和纯文本结果，拼接多行、解析 HTML 实体、统一换行符后保留空格与末尾换行。内嵌 PNG 按解码后的文件字节核对，允许同时存在纯文本备用表示。会检查 PNG 数据块边界和 CRC，不解压像素。同一张图重新编码后摘要可能改变。外链图片、富 HTML、交互组件、SVG、错误输出和其他不支持的格式需要人工复核。

**两个文件无法证明**代码是否运行过、哪份文件更新、结果是否正确、缺失是否出于有意筛选，或读者实际看到了什么。工具不计算样式表和浏览器布局，也不运行脚本。ID 可以复用，摘要不能证明来源。文件在内存中解析。

## 运行测试

```sh
python -m pip install '.[test]'
python -m unittest discover -s tests -v
```

测试从临时目录调用安装后的命令，用 nbconvert 在明确禁用执行的条件下导出合成数据。日常核对无需安装 nbconvert。[查看实际验证范围](VERIFICATION.md)。
