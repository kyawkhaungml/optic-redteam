# Optic red-team harness. Every target is reproducible from a clean checkout.
PY ?= python3.13
VENV := .venv
BIN := $(VENV)/bin
SEED ?= 0
N ?= 20

.PHONY: setup check-tesseract test generate baseline sweep sweep-demo demo demo-assets demo-video demo-open clean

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

demo: sweep-demo   # Session 4 adds the Markdown report and contact sheet

demo-assets: setup
	$(BIN)/python demo/build_assets.py

demo-video: demo-assets
	$(BIN)/python demo/record.py

demo-open: demo-assets
	@echo "serving demo at http://127.0.0.1:8765/index.html (ctrl-c to stop)"
	@(sleep 1; open http://127.0.0.1:8765/index.html) & $(BIN)/python -m http.server 8765 --directory demo

clean:
	rm -rf data/clean/* data/attacked/* data/results/*
