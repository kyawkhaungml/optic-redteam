# Optic red-team harness. Every target is reproducible from a clean checkout.
PY ?= python3.13
VENV := .venv
BIN := $(VENV)/bin
SEED ?= 0
N ?= 20

.PHONY: compare-all docling-setup baseline-docling sweep-docling compare-docling setup check-tesseract test generate baseline sweep sweep-demo report report-demo demo demo-assets demo-video demo-open clean

setup: $(VENV)/.installed check-tesseract

$(VENV)/.installed: pyproject.toml
	$(PY) -m venv $(VENV)
	$(BIN)/pip install -q --upgrade pip
	$(BIN)/pip install -q -e ".[dev]"
	touch $@

check-tesseract:
	@command -v tesseract >/dev/null 2>&1 || { \
	  echo "tesseract not found on PATH. Install it with:  brew install tesseract"; exit 1; }
	@tesseract --version 2>&1 | head -1

test: setup
	$(BIN)/pytest

generate: setup
	$(BIN)/optic generate --n $(N) --seed $(SEED) --out data/clean

baseline: generate
	$(BIN)/optic baseline --pages data/clean --out data/results/baseline.csv

sweep: generate
	$(BIN)/optic sweep --config configs/sweep.toml --pages data/clean --out data/results/sweep.csv --attacked data/attacked

sweep-demo: generate
	$(BIN)/optic sweep --config configs/sweep_demo.toml --pages data/clean --out data/results/sweep_demo.csv --attacked data/attacked

report: setup
	$(BIN)/optic report --csv data/results/sweep.csv --out data/results/report.md --config-name configs/sweep.toml

report-demo: setup
	$(BIN)/optic report --csv data/results/sweep_demo.csv --out data/results/report.md --config-name configs/sweep_demo.toml

demo: sweep-demo report-demo   # generate -> sweep (2 levels) -> report + contact sheet, a few minutes
	@echo "report: data/results/report.md   contact sheet: data/results/contact_sheet.png"

demo-assets: setup
	$(BIN)/python demo/build_assets.py

demo-video: demo-assets
	$(BIN)/python demo/record.py

demo-open: demo-assets
	@echo "serving demo at http://127.0.0.1:8765/index.html (ctrl-c to stop)"
	@(sleep 1; open http://127.0.0.1:8765/index.html) & $(BIN)/python -m http.server 8765 --directory demo

# ---- Docling backend (see docs/docling.md). ENGINE: docling-tesseract | docling-easyocr | docling-rapidocr
ENGINE ?= docling-tesseract
DOCLING_WORKERS ?= 2          # each worker loads Docling's layout model; keep this low

docling-setup: setup
	$(BIN)/pip install -q -e ".[docling]"
	$(BIN)/docling-tools models download layout tableformer   # only what docling-tesseract needs, from Hugging Face, one-time

baseline-docling: generate
	$(BIN)/optic baseline --engine $(ENGINE) --workers $(DOCLING_WORKERS) --pages data/clean --out data/results/baseline_$(ENGINE).csv

sweep-docling: generate
	$(BIN)/optic sweep --engine $(ENGINE) --workers $(DOCLING_WORKERS) --config configs/sweep_demo.toml --pages data/clean --out data/results/sweep_demo_$(ENGINE).csv --attacked data/attacked_$(ENGINE)

# native Tesseract (make sweep-demo) vs Docling on the same pages and attacks
compare-docling: setup
	$(BIN)/optic compare data/results/sweep_demo.csv data/results/sweep_demo_$(ENGINE).csv

# every engine you have run, side by side (add more CSVs as you create them)
compare-all: setup
	$(BIN)/optic compare-all data/results/sweep_demo.csv $(wildcard data/results/sweep_demo_docling-*.csv)

clean:
	rm -rf data/clean/* data/attacked/* data/results/*
