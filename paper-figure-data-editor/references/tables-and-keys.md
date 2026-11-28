# 表格编辑 + 左侧栏 + 快捷键

图是"改数字 → 重跑脚本重画"，表格是"改数字 → 原地改 `.tex` 源码"。两条路完全不同，
所以放在同一页面里时必须分清楚：**图可逆**（随时重画），**表直接动源文件**（必须备份）。

---

## 一、表格编辑

### 数据流

```
浏览器网格 ──POST /api/table/save──▶ latex_tables.apply_edits() ──▶ 只替换改动的那几行
                                          │
                                          └─ 保存前 shutil.copyfile → _tex_backup_<时间戳>.tex
```

### 解析器 `scripts/latex_tables.py`

```python
import latex_tables as lt
src = lt.read(TEX)                 # 保留原始换行（newline=""）
tables = lt.parse(src)             # [{id, caption, rows:[{i, cells, rule, pad, start, end}], ...}]
out, n = lt.apply_edits(src, table, {row_index: [cells...]})   # 只重写变化的行，n=改写行数
lt.write(TEX, out)
```

四个必须做到的事情（都是踩过的坑）：

1. **按字符偏移替换，不重新生成表格**。空保存必须让文件 sha256 与原文件完全一致——
   这是唯一的"没弄脏源码"证据，用 `serve.py --check` 的 `round-trip identical: True` 验收。
2. **规则行不是单元格**。`\toprule` / `\midrule` / `\cmidrule(lr){2-3}` / `\bottomrule`
   在 LaTeX 里位于两行之间、不带 `\\`，解析时会被并进下一行。必须用 `_split_rule()`
   剥离成 `row["rule"]` + `row["pad"]`（规则后面那段空白），写回时 `rule + pad + cells`
   原样拼回，否则会出现 `\midruleModel & ...` 这种把两行粘成一行、或规则重复两次的
   事故（把老历史快照套到新解析器上就会重复，所以历史里必须存 `_schema` 版本）。
3. **切分要看花括号深度**。`&` 只有深度 0 才是列分隔，`\\` 同理——`\multicolumn{3}{c}{..}`
   里没有 `&`，但 `\begin{tabular}{lccc}` 的列定义里有花括号。`tabular*` 还多一个宽度组，
   且列定义里可能嵌套 `@{\extracolsep{\fill}}`，所以跳头部要用 `_skip_tabular_head()`
   做括号匹配，不能用正则 `\{[^}]*\}`。
4. **id 用 `\label`**。没有 label 的表退化成为 `table@<序号>`；序号会随插入表而漂移，
   所以尽量给每张表加 label。

### 每张表自己的历史

```json
{ "_schema": 2,
  "_file": {"original": "<打开页面时的整份源码>"},
  "tab:results": {"undo": [[...上一版 cells...]], "initial": [[...打开时的 cells...]]} }
```

- `保存` → push 当前 cells 进 undo；
- `回退` → pop 并用它覆盖整张表（`apply_edits` 仍只改写真正不同的行）；
- `恢复原始` → 用 `initial` 覆盖；
- 三个操作**只作用于这一张表**，别的表一个字节都不动。

---

## 二、左侧栏：图片 / 表格切换

```html
<aside>
  <div class="seg" id="modeSeg">
    <button data-mode="fig" class="on">图片</button>
    <button data-mode="tab">表格</button>
  </div>
  <h2 id="sideTitle">图表 <span id="sideCount"></span></h2>
  <div id="picker"></div>        <!-- 图：勾选框 = 显隐 -->
  <div id="tablepicker" style="display:none"></div>   <!-- 表：点击跳转 -->
</aside>
<section id="charts"></section>
<section id="tables" style="display:none"></section>
```

```css
aside{ width:260px; position:sticky; top:62px;
       max-height:calc(100vh - 80px); overflow-y:auto; overscroll-behavior:contain; }
.seg{ position:sticky; top:-12px; z-index:3; }        /* 切换条常驻 */
aside label{ display:flex; gap:7px; align-items:flex-start; }
aside label > span{ flex:1; min-width:0; text-align:left; font-size:12.5px; line-height:1.35; }
aside label input{ width:auto; flex:0 0 auto; }        /* ← 见下面的坑 */
```

