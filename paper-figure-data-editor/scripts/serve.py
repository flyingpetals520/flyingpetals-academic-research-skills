# -*- coding: utf-8 -*-
"""Local server for the figure data editor.

    python figure_editor/serve.py            # -> http://127.0.0.1:8765/
    python figure_editor/serve.py --check    # validate editor_config.json and exit

All behaviour comes from editor_config.json next to this file:

{
  "name": "my-paper",                       # used for the browser storage key
  "python": null,                            # interpreter for the plot scripts
  "compile": {"cmd": ["pdflatex", "paper.tex"], "cwd": "..", "log": "paper.log"},
  "scripts": [
    {"file": "figures/make_fig1.py",         # relative to the project root
     "cwd": "..",                            # relative to figure_editor/
     "charts": ["fig1a", "fig1b"],           # chart ids this script draws
     "copy": [["figures/out/fig1.png", "figures/fig1.png"]]}
  ]
}

The server writes the posted numbers to figure_data.json, runs only the
scripts behind the requested charts with FIGDATA_OVERRIDE pointing at that file,
and copies whatever the config says. Plot scripts are never rewritten.
"""
import argparse
import io
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.parse
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
CFG_PATH = os.path.join(HERE, "editor_config.json")
JSON_PATH = os.path.join(HERE, "figure_data.json")
PORT = int(os.environ.get("PORT", "8765"))

# 同一页面也能改论文表格里的数字。表格写在 .tex 源码里，和"改 JSON 再重画"的图
# 走两条完全不同的路：图是可逆的（重画），表是原地改源码（所以每次保存前备份）。
sys.path.insert(0, HERE)
import latex_tables as lt  # noqa: E402

TABLE_SCHEMA = 2


def tex_path():
    """编辑器所在仓库的论文源文件：config 的 tex 字段，否则用上一层的 .tex。"""
    cfg = load_cfg()
    if cfg.get("tex"):
        return os.path.normpath(os.path.join(HERE, cfg["tex"]))
    root = os.path.dirname(HERE)
    for name in sorted(os.listdir(root)):
        if name.endswith(".tex") and not name.startswith("_"):
            return os.path.join(root, name)
    return os.path.join(root, "paper.tex")


TEX = None          # 首次用到时解析，避免启动就依赖文件存在


def _tex():
    global TEX
    if TEX is None:
        TEX = tex_path()
    return TEX


LOG = os.path.join(HERE, "history_log.jsonl")


