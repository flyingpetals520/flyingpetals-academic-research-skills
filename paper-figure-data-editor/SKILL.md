---
name: paper-figure-data-editor
version: 1.1.1
description: "给任意论文代码库装一个「只改数字、不改绘图」的图表数据编辑器：用浏览器拖动条/点、改表格、实时预览、一键回写图片，原绘图脚本与测量数据一律不动。支持条形图与折线图（含误差棒、非对称误差、CI 带），带历史记录、逐图回退、逐图恢复原始、逐图保存。同一页面还能直接改 LaTeX 表格里的数字（逐表保存/回退/恢复原始，只重写改动的那几行），左栏在「图片 / 表格」之间切换、点击跳转，Ctrl+S / Ctrl+Z 只作用于当前卡片。改动历史只有一处：磁盘追加式日志，图表都在、重启和换浏览器都保留，且图、表两种记录都能逐条回退。支持亮/暗双主题，一键切换并记住选择。"
---

# 论文图表数据编辑器

给一个已有论文仓库加一层"数据可编辑"的外壳，**绘图仍然由原脚本完成**，我们只替换它读到的数字。

## 什么时候该用

- 论文图里的数字需要反复微调（对齐基线、修正笔误、统一评测协议、审稿后补数）；
- 论文表格里的数字也要一起改（同一批实验，图和表经常要一起对齐）；
- 不想每次改一个数就改一次硬编码、跑一次脚本；
- **硬约束**：原仓库的绘图风格、脚本结构、测量数据文件都不能动。

不适合：需要重新跑实验才能得到的新数据；需要改图结构（加子图、换配色）的重画。

## 三条铁律

1. **不重写绘图**。图的每一个元素都由原脚本画出来，编辑器只喂数字。历史上所有"照着重画一份"的方案都会和论文里的图产生肉眼可见的差异，最终不可用。
2. **不写测量文件**。探针结果、benchmark json、日志一律只读。绘制时替换，落盘时不动。（表格是唯一的例外：它改的是论文 `.tex` 源码本身，所以**保存前必须备份**，见下。）
3. **不改脚本结构**。只在"取值 → 画图"之间插 3 行，在脚本末尾插 1 行。

## 六步安装

```bash
# 1. 装到目标仓库（不会碰任何已有文件）
python <skill>/scripts/scaffold.py --target <target-repo> --name mypaper
#    -> 生成 mypaper/figure_editor/{index.html,serve.py,figdata_hook.py,
#       latex_tables.py,editor_config.json}

# 2. 把绘图脚本登记进去（我一般让 agent 自己扫 scripts/*.py 填）
#    figure_editor/editor_config.json:
#    {"file": "figures/make_fig1.py", "cwd": "..", "charts": ["fig1a"],
#     "copy": [["figures/out/fig1.png", "figures/fig1.png"]]}
#
#    路径规则：cwd 相对 figure_editor/，file 和 copy 相对 cwd。
#    脚本原地覆盖论文用图的，copy 留空数组即可。
#    可选 "tex": "../paper.tex" —— 不写就在仓库根目录找第一个 .tex。

# 3. 给每个绘图脚本插 hook（见下）

# 4. 用"当前真实数字"播种编辑器
python figure_editor/seed.py

# 5. 证明"不改的时候一个像素都不变"——必须全 OK 才能继续
python figure_editor/verify_roundtrip.py

# 6. 开编辑器
python figure_editor/serve.py        # http://127.0.0.1:8765/
```

## Hook：每个脚本只需 4 行

```python
import sys
sys.path.insert(0, r"<repo>/figure_editor")
import figdata_hook as fdh

fdh.meta("fig1a", name="Input SNR", unit="dB", xlabel="SNR (dB)", type="line")

# ...原来的取值代码...
x, y = fdh.curve("fig1a", "Ours", x, y)              # 就在 ax.plot(x, y) 之前
vals, lo, hi = fdh.bars("fig7", "Model-A", [42.0, 88.0],
                        cols=("Train", "Inference"),
                        lo=[6.0, 5.0], hi=[5.0, 4.0]) # 就在 ax.barh(...) 之前

fdh.finish()                                          # 脚本最后一行
```

| 函数 | 用途 | 返回 |
|---|---|---|
| `fdh.meta(cid, ...)` | 图表名称/单位/横轴/类型，播种时用 | — |
| `fdh.curve(cid, label, x, y)` | 一条折线/散点序列，按 x 值匹配 | 替换后的 `(x, y)` |
| `fdh.bars(cid, row, values, cols=, lo=, hi=)` | 条形图的一行，按行名匹配 | `(values, lo, hi)` |
| `fdh.finish()` | 记录实际画出的数字 | — |

要点：
- `cid` 用稳定短 id（`fig3a`），**改名字会丢编辑器里已有的改动**；
- `curve` 的匹配键是 x 的数值，`bars` 的匹配键是行名 —— 名字必须和编辑器里显示的一致；
- 编辑器里没有的数字，脚本原样使用测出来的值，所以漏接一格不会把图弄坏。

