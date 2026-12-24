# Alignment Review Report — FoodSense AI Major Project Report

**Date:** 25 October 2026
**Source document (unmodified):** `FoodSense_AI_Documentation_Modified.docx`
**Corrected output:** `FoodSense_AI_Report_Alignment_Corrected.docx` / `.pdf` (77 pages)
**Tooling:** python-docx 1.2.0 (XML edit), Word COM export, PyMuPDF (measurement)

---

## 1. Scope and Method

The existing editable Word document was modified in place (no recreation). Every one of
the **77 rendered pages** was inspected — line-gap geometry was measured
programmatically for every text line in the PDF, and every page was then reviewed
visually from 100-dpi renders (20 montage sheets covering pages 1–77).

Alignment was decided by content type:

| Content | Alignment applied |
|---|---|
| Chapter / title headings (e.g. `CHAPTER 5 — RESULTS, TESTING, AND DISCUSSION`, `5.x` section headings are left as typeset) | Centered (unchanged) |
| Continuous academic prose (abstract, certificate, chapter body paragraphs) | Justified — **only where it renders cleanly** |
| Numbered lists, bullet lists, pipeline-stage enumerations | Left |
| Technical description blocks (`Configuration 1:`, `OCR Benchmark Results:`, etc.) | Left |
| Pseudocode / code blocks (Appendix 7.5–7.6, OCR/API output samples) | Left |
| Reference entries `[1]`–`[24]` | Left, existing 0.4″ hanging indent preserved |
| Abstract `Keywords:` line | Left |
| Figure captions | **Left** (see §5, decision note) |
| Table captions | Left (unchanged — already left) |
| Table cells | Per-column majority normalization; numeric metric columns of Tables 5.3/5.4 right-aligned |

### Justification retention rule
A justified paragraph was left-aligned only if its typical inter-word gap exceeded
**6.5 pt** or any line's gap exceeded **8.5 pt** (natural gap for 12 pt Times in this
layout ≈ **3.0 pt**; visually calibrated — gaps ≥ 9 pt are clearly awkward).
All other justified prose was kept justified.

---

## 2. Changes Applied (from `change_log.json`)

| Category | Count |
|---|---|
| Body paragraph alignment changes | **91** (75 justify→left, 16 center→left) |
| — of which justified prose with excessive stretch | 25 |
| — of which lists / stage enumerations | 23 |
| — of which technical description blocks | 10 |
| — of which figure captions (center→left) | 16 |
| — of which reference entries | 24 |
| — of which code/pseudocode blocks | 2 |
| — of which abstract `Keywords:` line | 1 |
| Hanging indents added to pure lists | **17** (numbered 0.18″, bullets 0.10″; mixed intro+bullet paragraphs left-aligned without indent) |
| Table cell alignment changes | **51** (18 left→right for numeric metric columns of Tables 5.3/5.4; 24 to column majority in Tables 2.1, 3.1–3.3, 4.2–4.4, 5.5) |
| List-of-Tables stray-indent fixes | **14** (283-twip indent removed so entries align with header; alignment value unchanged) |
| **Total logged changes** | **175** |

No manual spaces or tabs were introduced or removed in body text; no text content was
altered anywhere (verified — see §3).

---

## 3. Verification Results (all automated + visual checks passed)

**Structural diff (source vs corrected):**
- Body paragraphs 397 → 397 · tables 107 → 107 · embedded figures 18 → 18 · section geometry (A4, 1″ margins) identical
- **Text changes: 0** in body and in all table cells
- Alignment transitions match the change log exactly (91 body, 51 cell)

**Remaining justified text:**
- 92 body paragraphs remain justified — all continuous prose; **none contain bullets, numbers, code, or references**
- Re-measuring the **corrected** PDF: every justified paragraph is within rule —
  worst paragraph typical gap **6.5 pt**, worst single line **8.3 pt** (both under the
  6.5 / 8.5 pt limits); median paragraph gap dropped from 3.59 pt to 3.00 pt document-wide
