# 论文配图：搜寻、渲染、裁切、嵌入、复核

## 目标
为每条文献找到并嵌入**原文的方法/架构主图**（不是曲线、不是表格、不是标题页），文字标签完整可读，忠于原文，不自己画、不用别的论文的图。

## 一、抓取优先级（逐级回退）
1. **arXiv HTML figure**：`https://arxiv.org/html/<id>` 找 caption 以 `Figure 1`/`Fig. 1` 开头的 `<figure>`。注意 Figure 1 常是实验曲线——先看 caption 判断，不是方法图就换 Figure 2/3/4。资源有 `<img src>`、`<object data="...svg">`、内联 `<svg>`、`data:image/png;base64` 多种形式。
2. **arXiv PDF 裁切**：HTML 不可用、或需要忠实矢量文字时用 `scripts/reextract_figure.py`。PDF 里文字是矢量字形，裁出来文字一定完整。
3. **官方一手页**：GitHub README 的方法图（`raw.githubusercontent.com`）、项目主页、ACL Anthology、OpenReview、期刊/PMLR、HF 博客配图。
4. **确实找不到**：如实标失败，条目写"未找到可公开获取的方法主图"。ICLR 匿名投稿的 OpenReview 有 Challenge 验证墙（403），WebFetch/requests 均拦，不要浪费时间；可搜同名 arXiv 公开版本替代。

## 二、渲染：SVG 必须转 PNG
- arXiv inline SVG 用 `<use xlink:href="#font_...">` 引用 `<defs>` 里的字形路径。
- **PyMuPDF (`fitz.open(stream, filetype='svg')`) 不展开这些引用 → 文字全丢，只剩空框**（用户看到的主要 bug）。
- 用 **cairosvg** 渲染：`scripts/svg_to_png.py`。cairosvg 装在隔离 venv（`pip install cairosvg pillow`，约 3 分钟）。
- 即便如此，部分 agent 抓到的 inline SVG **源本身残缺**（只有框、字形没抓全），cairosvg 也救不回——必须从 PDF 重裁。

## 三、PDF 精确裁切（最忠实的路径）
`scripts/reextract_figure.py` 做法：
1. 下载原文 PDF 到临时目录；
2. `page.search_for("Figure N:")` 定位 caption（试 `Figure N`、`Fig. N`、`FIGURE N` 变体，遍历页面）；
3. 用 `page.get_drawings()` + 嵌入图 rect 圈定图形区域边界，**避免裁入正文/摘要**；
4. 渲染 `fitz.Matrix(2.6, 2.6)` 到 PNG，覆盖同名文件。
- 参数 `figure_num` 指定要哪张图（先判断哪张是方法图）；`mode=above|below` 控制图在 caption 上/下方。
- auto 模式有时会混入双栏正文，需目视后改 `above`/`below` 或调边界。
- 保留原文件名（md 引用的是文件名）；SVG 原件改 PNG 时同步更新结果 JSON 的 `file`。

## 四、视觉审查标准（必须逐张 Read 看图）
自动检测不可靠：深灰文字/浅色图的暗像素率极低，会大量误报（修好的图也会被标可疑）。**唯一可靠方法是目视**。派 agent 分批用 Read 工具逐张看，判断三类异常：

| 异常 | 特征 | 修复 |
|---|---|---|
| 空框无字 | 框/箭头在，框内文字全空 | 从原文 PDF 重裁（多为残缺 SVG/foreignObject） |
| 裁入正文 | 图里有大段摘要/正文/参考文献 | 从 PDF 重新定位图形区域裁切 |
| 错图/纯曲线 | 整张只有 loss/accuracy 曲线或表格 | 换抓同论文真正的方法总览图 |

合格标准：**方框/箭头结构清晰 且 框内文字标签可读**。若论文全篇只有实验/分析图、确无架构图，保留原文图并注明 `unfixable`，不替代、不自绘。

## 五、嵌入方法
用 `scripts/embed_figures.py`：在每个 `<a id="ref-XXX"></a>` 锚点之后插入
```
![方法主图：<caption>](figures/ref_<id>.png)
```
- 图片存于报告同目录 `figures/`，相对路径引用，保证任何渲染器可看。
- 六字段正文一字不动。
- caption 清洗：去 `Figure N:` 前缀、去字段名样、截断约 70 字、去换行。
- 失败条目插入 `*（该工作未找到可公开获取的方法主图）*`，保证"图片+标注"覆盖全部条目。

## 六、命令示例
```bash
# 批量抓图（系统 python，需 fitz/PIL/requests/bs4）
python scripts/fetch_figure.py batch batch.json <figures_dir>
# 从 PDF 重裁某条某图
python scripts/reextract_figure.py <id> <arxiv_id> figures/ref_<id>.png 2 above
# SVG 批量转 PNG（隔离 venv）
<venv-python> scripts/svg_to_png.py <figures_dir> <result_json>
# 嵌入
python scripts/embed_figures.py <report.md> <fig_map.json> <figures_rel>
# 核对
python scripts/verify_report.py <report.md> <figures_dir>
```

## 关键原则
- 忠于原文：一切从一手来源取，不编造、不自绘、不张冠李戴。
- 视觉问题只能目视解决，别信自动指标。
- 每张图都用 Read 亲眼看——这是不可省略的劳动密集环节。
