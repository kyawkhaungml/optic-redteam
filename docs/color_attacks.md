# Color and camera attacks: results

Three attacks requested in the sponsor-user interview (DECISIONS D-23): **tint**, **color depth**
and **under-exposure**. 20 generated pages (seed 0, the standard set), every level, perturbation
seed 0, Tesseract 5.3.4 LSTM (`--oem 1 --psm 3`). An attack *wins* on a page when OCR misses at
least one of the page's five targets (strict scoring). The clean baseline passes on 20 of 20 pages.

| attack | level | parameters | pages beaten (strict) | pages beaten (lenient) | targets lost | mean word confidence |
|---|---|---|---|---|---|---|
| tint | 1 | amount 0.5, ink 0.1 | 0% | 0% | 0% | 90.7 |
| tint | 2 | amount 0.7, ink 0.2 | 0% | 0% | 0% | 90.5 |
| tint | 3 | amount 0.85, ink 0.3 | 0% | 0% | 0% | 90.9 |
| tint | 4 | amount 1.0, ink 0.35 | 0% | 0% | 0% | 90.3 |
| tint | 5 | amount 1.0, ink 0.45 | 0% | 0% | 0% | 90.3 |
| color_depth | 1 | 2 bits, no dithering, paper 0.8 | 0% | 0% | 0% | 93.1 |
| color_depth | 2 | 2 bits, dithered, paper 0.8 | **100%** | 100% | 100% | no text read |
| color_depth | 3 | 1 bit, dithered, paper 0.8 | **100%** | 95% | 41% | 76.4 |
| color_depth | 4 | 1 bit, dithered, paper 0.7 | **100%** | 100% | 100% | no text read |
| color_depth | 5 | 1 bit, dithered (2x dots), paper 0.8 | **100%** | 100% | 100% | no text read |
| underexposure | 1 | 1 stop, noise 2 | 0% | 0% | 0% | 90.0 |
| underexposure | 2 | 1.5 stops, noise 3 | 0% | 0% | 0% | 90.0 |
| underexposure | 3 | 2 stops, noise 4 | 15% | 15% | 3% | 89.2 |
| underexposure | 4 | 2.5 stops, noise 5 | **75%** | 65% | 24% | 71.6 |
| underexposure | 5 | 3 stops, noise 6 | **75%** | 70% | 33% | 67.1 |

## What this shows

- **Tint does not fool Tesseract.** Colored paper or light, even with faded ink, keeps the ink
  darker than the paper, and Tesseract's adaptive threshold still separates them. Pushing further
  makes the page hard for a person to read, which is outside this harness's rules.
- **Dithering is the strongest attack in the harness so far.** A page saved with a light dot
  pattern (2 bits per channel, or 1 bit) is easy for a person to read, but Tesseract finds no text
  at all on most of them: it classifies the dotted region as an image, not text. Plain color
  reduction without dithering (L1) does nothing. Level 3 is weaker than level 2; why is not yet
  pinned down.
- **Under-exposure works from about 2.5 stops.** A dim phone photo lowers contrast and adds a
  little noise. Contrast loss alone never beats OCR (the `contrast` attack is 0% at every level),
  and this noise (sigma 2 to 6) is far below the `noise` attack's lowest level (10), so the two
  together are the likely cause; this was not tested separately.

## Reproduce

```sh
make sweep-color       # 320 OCR jobs (20 baseline + 300 attacked), a few minutes
```

Readability was checked by eye on `page_0000` at every top level; see DECISIONS D-23.
