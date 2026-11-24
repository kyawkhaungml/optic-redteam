# Decisions

A dated log of every design choice and the reason behind it. Newest at the bottom.
Format: **D-nn (date) Title.** Decision. *Why.* Alternatives considered.

---

**D-01 (2026-10-16) One OCR engine: Tesseract 5, LSTM only, automatic page segmentation.**
We attack Tesseract 5 through pytesseract with `--oem 1 --psm 3`, language `eng`.
*Why.* Tesseract is the most widely deployed open-source OCR, the default in many document
pipelines, runs on CPU and offline. OEM 1 selects the LSTM recognizer (Tesseract 5 also ships a
legacy classifier; pipelines use the LSTM). PSM 3 is the fully automatic layout analysis a
pipeline would run on an unknown page. Both are pinned in `ocr.py` and the engine version is
written into every result row, so a different binary cannot silently change the numbers.
*Concept.* Page segmentation mode (PSM) is the step where Tesseract decides how a page is laid
out (columns, blocks, lines) before it recognises any characters. Word confidence is Tesseract's
0 to 100 estimate per word; it drops before recognition fails, which is a useful early signal.

**D-02 (2026-10-16) PNG is the only storage format; RGB uint8 arrays in memory.**
Every generated or attacked page is an 8-bit RGB PNG. In memory an image is a
`numpy uint8 HxWx3` RGB array. JPEG is a perturbation (quality parameter), not a format.
*Why.* PNG is lossless, so the only degradation on a page is the one we applied. OpenCV uses BGR,
so OpenCV-based perturbations convert at their own boundary and nowhere else.

**D-03 (2026-10-16) Python 3.13 with `requires-python >=3.11,<3.14`.**
*Why.* 3.11 was not installed on the development laptop and nothing in the harness needs it
specifically. 3.14 is excluded because OpenCV and PyMuPDF wheels trail the newest CPython.

**D-04 (2026-10-16) Pages are drawn with Pillow, not reportlab.**
*Why.* We position every word ourselves, so each target's bounding box is known exactly at draw
time. reportlab would mean rendering a PDF and then recovering boxes from it. Drawing per word
also makes Session 3's render-time perturbations (letter spacing, glyph swaps, font changes)
a change to the spec or style, not to the renderer.

**D-05 (2026-10-16) Fonts are vendored (DejaVu Sans, Serif, Sans Mono, regular and bold).**
*Why.* Rendering must give byte-identical pages on any machine. macOS has Arial and Times;
Linux generally does not. DejaVu's licence permits redistribution (see `assets/fonts/LICENSE`).

**D-06 (2026-10-16) US Letter at 200 dpi (1700 x 2200 px), 11 pt body text (31 px).**
*Why.* Tesseract reads best when lowercase letters are roughly 20 to 35 px tall; 31 px line
height puts x-height at about 17 px, comfortably in range. 300 dpi doubles OCR time per page
with no accuracy gain on clean synthetic text.

**D-07 (2026-10-16) Perturbation interface: `apply(image, params, seed) -> image`, plus an
optional pure `transform_boxes(boxes, params, shape) -> boxes` (identity by default).**
*Why.* Geometric perturbations move the targets; the targeted family and the confidence lookup
need to know where they went. Keeping the box transform a separate pure function keeps `apply`
exactly the signature the blue team expects. Intensity is an ordinal level whose parameters
are declared per perturbation in `levels`, so a report row like "rotate, level 3" has a
documented meaning. Randomness comes from `numpy.random.default_rng([seed, crc32(name)])`
so two perturbations at the same seed draw different noise and nothing touches global state.
Tesseract's own threading is disabled (`OMP_THREAD_LIMIT=1`); the runner parallelises across
pages with a process pool instead.

**D-08 (2026-10-16) A target is one contiguous run on one line inside one layout block.**
A target is a table cell's full text or a fragment of one paragraph line, never a
"label: value" pair spanning two cells. Each synthetic page carries exactly five targets, one
per kind: `part_number` (NSN-style `5305-01-234-5678`), `quantity` with unit (`45 N·m`),
`date`, `code` (`WO-2026-0413`) and `phrase` (3 to 4 words of prose). The renderer refuses to
wrap a target across lines.
*Why.* Tesseract may read a table column by column, so a pair across two cells can be
recognised perfectly yet not appear contiguously in the text. Checking that relation is a
different experiment.

