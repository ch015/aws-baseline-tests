# Quick start targets. Each target is a thin wrapper over the commands in README.
.PHONY: setup test sample check clean

setup:            ## install pinned Python deps (uv.lock) and the pinned OPA binary
	uv sync --frozen
	uv run abt tools fetch

test:             ## run the full test suite (local fixtures only, no network)
	uv run pytest

sample:           ## run the v0.1 static experiment on the committed fixtures
	uv run abt run experiments/v0.1-static.yaml

check:            ## lint
	uv run ruff check src tests

clean:
	rm -rf .work results