## 编辑器操作（给用户的 MD）

**改数**：表格里直接改；折线图拖圆点改单点、拖整条线平移整组；条形图上下拖柱子。
拖动时鼠标旁有白框显示当前数值。

**两线太近拖不准** → 打开该图上的「高级选择」，选定模型 + 手势（只拖点 / 只拖线），其余曲线变暗且不响应。

**写盘**：
- 「只保存这张图」= 只重跑这张图的脚本并写回，不编译论文；
- 「一键绘图 → 写入论文」= 全部重画（可选同时编译 PDF）。

**后悔药**：
- 每张图右上角「↶ 回退」= 撤销这张图的上一次改动；
- 顶栏「历史修改记录」= 逐条 diff，可"回退到此"（连同之后的一起回滚）；
- 每张图「↺ 恢复原始」= 回到实测值并立刻重画这张图。

**备份**：顶栏「导出 JSON」存一份到仓库里；浏览器缓存会因清理/换机丢失。导出文件也可以用「导入 JSON」还原。

## 表格编辑（图之外的第二种数据）

同一页面也能改论文 **LaTeX 表格里的数字**。它和图走两条不同的路：

| | 图 | 表 |
|---|---|---|
| 数字在哪 | `figure_data.json` | `.tex` 源码本身 |
| 保存方式 | 重跑脚本重画 | 原地替换改动的那几行 |
| 可逆性 | 随时可重画 | 必须备份 + 逐表历史 |

```bash
python figure_editor/serve.py --check     # 解析全部表格，断言"空保存逐字节不变"
```

接口：

```
GET  /api/tables                      -> [{id, caption, rows:[{i, cells, editable}], undo}]
POST /api/table/save?id=<label>       body {"rows": {行号: [单元格...]}}
POST /api/table/undo?id=<label>       body {}
POST /api/table/reset?id=<label>      body {}
```

表 id 取 `\label{...}`；`scripts/latex_tables.py` 负责括号感知切分、把
`\toprule/\midrule/\cmidrule` 从单元格里剥离、按字符偏移只重写变化的行。
**验收标准：不点保存时整份 `.tex` 的 sha256 不变。**

每张表各自独立的历史：`保存` push、`回退` pop、`恢复原始` 回到打开页面时的状态，
三个动作都只作用于这一张表。

细节与坑：`references/tables-and-keys.md`

## 左侧栏与快捷键

- 左栏顶部 `图片 ｜ 表格` 切换（`setMode("fig"|"tab")`，表格懒加载）；
  两条列表都**必须可滚动**：`max-height:calc(100vh - 80px); overflow-y:auto`。
  否则条目一多就超出视口、滚轮无效，看起来"显示不全"。
- 点名字平滑跳到对应卡片并高亮；图当前是隐藏状态时，先自动勾上再跳。
- 卡片 id：`chart-<cid>` / `tcard-<tid>`；深链 `#tables` 直接进表格模式。
- **Ctrl+S / Ctrl+Z 只作用于"当前卡片"**：点过哪张卡片，就只保存/回退那一张。
  只在真正处理时 `preventDefault()`，未选中对象时给提示；带 `Alt`/`Shift` 的组合一律放行。
  网页的 `keydown` 只在页面有焦点时触发，因此不会和别的软件抢快捷键。

实现代码（CSS/JS 全量片段 + 验收命令）：`references/tables-and-keys.md`

## 亮 / 暗主题

顶栏标题右边一个太阳/月亮图标按钮，点一下整页切换，选择存在 `localStorage`；
首次打开跟随系统的 `prefers-color-scheme`。深链接：`?theme=dark` / `?theme=light`。

三件事必须一起做，少一件就会"看起来切了、其实没切"：

1. **在 `<head>` 里定主题**，不要等主脚本执行完——否则白底会先闪一下。
2. **声明 `color-scheme`**：亮色 `light`、暗色 `dark`。只改 CSS 变量的话，
   数字框微调箭头、滚动条、复选框仍然按浅色渲染。
3. **给 `input` 加 `color:inherit`**。表单控件不继承父级 `color`，UA 给的是
   `color: fieldtext`（黑），页面变暗后输入框里的字仍然是黑的——这是本技能
   v1.1.0 最容易被漏掉的 bug。

暗色只覆盖"写死的浅色"（`#fff` / `#f9fafc` / `#f4f6f9` 那些），其余走变量。
论文用图是白底位图，**不改色**：暗色下它就是白方块，这是正确行为。
SVG 图表里的刻度/数值要写成 `style="fill:var(--ink)"`（`fill="var(...)"` 作为
表现属性不生效）。

## 历史与溯源（哪些会丢、哪些不会）

## 历史与溯源（哪些会丢、哪些不会）

