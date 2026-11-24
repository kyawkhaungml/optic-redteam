# Optic red-team harness

Which human-readable perturbations make a mainstream OCR engine fail to read known
target text? This repo generates its own test documents, perturbs them, runs
Tesseract 5, and reports attack success rate by perturbation family and intensity.

Built by Team Optic for "Trust the Source", a Columbia Hacking for Defense project
sponsored by NIWC Pacific. Defensive research on documents we generate ourselves. The
results feed a disagreement-based detector built next by the blue team, which reuses
the perturbation library and the scorer unchanged.

## Reproduce everything

```
brew install tesseract              # one-time; the only non-Python dependency
make setup                          # venv on python3.13, installs `optic`
make demo                           # generate 20 pages -> sweep at 2 levels -> report, about 4 minutes
open data/results/report.md         # the results, with the contact sheet embedded
```

`make sweep && make report` runs every level (about 7 minutes) and writes the full table.
Both are deterministic: the same seed and Tesseract build give byte-identical pages,
attacked pages and CSV. The committed `docs/report.md` and `docs/contact_sheet.png` are the
output of the full run on this laptop (Apple M-series, Tesseract 5.5.3).

## Quick start

```
brew install tesseract      # one-time; the only non-Python dependency
make setup                  # venv on python3.13, installs the package as `optic`
make test
make baseline               # 20 clean pages -> Tesseract -> pass/fail gate
make sweep                  # every perturbation x level on 20 pages (~7 min), prints the table
make sweep-demo             # two levels per perturbation (~3 min)
```

`make baseline` ends with a table like this (Tesseract 5.5.3, Apple M-series laptop,
about 3 seconds for 20 pages across 7 processes):

```
pages: 20   tesseract 5.5.3
page pass   strict 100.0%   lenient 100.0%
target pass strict 100.0%   lenient 100.0%
baseline gate passed (100.0% >= 98%)
```

Everything is deterministic: `optic generate --seed 0` produces byte-identical PNGs on
any machine (fonts are vendored), and Tesseract is pinned to one engine mode with its
own threading disabled, so the same page always gives the same text.

## What a run does

1. **Generate** (`optic generate`): renders synthetic one-page documents (maintenance
   record, memorandum, parts requisition) at US Letter, 200 dpi. Each page carries five
   target strings, one per kind: part number, quantity with unit, date, code, phrase.
   A JSON manifest next to each PNG records every target and its pixel bounding box.
   `optic import-pdf our.pdf -t "45 N-m" -t "WO-2026-0413"` does the same for our own
   PDFs, locating the targets in the text layer. `optic import-image page.png -t ...`
   imports a screenshot or scan, locating the targets with Tesseract on the clean image.
2. **Perturb** (`perturb/`): each perturbation is a pure function
   `(image, params, seed) -> image` with documented intensity levels (DECISIONS D-15).
   Geometric: rotate, skew, warp. Degradation: blur, noise, salt-and-pepper, JPEG,
   downscale. Lighting: contrast, brightness, uneven illumination. Typographic: font swap,
   italic, letter spacing, underline, strikethrough (these re-render the page, so they
   apply to generated pages only). Overlay: background pattern, scanner streaks,
   bleed-through, watermark. Character-level: diacritics, punctuation variants, broken
   strokes. Targeted: blur, noise, specks, fade or shading applied only inside the target
   boxes. Color and camera (added after the sponsor-user interview): tint, color depth,
   under-exposure (`perturb/color.py`, DECISIONS D-23, results in `docs/color_attacks.md`).
   31 perturbations, 134 (perturbation, level) cells.
   `optic list-perturbations` shows what is registered;
   `docs/readability_strip_session2.png` shows one target at every level.
3. **OCR** (`ocr.py`): one Tesseract call per page, `--oem 1 --psm 3`, returning the page
   text plus every word's box and confidence.
4. **Score** (`score.py`): a target is found if its normalised text is a substring of the
   normalised page text. *Strict* mode normalises case and whitespace only. *Lenient*
   mode additionally collapses the classic OCR confusions (0/O, 1/l/I, 5/S, ...) and
   drops punctuation. A page passes when every target is found. `optic score --explain`
   prints the exact rules.
5. **Report** (`optic report`): from the CSV, a Markdown report with the baseline row, a
   ranking, attack success by perturbation and level (strict and lenient), per-family
   summaries, loss by target kind, confidence per level, the pass/fail definition and the
   level tables, plus a contact sheet of one target at every level so a person can confirm
   the pages are still readable.

Results are a long-format CSV, one row per (run, target), in `data/results/`.

## First results (Session 2, 20 pages, one seed, strict mode)

Attack success is the fraction of pages where at least one target was lost. Full table in
`docs/sweep_session2.txt`; the raw rows in `data/samples/sweep.csv`.

| perturbation | weakest level that fails any page | strongest level tested |
|---|---|---|
| noise (Gaussian) | L1 sigma 10: 25% | L3 sigma 35: 100%, L4 and up: nothing recognised at all |
| salt and pepper | L1 0.5% of pixels: 50% strict, 0% lenient | L5 8%: 100% |
| uneven illumination | L2 strength 0.4: 65% | L5: 90% |
| blur | L4 sigma 2.5: 40% | L5 sigma 3.0: 70% |
| rotate | L3 2 degrees: 15% | L4 3 degrees: 45% |
| warp | L4 amplitude 12 px: 45% | |
| brightness (fade) | L1: 5%, flat at about 10% | |
| downscale, jpeg | at most 5% | |
| contrast, skew | 0% at every level | |

