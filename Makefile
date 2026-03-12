VENV   := .venv
PYTHON := $(VENV)/bin/python3

.PHONY: install test test-unit test-integration lint format clean

$(VENV):
	python3 -m venv $(VENV)

install: $(VENV)
	$(PYTHON) -m pip install -e ".[dev]"

test: install
	$(PYTHON) -m pytest -v

test-unit: install
	$(PYTHON) -m pytest tests/test_filter.py -v

test-integration: install
	$(PYTHON) -m pytest tests/test_integration.py -v

lint: install
	$(PYTHON) -m ruff check .

format: install
	$(PYTHON) -m ruff format .

clean:
	rm -rf $(VENV) build dist *.egg-info .pytest_cache .ruff_cache
	find . -type d -name __pycache__ -exec rm -rf {} +
