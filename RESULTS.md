# OCR Red-Team Results — Four-Engine Comparison

Results of running the attack sweep across four OCR pipelines on the
20 synthetic pages (demo config: seed 0, levels 2 and 4).

## Overall failure rate by engine

| Pipeline | Overall failure rate |
| --- | --- |
| Native Tesseract | 19.3% |
| Docling + Tesseract | 25.6% |
| Docling + RapidOCR | 5.4% |
| Docling + EasyOCR | 17.8% |

- RapidOCR is the most robust; wrapping Tesseract in Docling made it worse.
- Only ~9% of attacked pages were misread by all four engines at once.

## Versions (pin these — results shift with them)

- Python 3.13, Tesseract 5.5.3, Docling 2.149.0, EasyOCR 1.7.2
- RapidOCR: bundled in Docling
- Repo commit: (run `git rev-parse --short HEAD` and paste it here)

## Result files (data/results/)

- sweep_demo.csv — native Tesseract
- sweep_demo_docling-tesseract.csv / -rapidocr.csv / -easyocr.csv
- baseline_docling-*.csv — clean-page baselines

## Reproduce

    make docling-setup
    make sweep-docling ENGINE=docling-tesseract
    make sweep-docling ENGINE=docling-rapidocr
    make sweep-docling ENGINE=docling-easyocr DOCLING_WORKERS=1
    make compare-all

Attacked page images are not committed (data/ is gitignored); they
regenerate deterministically from page + attack + seed.
