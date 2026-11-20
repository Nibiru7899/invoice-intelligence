"""LayoutLMv3 512-token risk (CONTEXT 5.11): token-length distribution, all splits.

Two views: GT words (`valid_line`, labelled lines only) and OCR words (what serving sees, whole
receipt incl. header/footer). LayoutLMv3 uses the RoBERTa byte-level BPE; each word is tokenized
with a leading space, plus <s> and </s>. -> eval/reports/token_lengths.md
"""

from __future__ import annotations

import statistics
from pathlib import Path

from huggingface_hub import hf_hub_download
from src.config import load_config
from src.data.loader import iter_split
from src.extraction.align import gt_words, ocr_words
from src.ocr.base import OcrResult, cache_path
from tokenizers import Tokenizer

LIMIT = 512
REPORT = Path("eval/reports/token_lengths.md")


def _row(label: str, lens: list[int]) -> str:
    s = sorted(lens)

    def q(p: float) -> int:
        return s[int(p * (len(s) - 1))]

    over = sum(n > LIMIT for n in lens)
    return (
        f"| {label} | {len(lens)} | {statistics.median(lens):.0f} | {q(0.95)} | {q(0.99)} | "
        f"{s[-1]} | {over} | {100 * over / len(lens):.1f} |"
    )


def main() -> None:
    tok = Tokenizer.from_file(hf_hub_download("FacebookAI/roberta-base", "tokenizer.json"))
    cfg = load_config()
    root = Path(cfg["data"]["root"])
    cache_dir, variant = Path(cfg["ocr"]["cache_dir"]), cfg["ocr"]["variant"]

    def n_tokens(words: list[str]) -> int:
        enc = tok.encode_batch([" " + w for w in words], add_special_tokens=False)
        return sum(len(e.ids) for e in enc) + 2

    lines = [
        "# Token lengths (RoBERTa BPE, words + 2 special tokens)",
        "",
        f"LayoutLMv3 limit: {LIMIT}. Sliding window needed if > ~2% exceed it (CONTEXT 5.11).",
        f"OCR rows use the cached OCR variant `{variant}`.",
        "",
        "| view | N | median | p95 | p99 | max | > 512 | % > 512 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for split in ("train", "val", "test"):
        gt_lens: list[int] = []
        ocr_lens: list[int] = []
        for row in iter_split(root, split):
            gt_lens.append(n_tokens([w.text for w in gt_words(row["ground_truth"])]))
            p = cache_path(cache_dir, variant, row["sha256"])
            if p.exists():
                res = OcrResult.model_validate_json(p.read_text(encoding="utf-8"))
                ocr_lens.append(n_tokens([w.text for w in ocr_words(res)]))
        lines.append(_row(f"{split} GT words", gt_lens))
        if ocr_lens:
            lines.append(_row(f"{split} OCR words", ocr_lens))
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
