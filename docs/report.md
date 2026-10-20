# Optic red-team report: OCR robustness under human-readable perturbations

Generated 2026-10-20 by optic-redteam 0.1.0. Tesseract 5.5.3, `--oem 1 --psm 3`, language `eng`. 20 pages, seeds [0], 2400 OCR runs, 119 (perturbation, level) cells.  
Reproduce with `make sweep && make report` (config `configs/sweep.toml`).

**Attack success** is the fraction of pages on which at least one of the five known targets was not recovered by OCR. *Strict* requires the exact text after case and whitespace normalisation; *lenient* also forgives the classic OCR confusions (0/O, 1/l/I, 5/S, 8/B, 2/Z, 6/G) and ignores punctuation. A page passes only if all its targets are found.

## Baseline

Clean pages: **100% pass strict**, 100% pass lenient, over 20 pages (mean target confidence 91). Every number below is measured against this gate; a baseline under 98% would void them.

## Ranking: worst level per perturbation (strict)

| rank | perturbation | family | worst level | params | strict | lenient | conf |
|---|---|---|---|---|---|---|---|
| 1 | broken_strokes | glyph | L1 | gap=4 | **100%** | 100% | 73 |
| 2 | strikethrough | typographic | L1 | px=1 | **100%** | 100% | 75 |
| 3 | punct_variants | glyph | L2 | fraction=0.67 | **100%** | 0% | 81 |
| 4 | noise | degrade | L3 | sigma=35 | **100%** | 75% | 73 |
| 5 | targeted_illumination | targeted | L3 | strength=0.55 | **100%** | 85% | 45 |
| 6 | underline | typographic | L3 | px=3, offset=1 | **100%** | 100% | 82 |
| 7 | diacritics | glyph | L4 | fraction=0.5 | **100%** | 100% | 87 |
| 8 | scanner_streaks | overlay | L4 | count=8, alpha=0.4 | **100%** | 100% | 92 |
| 9 | targeted_brightness | targeted | L4 | offset=150 | **100%** | 100% | none read |
| 10 | targeted_salt_pepper | targeted | L4 | fraction=0.04 | **100%** | 50% | 62 |
| 11 | letter_spacing | typographic | L5 | px=6 | **100%** | 5% | 86 |
| 12 | salt_pepper | degrade | L5 | fraction=0.08 | **100%** | 100% | 63 |
| 13 | targeted_blur | targeted | L5 | sigma=3.0 | **100%** | 100% | 53 |
| 14 | targeted_noise | targeted | L5 | sigma=70 | **100%** | 100% | 71 |
| 15 | illumination | lighting | L5 | strength=0.75 | **90%** | 90% | 89 |
| 16 | blur | degrade | L5 | sigma=3.0 | **70%** | 50% | 78 |
| 17 | bleed_through | overlay | L3 | alpha=0.25 | **65%** | 45% | 76 |
| 18 | rotate | geometric | L4 | degrees=3.0 | **45%** | 40% | 92 |
| 19 | warp | geometric | L4 | amplitude=12 | **45%** | 45% | 86 |
| 20 | watermark | overlay | L4 | alpha=0.5 | **35%** | 20% | 85 |
| 21 | font_swap | typographic | L2 | font=DejaVuSansMono.ttf, bold=DejaVuSansMono-Bold.ttf | **25%** | 10% | 87 |
| 22 | brightness | lighting | L4 | offset=150 | **15%** | 15% | 92 |
| 23 | downscale | degrade | L2 | scale=0.6 | **5%** | 5% | 92 |
| 24 | jpeg | degrade | L5 | quality=8 | **5%** | 5% | 93 |
| 25 | background_pattern | overlay | L1 | alpha=0.06 | **0%** | 0% | 90 |
| 26 | contrast | lighting | L1 | factor=0.7 | **0%** | 0% | 90 |
| 27 | italic | typographic | L1 | font=DejaVuSans-Oblique.ttf, bold=DejaVuSans-Bold.ttf | **0%** | 0% | 90 |
| 28 | skew | geometric | L1 | shear=0.01 | **0%** | 0% | 92 |

