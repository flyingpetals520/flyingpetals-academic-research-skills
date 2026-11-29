---
name: loop-literature-survey-builder
description: Build, expand, and maintain a large-scale academic literature survey Markdown report for ANY research topic. Use when the user asks to survey many papers into one long MD with per-paper one-paragraph summaries, deepen/expand each paper's method section by reading full papers, append newly published papers, add a clickable table of contents, embed each paper's original method figure, or derive non-overlapping conference research directions from the survey. Covers parallel-agent orchestration, figure fetch/crop/embed, and all hard-won pitfalls. Topic-agnostic: never reuse papers from a previous survey.
agent_created: true
---

# Literature Survey Builder

## Purpose

Build and maintain a **publication-quality, book-length Markdown literature survey** in which every paper is summarized as one readable paragraph in a fixed six-field format, with original paper method figures embedded, a clickable table of contents, and a closing chapter of novel research directions. The workflow is deliberately labor-intensive and is executed by **dispatching many parallel agents**, each handling a batch, then merging and verifying centrally.

An **anonymized format skeleton** is bundled as `assets/example_report.md` (chapter structure, anchors, the six-field entry template, figure-embed syntax) plus a sample figure library under `assets/figures/`. Its appendix contains **2 real historical entries, purely as style examples**. Consult the whole file **for layout and writing style ONLY**: the two example paragraphs teach tone and field writing, but their papers, topics, IDs and conclusions MUST NOT be copied into a new report. New literature must come from this task's own first-hand searches.

## When to Use

Trigger this skill when the user requests any of:

- Survey a research topic into one long Markdown report, one paragraph per paper.
- Expand/deepen the `原理方法` (method) field of every entry by actually reading full papers.
- Append newly published papers to an existing survey, keeping format identical.
- Add a clickable TOC that jumps to every entry in a very long MD.
- Find, crop, and embed each paper's **original** method/architecture figure.
- Visually audit embedded figures and fix blank/broken ones from the source paper.
- Read the whole survey and propose non-duplicative conference (CCF-A) research directions.

## Core Principles (never violate)

1. **Faithful to source, never fabricate.** Every claim, number, formula, and figure must come from a first-hand source (arXiv abstract + full HTML/PDF, OpenReview, ACL Anthology, project page, official GitHub). If unavailable, keep a "据摘要/待核/项目笔记所述" qualifier — never invent numbers or draw figures by hand.
2. **One paragraph, no bullets.** Each entry is exactly one paragraph, six fields joined by Chinese semicolons `；`. No lists, no subheadings, no line breaks inside an entry.
3. **Plain language, no jargon dumps.** Explain any technical term in parentheses in plain words on first use.
4. **LaTeX must be renderer-safe.** Use only the KaTeX/MathJax common subset. Bold math uses `\boldsymbol{}`/`\mathbf{}`; **never `\bm{}`**.
5. **Parallelize, then verify centrally.** Dispatch agents per batch; the orchestrator alone merges and runs integrity checks.
6. **Topic isolation — NEVER reuse a previous survey's papers.** The topic is whatever the CURRENT user asks for; derive it fresh from the request. `assets/example_report.md` and `assets/figures/` are FORMAT samples only: never copy their paper titles, arXiv IDs, authors, conclusions, or figures into the new report. After Phase 0, check that every entry's arXiv ID was discovered during THIS task's search, not inherited from bundled assets. If an entry cannot be traced to a source fetched in this task, drop it.

## Workflow Overview

Follow these phases in order; load the referenced files as needed.

### Phase 0 — Understand scope and dedupe
- Read all target MD files. Parse entries with `scripts/parse_report.py`.
- Extract existing arXiv IDs / titles to a dedupe set. For "new papers" requests, query arXiv API sorted by `submittedDate` and diff against the set.
- Decide the insertion point by **anchor, not assumption** — see pitfalls.

### Phase 1 — Write or expand entries
- Load `references/entry_format.md` for the exact six-field contract, tone rules, and math rules.
- Split entries into batches (~14 each) with `scripts/parse_report.py`.
- Dispatch agents with the prompt templates in `scripts/agent_prompts/` (`expand_principles.md`, `write_new_entries.md`). Each agent must **read the full paper** before writing and output a JSON of `id -> text`.
- Merge outputs with a Lambda-based replacement (never a raw string as regex replacement) via `scripts/merge_entries.py`.

