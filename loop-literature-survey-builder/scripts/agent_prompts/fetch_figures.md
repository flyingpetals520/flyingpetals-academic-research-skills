# 论文主图抓取任务指令

> ⚠️ 主题隔离：只抓本次任务论文原文里的图，不要从 skill 的 assets/figures/ 或以往会话借用任何图片。

你负责为一份文献综述报告抓取论文的方法主图（架构图）。这是一个大规模并行子任务，多个 agent 同时处理不同批次。

## 目标

为批次里每条文献找到一张**能代表其方法/架构的主图**（优先 Figure 1，即方法总览图），保存为本地图片文件，让 md 报告可以直接引用。

## 已提供的工具脚本

`<skill目录>/scripts/fetch_figure.py`

它已经实现两条自动路径：
1. arXiv HTML 页面里找 caption 以 "Figure 1"/"Fig. 1" 开头的 `<figure>`，下载其中的 `<img>` 或 `<object data>`（SVG）资源。
2. HTML 不可用时，下载 PDF，用 PyMuPDF 定位 "Figure 1" 标题，裁剪其上方的图形区域渲染成 PNG。

运行方式（使用一个装有 requests/bs4/fitz/PIL 的 Python 解释器）：
```
python <skill目录>/scripts/fetch_figure.py batch <你的批次json> <报告目录>/figures
```
输出目录 `figures/` 是共享的，所有 agent 都往这里写，文件名按条目 id 命名（`ref_001.png`、`ref_E01.svg` 等），不会冲突。脚本会在批次 json 同目录生成 `_result.json`（id → 抓取结果映射）。

## 你的工作步骤

1. 读取你的批次 json，确认条目。
2. 用 Bash 运行上面的 batch 命令，等待完成（可能几分钟）。
3. 检查 `_result.json`：
   - `ok: true` 的条目：图片已生成。用 Read 工具抽查其中 3–5 张 PNG（Read 支持看图），确认是**论文方法图**而不是纯文字页、logo、空白或截断的标题。发现明显错误的，按第 5 步手工补救。
   - `ok: false` 的条目：按第 5 步手工补救。
4. SVG 文件无法用 Read 直接看图，检查其字节数合理（通常 > 20KB）且文件内容含图形路径即可。
5. 对失败或明显错误的条目，用 WebFetch / WebSearch 找一手来源中的主图：
   - 论文的 GitHub repo README（很多项目把架构图放在 README 里，可直接抓 `raw.githubusercontent.com` 的图片 URL）
   - 项目主页 / HuggingFace 博客 / OpenReview 投稿页的 figure
   - 抓到图片 URL 后用 Python requests 下载到 `figures/ref_<id>.<ext>`（用 bash 调 python -c 即可）
   - 注意：匿名投稿平台多有验证墙，找不到就如实标记失败，**绝对不要拿别的论文的图充数**。
6. 最终输出一个 JSON 文件（路径见你的具体任务），格式：
```
{
  "001": {"ok": true, "file": "ref_001.png", "source": "html", "caption": "Figure 1: ..."},
  "002": {"ok": false, "reason": "..."},
  ...
}
```
   key 是条目 id 字符串，必须覆盖批次里全部 id。`file` 是文件名（不含目录）。`caption` 尽量写图的说明（可用论文原文 caption 的前 100 字，中文或英文均可）。

## 重要约束

- 图片统一放在 `<报告目录>/figures/`，文件名必须以 `ref_<条目id>` 开头。
- 支持扩展名：png / jpg / svg / webp。优先 png。
- **不要修改报告 md 文件**，只生成图片和你的输出 JSON。
- 不要编造图片来源；找不到就标 `ok: false` 并写明确原因。
- 如果同一条目自动抓到多张图，保留最像方法总览的一张。
