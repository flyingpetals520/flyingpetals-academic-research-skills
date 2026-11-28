# -*- coding: utf-8 -*-
"""Read the tables out of a LaTeX source and write edited cells back.

The editor never regenerates a table: it keeps every byte of the file except
the rows someone actually changed, so an untouched save leaves the .tex
identical and a changed save touches exactly one line.

Row and cell splitting is brace-aware, because a cell legitimately contains
`&` inside \multicolumn{...} and `\\` inside a nested tabular.
"""
import io
import re

BEGIN_TAB = re.compile(r"\\begin\{(table\*?)\}")
END_TAB = re.compile(r"\\end\{(table\*?)\}")
CAPTION = re.compile(r"\\caption(?:\[[^\]]*\])?\{")


def read(path):
    with io.open(path, encoding="utf-8", newline="") as f:
        return f.read()


def write(path, text):
    with io.open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def _match_brace(s, i):
    """Index just past the group that opens at s[i] == '{'."""
    depth = 0
    while i < len(s):
        c = s[i]
        if c == "\\":
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return i + 1
        i += 1
    return -1


def _find_env(text, kind, start=0):
    """(begin_start, body_start, body_end, end_stop) of the next environment."""
    b = BEGIN_TAB.search(text, start) if kind == "table" else None
    while b:
        name = b.group(1)
        e = re.compile(r"\\end\{%s\}" % re.escape(name)).search(text, b.end())
        if not e:
            return None
        return b.start(), b.end(), e.start(), e.end()
    return None


def _split_rows(s):
    """Split a tabular body into rows, on `\\\\` at brace depth 0."""
    rows, buf, depth, i = [], [], 0, 0
    while i < len(s):
        c = s[i]
        if c == "\\":
            if s.startswith("\\\\", i) and depth == 0:
                text_so_far = "".join(buf)
                rows.append((text_so_far, i - len(text_so_far), i + 2))
                buf = []
                i += 2
                continue
            buf.append(s[i:i + 2])
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        buf.append(c)
        i += 1
    tail = "".join(buf)
    if tail.strip():
        rows.append((tail, len(s) - len(tail), len(s)))
    return rows


def _split_cells(row):
    """Split one row on `&` at brace depth 0."""
    cells, buf, depth, i = [], [], 0, 0
    while i < len(row):
        c = row[i]
        if c == "\\" and i + 1 < len(row) and row[i + 1] in "\\%&_$#{}":
            buf.append(row[i:i + 2])
            i += 2
            continue
        if c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
        if c == "&" and depth == 0:
            cells.append("".join(buf))
            buf = []
            i += 1
            continue
        buf.append(c)
        i += 1
    cells.append("".join(buf))
    return cells


def _skip_tabular_head(s, i, kind):
    """Index of the first byte after `\\begin{tabular*}<width><cols>`.

    tabular* takes an explicit width group before the column spec, and the
    column spec itself may nest braces (`@{\\extracolsep{\\fill}}`), so the
    groups have to be matched, not regex-skipped.
    """
    groups = 2 if kind == "tabular*" else 1
    seen = 0
    while seen < groups:
        while i < len(s) and s[i] in " \t\r\n":
            i += 1
        if i < len(s) and s[i] == "[":
            j = s.find("]", i)
            if j < 0:
                return -1
            i = j + 1
            continue
        if i < len(s) and s[i] == "{":
            j = _match_brace(s, i)
            if j < 0:
                return -1
            i = j
            seen += 1
            continue
        return -1
    return i


RULE_PREFIX = re.compile(
    r"^\s*(?:(?:\\toprule|\\midrule|\\bottomrule|\\hline|"
    r"\\cmidrule(?:\([^)]*\))?(?:\[[^\]]*\])?(?:\{[^}]*\})?|"
    r"\\addlinespace(?:\[[^\]]*\])?|"
    r"\\morecmidrules|"
    r"\\specialrule\{[^}]*\}\{[^}]*\}\{[^}]*\})\s*)+")


ONE_RULE = re.compile(
    r"\\toprule|\\midrule|\\bottomrule|\\hline|"
    r"\\cmidrule(?:\([^)]*\))?(?:\[[^\]]*\])?(?:\{[^}]*\})*|"
    r"\\addlinespace(?:\[[^\]]*\])?|\\morecmidrules|"
    r"\\specialrule\{[^}]*\}\{[^}]*\}\{[^}]*\}")