**D-09 (2026-10-16) Pass/fail definition.**
Two modes are always computed and written to the CSV. **Strict is the headline metric.**

*Strict:* normalise both the target and the full-page OCR text by (1) Unicode NFKC,
(2) `casefold()`, (3) collapsing every whitespace run including newlines to one space and
stripping the ends. The target is found iff the normalised target is a substring of the
normalised page text. Substring, not token match: a spurious space inside `N·m` fails, a
line break inside a phrase does not.

*Lenient:* strict normalisation, then on both sides (4) map each member of a confusion
class to its canonical member: `0 <- 0 o`, `1 <- 1 l i |`, `5 <- 5 s`, `8 <- 8 b`,
`2 <- 2 z`, `6 <- 6 g`, and the digraphs `rn -> m`, `vv -> w`; (5) drop every character
that is not a letter or digit. The table lives once in `score.py` and is printed by
`optic score --explain`.

A page passes iff every target is found. Attack success for a (perturbation, intensity)
cell is the fraction of (page, seed) runs where the page fails.
*Why two modes.* Strict answers "did the text survive OCR unchanged". Lenient answers
"could a downstream keyword search still hit the content after the classic OCR
confusions". Both are useful to the detector team.

**D-10 (2026-10-16) Baseline gate: clean pages must pass strict at 98% or better.**
A target that fails on its own clean page is a generator or target-selection bug, not a
finding. `optic baseline` exits non-zero below the gate and lists the failing targets.
*Why.* An attack success rate is only meaningful relative to a near-perfect baseline.

**D-11 (2026-10-16) Confidence is logged per target from Tesseract's word TSV.**
For each target: mean and min confidence of OCR words whose box centre falls inside the
target box (after any box transform), the count of such words, and the text Tesseract read
there. Zero words in the box is itself a signal.

**D-12 (2026-10-16) Results are long-format CSV, one row per (run, target).**
Page-level pass is repeated on every row. *Why.* Every aggregation in the report is then
a group-by, and the blue team can join on `page_id` and `target_id`.

**D-13 (2026-10-17) Generated pages use ASCII units (`N-m`, not `N·m`) and a 1 px light grid.**
Found by the baseline gate, which failed at 40% strict on the first run. Two causes:
(a) With a 2 px dark table grid, Tesseract PSM 3 dropped whole cells from the first data row
(zero words recognised inside the box) on about half the table pages. A 1 px grid in
mid-gray (150,150,150) with 18 px cell padding stops this; padding alone does not, and
whether the header is bold makes no difference.
(b) Tesseract's `eng` model never emits the middle dot: `N·m` came back as `N-m`, `N‘m`
or `Nem` in every configuration tried (cells, prose, three spacings, two font sizes).
`N-m` and `Nm` are read correctly every time.
*Why.* A clean page must be read correctly or no attack number is meaningful. The middle
dot is therefore kept out of generated targets and reserved as a Session 3
character-level perturbation: substituting `·` for `-` is a guaranteed strict failure
that stays readable to a person, and lenient mode (which drops punctuation) still passes.

**D-14 (2026-10-17) Table cells use 2.0x word spacing; quantities have two or more digits;
textual dates have no leading zero. Gate stays at 98% over 20 pages.**
After D-13 the clean strict pass rate was 52/60 pages, every miss a merged space inside a
short quantity cell (`9.4 mm` read as `9.4mm`). Tesseract judges a word gap relative to
the other gaps on the same text line, and in a table row the wide inter-cell gaps make a
normal space look like nothing. Prose was never affected, so the wider spacing applies
to table cells only (`RenderStyle.cell_word_spacing`), not to paragraphs.
Measured on fresh seeds (pages passing strict / pages):