### Phase 2 — Build the document structure
- Load `references/doc_structure.md` for the full chapter skeleton (TOC, plain-language logic map, chronological route chapters, per-route conclusions, closing contradictions, candidate directions, errata).
- Add a clickable TOC with explicit HTML anchors via `scripts/build_toc.py`; each entry and chapter gets an anchor, each chapter header gets a `[↑目录](#toc)` backlink.

### Phase 3 — Research directions (optional)
- Read the whole survey (title/motivation/conclusion per entry) plus the project's own threat index / prior plans to avoid collisions.
- Draft candidates, then dispatch independent agents to review from novelty/dedup, feasibility/budget, and venue-value angles. Revise and append as a final chapter. See `references/doc_structure.md`.

### Phase 4 — Figures: fetch, render, crop, embed
- Load `references/figure_workflow.md` for the complete standard.
- Fetch in priority order: arXiv HTML figure → arXiv PDF crop → official page/GitHub. Use `scripts/fetch_figure.py` for bulk fetch and `scripts/reextract_figure.py` for faithful PDF crops.
- Convert SVGs to PNG with `scripts/svg_to_png.py` (cairosvg) — PyMuPDF silently drops `<use>` glyph text.
- **Visually audit every image with the Read tool** (agents, batched) using `scripts/agent_prompts/review_figures.md`. Fix blank boxes / body-text crops / wrong-figure by re-cropping from the source PDF.
- Embed with `scripts/embed_figures.py`: insert `![方法主图：caption](figures/ref_<id>.png)` right after each entry's anchor, leaving all six fields byte-identical.

### Phase 5 — Verify
- Run `scripts/verify_report.py`: 219 unique entries, six fields exactly once each, anchors ↔ links balanced, all image files exist, no broken macros.
- Read `references/pitfalls.md` before any edit operation — it records every bug hit in the canonical build.

## Environment Notes

- On Windows, the bundled Git Bash shim lacks `ls`/`tail`/`dirname`. Use Python (`-c` or scripts) for all file listing and piping.
- The managed Python lacks third-party libs. For figure work use a system Python that has `fitz`, `PIL`, `requests`, `bs4` (locate a system Python that has them). For cairosvg, create an isolated virtual environment and `pip install cairosvg pillow` (download is slow, ~3 min).
- Write temporary helper scripts to files rather than long `python -c` one-liners containing backticks or `$`.

## Optional links to sibling skills

All links below are **conditional**: activate a handoff only when the named sibling skill is actually installed in the environment (check for its `SKILL.md` in the skills directory). If it is absent, ignore that bullet and continue with this skill's native workflow — no capability is lost.

- **If `lm-arch-bottleneck-scout` is installed**: the survey's per-paper `创新点动机` and `原理方法` fields are a ready-made "previous bottleneck → solving move → new bottleneck" corpus. After Phase 1, feed them into that skill's `case-library.md` to build the lineage map before drafting Chapter 9. Conversely, use its "谱系坐标 + 上一代自身制造的新瓶颈" rule as a mechanical dedup check on each candidate (reject a candidate that lands on the same bottleneck as an existing lineage entry).
- **If `scaling-law-frontier-scout` is installed**: map each entry's `对比的性能指标项目` + `结论` to that skill's `paper_note.json`, and treat every survey update (new papers appended) as its "base `last_updated` 之后的增量", triggering targeted search instead of a full re-scan. When drafting Chapter 9, run candidates through its `direction_card.md` template and five-dimension venue scoring so the chapter becomes falsifiable direction cards (assumption, evidence, budget, kill criteria) rather than opinion-only proposals.
- The exact field-to-field mapping is in `references/handoff_format.md`; load it only when a sibling skill is present.

## Resources

- `references/entry_format.md` — six-field contract, plain-language style, detailed method writing, LaTeX macro safety, worked examples.
- `references/doc_structure.md` — complete document skeleton and research-direction chapter format.
- `references/figure_workflow.md` — figure sourcing, rendering, cropping, visual-audit, and embedding standards.
- `references/pitfalls.md` — exhaustive pitfall list with fixes.
- `references/handoff_format.md` — conditional handoff schema to the two scout skills (load only if installed).
- `scripts/` — reusable, parameter-driven scripts (parse, fetch, crop, svg→png, embed, TOC, merge, verify) and agent prompt templates under `scripts/agent_prompts/`.
- `assets/example_report.md` — an **anonymized format skeleton**; its appendix has 2 real entries as style examples. Format/style reference ONLY, never a content source.
- `assets/figures/` — sample figure files demonstrating the embed naming convention. The images are real paper figures from a prior survey; use them ONLY to understand layout, never copy them into a new report. New reports fetch their own figures from their own papers.