`setMode("fig"|"tab")` 只做四件事：切按钮高亮、切 `#charts`/`#tables` 显隐、
切两个 picker 显隐、懒加载 `loadTables()`。

**点击跳转**：卡片 id 依次为 `chart-<cid>` / `tcard-<tid>`，
`el.scrollIntoView({behavior:"smooth", block:"start"})` + 1.2 秒蓝框高亮；
点图表名时若该图当前是隐藏状态，先自动勾上再跳。

深链：`location.hash === "#tables"` 时启动即进表格模式（方便单独收藏）。

---

## 三、快捷键：只作用于"当前卡片"

```js
var ACTIVE = null;                     // {kind:"chart"|"table", id}

document.addEventListener("mousedown", e => {          // 点卡片任意位置即选中
  const card = e.target.closest && e.target.closest(".card");
  if (!card) return;
  if (card.id.indexOf("chart-") === 0) setActive("chart", card.id.slice(6));
  else if (card.id.indexOf("tcard-") === 0) setActive("table", card.id.slice(6));
}, true);

document.addEventListener("keydown", e => {
  const meta = e.ctrlKey || e.metaKey;
  if (!meta || e.altKey || e.shiftKey) return;   // Ctrl+Shift+S / Z 留给浏览器
  const k = (e.key || "").toLowerCase();
  if (k !== "s" && k !== "z") return;
  if (!ACTIVE){ if (k === "s"){ e.preventDefault(); toast("先点一下要保存的图或表"); } return; }
  e.preventDefault(); e.stopPropagation();
  k === "s" ? saveActive() : undoActive();
}, true);
```

`saveActive()` / `undoActive()` 复用的是卡片上已有的按钮，别重写一套逻辑：

| 当前卡片 | Ctrl+S | Ctrl+Z |
|---|---|---|
| 表 | 点 `[data-act="save"]`（只写回这张表改动的行） | 点 `[data-act="undo"]`（这张表的上一步） |
| 图 | `publishQuiet([id])` = `POST /api/render?compile=0&only=<id>`，只重绘这一张 | `undoChart(id)` |

**不影响别的软件**：

- 用普通的 `document.addEventListener("keydown")`，浏览器**只在页面有焦点时**才派发；
  不注册任何系统级热键，切到 Word / 资源管理器后它们的 Ctrl+S / Ctrl+Z 照常工作。
- 带 `Alt` / `Shift` 的组合一律放行（`Ctrl+Shift+S` 另存为、`Ctrl+Shift+Z` 重做）。
- **只有真正处理了这次按键才 `preventDefault()`**，其余 return，不拦。

**语义取舍**：在表格单元格里打字时 Ctrl+Z 回退的是这张表的上一步保存，不是原生文本撤销。
两个键语义统一、不会出现"有时撤字、有时撤表"；想改成输入框内放行原生撤销，
在 keydown 里加 `if (e.target.tagName === "INPUT") return;` 即可。

---

## 四、改动历史：一个面板，两种记录，逐条回退

v1.1.0 里图的历史在 `localStorage`、表的历史在磁盘，顶栏「历史修改记录」只读前者
——**改表格的人永远看到一个空面板**，这是"历史没保留"投诉最常见的来源。
v1.1.1 把两者合成一个面板：

```js
// 磁盘那份 + 比最后一条磁盘记录更新的"未落盘"图改动
const lastTs = log.length ? (Date.parse(log[log.length - 1].ts) || 0) : 0;
const pending = HISTORY.map((e, i) => ({e, i}))
                       .filter(({e}) => !(lastTs && e.t <= lastTs));
```

去重用"比最后一条磁盘记录新"这个判据，而不是内容哈希：图拖完点保存后，
磁盘记录的时间必然晚于拖拽记录，所以同一次改动不会出现两遍。

### 逐条回退

日志里存了 `before`，所以任何一条都能反着执行一次：

| 记录 | 做法 | 代码 |
|---|---|---|
| 表 | 把 `rows[].before` 覆盖那几行 | `POST /api/table/save?id=<label>`，body `{"rows": {行号: cells}}` |
| 图 | 按 `cells[].path` 写回 | `^(data\|err)\[(\d+)\]\[(\d+)\]$` → `chart[key][i][j] = before` → `publishQuiet([id])` |
| 未落盘的图 | 整张快照 | `undoToEntry(idx)`（localStorage 里存了全量 before/after） |