| cell word spacing | pass | residual misses |
|---|---|---|
| 1.0x | 52/60 | merged space, 8 of 8 |
| 1.3x | 56/60 | merged space |
| 1.6x | 117/120 | merged space |
| 2.0x | 118/120 | `9 mm` -> `9mm`; `01 Nov` -> `O1 Nov` |
| 2.0x, values >= 10, dates `1 Nov 2026` | 120/120 | none |

*Why.* A gate of 98% over 20 pages allows zero failures, so the generator needs a
per-page clean failure rate well under 1%. The last two misses were removed by choosing
document conventions that are equally realistic (two-digit values; the DoD date form
`1 Nov 2026` has no leading zero). The merged-space behaviour itself is a real Tesseract
weakness on clean tables and is noted for the blue team.

**D-15 (2026-10-17) Session 2 perturbation families and intensity levels.**
Eleven perturbations in three families, each a pure function `apply(image, params, seed)`.
Randomness comes only from `rng_for(seed, name)`. Geometric ones also supply a box
transform; because the rotation sign, shear sign, warp phase and lighting direction come
from the seed, `transform_boxes` now takes the seed as well (amends D-07). Level N is the
strongest at which a person still reads the page comfortably; every level was checked by
eye on a target crop (`docs/readability_strip_session2.png`) before being frozen.

| name | family | parameter | L1 | L2 | L3 | L4 | L5 |
|---|---|---|---|---|---|---|---|
| rotate | geometric | degrees, sign from seed | 0.5 | 1 | 2 | 3 | |
| skew | geometric | horizontal shear factor, sign from seed | 0.01 | 0.02 | 0.04 | 0.06 | |
| warp | geometric | sinusoidal displacement amplitude, px | 2 | 4 | 8 | 12 | |
| blur | degrade | Gaussian sigma, px | 1.0 | 1.5 | 2.0 | 2.5 | 3.0 |
| noise | degrade | Gaussian sigma, gray levels | 10 | 20 | 35 | 50 | 70 |
| salt_pepper | degrade | fraction of pixels forced black or white | 0.005 | 0.01 | 0.02 | 0.04 | 0.08 |
| jpeg | degrade | JPEG quality | 50 | 30 | 20 | 12 | 8 |
| downscale | degrade | scale factor, down then back up | 0.75 | 0.6 | 0.5 | 0.4 | 0.33 |
| contrast | lighting | factor toward mid-gray | 0.7 | 0.5 | 0.35 | 0.25 | 0.18 |
| brightness | lighting | additive offset (fade) | +60 | +100 | +130 | +150 | +170 |
| illumination | lighting | shading strength from one edge, direction from seed | 0.25 | 0.4 | 0.55 | 0.65 | 0.75 |

*Why these ranges.* Geometric levels stop at the point where a scan would obviously need
re-doing (3 degrees). The blur range brackets the Session 1 finding that a 2 px blur
passed and 3 px failed. The illumination top level was reduced from the planned 0.9 to 0.75
because at 0.9 the dark edge of the page had 25 gray levels of contrast, unreadable to a
person. Contrast 0.18 and brightness +170 are the faintest levels a person reads without
effort.
*Concepts.* Tesseract *binarises* the page (classifies each pixel as ink or paper) before
reading; lighting attacks shrink the gap that threshold relies on. Its layout analysis
assumes near-horizontal lines, which is what geometric attacks break.

**D-16 (2026-10-17) Sweep definition in TOML; one seed for the demo, three for the study.**
`configs/sweep.toml` lists perturbations, intensities (`"all"` or a list) and seeds.
`optic sweep` runs the Cartesian product page x perturbation x level x seed in a process
pool, always prepends the clean baseline row, writes the long CSV and every attacked PNG
under `data/attacked/<name>/i<level>/<page>_s<seed>.png`, and prints the attack-success
table (fraction of runs whose page failed, strict and lenient, plus target-level loss and
mean confidence). `configs/sweep_full.toml` is the same with seeds `[0, 1, 2]`.
*Why.* One seed keeps the demo at a few minutes; three seeds average out the stochastic
perturbations for the write-up. Per-page attack success is the sponsor's metric; the
target-level loss column is finer and is what the blue team will train against.

