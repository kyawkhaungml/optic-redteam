# Running the red-team sweep through Docling

Docling is a document converter (layout model + OCR + reading order). The native harness calls
Tesseract directly; this backend sends the same attacked pages through Docling instead, so we
can see whether an attack that beats bare Tesseract also beats a realistic ingestion pipeline.

## Engines

| `--engine` | What runs |
|---|---|
| `tesseract` | native harness, unchanged (default) |
| `docling-tesseract` | Docling pipeline with Tesseract CLI as its OCR (apples-to-apples with `tesseract`) |
| `docling-rapidocr` | Docling pipeline with RapidOCR |
| `docling-easyocr` | Docling pipeline with EasyOCR (`pip install -e ".[easyocr]"`) |

All Docling engines force full-page OCR, so the embedded text layer is never used. Page text is
Docling's `export_to_text()`, the string a RAG chunker would see. Scoring is unchanged: same
manifests, same strict/lenient substring rules.

## Run it

```
make docling-setup                       # one-time; downloads Docling models from Hugging Face
make sweep-demo                          # native Tesseract reference (skip if already done)
make baseline-docling                    # gate: clean pages must pass before attack numbers mean anything
make sweep-docling                       # same demo sweep through docling-tesseract
make compare-docling                     # side-by-side, * marks cells where the engines differ by 15+ points
make sweep-docling ENGINE=docling-rapidocr && make compare-docling ENGINE=docling-rapidocr
```

For the full sweep, use `--config configs/sweep.toml` instead of the demo config.

## Things to check in the first results

- **Baseline gate first.** If clean pages fail under Docling, the cause is the pipeline
  (layout model dropping a region, table handling), not an attack. Look at `ocr_in_box`
  in the baseline CSV before reading any sweep number.
- **Layout vs recognition.** The native results showed that Tesseract's page segmentation
  fails before character recognition does. Docling adds its own layout model on top, so
  attacks that confuse layout may transfer differently.
- **Upscaling.** Docling's OCR stage upsamples the page (scale 3.0 by default), which may
  rescue some blur/downscale attacks that beat native Tesseract.
- **Confidence columns.** Docling may not expose per-word confidence in every version; when it
  doesn't, `conf_mean` is empty and only the pass/fail columns are meaningful.
- **Memory/time.** Each worker process loads the layout model. Use `DOCLING_WORKERS=2` on a
  laptop, or run on university compute for the full sweep.

Offline machines: run `docling-tools models download` somewhere with access and set
`OPTIC_DOCLING_ARTIFACTS=/path/to/models`.
