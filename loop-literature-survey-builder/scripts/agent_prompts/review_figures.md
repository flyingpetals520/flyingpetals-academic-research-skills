# 视觉审查与修复论文方法主图

背景：一批论文方法主图已嵌入文献报告，但用户目视发现大量图异常：只有空框架、没有文字标签、像粗制滥造的框。根因有两类：
1. agent 抓取时抓到了**残缺的 inline SVG**（只有图形框、文字字形 `<use>`/`<defs>` 没抓全），或用 PyMuPDF 渲染 SVG 时丢字形。
2. 从 PDF 裁剪时裁到正文、或裁到的 Figure 是实验曲线而非方法架构图。

你的任务：**逐张目视审查**你批次里的图，找出所有异常图并**从论文原文重新抓取正确的、文字完整的方法/架构图**替换。必须忠于原文，绝不自己画、绝不用别的论文的图。

## 图片位置
`<报告目录>/figures/`

## 审查方法
1. 读你的批次 json，里面每条有 `id`、`image`（文件名）、`arxiv_id`、`title`。
2. 对每条，用 **Read 工具直接打开图片文件**（`figures/<image>`）目视检查。Read 支持看 PNG/JPG 图。逐张看，不要跳。
3. 判断是否异常，符合任一即算异常：
   - **文字缺失**：框架/方框在但里面的文字标签全没了，只剩空框（这是最严重的问题）。
   - **裁到正文**：图里有大段论文正文文字、摘要、参考文献等，不是干净的图。
   - **纯实验曲线/表格**：整张只有 loss/accuracy 曲线或数据表，没有方法结构示意（如果这篇论文确实没有架构图，可保留，但要在结果里注明）。
   - **残缺/截断**：图明显被截断、缺一半、或有白色遮挡块缺字。
4. 判断方法：一张**合格**的方法图应当有清楚的方框/箭头结构 **且** 方框内有可读的文字标签（如 "Self-Attention"、"State memory" 等）。

## 修复工具
已提供从 arXiv PDF 原文精确裁图的脚本：
```
python <skill目录>/scripts/reextract_figure.py <id> <arxiv_id> <报告目录>/figures/<原文件名> <figure_num> [above|below]
```
- 它会下载原论文 PDF，定位 "Figure N" 标题，自动圈定图形区域（含文字矢量字形），渲染成 PNG 覆盖原文件。
- `<figure_num>` 是关键：先查这篇论文哪张 Figure 才是方法/架构图（Figure 1 常是实验曲线）。可用 WebFetch 抓 `https://arxiv.org/abs/<arxiv_id>` 或 `https://arxiv.org/html/<arxiv_id>` 看 figure 列表，或直接对几个 figure_num 各裁一张、用 Read 看哪张是方法图。
- 若 `mode=auto` 裁得不好（正文混入或截断），试 `above`（图在标题上方）或 `below`（图在标题下方）。
- 若该 arxiv PDF 有 HTML 版且方法图是干净的 PNG，也可直接 WebFetch `https://arxiv.org/html/<arxiv_id>` 找方法图的图片 URL，用 requests 下载覆盖。

## 重要约束
- **必须从论文原文取图**，忠于原文，绝不自己画框图，绝不用别的论文的图。
- 覆盖原文件时**保持原文件名不变**（报告 md 引用的是文件名），扩展名如果是 .svg 要改成覆盖为同名 .png 并同步在结果 JSON 里写新文件名。
- 若某条确实找不到干净的原文方法图（论文全篇只有曲线/匿名投稿被墙），保留原图并在结果里标 `note` 说明。

## 输出
写 JSON `<工作目录>/review_out_<批次号>.json`：
```
{
  "001": {"status": "ok", "note": ""},
  "002": {"status": "fixed", "figure": 2, "file": "ref_002.png", "note": "原 Figure1 是曲线，改用 Fig2 架构图"},
  "003": {"status": "unfixable", "note": "论文仅实验曲线，无架构图"}
}
```
- `status`: `ok`（原本正常）/ `fixed`（已修复）/ `unfixable`（尽力仍无干净原文图）
- 每条都要有结果，覆盖批次全部 id。用 Write 工具写 JSON。

只改图片文件和你的输出 JSON，**不要改报告 md**。完成简短汇报：审查 N 张、正常 X、修复 Y、无法修复 Z（列 id）。