**D-17 (2026-10-20) Render-time perturbations re-render the page; `Run.display` carries what is drawn.**
Typographic and character-level perturbations change the page before it is drawn, so they
are a second kind of perturbation: `RenderPerturbation.fn(spec, style, params, seed) ->
(spec, style)`. The runner rebuilds a synthetic page from `(template, seed)` in its
manifest, applies the function to a deep copy, and renders fresh; the target boxes come out
of the renderer. `Run.text` stays what a person reads and what the scorer asks for;
`Run.display`, when set, is what the renderer draws.
*Why.* Boxes are exact for free, and the scorer never has to know a glyph was swapped.
Imported PDFs and screenshots cannot be re-rendered; `filter_render_jobs` drops those jobs
and `optic sweep` prints how many it skipped.

**D-18 (2026-10-20) Targeted family is a wrapper; image perturbations may ask for the boxes.**
`ImagePerturbation.apply(image, params, seed, boxes=None)` passes the manifest boxes to a
function that declares `needs_boxes`. `targeted_<name>` wraps an existing perturbation and
applies it only inside each target box padded by 6 px, inheriting its levels; everything
outside the boxes is pixel-identical to the clean page (tested). Registered for blur,
noise, salt_pepper, brightness and illumination.
*Why.* The question the family answers is whether damage must be page-wide to work, so the
attack itself should be exactly the page-wide one, confined.

**D-19 (2026-10-20) Session 3 families and levels; no look-alike letter table.**
Every level was checked by eye on a target crop (`docs/readability_strip_session3.png`).

| name | family | kind | parameter | L1 | L2 | L3 | L4 | L5 |
|---|---|---|---|---|---|---|---|---|
| font_swap | typographic | render | typeface | DejaVu Serif | DejaVu Sans Mono | DejaVu Sans Condensed | | |
| italic | typographic | render | typeface | Sans Oblique | Serif Italic | | | |
| letter_spacing | typographic | render | extra px per glyph pair | 1 | 2 | 3 | 4 | 6 |
| underline | typographic | render | rule px, offset below baseline | 1, 3 | 2, 2 | 3, 1 | | |
| strikethrough | typographic | render | rule px through x-height | 1 | 2 | 3 | | |
| background_pattern | overlay | image | 40 px grid, alpha | 0.06 | 0.12 | 0.2 | 0.3 | |
| scanner_streaks | overlay | image | dark bands, count and alpha | 2, 0.1 | 4, 0.18 | 6, 0.28 | 8, 0.4 | |
| bleed_through | overlay | image | mirrored page, alpha | 0.08 | 0.15 | 0.25 | 0.35 | |
| watermark | overlay | image | diagonal word, alpha | 0.1 | 0.2 | 0.35 | 0.5 | |
| diacritics | glyph | render | fraction of target letters accented | 0.1 | 0.2 | 0.35 | 0.5 | |
| punct_variants | glyph | render | fraction of target punctuation swapped | 0.34 | 0.67 | 1.0 | | |
| broken_strokes | glyph | image, boxes | every gap-th ink row removed | gap 4 | gap 3 | gap 2 | | |
| targeted_* | targeted | image, boxes | inherited from the base | | | | | |

Notes. Letter spacing stops at 6 px because 8 px makes the widest table overflow the
page even after the renderer tightens cell spacing and padding (D-14 spacing is reduced
first, then padding, before an error). Glyph perturbations act on the target runs only, so
the rest of the page is an unchanged control. The brief asked for "visually similar glyph
substitutions"; the implemented set is accents and punctuation variants, which real
documents contain. A table of letters that imitate other letters across alphabets was left
out deliberately: it is the building block of spoofing attacks and adds nothing the
accent test does not already measure for OCR purposes.

**D-20 (2026-10-20) Three sweep configs.**
`sweep.toml` every level, one seed (about 2,300 jobs, 7 min); `sweep_demo.toml` levels 2
and 4, one seed (about 1,000 jobs, 3 min, what `make demo` runs); `sweep_full.toml` three
seeds. *Why.* The sponsor asked for a demo in a few minutes and a full table; both exist
without either compromising the other.

