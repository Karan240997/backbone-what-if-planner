.PHONY: install web-build demo test lint typecheck benchmark

install:
	uv sync --locked
	npm --prefix web ci

web-build:
	npm --prefix web run build

demo: web-build
	BACKBONE_WEB_DIST="$$PWD/web/dist" uv run --locked uvicorn api.main:app --host 127.0.0.1 --port 8000

test:
	uv run --locked pytest --cov=planner.engine --cov-report=term-missing --cov-fail-under=80

lint:
	uv run --locked ruff check .
	uv run --locked ruff format --check .

typecheck:
	uv run --locked mypy planner api gen bench
	npm --prefix web run build

benchmark:
	uv run --locked python -m bench.run --sizes 50 250 1000 --pairs 12 --workers 4
