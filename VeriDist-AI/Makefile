TLA_VERSION ?= 1.8.0
TLA_JAR     := tools/tla2tools.jar
PY          ?= python3

.PHONY: install tools test test-all validate manifest pilot analyze-pilot dashboard report notebooks clean lint

install:
	$(PY) -m pip install -e ".[analysis,dashboard,dev]"

tools: $(TLA_JAR)
$(TLA_JAR):
	mkdir -p tools
	curl -fsSL -o $(TLA_JAR) https://github.com/tlaplus/tlaplus/releases/download/v$(TLA_VERSION)/tla2tools.jar
	sha256sum $(TLA_JAR) | tee tools/tla2tools.sha256

test:            ## fast tests (no TLC)
	$(PY) -m pytest -q -m "not tlc"

test-all: tools  ## all tests including real TLC model checking
	$(PY) -m pytest -q

validate: tools  ## confirm every reference/defective expected outcome with TLC
	veridist manifest
	veridist validate

manifest:        ## re-hash trusted files AFTER human review of the change
	veridist manifest --update

pilot: tools     ## non-LLM random-search baseline (no API key needed)
	veridist run pilot_random
	veridist analyze pilot_random

dashboard:
	streamlit run dashboard/app.py

notebooks:
	jupyter nbconvert --to notebook --execute --inplace notebooks/*.ipynb

report:
	cd research/report && latexmk -pdf -interaction=nonstopmode main.tex

lint:
	ruff check src tests

clean:
	rm -rf .pytest_cache build *.egg-info research/report/*.aux research/report/*.log
