.PHONY: test lint format run run-stable

test:
	uv run --locked --offline pytest

lint:
	uv run --locked --offline ruff check app tests

format:
	uv run --locked --offline ruff format --check app tests

run:
	uv run --locked uvicorn app.main:app --reload --host 0.0.0.0 --port 8000

# Browser QA and long-running SSE streams must not be interrupted by reloads.
run-stable:
	uv run --locked uvicorn app.main:app --host 0.0.0.0 --port 8000
