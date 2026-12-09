.PHONY: setup setup-ocr setup-train data audit ocr eval eval-final textract test lint fmt \
        train predict calibrate plot export seed ddb api web web-build run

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

# TEST split, once per model family (AGENTS 9: the human approves it). Appends to eval/results.csv
# with the git SHA; refuses to rerun a system that already has test rows unless FORCE=1.
eval-final: export UV_PROJECT_ENVIRONMENT := .venv-train
eval-final:
	$(PY) -m eval.run_final $(if $(FORCE),--force,)

# Paid (~$0.01/page): Textract AnalyzeExpense on the 100 test receipts, cached in eval/textract_cache/.
textract:
	$(PY) -m eval.textract_baseline --profile $(AWS_PROFILE_NAME)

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

# --- Session 3: ONNX fp32 + dynamic int8 of runs/v2-ocr/best -> models/onnx/, then the E5 parity
# test on VAL (torch fp32 vs ONNX fp32 vs int8, CPU). Fails if the shipped variant's entity F1
# drops > 0.5 pt vs torch. Train env (torch + onnx + onnxruntime; `make setup-train`). CPU only.
# `make export` is an alias of onnx-export.
onnx-export: export UV_PROJECT_ENVIRONMENT := .venv-train
onnx-export: export HF_HUB_OFFLINE := 1
onnx-export:
	uv run --no-sync python -m src.extraction.export_onnx --model runs/v2-ocr/best --out models/onnx
	uv run --no-sync python -m eval.onnx_parity

export: onnx-export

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

# --- Session 3: AWS (S3 -> SQS -> Lambda -> DynamoDB). HUMAN APPROVAL REQUIRED (AGENTS 9).
# These targets create, change or delete real AWS resources. An agent never runs them; the
# human runs them after saying yes in chat. terraform apply/destroy still ask "yes" themselves.
.PHONY: lambda-build aws-up deploy aws-down aws-check

TF = terraform -chdir=infra/terraform
AWS_PROFILE_NAME ?= capstone
AWS_REGION ?= ap-south-1
AWS_ARGS = --region $(AWS_REGION) --profile $(AWS_PROFILE_NAME)
IMAGE ?= invoice-intel-worker
IMAGE_TAG ?= latest
# login to ECR, tag the local image, push it (shell snippet; reads the URL from terraform output)
PUSH_IMAGE = ECR="$$($(TF) output -raw ecr_repository_url)" && \
	aws ecr get-login-password $(AWS_ARGS) | docker login --username AWS --password-stdin "$${ECR%%/*}" && \
	docker tag $(IMAGE):$(IMAGE_TAG) "$$ECR:$(IMAGE_TAG)" && \
	docker push "$$ECR:$(IMAGE_TAG)"

# Local only: builds the worker image (no AWS). Needs the ONNX export in models/onnx/.
lambda-build:
	@test -d models/onnx || { echo "models/onnx/ is missing: run the ONNX export first"; exit 1; }
	docker build --platform linux/amd64 --provenance=false -f infra/lambda/Dockerfile -t $(IMAGE):$(IMAGE_TAG) .

# First deploy: ECR repo -> push image -> everything else (the Lambda needs the image to exist).
aws-up: lambda-build
	@echo "!! aws-up creates AWS resources (S3, SQS, Lambda, ECR, DynamoDB, alarms)."
	@echo "!! Human approval in chat is required first; the 5 USD budget alarm must already exist."
	$(TF) init -input=false
	$(TF) apply -target=aws_ecr_repository.worker -target=aws_ecr_lifecycle_policy.worker
	$(PUSH_IMAGE)
	$(TF) apply

# Code change: rebuild, push, point the Lambda at the new image.
deploy: lambda-build
	@echo "!! deploy pushes to ECR and updates the Lambda. Human approval required."
	$(PUSH_IMAGE)
	aws lambda update-function-code $(AWS_ARGS) --no-cli-pager \
		--function-name "$$($(TF) output -raw function_name)" \
		--image-uri "$$($(TF) output -raw ecr_repository_url):$(IMAGE_TAG)"
	aws lambda wait function-updated $(AWS_ARGS) --function-name "$$($(TF) output -raw function_name)"

# Same day as the demo. force_destroy / force_delete empty the bucket and the ECR repo.
aws-down:
	@echo "!! aws-down destroys every resource in infra/terraform. Human approval required."
	$(TF) destroy
	"$(MAKE)" aws-check

# Read-only: every resource still tagged project=invoice-intel (expect an empty list after
# aws-down; the tagging API can lag a few minutes behind deletions).
aws-check:
	aws resourcegroupstaggingapi get-resources $(AWS_ARGS) --no-cli-pager \
		--tag-filters Key=project,Values=invoice-intel \
		--query "ResourceTagMappingList[].ResourceARN" --output table
