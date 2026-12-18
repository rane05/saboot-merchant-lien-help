"""Deterministic rules engine, MHA SOP timeline calculation, and ReportLab PDF pack builder."""
from __future__ import annotations

import io
from datetime import date, timedelta
from typing import Any
from xml.sax.saxutils import escape

from fastapi import HTTPException
from pydantic import BaseModel, Field
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


class CaseInput(BaseModel):
    merchant: str = "Ramesh Mobile Accessories (fictional)"
    amount: int = Field(..., ge=0)
    utr_last4: str
    balance: int = Field(..., ge=0)
    blocked: int = Field(..., ge=0)
    bill_total: int | None = Field(default=None, ge=0)
    items: str = ""
    handover_proof: str = ""
    police_ref: str = ""
    ordering_authority: str = ""
    complaint_date: date
    bank_upload_date: date | None = None


def fmt(d: date) -> str:
    return d.strftime("%d %b %Y")


def analyse_case(c: CaseInput, txns: list[dict[str, Any]]) -> dict[str, Any]:
    """Match payment, quantify over-block, separate verified claims vs gaps, and compute MHA SOP dates."""
    if c.bank_upload_date and c.bank_upload_date < c.complaint_date:
        raise HTTPException(422, "Bank upload date cannot be before the complaint date")

    utr_tail = c.utr_last4.strip()
    found = [t for t in txns if t["utr"].endswith(utr_tail) and t["amount"] == c.amount] if len(utr_tail) == 4 else []
    txn = found[0] if len(found) == 1 else None

    claims: list[dict[str, str]] = []
    gaps: list[str] = []
    flags: list[str] = []

    if txn:
        claims.append(
            {
                "text": f"Rs {txn['amount']:,} was received on {fmt(date.fromisoformat(txn['date']))}, UTR {txn['utr']}.",
                "source": f"Payment record {txn['id']} (synthetic)",
            }
        )
    elif len(found) > 1:
        gaps.append(
            f"Multiple payments ({len(found)}) match Rs {c.amount:,} and UTR ending {utr_tail}. "
            "Saboot requires a unique match before generating a pack."
        )
    else:
        gaps.append("No single payment matches this amount and UTR. Saboot will not assert a sale.")

    effective_bill_total = c.bill_total
    effective_items = c.items.strip()
    if effective_bill_total is None and txn and txn.get("bill_total") is not None:
        effective_bill_total = txn["bill_total"]
    if not effective_items and txn and txn.get("items"):
        effective_items = txn["items"]

    if effective_bill_total is None:
        gaps.append("No bill attached.")
    elif txn and effective_bill_total != c.amount:
        flags.append(f"Bill total Rs {effective_bill_total:,} differs from payment Rs {c.amount:,}.")
    elif txn:
        claims.append(
            {
                "text": f"A bill for Rs {effective_bill_total:,} ({effective_items or 'items not read'}) matches the payment amount.",
                "source": (
                    f"Sale-time bill record ({txn['id']})"
                    if c.bill_total is None and txn.get("bill_total") is not None
                    else "Uploaded bill, confirmed by merchant"
                ),
            }
        )

    # Sale-time or merchant-supplied handover proof
    sale_handover = (txn.get("handover_note") or "").strip() if txn else ""
    sale_serial = (txn.get("serial_or_ref") or "").strip() if txn else ""
    sale_hash = (txn.get("proof_sha256") or "").strip() if txn else ""
    merchant_handover = c.handover_proof.strip()

    if txn and (sale_handover or sale_serial or sale_hash):
        parts = [p for p in [sale_handover, f"Serial/Ref: {sale_serial}" if sale_serial else ""] if p]
        desc = "; ".join(parts) if parts else "Proof artifact attached at time of sale"
        hash_note = f" (SHA-256: {sale_hash[:12]}...)" if sale_hash else ""
        claims.append(
            {
                "text": f"Sale-time handover proof recorded: {desc}{hash_note}.",
                "source": f"Sale-time proof capture {txn['id']} ({txn.get('proof_captured_at') or 'recorded'})",
            }
        )
    elif merchant_handover:
        claims.append(
            {
                "text": f"Delivery or handover proof noted: {merchant_handover}.",
                "source": "Merchant handover note, to be verified at branch",
            }
        )
    else:
        gaps.append("Delivery or handover proof.")

    if c.police_ref.strip() and c.ordering_authority.strip():
        claims.append(
            {
                "text": f"Police/NCRP reference {c.police_ref.strip()} recorded under {c.ordering_authority.strip()}.",
                "source": "Bank / grievance record",
            }
        )
    else:
        gaps.append("Police reference and ordering authority (ask the bank).")

    extra = max(c.blocked - c.amount, 0)
    if extra:
        claims.append(
            {
                "text": f"Rs {c.blocked:,} is unusable although the reported amount is Rs {c.amount:,}.",
                "source": "Bank message, confirmed by merchant",
            }
        )

    due = c.complaint_date + timedelta(days=7)
    timeline = [
        {"step": "You complain at your bank branch", "date": fmt(c.complaint_date), "ref": "Para 10"},
        {"step": "Bank should upload the grievance by", "date": fmt(due), "ref": "Para 10.1(a), 10.2(b)"},
    ]
    u = c.bank_upload_date
    timeline.append(
        {
            "step": "Police officer should respond by",
            "date": fmt(u + timedelta(days=15)) if u else "15 days after bank upload",
            "ref": "Para 10.1(e), 10.2(e)",
        }
    )
    timeline.append(
        {
            "step": "90-day point for a contested hold (not automatic release)",
            "date": fmt(u + timedelta(days=90)) if u else "90 days after bank upload",
            "ref": "Para 10.1",
        }
    )

    ready = bool(txn) and effective_bill_total is not None and not flags
    return {
        "matched": txn,
        "extra_blocked": extra,
        "claims": claims,
        "gaps": gaps,
        "flags": flags,
        "timeline": timeline,
        "ready": ready,
        "effective_bill_total": effective_bill_total,
        "effective_items": effective_items,
    }


