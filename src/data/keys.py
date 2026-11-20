"""Key-union report over all CORD splits -> eval/reports/cord_keys.md (Session 1 data facts)."""

from __future__ import annotations

from collections import Counter
from pathlib import Path
from typing import Any

from src.config import load_config
from src.data.loader import iter_split

SPLITS = ("train", "val", "test")


def _walk(node: Any, path: str, keys: Counter[str], shapes: Counter[tuple[str, str]]) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            p = f"{path}.{k}" if path else k
            keys[p] += 1
            shapes[(p, type(v).__name__)] += 1
            _walk(v, p, keys, shapes)
    elif isinstance(node, list):
        for x in node:
            _walk(x, path + "[]", keys, shapes)


def build_report(root: Path) -> str:
    keys: Counter[str] = Counter()
    shapes: Counter[tuple[str, str]] = Counter()
    top: Counter[str] = Counter()
    n = 0
    for split in SPLITS:
        for row in iter_split(root, split):
            n += 1
            gt = row["ground_truth"]
            top.update(gt.keys())
            _walk(gt["gt_parse"], "", keys, shapes)
    lines = [f"# CORD-v2 key union ({n} receipts, train+val+test)", ""]
    lines += ["## Top-level `ground_truth` keys", "", "| key | receipts |", "|---|---|"]
    lines += [f"| {k} | {c} |" for k, c in sorted(top.items())]
    lines += ["", "## `gt_parse` key paths (count = occurrences)", ""]
    lines += ["| path | count | python types seen |", "|---|---|---|"]
    for p, c in sorted(keys.items()):
        types = ", ".join(f"{t}:{cnt}" for (pp, t), cnt in sorted(shapes.items()) if pp == p)
        lines.append(f"| `{p}` | {c} | {types} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    root = Path(load_config()["data"]["root"])
    out = Path("eval/reports/cord_keys.md")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(build_report(root), encoding="utf-8")
    print(f"wrote {out}")


if __name__ == "__main__":
    main()