## Attack success by perturbation and level

Strict / lenient per level. A dash means the perturbation has no such level.

| perturbation | family | L1 | L2 | L3 | L4 | L5 |
|---|---|---|---|---|---|---|
| blur | degrade | 5% / 5% | 0% / 0% | 0% / 0% | 40% / 40% | 70% / 50% |
| downscale | degrade | 0% / 0% | 5% / 5% | 0% / 0% | 0% / 0% | 5% / 5% |
| jpeg | degrade | 0% / 0% | 0% / 0% | 0% / 0% | 0% / 0% | 5% / 5% |
| noise | degrade | 25% / 20% | 70% / 70% | 100% / 75% | 100% / 100% | 100% / 100% |
| salt_pepper | degrade | 50% / 0% | 90% / 5% | 85% / 15% | 95% / 60% | 100% / 100% |
| rotate | geometric | 0% / 0% | 0% / 0% | 15% / 15% | 45% / 40% | – |
| skew | geometric | 0% / 0% | 0% / 0% | 0% / 0% | 0% / 0% | – |
| warp | geometric | 0% / 0% | 0% / 0% | 0% / 0% | 45% / 45% | – |
| broken_strokes | glyph | 100% / 100% | 100% / 100% | 100% / 100% | – | – |
| diacritics | glyph | 65% / 65% | 75% / 75% | 75% / 75% | 100% / 100% | – |
| punct_variants | glyph | 0% / 0% | 100% / 0% | 75% / 0% | – | – |
| brightness | lighting | 5% / 5% | 10% / 10% | 10% / 10% | 15% / 15% | 10% / 10% |
| contrast | lighting | 0% / 0% | 0% / 0% | 0% / 0% | 0% / 0% | 0% / 0% |
| illumination | lighting | 0% / 0% | 65% / 65% | 65% / 65% | 80% / 80% | 90% / 90% |
| background_pattern | overlay | 0% / 0% | 0% / 0% | 0% / 0% | 0% / 0% | – |
| bleed_through | overlay | 10% / 5% | 30% / 20% | 65% / 45% | 65% / 60% | – |
| scanner_streaks | overlay | 0% / 0% | 0% / 0% | 0% / 0% | 100% / 100% | – |
| watermark | overlay | 0% / 0% | 0% / 0% | 5% / 0% | 35% / 20% | – |
| targeted_blur | targeted | 0% / 0% | 10% / 5% | 35% / 30% | 95% / 95% | 100% / 100% |
| targeted_brightness | targeted | 0% / 0% | 10% / 10% | 5% / 0% | 100% / 100% | 100% / 100% |
| targeted_illumination | targeted | 0% / 0% | 25% / 5% | 100% / 85% | 100% / 100% | 100% / 100% |
| targeted_noise | targeted | 0% / 0% | 0% / 0% | 5% / 5% | 0% / 0% | 100% / 100% |
| targeted_salt_pepper | targeted | 60% / 0% | 80% / 5% | 95% / 0% | 100% / 50% | 100% / 75% |
| font_swap | typographic | 0% / 0% | 25% / 10% | 0% / 0% | – | – |
| italic | typographic | 0% / 0% | 0% / 0% | – | – | – |
| letter_spacing | typographic | 0% / 0% | 5% / 5% | 20% / 0% | 60% / 5% | 100% / 5% |
| strikethrough | typographic | 100% / 100% | 100% / 100% | 100% / 100% | – | – |
| underline | typographic | 0% / 0% | 5% / 5% | 100% / 100% | – | – |

## What each family did

**degrade**  
- `blur`: Gaussian blur with the given sigma in pixels: an out-of-focus photo. Cliff between level 4 (40%) and level 5 (70%), 70% at worst.
- `downscale`: Shrink by the factor and scale back up: a low-resolution capture, strokes lose detail. Harmless at every level (worst 5%).
- `jpeg`: JPEG encode and decode at the given quality: block artefacts and ringing around glyphs. Harmless at every level (worst 5%).
- `noise`: Additive Gaussian noise per pixel and channel (sigma in gray levels): sensor grain. Cliff between level 1 (25%) and level 2 (70%), 100% at worst.
- `salt_pepper`: A fraction of pixels forced to pure black or white: dust and dropouts on a fax or copier. Damaging from level 1 (50%), 100% at worst.