def build_pack_pdf(
    c: CaseInput,
    r: dict[str, Any],
    *,
    case_id: str | None = None,
    status: str | None = None,
    officer_name: str = "",
    reviewer_note: str = "",
) -> bytes:
    """Build a structured, source-linked ReportLab PDF evidence pack for the bank branch."""
    if not r["matched"]:
        raise HTTPException(422, "Cannot build a pack without a matched payment")

    s = getSampleStyleSheet()
    buf = io.BytesIO()
    P = lambda t, style="BodyText": Paragraph(escape(t), s[style])

    ask = (
        "Please confirm whether this is a hold on an amount or a suspension of the account. "
        "If it rests only on this transaction and no wider lawful direction applies, please limit it to the reported amount."
        if r["extra_blocked"]
        else "Please review the hold on this transaction."
    )

    story: list[Any] = [
        P("Saboot Branch Evidence Pack", "Title"),
        P("To the Branch Grievance Officer", "Heading2"),
        P(
            f"From: {c.merchant}. Complaint date: {fmt(c.complaint_date)}."
            + (f" Case ID: {case_id}." if case_id else "")
            + (f" Current status: {status}." if status else "")
        ),
        Spacer(1, 6),
        P(
            "I request that my grievance be submitted to the Grievance Redressal Module "
            "under para 10 of the MHA SOP dated 2 January 2026."
        ),
        P(ask),
        Spacer(1, 10),
    ]

    # Case numbers summary table
    matched = r["matched"]
    summary_rows = [
        ["Matched Payment ID", f"{matched['id']} (synthetic)", "UTR", matched["utr"]],
        ["Reported Amount", f"Rs {c.amount:,}", "Account Balance", f"Rs {c.balance:,}"],
        ["Amount Unusable", f"Rs {c.blocked:,}", "Blocked Beyond Reported", f"Rs {r['extra_blocked']:,}"],
        [
            "Bill Total",
            f"Rs {r['effective_bill_total']:,}" if r.get("effective_bill_total") is not None else "Not attached",
            "Sale-Time Proof Hash",
            (matched.get("proof_sha256")[:16] + "...") if matched.get("proof_sha256") else "None",
        ],
    ]
    summary_tbl = Table(summary_rows, colWidths=[115, 130, 115, 130])
    summary_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#eef4fb")),
                ("BACKGROUND", (2, 0), (2, -1), colors.HexColor("#eef4fb")),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#c5d3e6")),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story += [summary_tbl, Spacer(1, 10)]

    story += [P("Facts and their sources", "Heading3")]
    story += [P(f"{i}. {x['text']} [{x['source']}]") for i, x in enumerate(r["claims"], 1)]

    story += [Spacer(1, 6), P("Points to check / missing items", "Heading3")]
    checks = r["flags"] + r["gaps"]
    if checks:
        story += [P("- " + g) for g in checks]
    else:
        story += [P("- All standard items recorded for branch review.")]

    story += [Spacer(1, 6), P("Timeline (MHA SOP, 2 January 2026)", "Heading3")]
    tl_rows = [["Step", "Date / SLA", "Reference"]] + [
        [t["step"], t["date"], t["ref"]] for t in r["timeline"]
    ]
    tl_tbl = Table(tl_rows, colWidths=[250, 130, 110])
    tl_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#002970")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#c5d3e6")),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
                ("PADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story += [tl_tbl]

    if officer_name or reviewer_note:
        story += [Spacer(1, 8), P("Bank Officer Review Note", "Heading3")]
        if officer_name:
            story.append(P(f"Reviewer: {officer_name}"))
        if reviewer_note:
            story.append(P(f"Note: {reviewer_note}"))

    story += [
        Spacer(1, 24),
        P("Merchant Signature: ____________________"),
        Spacer(1, 6),
        P("Draft made with synthetic data for a prototype. Not legal advice.", "Italic"),
    ]
    SimpleDocTemplate(buf, pagesize=A4).build(story)
    return buf.getvalue()
