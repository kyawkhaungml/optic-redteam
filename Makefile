# Optic red-team harness. Every target is reproducible from a clean checkout.
PY ?= python3.13
VENV := .venv
BIN := $(VENV)/bin
SEED ?= 0
N ?= 20

.PHONY: setup check-tesseract test generate baseline sweep sweep-demo sweep-color report report-demo demo demo-assets demo-video demo-open concept-assets concept-voice concept-video concept-open clean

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

sweep-color: generate
	$(BIN)/optic sweep --config configs/sweep_color.toml --pages data/clean --out data/results/sweep_color.csv --attacked data/attacked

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

concept-assets: setup
	$(BIN)/python concept/build_assets.py

concept-voice:
	$(BIN)/python concept/voice.py

concept-video: concept-assets concept-voice
	$(BIN)/python concept/record.py

concept-open: concept-assets
	@echo "serving concept trailer at http://127.0.0.1:8766/index.html (ctrl-c to stop)"
	@(sleep 1; open http://127.0.0.1:8766/index.html) & $(BIN)/python -m http.server 8766 --directory concept

demo-open: demo-assets
	@echo "serving demo at http://127.0.0.1:8765/index.html (ctrl-c to stop)"
	@(sleep 1; open http://127.0.0.1:8765/index.html) & $(BIN)/python -m http.server 8765 --directory demo

clean:
	rm -rf data/clean/* data/attacked/* data/results/*