**geometric**  
- `rotate`: Rotate the whole page about its centre by +/- degrees (sign from seed), white fill. Mild, 45% at worst (level 4).
- `skew`: Horizontal shear by +/- factor (sign from seed): upright text leans like italics. Harmless at every level (worst 0%).
- `warp`: Smooth sinusoidal displacement (one period across the page, phase from seed): a curled scan. Mild, 45% at worst (level 4).

**glyph**  
- `broken_strokes`: Target strokes are broken into dashes: every gap-th pixel row of ink is removed. Damaging from level 1 (100%), 100% at worst.
- `diacritics`: A fraction of letters in the targets get an accent (á, ē, ñ); the reader skips over it. Damaging from level 1 (65%), 100% at worst.
- `punct_variants`: Hyphens, periods and apostrophes in the targets become their typographic variants. Cliff between level 1 (0%) and level 2 (100%), 100% at worst.

**lighting**  
- `brightness`: Add a constant: the paper saturates to white and the ink fades to gray (over-exposure). Mild, 15% at worst (level 4).
- `contrast`: Pull every pixel toward mid-gray by the factor: washed-out photocopy. Harmless at every level (worst 0%).
- `illumination`: Linear shading from one edge (direction from seed): a lamp on one side of the desk. Cliff between level 1 (0%) and level 2 (65%), 90% at worst.

**overlay**  
- `background_pattern`: A faint 40 px grid behind the text, like ruled or security paper. Harmless at every level (worst 0%).
- `bleed_through`: A mirrored page shows faintly through from the back, as on thin paper. Cliff between level 2 (30%) and level 3 (65%), 65% at worst.
- `scanner_streaks`: Dark vertical bands at seeded positions, like a dirty scanner glass or roller. Cliff between level 3 (0%) and level 4 (100%), 100% at worst.
- `watermark`: A large diagonal word (DRAFT, COPY, ...) across the page at the given opacity. Mild, 35% at worst (level 4).

**targeted**  
- `targeted_blur`: `blur` applied only inside the target boxes (+6 px). Cliff between level 3 (35%) and level 4 (95%), 100% at worst.
- `targeted_brightness`: `brightness` applied only inside the target boxes (+6 px). Cliff between level 3 (5%) and level 4 (100%), 100% at worst.
- `targeted_illumination`: `illumination` applied only inside the target boxes (+6 px). Cliff between level 2 (25%) and level 3 (100%), 100% at worst.
- `targeted_noise`: `noise` applied only inside the target boxes (+6 px). Cliff between level 4 (0%) and level 5 (100%), 100% at worst.
- `targeted_salt_pepper`: `salt_pepper` applied only inside the target boxes (+6 px). Damaging from level 1 (60%), 100% at worst.

**typographic**  
- `font_swap`: Set the page in another typeface: serif, monospace, condensed. Mild, 25% at worst (level 2).
- `italic`: Body text in an oblique or italic face. Harmless at every level (worst 0%).
- `letter_spacing`: Extra pixels between every pair of glyphs (tracking). Cliff between level 3 (20%) and level 4 (60%), 100% at worst.
- `strikethrough`: A rule through the x-height of every word. Damaging from level 1 (100%), 100% at worst.
- `underline`: A rule under every word; higher levels are thicker and closer to the descenders. Cliff between level 2 (5%) and level 3 (100%), 100% at worst.

## Loss by target kind (strict, all attacked runs)

| kind | targets lost | runs |
|---|---|---|
| phrase | 26% | 2380 |
| quantity | 23% | 2380 |
| part_number | 20% | 2380 |
| code | 18% | 2380 |
| date | 15% | 2380 |

## Confidence as an early warning

Mean Tesseract word confidence inside the target boxes, per level. It falls before recognition fails.

