"""Evaluate live Gemini extraction accuracy against varied synthetic images."""
from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app import extract_document_bytes  # noqa: E402

EVAL_DIR = ROOT / "samples" / "eval"
GT_PATH = EVAL_DIR / "ground_truth.json"


def _normalize(val):
    if isinstance(val, str):
        return " ".join(val.lower().split())
    return val


async def run_eval() -> int:
    if not os.getenv("GEMINI_API_KEY"):
        print("GEMINI_API_KEY is not set. Skipping live Gemini evaluation (no synthetic accuracy numbers invented).")
        return 0

    if not GT_PATH.exists():
        print("Missing samples/eval/ground_truth.json. Run `python scripts/make_samples.py` first.")
        return 1

    cases = json.loads(GT_PATH.read_text(encoding="utf-8"))
    total_fields = 0
    exact_matches = 0

    for c in cases:
        img_path = EVAL_DIR / c["file"]
        data = img_path.read_bytes()
        t0 = time.perf_counter()
        res = await extract_document_bytes(c["kind"], data, "image/png")
        dt = time.perf_counter() - t0
        fields = res.get("fields", {})
        print(f"\n[{c['file']}] kind={c['kind']} source='{res.get('source')}' ({dt:.2f}s)")
        for k, expected in c["expected"].items():
            total_fields += 1
            got = fields.get(k)
            ok = _normalize(got) == _normalize(expected)
            if ok:
                exact_matches += 1
            print(f"  - {k}: expected={expected!r} | got={got!r} | match={ok}")

    pct = (100.0 * exact_matches / total_fields) if total_fields else 0.0
    print(f"\nExact-match field accuracy: {exact_matches}/{total_fields} ({pct:.1f}%)")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run_eval()))
