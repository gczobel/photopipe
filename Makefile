.PHONY: dev lint format test audit

dev:
	uv sync --group dev

lint:
	uv sync --group lint
	uv run ruff check

format:
	uv sync --group lint
	uv run ruff format && uv run ruff check --fix

test:
	uv sync --group test
	uv run pytest -v --timeout=300

audit:
	uv audit