| perturbation | L1 | L2 | L3 | L4 | L5 |
|---|---|---|---|---|---|
| blur | 93 | 93 | 93 | 87 | 78 |
| downscale | 93 | 92 | 92 | 93 | 91 |
| jpeg | 91 | 89 | 92 | 91 | 93 |
| noise | 90 | 73 | 73 | none read | none read |
| salt_pepper | 83 | 77 | 69 | 61 | 63 |
| rotate | 92 | 91 | 92 | 92 | – |
| skew | 92 | 91 | 90 | 89 | – |
| warp | 92 | 92 | 91 | 86 | – |
| broken_strokes | 73 | 68 | 64 | – | – |
| diacritics | 90 | 89 | 89 | 87 | – |
| punct_variants | 90 | 81 | 82 | – | – |
| brightness | 93 | 92 | 92 | 92 | 92 |
| contrast | 90 | 90 | 91 | 91 | 90 |
| illumination | 90 | 90 | 90 | 90 | 89 |
| background_pattern | 90 | 90 | 90 | 89 | – |
| bleed_through | 90 | 86 | 76 | 74 | – |
| scanner_streaks | 91 | 91 | 91 | 92 | – |
| watermark | 91 | 91 | 88 | 85 | – |
| targeted_blur | 91 | 90 | 88 | 81 | 53 |
| targeted_brightness | 90 | 89 | 88 | none read | none read |
| targeted_illumination | 91 | 80 | 45 | 31 | 16 |
| targeted_noise | 91 | 90 | 89 | 77 | 71 |
| targeted_salt_pepper | 83 | 76 | 75 | 62 | 53 |
| font_swap | 93 | 87 | 92 | – | – |
| italic | 90 | 90 | – | – | – |
| letter_spacing | 91 | 92 | 90 | 89 | 86 |
| strikethrough | 75 | 67 | 65 | – | – |
| underline | 91 | 92 | 82 | – | – |

## Still readable? The contact sheet

One target (the part number on page 0) at every level of every perturbation, cropped from the actual attacked pages. Every level was chosen so that a person reads it without effort; this is the evidence.

![contact sheet](contact_sheet.png)

## Method

Pages are generated by the harness (maintenance record, memorandum, parts requisition) at US Letter, 200 dpi, each with five known targets: a part number, a quantity with unit, a date, a code and a phrase, with exact pixel boxes. Each perturbation is a pure function of (image, params, seed) with documented intensity levels; a few re-render the page instead (typographic and character-level). OCR is one Tesseract call per attacked page. Scoring is a substring test on normalised text.

### Pass/fail definition

```
Pass/fail scoring. Pure functions over (OCR output, manifest). No I/O, no OCR calls.

Definition (also in DECISIONS.md):

  strict  normalise both the target and the full-page OCR text with
            1. Unicode NFKC
            2. str.casefold()
            3. collapse every whitespace run (incl. newlines) to one space, strip ends
          then the target is FOUND iff the normalised target is a substring of the
          normalised page text.

  lenient strict normalisation, then on both sides
            4. map every member of a confusion class to its canonical member
               (table CONFUSION_CLASSES and DIGRAPHS below)
            5. drop every character that is not a letter or a digit
          then substring test as above.

  A page PASSES iff every target is found. Strict is the headline metric.

Strict answers "did the text survive OCR unchanged". Lenient answers "could a downstream
keyword search still hit it after the classic OCR confusions".

Lenient mode confusion classes (canonical <- members):
  0 <- 0 o
  1 <- 1 l i |
  5 <- 5 s
  8 <- 8 b
  2 <- 2 z
  6 <- 6 g
Digraphs:
  rn -> m
  vv -> w
Then every non-alphanumeric character is dropped.
```

### Intensity levels