- Zero justified paragraphs remain in any table cell

**Pagination integrity (corrected PDF vs original PDF):**
- Both 77 pages; per-page word counts identical on every page, including the same
  low-word pages — **no reflow occurred**
- Chapter start pages match the maintained TOC exactly:
  Ch 1 → body p.1 · Ch 2 → 8 · Ch 3 → 14 · Ch 4 → 27 · Ch 5 → 40 · Ch 6 → 53 · Ch 7 → 56 · References → 63
- **List of Figures: 16/16 page numbers verified correct · List of Tables: 14/14 verified correct**
- Footer numbering intact: front matter II–XIII (title page suppressed by design), body 1–64
- No blank pages introduced; no stranded headings detected (no heading is the last line of any page)

**Visual inspection of all 77 pages confirmed:**
- Numbered/bullet lists wrap with correct hanging indents (wrapped lines align to text, not markers)
- Tables: consistent column alignment, right-aligned numeric metrics in Tables 5.3/5.4
- Code/pseudocode blocks (pp. 57–59) fully left-aligned, no ragged justification
- References (pp. 63–64) left-aligned with clean hanging indents
- All figure and table captions left-aligned and consistent
- Chapter openings, LOF/LOT, and TOC pages unaffected; university template, headers/footers, page numbering preserved

---

## 4. Pages/Items Noting Pre-existing Issues (NOT caused by this correction)

These were identical in the source document and were deliberately left untouched; they
may deserve attention in a future editing pass:

1. **Body page 52 (PDF p. 65) is blank** — pre-exists in the original (chapter-break
   pagination). No footer/text other than the numeral. Verify this is intended before
   final submission.
2. **Table 5.5 (body p. 47 / PDF p. 60)** — very narrow metric columns cause mid-word
   header wrapping ("Precisio", "Recal", "F1-Scor e") and right-aligned digits wrapping
   to a second line. Confirmed pixel-identical in the original PDF; fixing it requires
   column-width changes (out of scope for an alignment-only pass). **Manual inspection
   recommended.**
3. **Cover page (PDF p. 1)** — an ~11 pt gap between each author's name and roll number
   comes from literal spaces inside the centered line ("G. Akhil␣␣␣␣(2311CS030139)").
   Pre-existing, cosmetic, and not a justification artifact; left as-is to keep text
   unchanged.

---

## 5. Decisions Taken (reversible if the supervisor prefers otherwise)

- **Figure captions changed from centered to left** to match the already-left table
  captions and the task's content-type rule. If centered figure captions are preferred,
  this is a one-command revert (16 paragraphs, listed in `change_log.json`).
- **Justified prose was kept justified** wherever it renders cleanly — the report body
  retains its academic justified look; only genuinely stretched paragraphs were switched
  to left.
- **Hanging indents** were added only to pure list paragraphs (numbered 0.18″,
  bullets 0.10″) so list continuation lines align under the text, not the marker;
  paragraphs that introduce a list keep left alignment without an extra indent.
- **Numeric metric columns** (accuracy ± std-dev, support counts) in Tables 5.3 and 5.4
  are right-aligned per standard practice; all other table cells follow their column
  majority.

---

## 6. Files

| File | Purpose |
|---|---|
| `FoodSense_AI_Report_Alignment_Corrected.docx` | Corrected editable report |
| `FoodSense_AI_Report_Alignment_Corrected.pdf` | Exported PDF (77 pp, verified) |
| `Alignment_Review_Report.md` | This report |
| `FoodSense_AI_Documentation_Modified.docx` | Original source — **unmodified** |

Supporting evidence (change log, per-paragraph gap statistics, before/after gap
analyses, renders) retained in the working directory
`C:\Users\jeeva\AppData\Local\Temp\opencode\foodsense_alignment\`
(`change_log.json`, `change_summary.txt`, `para_stats.tsv`, `para_stats_after.tsv`,
`gaps_after.txt`, `render_after\`).
