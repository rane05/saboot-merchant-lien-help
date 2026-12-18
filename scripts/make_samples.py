"""Generate synthetic handover sample and varied Gemini evaluation images."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"
EVAL_DIR = SAMPLES / "eval"

FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/arial.ttf",
]


def load_font(size: int):
    for p in FONT_CANDIDATES:
        if Path(p).exists():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def make_image(path: Path, lines: list[str], *, bg: str = "white", fg: str = "black", size: int = 21) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    im = Image.new("RGB", (680, 60 + 40 * len(lines)), bg)
    d = ImageDraw.Draw(im)
    font = load_font(size)
    for i, line in enumerate(lines):
        d.text((28, 28 + 40 * i), line, font=font, fill=fg)
    im.save(path)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--overwrite-core", action="store_true", help="Also regenerate notice.png and bill.png")
    args = parser.parse_args()

    if args.overwrite_core:
        make_image(
            SAMPLES / "notice.png",
            [
                "SAMPLE BANK (fictional)",
                "Debit transactions stopped: cyber complaint",
                "Reported amount: Rs 4,800",
                "UTR ending: 4821",
                "Account balance: Rs 1,86,000",
                "Amount unusable: Rs 1,86,000",
            ],
        )
        make_image(
            SAMPLES / "bill.png",
            [
                "Ramesh Mobile Accessories (SAMPLE)",
                "Date: 03-10-2026",
                "Earphones ........ Rs 3,500",
                "Charger .......... Rs 1,300",
                "Total ............ Rs 4,800",
            ],
        )

    # Handover sample (new)
    make_image(
        SAMPLES / "handover.png",
        [
            "COUNTER HANDOVER SLIP (SAMPLE)",
            "Shop: Ramesh Mobile Accessories",
            "Date: 03-10-2026 | UTR ending: 4821",
            "Items: Earphones, charger",
            "Serial/Ref: RM-4821",
            "Received in good condition (signed)",
        ],
    )

    # Varied synthetic evaluation images for testing Gemini Vision extraction
    eval_cases = [
        {
            "file": "notice_sms.png",
            "kind": "notice",
            "lines": [
                "SMS Alert: A/c XX4012 (fictional)",
                "Lien marked per cyber cell complaint",
                "Disputed txn amt: INR 4,800 (UTR *4821)",
                "Available bal: Rs 1,86,000 | Hold: Rs 1,86,000",
            ],
            "expected": {"amount": 4800, "utr_last4": "4821", "balance": 186000, "blocked": 186000},
        },
        {
            "file": "notice_partial_lien.png",
            "kind": "notice",
            "lines": [
                "BHARAT BANK NOTICE (SAMPLE)",
                "Complaint ref: CYB-2026-88",
                "Reported amount: Rs 900",
                "UTR ending: 3310",
                "Account balance: Rs 52,000",
                "Amount unusable: Rs 25,000",
            ],
            "expected": {"amount": 900, "utr_last4": "3310", "balance": 52000, "blocked": 25000},
        },
        {
            "file": "bill_itemized.png",
            "kind": "bill",
            "lines": [
                "TAX INVOICE (FICTIONAL)",
                "Ramesh Mobile Accessories",
                "1x Neckband Earphones ...... 3,500",
                "1x Fast Charger 25W ........ 1,300",
                "Grand Total: Rs 4,800",
            ],
            "expected": {"bill_total": 4800, "items": "Neckband Earphones, Fast Charger 25W"},
        },
        {
            "file": "handover_slip.png",
            "kind": "handover",
            "lines": [
                "DELIVERY ACKNOWLEDGEMENT (SAMPLE)",
                "Items handed over: Earphones, charger",
                "Customer confirmed at counter on 03 Oct 2026",
                "Serial: RM-4821",
            ],
            "expected": {
                "handover_proof": "Customer confirmed at counter on 03 Oct 2026 (Serial: RM-4821)",
                "items": "Earphones, charger",
            },
        },
    ]

    for item in eval_cases:
        make_image(EVAL_DIR / item["file"], item["lines"], bg="#f7f9fc", fg="#112233", size=19)

    gt = [{"file": c["file"], "kind": c["kind"], "expected": c["expected"]} for c in eval_cases]
    (EVAL_DIR / "ground_truth.json").write_text(json.dumps(gt, indent=2), encoding="utf-8")
    print(f"Generated handover.png and {len(eval_cases)} eval images in {EVAL_DIR}")


if __name__ == "__main__":
    main()