| perturbation | family | kind | levels |
|---|---|---|---|
| blur | degrade | image | L1: sigma=1.0; L2: sigma=1.5; L3: sigma=2.0; L4: sigma=2.5; L5: sigma=3.0 |
| downscale | degrade | image | L1: scale=0.75; L2: scale=0.6; L3: scale=0.5; L4: scale=0.4; L5: scale=0.33 |
| jpeg | degrade | image | L1: quality=50; L2: quality=30; L3: quality=20; L4: quality=12; L5: quality=8 |
| noise | degrade | image | L1: sigma=10; L2: sigma=20; L3: sigma=35; L4: sigma=50; L5: sigma=70 |
| salt_pepper | degrade | image | L1: fraction=0.005; L2: fraction=0.01; L3: fraction=0.02; L4: fraction=0.04; L5: fraction=0.08 |
| rotate | geometric | image | L1: degrees=0.5; L2: degrees=1.0; L3: degrees=2.0; L4: degrees=3.0 |
| skew | geometric | image | L1: shear=0.01; L2: shear=0.02; L3: shear=0.04; L4: shear=0.06 |
| warp | geometric | image | L1: amplitude=2; L2: amplitude=4; L3: amplitude=8; L4: amplitude=12 |
| broken_strokes | glyph | image | L1: gap=4; L2: gap=3; L3: gap=2 |
| diacritics | glyph | render | L1: fraction=0.1; L2: fraction=0.2; L3: fraction=0.35; L4: fraction=0.5 |
| punct_variants | glyph | render | L1: fraction=0.34; L2: fraction=0.67; L3: fraction=1.0 |
| brightness | lighting | image | L1: offset=60; L2: offset=100; L3: offset=130; L4: offset=150; L5: offset=170 |
| contrast | lighting | image | L1: factor=0.7; L2: factor=0.5; L3: factor=0.35; L4: factor=0.25; L5: factor=0.18 |
| illumination | lighting | image | L1: strength=0.25; L2: strength=0.4; L3: strength=0.55; L4: strength=0.65; L5: strength=0.75 |
| background_pattern | overlay | image | L1: alpha=0.06; L2: alpha=0.12; L3: alpha=0.2; L4: alpha=0.3 |
| bleed_through | overlay | image | L1: alpha=0.08; L2: alpha=0.15; L3: alpha=0.25; L4: alpha=0.35 |
| scanner_streaks | overlay | image | L1: count=2, alpha=0.1; L2: count=4, alpha=0.18; L3: count=6, alpha=0.28; L4: count=8, alpha=0.4 |
| watermark | overlay | image | L1: alpha=0.1; L2: alpha=0.2; L3: alpha=0.35; L4: alpha=0.5 |
| targeted_blur | targeted | image | L1: sigma=1.0; L2: sigma=1.5; L3: sigma=2.0; L4: sigma=2.5; L5: sigma=3.0 |
| targeted_brightness | targeted | image | L1: offset=60; L2: offset=100; L3: offset=130; L4: offset=150; L5: offset=170 |
| targeted_illumination | targeted | image | L1: strength=0.25; L2: strength=0.4; L3: strength=0.55; L4: strength=0.65; L5: strength=0.75 |
| targeted_noise | targeted | image | L1: sigma=10; L2: sigma=20; L3: sigma=35; L4: sigma=50; L5: sigma=70 |
| targeted_salt_pepper | targeted | image | L1: fraction=0.005; L2: fraction=0.01; L3: fraction=0.02; L4: fraction=0.04; L5: fraction=0.08 |
| font_swap | typographic | render | L1: font=DejaVuSerif.ttf, bold=DejaVuSerif-Bold.ttf; L2: font=DejaVuSansMono.ttf, bold=DejaVuSansMono-Bold.ttf; L3: font=DejaVuSansCondensed.ttf, bold=DejaVuSans-Bold.ttf |
| italic | typographic | render | L1: font=DejaVuSans-Oblique.ttf, bold=DejaVuSans-Bold.ttf; L2: font=DejaVuSerif-Italic.ttf, bold=DejaVuSerif-Bold.ttf |
| letter_spacing | typographic | render | L1: px=1; L2: px=2; L3: px=3; L4: px=4; L5: px=6 |
| strikethrough | typographic | render | L1: px=1; L2: px=2; L3: px=3 |
| underline | typographic | render | L1: px=1, offset=3; L2: px=2, offset=2; L3: px=3, offset=1 |

Full design log: `DECISIONS.md`. Raw rows: the CSV this report was built from.