| 东西 | 存哪 | 换浏览器 / 清缓存 | 重启服务 / 换机器 |
|---|---|---|---|
| **改动历史（唯一面板）** | `figure_editor/history_log.jsonl`（+ 浏览器里尚未落盘的图改动） | 在 | 在 |
| 图的当前数值 | 浏览器 `localStorage` + `figure_data.json` | 磁盘那份还在 | 在 |
| 表的撤销栈 | `figure_editor/table_history.json` | 不受影响 | 在 |
| 表每次保存前的源码快照 | `figure_editor/_tex_backup_<时间戳>.tex` | 不受影响 | 在 |

**只有一把历史的钥匙**：顶栏「历史修改记录」= 磁盘日志 + 浏览器里尚未落盘的图改动，
图、表两种记录按时间倒序混排。磁盘那份是本机唯一的长期记录，只追加、不重写。

**每条都能单独回退**（面板右下角按钮）：

| 记录 | 按钮 | 做法 |
|---|---|---|
| 表（磁盘） | 回退此条 | 用日志里 `rows[].before` 覆盖那几行，走 `/api/table/save`，**回退本身也入账** |
| 图（磁盘） | 回退此条 | 按 `cells[].path`（`data[i][j]` / `err[i][j]`）把数值写回 `before`，只重绘这几张 |
| 图（未落盘） | 回退到此 | 整张快照回退（localStorage 里存了 before/after 全量） |

**审计日志是溯源的唯一可靠依据**：JSON Lines，一行一条，只追加不重写：

```json
{"ts":"2026-11-28T14:46:22","kind":"table","id":"tab:results","action":"save",
 "changed":1,"rows":[{"row":3,"before":["Model B","12.34","..."],
                      "after":["Model B","12.56","..."]}],
 "backup":"_tex_backup_20261128_144622.tex"}
{"ts":"2026-11-28T14:47:03","kind":"figure","action":"render","only":["fig3a"],
 "charts":[{"id":"fig3a","cells":[{"path":"data[0][0]","before":1.20,"after":1.25}]}]}
```

页面右上角「磁盘历史」按钮读的就是它（`GET /api/history?limit=300`）。
想让浏览器里的图历史也持久，唯一的办法是导出 JSON 存进仓库（顶栏「导出 JSON」）。

## 验收标准

1. `verify_roundtrip.py` 全 `OK`（这是唯一可信的"没画歪"证据）；
2. `seed.py` 打印的 `rows × cols` 与图里实际的点/柱子数量一致；
3. 在浏览器里把某个点拖开后，图片确实变了，且只有目标图变了（看 mtime）；
4. `serve.py --check` 打印 `round-trip identical: True`（表格解析器没弄脏源码）；
5. 表格改一格保存 → `git diff` 只有那一行；`/api/table/undo` 后 sha256 回到原值；
6. 历史面板里图、表记录都在，每条都有可点的「回退此条」；
7. `?theme=dark&themeselftest=1` 的标题里 `num=` / `txt=` 不是 `rgb(0, 0, 0)`
   ——为 `rgb(0, 0, 0)` 就说明输入框没继承主题色（漏了 `color:inherit` 或 `color-scheme`）。

## 出错时查

- 图跟原版不一样、坐标轴/配色不对 → 你多半重画了图，回退到 hook 方案
- 编辑器的数字进去了但图没变 → hook 插在取值之后、画图之后
- `verify_roundtrip` 报 DIFF → 看 `references/pitfalls.md` 的"插值不完整"一节
- 浏览器看不到新加的图 → 不要改 storage key，合并逻辑会自动补新图
- **主区一片空白、左栏却正常** → 顶部红条会写明原因；没有红条就去挂
  `unhandledrejection`（初始化链是 promise，抛错不会触发 `error` 事件）
- **切了暗色但表里的字还是黑的** → 漏了 `input{color:inherit}` 或 `color-scheme`；
  表单控件不继承 `color`，UA 默认是黑的
- **历史一片空** → 先确认改的是不是表：图的历史在浏览器、表的历史在磁盘，
  v1.1.1 起统一面板会同时读两边；再确认没把 `localhost` 和 `127.0.0.1` 当同一个源
- 表格保存后 LaTeX 编译不过 → `_tex_backup_<时间戳>.tex` 就在 `figure_editor/` 里

详细踩坑清单：`references/pitfalls.md`
编辑器完整操作手册：`references/ui-guide.md`
各绘图库的 hook 写法（matplotlib / seaborn / 横向条形 / 分组条形 / 带 CI）：`references/hook-recipes.md`
表格编辑 + 左栏 + 快捷键的实现细节：`references/tables-and-keys.md`

## 目录

```
scripts/scaffold.py         装到目标仓库
scripts/seed.py             播种（跑脚本→dump→生成编辑器数据）
scripts/verify_roundtrip.py 像素级一致性验证
scripts/serve.py            本地服务（图：按图跑脚本；表：改 .tex）
scripts/figdata_hook.py     插进绘图脚本的库
scripts/latex_tables.py     论文表格的解析与原地改写
assets/index.html           浏览器编辑器（单文件，图片/表格双模式）
```
