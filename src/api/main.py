"""uvicorn entry point: `uvicorn src.api.main:app --port 8000` (env vars below).

DYNAMODB_ENDPOINT   DynamoDB Local URL (e.g. http://localhost:8000); empty = real AWS
KIE_MODEL_DIR       optional path to a fine-tuned model (enables uploads; needs torch + OCR)
"""

from __future__ import annotations

import os
from pathlib import Path

from src.api.app import Processor, create_app
from src.config import load_config
from src.storage.ledger import LedgerRepository
from src.validation.gate import GateConfig

cfg = load_config()
repo = LedgerRepository(
    endpoint_url=os.environ.get("DYNAMODB_ENDPOINT") or None,
    region=os.environ.get("AWS_REGION", "ap-south-1"),
)
repo.ensure_tables()

processor: Processor | None = None
model_dir = os.environ.get("KIE_MODEL_DIR")
if model_dir and Path(model_dir).exists():
    from src.pipeline import Pipeline

    processor = Pipeline(model_dir, cfg)

data_root = Path(cfg["data"]["root"])
app = create_app(
    repo,
    GateConfig.from_dict(cfg["gate"]),
    image_roots=[data_root, Path("uploads")],
    processor=processor,
    upload_dir=Path("uploads"),
    static_dir=Path("web/dist"),
)
