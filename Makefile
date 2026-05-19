.PHONY: install test lint run clean help

help:
	@echo "Available targets:"
	@echo "  install  - Install dependencies via pip"
	@echo "  test     - Run pytest"
	@echo "  lint     - Run ruff check"
	@echo "  format   - Format code with ruff"
	@echo "  run      - Start FastAPI dev server"
	@echo "  clean    - Remove build artifacts"
	@echo "  schema   - Initialize DuckDB schema"

install:
	pip install -e ".[dev]"

test:
	python -m pytest tests/ -v

lint:
	python -m ruff check src/ tests/

format:
	python -m ruff format src/ tests/

run:
	uvicorn src.main:app --reload --port 8000

clean:
	rm -rf build/ dist/ *.egg-info .pytest_cache .ruff_cache

schema:
	python -m src.db.schema

fixtures:
	python -m src.agents.fixtures