def append_log(entry):
    """只追加的审计日志：谁在什么时候把哪个数字从 X 改成了 Y。

    浏览器 localStorage 会随缓存清理、换浏览器、换端口一起消失，磁盘上这份不会。
    JSON Lines 格式，一行一条，永不重写、永不裁剪。
    """
    entry["ts"] = time.strftime("%Y-%m-%dT%H:%M:%S")
    try:
        with io.open(LOG, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except Exception:          # noqa: BLE001  记录失败不能影响保存本身
        pass


def read_log(limit=300):
    if not os.path.exists(LOG):
        return []
    rows = []
    with io.open(LOG, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except Exception:  # noqa: BLE001
                continue
    return rows[-limit:]


def load_hist():
    if not os.path.exists(HIST):
        return {"_schema": TABLE_SCHEMA}
    with io.open(HIST, encoding="utf-8") as f:
        h = json.load(f)
    if h.get("_schema") != TABLE_SCHEMA:
        return {"_schema": TABLE_SCHEMA}
    return h


def save_hist(h):
    h["_schema"] = TABLE_SCHEMA
    with io.open(HIST, "w", encoding="utf-8") as f:
        f.write(json.dumps(h, ensure_ascii=False, indent=1))


def tables_payload():
    src = lt.read(_tex())
    tables = lt.parse(src)
    hist = load_hist()
    hist.setdefault("_file", {"original": src})
    out = []
    for t in tables:
        entry = hist.setdefault(t["id"], {"undo": [], "initial": None})
        if entry["initial"] is None:
            entry["initial"] = [r["cells"] for r in t["rows"]]
        out.append({
            "id": t["id"],
            "caption": t["caption"],
            "table": True,
            "rows": [{"i": r["i"], "cells": r["cells"],
                      "editable": len(r["cells"]) > 1} for r in t["rows"]],
            "undo": len(entry["undo"]),
        })
    save_hist(hist)
    return out


HIST = os.path.join(HERE, "table_history.json")


def load_cfg():
    with io.open(CFG_PATH, encoding="utf-8") as f:
        return json.load(f)


def run(cmd, cwd, env=None):
    p = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    return p.returncode, (p.stdout or "") + (p.stderr or "")


def script_path(spec):
    """Absolute path of a plot script.

    Config rule: `cwd` is relative to figure_editor/, `file` is relative to `cwd`.
    """
    return os.path.normpath(os.path.join(HERE, spec.get("cwd", "."), spec["file"]))


def script_cwd(spec):
    return os.path.normpath(os.path.join(HERE, spec.get("cwd", ".")))


def make_figures(only=None):
    """Redraw the figures behind `only` (all figures when `only` is None)."""
    cfg = load_cfg()
    env = dict(os.environ)
    env["FIGDATA_OVERRIDE"] = JSON_PATH
    py = cfg.get("python") or sys.executable

    todo = []
    for spec in cfg.get("scripts", []):
        charts = spec.get("charts") or []
        if only and not (set(charts) & set(only)):
            continue
        todo.append(spec)

    if only and not todo:
        return 0, "unknown chart id(s): %s" % ",".join(only), []

    logs = []
    for spec in todo:
        rc, out = run([py, script_path(spec)], script_cwd(spec), env)
        logs.append(out)
        if rc != 0:
            return rc, "".join(logs), []

    figs = []
    for spec in todo:
        for src, dst in spec.get("copy") or []:
            s_path = os.path.normpath(os.path.join(script_cwd(spec), src))
            d_path = os.path.normpath(os.path.join(script_cwd(spec), dst))
            if not os.path.exists(s_path):
                return 1, "missing %s" % s_path, []
            if os.path.abspath(s_path) != os.path.abspath(d_path):
                shutil.copyfile(s_path, d_path)
            figs.append(os.path.relpath(d_path, script_cwd(spec)))
        for out in spec.get("report") or []:
            figs.append(out)
    return 0, "".join(logs), figs


def compile_pdf():
    cfg = load_cfg()
    c = cfg.get("compile")
    if not c:
        return True, "", None
    cwd = os.path.normpath(os.path.join(HERE, c.get("cwd", "..")))
    logs = []
    for _ in range(int(c.get("passes", 2))):
        rc, out = run(c["cmd"], cwd)
        logs.append(out)
        if rc != 0:
            return False, "".join(logs)[-1500:], None
    pages = None
    log = os.path.join(cwd, c.get("log", ""))
    if c.get("log") and os.path.exists(log):
        with io.open(log, encoding="utf-8", errors="replace") as f:
            for line in f:
                if "Output written on" in line:
                    pages = line.strip()
    return True, "", pages


class Handler(SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=HERE, **kw)

    def log_message(self, fmt, *args):
        sys.stderr.write("[serve] " + (fmt % args) + "\n")

    def _send_json(self, obj, code=200):
        body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
        self.end_headers()

    def do_GET(self):
        if self.path.startswith("/favicon.ico"):
            self.send_response(204)
            self.end_headers()
            return
        if self.path.startswith("/api/ping"):
            cfg = load_cfg()
            self._send_json({"ok": True, "name": cfg.get("name", ""),
                             "scripts": len(cfg.get("scripts", [])),
                             "tables": os.path.exists(_tex())})
            return
        if self.path.startswith("/api/tables"):
            if not os.path.exists(_tex()):
                self._send_json({"ok": True, "tex": _tex(), "tables": []})
                return
            self._send_json({"ok": True, "tex": _tex(), "tables": tables_payload()})
            return
        if self.path.startswith("/api/history"):
            q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            limit = int((q.get("limit") or ["300"])[0])
            self._send_json({"ok": True, "log": read_log(limit), "path": LOG})
            return
        if self.path in ("/", ""):
            self.path = "/index.html"
        return super().do_GET()

    def _table_action(self, path, tid, payload):
        src = lt.read(_tex())
        tables = {t["id"]: t for t in lt.parse(src)}
        if tid not in tables:
            self._send_json({"ok": False, "error": "unknown table %r" % tid}, 404)
            return
        hist = load_hist()
        entry = hist.setdefault(tid, {"undo": [], "initial": None})
        if entry["initial"] is None:
            entry["initial"] = [r["cells"] for r in tables[tid]["rows"]]

        current = [r["cells"] for r in tables[tid]["rows"]]

        if path == "/api/table/save":
            rows = {int(k): v for k, v in (payload.get("rows") or {}).items()}
            entry["undo"].append(current)
            out, n = lt.apply_edits(src, tables[tid], rows)
            diff = [{"row": i, "before": current[i],
                     "after": [c.strip() for c in cells]}
                    for i, cells in sorted(rows.items())
                    if 0 <= i < len(current) and [c.strip() for c in cells] != current[i]]
            bak = ""
            if n:
                bak = os.path.join(HERE, "_tex_backup_%s.tex"
                                   % time.strftime("%Y%m%d_%H%M%S"))
                shutil.copyfile(_tex(), bak)
                lt.write(_tex(), out)
            save_hist(hist)
            append_log({"kind": "table", "id": tid, "action": "save",
                        "changed": n, "rows": diff,
                        "backup": os.path.basename(bak) if bak else ""})
            self._send_json({"ok": True, "changed": n, "undo": len(entry["undo"])})
            return

        if path in ("/api/table/undo", "/api/table/reset"):
            if path == "/api/table/undo":
                if not entry["undo"]:
                    self._send_json({"ok": True, "changed": 0, "undo": 0})
                    return
                target = entry["undo"].pop()
                action = "undo"
            else:
                target = entry["initial"]
                entry["undo"].append(current)
                action = "reset"
            rows = {i: c for i, c in enumerate(target)}
            out, n = lt.apply_edits(src, tables[tid], rows)
            diff = [{"row": i, "before": current[i], "after": list(c)}
                    for i, c in sorted(rows.items())
                    if i < len(current) and list(c) != current[i]]
            if n:
                lt.write(_tex(), out)
            save_hist(hist)
            append_log({"kind": "table", "id": tid, "action": action,
                        "changed": n, "rows": diff})
            self._send_json({"ok": True, "changed": n, "undo": len(entry["undo"])})
            return
        self._send_json({"ok": False, "error": "unknown endpoint"}, 404)

    def do_POST(self):
        if self.path.startswith("/api/table/"):
            u = urllib.parse.urlparse(self.path)
            tid = (urllib.parse.parse_qs(u.query).get("id") or [""])[0]
            try:
                n = int(self.headers.get("Content-Length", 0))
                payload = json.loads(self.rfile.read(n).decode("utf-8") or "{}")
            except Exception:      # noqa: BLE001
                payload = {}
            self._table_action(u.path, tid, payload)
            return
        if not self.path.startswith("/api/render"):
            self._send_json({"ok": False, "error": "unknown endpoint"}, 404)
            return
        try:
            n = int(self.headers.get("Content-Length", 0))
            payload = json.loads(self.rfile.read(n).decode("utf-8"))
        except Exception as exc:  # noqa: BLE001
            self._send_json({"ok": False, "error": "bad json: %s" % exc}, 400)
            return

        # 落盘前算出"哪张图的哪个数字变了"，写进磁盘审计日志
        old = {}
        if os.path.exists(JSON_PATH):
            try:
                with io.open(JSON_PATH, encoding="utf-8") as f:
                    for c in json.load(f).get("charts", []):
                        old[c.get("id")] = c
            except Exception:      # noqa: BLE001
                old = {}
        changed = []
        for c in payload.get("charts", []):
            o = old.get(c.get("id"))
            if o is None:
                continue
            cells = []
            for key in ("data", "err"):
                a, b = o.get(key) or [], c.get(key) or []
                for i in range(min(len(a), len(b))):
                    for j in range(min(len(a[i] or []), len(b[i] or []))):
                        if a[i][j] != b[i][j]:
                            cells.append({"path": "%s[%d][%d]" % (key, i, j),
                                          "before": a[i][j], "after": b[i][j]})
            if cells:
                changed.append({"id": c.get("id"), "name": c.get("name", ""),
                                "cells": cells})

        with io.open(JSON_PATH, "w", encoding="utf-8") as f:
            f.write(json.dumps(payload, ensure_ascii=False, indent=1))

        q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
        only = [c for c in q.get("only", [""])[0].split(",") if c]
        if changed:
            append_log({"kind": "figure", "action": "render",
                        "only": only, "charts": changed})

        rc, out, figs = make_figures(only or None)
        if rc != 0:
            self._send_json({"ok": False, "error": out[-1500:]})
            return

        result = {"ok": True, "figures": figs}
        if not only and q.get("compile", ["0"])[0] == "1":
            ok, log, pages = compile_pdf()
            result["pdf"] = ok
            result["pages"] = pages
            result["log"] = log if not ok else ""
        self._send_json(result)


def check():
    cfg = load_cfg()
    bad = 0
    print("project: %s" % cfg.get("name", "(unnamed)"))
    print("python : %s" % (cfg.get("python") or sys.executable))
    for spec in cfg.get("scripts", []):
        p = script_path(spec)
        ok = os.path.exists(p)
        bad += 0 if ok else 1
        print("%s %-40s charts=%s" % ("OK  " if ok else "MISS", spec["file"],
                                      ",".join(spec.get("charts") or [])))
        for src, _dst in spec.get("copy") or []:
            sp = os.path.normpath(os.path.join(script_cwd(spec), src))
            if not os.path.exists(sp):
                print("     (output not created yet: %s)" % src)
    print("charts in figure_data.json: ", end="")
    try:
        with io.open(JSON_PATH, encoding="utf-8") as f:
            print(len(json.load(f).get("charts", [])))
    except Exception:
        print("not seeded yet")

    # 表格：解析一遍，并断言"空保存"不会改动源码的任何字节
    tex = _tex()
    if not os.path.exists(tex):
        print("tables: no .tex found at %s" % tex)
        return 1 if bad else 0
    src = lt.read(tex)
    tables = lt.parse(src)
    out, changed = src, 0
    for t in tables:
        out, n = lt.apply_edits(out, t, {})
        changed += n
        widths = [len(r["cells"]) for r in t["rows"]]
        print("  %-22s rows=%2d cols=%d" % (t["id"], len(t["rows"]),
                                            max(widths) if widths else 0))
    same = (out == src)
    print("tables in %s: %d" % (os.path.basename(tex), len(tables)))
    print("round-trip identical: %s (%d rows rewritten)" % (same, changed))
    if not same:
        bad += 1
    return 1 if bad else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.check:
        sys.exit(check())
    os.chdir(HERE)
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print("serving %s" % HERE)
    print("open  http://127.0.0.1:%d/" % PORT)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