两个原则：

1. **回退本身要入账**。表的回退走同一个 save 接口，日志里多一条 save，原来那条
   不动——溯源链是"追加"，不是"覆盖"。
2. **只回退记录里出现过的格子**。结构性变化（换图类型、加列）不在 `data/err`
   里，写不回去就跳过并提示，不要假装成功。

## 五、亮 / 暗主题

```css
:root{ color-scheme:light; --bg:#f6f7f9; --card:#fff; --ink:#1d2129; }
html[data-theme="dark"]{
  color-scheme:dark;                     /* 关键：原生控件跟着变 */
  --bg:#12151a; --card:#1a1f27; --ink:#e6e9ee; --line:#2c333d;
}
input{ border:none; background:transparent; font:inherit; color:inherit; /* 关键 */ }
```

```html
<!-- 必须在 <head>，否则首屏会先闪一下白 -->
<script>
try{
  var _m=/[?&]theme=(dark|light)/.exec(location.search);
  var _t=(_m&&_m[1])||localStorage.getItem("figdata_theme")||
         (matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light");
  document.documentElement.setAttribute("data-theme", _t);
}catch(e){}
</script>
```

三个坑：

1. **表单控件不继承 `color`**。UA 给 input 的是 `color: fieldtext`，不写
   `color:inherit` 的话，页面变暗后输入框里的字还是黑的——图表数据表的行名、
   数值、表单元格全是 input，整张表直接看不见。
2. **不声明 `color-scheme`**，数字框微调箭头、滚动条、复选框仍按浅色渲染。
3. **图标双显**。`#themeBtn svg{display:block}` 的优先级（1,0,1）高于
   `html[data-theme="dark"] .ic-sun`（0,2,1），隐藏规则会失效；隐藏规则必须带
   `#themeBtn` 前缀。

SVG 图表里的文字用 `style="fill:var(--ink)"`；`fill="var(--ink)"` 作为表现属性
在多数浏览器里不生效。

## 六、验收清单

```bash
# 1) 解析器自检：空保存必须逐字节不变
python figure_editor/serve.py --check    # round-trip identical: True

# 2) 端到端（表）
curl -X POST "http://127.0.0.1:8765/api/table/save?id=tab:results" \
     -H "Content-Type: application/json" -d '{"rows":{"3":["Model B","12.56","7.89","7.91"]}}'
sha256sum paper.tex                      # 应变化，且 diff 只有那一行
curl -X POST "http://127.0.0.1:8765/api/table/undo?id=tab:results" -d '{}'
sha256sum paper.tex                      # 应精确回到原值

# 3) 端到端（图）：only= 只重绘一张
curl -X POST "http://127.0.0.1:8765/api/render?only=<cid>" -d @figure_data.json

# 4) 无头浏览器冒烟（没有 GUI 也能验页面是否渲染）
msedge.exe --headless=new --dump-dom http://127.0.0.1:8765/ > dom.html
grep -c 'id="chart-' dom.html            # 应等于勾选的图数
grep -c 'class="card tcard"' dom.html    # 表格模式下应等于表的数量

# 5) 暗色：输入框颜色不能是黑色（漏 color:inherit 就会）
msedge.exe --headless=new --dump-dom "http://127.0.0.1:8765/?theme=dark&themeselftest=1" > dom.html
grep -o "<title>[^<]*</title>" dom.html  # num= / txt= 必须是浅色

# 6) 历史面板：磁盘记录都在，且每条都有回退按钮
msedge.exe --headless=new --dump-dom "http://127.0.0.1:8765/?histselftest=1" > dom.html
grep -o "<title>[^<]*</title>" dom.html       # items= 条数
grep -c '>回退此条</button>' dom.html         # 应等于磁盘记录条数
```

页面自带两条兜底：`window.onerror` 与 `unhandledrejection` 都会把报错打到顶部红条
（`#bootErr`）。**初始化链是 promise，里面抛错不会触发 error 事件、只会静默变成
unhandledrejection——主区一片空白却毫无提示，几乎都是这个原因**，所以两条都要挂。