def _split_rule(row_text):
    """(rule commands, padding after them, rest of the row) — rules are not cells.

    The commands keep the whitespace that separates them, and the padding after
    the last one (usually a newline plus indentation) is returned separately, so
    writing the row back reproduces the original layout instead of gluing a rule
    onto the line below it.
    """
    i, first, last = 0, None, 0
    n = len(row_text)
    while True:
        j = i
        while j < n and row_text[j] in " \t\r\n":
            j += 1
        m = ONE_RULE.match(row_text, j)
        if not m:
            break
        if first is None:
            first = j
        last = m.end()
        i = m.end()
    if first is None:
        return "", "", row_text
    rest = row_text[last:]
    pad = rest[:len(rest) - len(rest.lstrip())]
    return row_text[first:last], pad, rest[len(pad):]


def _caption_of(body):
    m = CAPTION.search(body)
    if not m:
        return ""
    start = m.end() - 1
    end = _match_brace(body, start)
    if end < 0:
        return ""
    txt = body[start + 1:end - 1]
    txt = re.sub(r"\s+", " ", txt).strip()
    return txt[:160]


def _label_of(body):
    m = re.search(r"\\label\{([^}]*)\}", body)
    return m.group(1) if m else ""


def parse(text):
    """All tables in `text`, with their rows and the byte spans of each row."""
    out = []
    pos = 0
    while True:
        found = _find_env(text, "table", pos)
        if not found:
            break
        t0, body0, body1, t1 = found
        body = text[body0:body1]
        tab = re.search(r"\\begin\{(tabular\*?)\}", body)
        table = {
            "id": _label_of(body) or "table@%d" % len(out),
            "label": _label_of(body),
            "caption": _caption_of(body),
            "env": text[t0:body0].strip(),
            "rows": [],
            "tabular": None,
        }
        if tab:
            inner_start = _skip_tabular_head(body, tab.end(), tab.group(1))
            if inner_start < 0:
                out.append(table)
                pos = t1
                continue
            inner_start += body0
            inner_end = body.find("\\end{%s}" % tab.group(1))
            if inner_end >= 0:
                inner_end += body0
                raw = text[inner_start:inner_end]
                table["tabular"] = {"start": inner_start, "end": inner_end}
                for k, (row_text, rs, re_) in enumerate(_split_rows(raw)):
                    # the span replaced on save starts at the first non-space
                    # character, so the newline and indentation before a row
                    # survive an edit; it ends just past the row's `\\`.
                    lead = len(row_text) - len(row_text.lstrip())
                    rule, pad, body_text = _split_rule(row_text)
                    cells = [c.strip() for c in _split_cells(body_text)] if body_text.strip() else [""]
                    table["rows"].append({
                        "i": k,
                        "cells": cells,
                        "rule": rule,
                        "pad": pad,
                        "start": inner_start + rs + lead,
                        "end": inner_start + re_,
                        "raw": row_text,
                    })
        out.append(table)
        pos = t1
    return out


def apply_edits(text, table, new_rows):
    """Rewrite only the rows whose cells changed; everything else is untouched.

    `new_rows` maps a row index to the list of cell strings for that row.
    """
    changed = []
    for row in table["rows"]:
        i = row["i"]
        if i not in new_rows:
            continue
        cells = [c.strip() for c in new_rows[i]]
        if cells == row["cells"]:
            continue
        prefix = row.get("rule", "") + row.get("pad", "")
        changed.append((row["start"], row["end"],
                        prefix + " & ".join(cells) + r" \\"))

    for start, end, payload in sorted(changed, reverse=True):
        text = text[:start] + payload + text[end:]
    return text, len(changed)


def outline(text):
    """Compact listing for the UI: id, caption, row count, column count."""
    out = []
    for t in parse(text):
        widths = [len(r["cells"]) for r in t["rows"]]
        out.append({
            "id": t["id"],
            "caption": t["caption"],
            "rows": len(t["rows"]),
            "cols": max(widths) if widths else 0,
        })
    return out
