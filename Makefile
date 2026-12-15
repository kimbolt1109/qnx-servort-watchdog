.PHONY: setup dev test lint format build

setup:
	uv sync

dev:
	uv run qnx-servort verify --scenario all

test:
	uv run pytest

lint:
	uv run ruff check . && uv run pyright

format:
	uv run ruff format .

build:
	uv build
