.PHONY: setup setup-ocr setup-train data audit ocr eval test lint fmt

PY = uv run python

setup:
	uv sync
	uv run pre-commit install

setup-ocr:
	uv sync --group ocr

# Separate env: torch + CUDA. Never mixed with Paddle (CONTEXT 5.6).
setup-train:
	UV_PROJECT_ENVIRONMENT=.venv-train uv sync --group train

data:
	$(PY) -m src.data.download

audit:
	$(PY) -m eval.e1_gt_gate

ocr:
	uv run --group ocr python -m src.ocr.run_cache

eval:
	$(PY) -m eval.run_val

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy src

fmt:
	uv run ruff check --fix .
	uv run ruff format .

test: lint
	uv run pytest
