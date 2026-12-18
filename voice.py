"""Voice transcript parsing for Hindi, Marathi, and English merchant input."""
from __future__ import annotations

import json
import os
import re
from typing import Any

import httpx

DEVANAGARI_DIGITS = str.maketrans("०१२३४५६७८९", "0123456789")

VOICE_FIELDS = [
    "amount",
    "utr_last4",
    "balance",
    "blocked",
    "bill_total",
    "items",
    "handover_proof",
]


def _normalize_text(text: str) -> str:
    return text.translate(DEVANAGARI_DIGITS).strip()


def _parse_indian_number(fragment: str) -> int | None:
    """Convert spoken/written Indian numbers like '1 lakh 86 hazaar', '1,86,000', or '4800' to int."""
    s = _normalize_text(fragment).lower()
    # Handle compound lakh + thousand expressions: e.g. "1 lakh 86 thousand", "1 लाख 86 हजार"
    lakh_m = re.search(r"(\d+(?:\.\d+)?)\s*(?:lakh|lakhs|lac|lacs|लाख)", s)
    thou_m = re.search(r"(\d+(?:\.\d+)?)\s*(?:thousand|hazaar|hazar|k|हजार|हज़ार)", s)
    hund_m = re.search(r"(\d+(?:\.\d+)?)\s*(?:hundred|sau|सौ|शंभर)", s)
    if lakh_m or thou_m:
        total = 0.0
        if lakh_m:
            total += float(lakh_m.group(1)) * 100_000
        if thou_m:
            total += float(thou_m.group(1)) * 1_000
        if hund_m:
            total += float(hund_m.group(1)) * 100
        # Check for trailing plain integer after thousand/lakh, e.g. "4 hazaar 800"
        tail_source = s[(thou_m or lakh_m).end() :]
        tail_m = re.search(r"\b(\d{1,3})\b", tail_source)
        if tail_m and not hund_m:
            total += int(tail_m.group(1))
        return int(round(total))

    # Plain digits with optional Indian commas (e.g. 1,86,000 or 4800)
    num_m = re.search(r"\b(\d[\d,]*)\b", s)
    if num_m:
        cleaned = num_m.group(1).replace(",", "")
        if cleaned.isdigit():
            return int(cleaned)
    return None


def parse_voice_local(transcript: str) -> dict[str, Any]:
    """Deterministically extract case fields from Hindi, Marathi, or English text without calling an LLM."""
    text = _normalize_text(transcript)
    lower = text.lower()
    fields: dict[str, Any] = {}

    # 1. UTR last 4 digits
    utr_m = re.search(
        r"(?:utr|यूटीआर|reference|रेफरेंस|शेवटचे|आखिरी|ending|last\s*4)[^\d]{0,20}(\d{4})\b",
        lower,
    )
    if utr_m:
        fields["utr_last4"] = utr_m.group(1)

    # Split into short clauses without breaking Indian comma-formatted numbers like 1,86,000
    clauses = re.split(
        r"(?<!\d),(?!\d)|[;\n।|]+|(?:\s+(?:aur|and|आणि|और|तथा)\s+)",
        text,
        flags=re.IGNORECASE,
    )
    for clause in clauses:
        cl = clause.lower()
        val = _parse_indian_number(clause)
        if val is None:
            continue

        # Skip if this clause was solely the 4-digit UTR
        if utr_m and str(val) == utr_m.group(1) and ("utr" in cl or "यूटीआर" in cl):
            continue

        if any(k in cl for k in ["block", "blocked", "unusable", "hold", "lien", "freeze", "ब्लॉक", "होल्ड", "लियन", "अटका", "गोठव", "थांबव", "बंद"]):
            fields.setdefault("blocked", val)
        elif any(k in cl for k in ["balance", "बैलेंस", "ब्यालेन्स", "खाते", "account", "शिल्लक", "अकाउंट"]):
            fields.setdefault("balance", val)
        elif any(k in cl for k in ["bill", "invoice", "बिल", "पावती", "रसीद"]):
            fields.setdefault("bill_total", val)
        elif any(k in cl for k in ["report", "reported", "payment", "sale", "txn", "रिपोर्ट", "पेमेंट", "बिक्री", "रक्कम", "भुगतान", "पैसे", "मिळाले"]):
            fields.setdefault("amount", val)

    # Extract items if mentioned explicitly
    items_m = re.search(
        r"(?:items?|सामान|वस्तू|sold|बेचा|विक्री)\s*(?:is|are|was|were|है|हैं|आहे|:-|:)?\s*([a-zA-Z0-9\u0900-\u097F ,&-]{3,60})",
        text,
        re.IGNORECASE,
    )
    if items_m:
        candidate = items_m.group(1).strip(" .,-")
        if candidate and not candidate.isdigit():
            fields["items"] = candidate

    return fields


async def parse_voice_transcript(transcript: str, language: str = "auto") -> dict[str, Any]:
    """Extract case fields from spoken Hindi/Marathi/English text using Gemini if configured, else local parser."""
    cleaned = transcript.strip()
    if not cleaned:
        return {"source": "Empty transcript.", "fields": {}}

    key = os.getenv("GEMINI_API_KEY")
    if key:
        model = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")
        prompt = (
            f"Extract {VOICE_FIELDS} from this merchant voice transcript (language hint: {language}) "
            "as one JSON object. Convert Indian number words (e.g. '1 lakh 86 hazaar', 'चार हजार आठ सौ') "
            "into plain integer values. Return utr_last4 as a 4-character string. "
            "Use null for any field not clearly stated. Do not invent values.\n\n"
            f"Transcript: {cleaned}"
        )
        body = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"responseMimeType": "application/json"},
        }
        try:
            async with httpx.AsyncClient(timeout=25) as client:
                r = await client.post(
                    f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                    headers={"x-goog-api-key": key},
                    json=body,
                )
            r.raise_for_status()
            raw = r.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
            if raw.startswith("```"):
                raw = raw.strip("`")
                if raw.startswith("json"):
                    raw = raw[4:].strip()
            out = json.loads(raw)
            if isinstance(out, dict):
                return {
                    "source": "Parsed by Gemini from voice transcript. Please check.",
                    "fields": {k: out.get(k) for k in VOICE_FIELDS if out.get(k) is not None},
                }
        except Exception:
            pass

    local_fields = parse_voice_local(cleaned)
    return {
        "source": "Parsed locally from Hindi/Marathi/English transcript (no API key set). Please check.",
        "fields": local_fields,
    }