Three things worth knowing before reading the numbers:

- **Layout analysis fails before character recognition does.** Under a 40% shading
  gradient, whole phrases disappear from the output with no words detected in their boxes
  at all, while a person reads the page without effort. The same happens with noise.
- **Strict versus lenient tells you what kind of failure it is.** Salt-and-pepper at
  0.5% fails half the pages strictly but none leniently: the specks are read as stray
  punctuation (`78:4 kg,`), not as wrong characters.
- **Fading causes hallucination, not loss.** Faded `WO-2026-8940` comes back as
  `W0O-2026-8940` with the confidence halved.

Session 3 added four families (full table in `docs/sweep_session3.txt`):

| perturbation | result |
|---|---|
| strikethrough | 100% at a 1 px rule; the page is still perfectly readable |
| underline | harmless at 1 px, 100% once the rule touches the descenders |
| letter spacing | 100% strict at 6 px but 5% lenient: the gaps are read as spaces, the letters survive |
| broken strokes (targets only) | 100% at every level |
| diacritics (targets only) | 65% with one letter in ten accented |
| punctuation variants (targets only) | 100% strict, 0% lenient: a hyphen variant is read as something else |
| bleed-through | 65% at a quarter opacity |
| scanner streaks, watermark | harmless until the top level |
| background grid, italics, serif font | harmless at every level |
| targeted fade / shading | far worse than page-wide: fading only the target box loses every page from level 4, where page-wide fade loses 10% |
| targeted noise | far milder than page-wide: local grain does not break the layout stage |

Disk note: `make sweep` writes about 2,300 attacked PNGs (roughly 800 MB, since noisy
images compress badly). They are gitignored; `make clean` removes them.

## Walkthrough video

`demo/` holds a self-playing 3D walkthrough (Three.js) in the same visual language as the
Optic concept demo: sixteen scenes, about four minutes, every page, OCR readout and number taken
from the harness's own output. `demo/SCRIPT.md` is the voice-over script with timings.

```
make demo-open      # play it live in the browser
make demo-video     # render demo/out/optic_redteam_demo.mp4 (1080p, 30 fps, deterministic)
```

Rendering needs two one-time installs: `.venv/bin/pip install playwright && .venv/bin/playwright
install chromium`, and ffmpeg (`brew install ffmpeg`). The page is driven by a single time
variable, so the recorder steps it frame by frame and the MP4 is identical on every run.

## Concept trailer: what the product would look like

`concept/` is a 90-second narrated trailer of the *proposed* product (web app, S3 bucket trigger,
Python SDK, browser extension, AWS architecture). It is a mock-up, not running software: the
screens are HTML driven by a single time variable, the voice is macOS text-to-speech, and the
logo is `concept/logo.svg`. What is real inside it: the page, every word box and confidence, and
the two unreadable fields come from running the harness on `data/attacked/targeted_illumination/i3`
(`concept/build_assets.py`). The risk score, the second reader and the cloud log lines are
illustrative. `concept/SCRIPT.md` has the narration with timings.

```
make concept-video   # assets -> narration (say + ffmpeg) -> concept/out/optic_concept_trailer.mp4
make concept-open    # play it in the browser (audio plays if the narration was built)
```

## Two OCR concepts you need

*Page segmentation* is Tesseract's first step: it decides where the text blocks, lines
and words are before recognising a single character. Most pipeline failures we have seen
so far happen here, not in character recognition. For example a dark 2 px table grid made
Tesseract drop whole cells from a clean page, and a normal word space inside a short
table cell was read as no space because the gaps between cells on the same row were so
much wider.

*Word confidence* is Tesseract's 0 to 100 estimate for each word. It falls before
recognition fails, so the harness logs it per target as an early-warning signal for the
detector.

## Layout

```
src/optic_redteam/
  manifest.py      page manifest schema (targets + boxes); shared with the blue team
  generate/        spec.py (content model), templates.py (seeded documents),
                   render.py (Pillow renderer), pdf_import.py (our own PDFs via PyMuPDF)
  perturb/         base.py (interface + registry), geometric.py, degrade.py, lighting.py,
                   typographic.py, overlay.py, glyph.py, targeted.py, color.py
  report.py        attack-success table, Markdown report, contact sheet
  ocr.py           Tesseract wrapper
  score.py         pass/fail definition, pure
  run.py           job runner (process pool) and CSV
  cli.py           `optic` entrypoint
tests/             pytest; OCR tests skip when tesseract is absent
assets/fonts/      vendored DejaVu fonts (see LICENSE there)
configs/           sweep.toml (demo, 1 seed), sweep_full.toml (3 seeds),
                   sweep_color.toml (the three color and camera attacks)
data/              generated pages and results (gitignored); data/samples is committed
demo/              3D walkthrough of the harness; concept/ narrated mock-up of the proposed product
DECISIONS.md       every design decision, dated, with the reason
```

## Status

Session 1 done: scaffold, generator with manifests, PDF import, OCR wrapper, scorer,
runner, baseline gate at 100%.
Session 2 done: eleven perturbations in three families, `optic sweep`, attack-success
table.
Session 3 done: typographic, overlay, character-level and targeted families, 28
perturbations in all, `optic import-image`.
Session 4 done: `optic report` (Markdown + contact sheet), `make demo`. The red-team
harness is feature-complete for the sponsor's definition of success.
Sponsor-user follow-up: color and camera attacks (tint, color depth, under-exposure) from the
interview's list, with their own sweep (`make sweep-color`) so earlier results are unchanged.
