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

# GHSA-rr9w-vmjp-9cg9: Pillow ImageMath, which this tool does not use. No fix released yet;
# the audit fails again as soon as there is one.
audit:
	uv audit --ignore-until-fixed GHSA-rr9w-vmjp-9cg9
