.PHONY: setup setup-ocr setup-train data audit ocr eval test lint fmt \
        train predict calibrate plot seed ddb api web web-build run

PY = uv run python
DDB ?= http://127.0.0.1:8001

setup:
	uv sync
	uv run pre-commit install

setup-ocr:
	uv sync --group ocr

# Separate env: torch + CUDA (+ RapidOCR for the API). Never mixed with Paddle (CONTEXT 5.6).
setup-train: export UV_PROJECT_ENVIRONMENT := .venv-train
setup-train:
	uv sync --group train --group ocr --group ui
	cd web && npm install

data:
	$(PY) -m src.data.download

audit:
	$(PY) -m eval.e1_gt_gate

ocr:
	uv run --group ocr python -m src.ocr.run_cache

eval:
	$(PY) -m eval.run_val

# --- Session 2: model (GPU, train env). Long: run in the background, log under runs/<id>/log.txt
train: export UV_PROJECT_ENVIRONMENT := .venv-train
train:
	uv run python -m src.extraction.train --run v1-gt --source gt
	uv run python -m src.extraction.train --run v2-ocr --source ocr

predict: export UV_PROJECT_ENVIRONMENT := .venv-train
predict:
	uv run python -m src.extraction.predict_cli --model runs/v1-gt/best --split val --source gt --out runs/v1-gt/pred_val_gt.jsonl
	uv run python -m src.extraction.predict_cli --model runs/v1-gt/best --split val --source ocr --out runs/v1-gt/pred_val_ocr.jsonl
	uv run python -m src.extraction.predict_cli --model runs/v2-ocr/best --split val --source ocr --out runs/v2-ocr/pred_val_ocr.jsonl

calibrate:
	$(PY) -m eval.calibrate

plot:
	$(PY) -m eval.plot_tradeoff

# --- review app: DynamoDB Local (docker) + API + React UI
ddb:
	docker compose up -d dynamodb

seed:
	DYNAMODB_ENDPOINT=$(DDB) $(PY) scripts/seed_ledger.py --pred runs/v2-ocr/pred_val_ocr.jsonl --limit 40

api: export DYNAMODB_ENDPOINT := $(DDB)
api: export KIE_MODEL_DIR := runs/v2-ocr/best
api: export UV_PROJECT_ENVIRONMENT := .venv-train
api:
	uv run uvicorn src.api.main:app --host 127.0.0.1 --port 8000

web:
	cd web && npm run dev

web-build:
	cd web && npm run build

run: ddb
	@echo "DynamoDB Local is up. In two more terminals: 'make api' and 'make web', then open http://127.0.0.1:5173"

lint:
	uv run ruff check .
	uv run ruff format --check .
	uv run mypy src

fmt:
	uv run ruff check --fix .
	uv run ruff format .

test: lint
	uv run pytest