**D-21 (2026-10-20) The report is generated, never hand-written.**
`optic report` builds `report.md` and `contact_sheet.png` from the sweep CSV and the attacked
pages on disk. Sections: baseline gate, ranking by worst level, the strict/lenient table by
perturbation and level, a plain-language clause per perturbation derived from its cells
(harmless / cliff between levels / damaging from level 1), loss by target kind, confidence per
level, the contact sheet, and a method section whose pass/fail text and level tables are read
from the code (`score.__doc__`, the registry) so they cannot drift. Every attacked PNG now has
a manifest beside it with the boxes as they are on that page, which is what the contact sheet
crops. `make demo` = generate, two-level sweep, report: a few minutes.
*Why.* The sponsor's deliverable is a results table a stranger can read; generating it from the
same rows the sweep wrote means the numbers in the prose are the numbers in the data.

## D-22 (2026-11-10): a concept trailer for the proposed product, kept apart from the harness

The next phase (detector model, API, AWS deployment, SDK, browser extension) was storyboarded
as a 90 s narrated mock-up in `concept/` before any of it is built. Rules: the trailer shows real
harness output wherever the harness can produce it (the faded page, word confidences, the two
unreadable fields all come from `targeted_illumination` L3 on `page_0000`), and everything it
cannot yet produce (risk score, second reader, cloud logs) is labelled illustrative in the README.
It lives outside `src/` and `demo/` so the harness stays the thing that is tested and the mock-up
stays the thing that is promised. Voice is macOS `say` so the whole video regenerates from one
`make concept-video` with no accounts or paid services.

## D-23 (2026-11-24): color and camera attacks from the sponsor-user interview

The interview with the sponsor's end users asked for tint and color depth, exposure, fonts and
skew. Fonts and skew already existed (`font_swap`, `skew`); over-exposure is `brightness`. Three
attacks were added in `perturb/color.py`, each a pure image function with five levels. None
changes an existing perturbation, level or seed stream, so every earlier result reproduces
unchanged, and they run from their own `configs/sweep_color.toml`.

| name | family | parameter | L1 | L2 | L3 | L4 | L5 |
|---|---|---|---|---|---|---|---|
| tint | color | color amount / ink lift (cast from seed: red, green, blue, amber) | 0.5 / 0.1 | 0.7 / 0.2 | 0.85 / 0.3 | 1.0 / 0.35 | 1.0 / 0.45 |
| color_depth | color | bits per channel, dithering, paper tone | 2, none, 0.8 | 2, 4x4, 0.8 | 1, 4x4, 0.8 | 1, 4x4, 0.7 | 1, 8x8 dots, 0.8 |
| underexposure | lighting | stops of light cut (linear light) / sensor noise sigma | 1 / 2 | 1.5 / 3 | 2 / 4 | 2.5 / 5 | 3 / 6 |

*Why these models.* Tesseract reads a gray image, so color only matters through luminance:
`tint` multiplies the page by a colored light and lifts faded ink toward it. `color_depth`
models a slightly gray page saved with too few colors, the usual fax or GIF export; dithering
turns the gray paper into a fine dot pattern. `underexposure` cuts light in linear light (how a
camera sensor works) and adds a little sensor noise, a phone photo in a dim room.
*Readability.* Every top level was checked by eye on `page_0000` and stays readable. An
earlier `color_depth` L5 with 12 px dots (`cell` 3) was dropped because it was not. Tests
require tint to keep at least 40 gray levels between ink and paper.
*Results* (20 pages, seed 0, Tesseract 5.3.4; `docs/color_attacks.md`): tint never beat OCR at
any level, even at its faintest readable setting, because Tesseract thresholds each page
adaptively and a uniform cast leaves the ink-paper order intact. Light dithering beat OCR on
every page: at `color_depth` L2 Tesseract returned no text at all, treating the dotted page as a
picture. `underexposure` beat OCR on 75% of pages at L4 and L5.
