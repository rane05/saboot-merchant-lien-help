"""SQLite persistence for synthetic transactions, sale-time proofs, cases, and audit events."""
from __future__ import annotations

import hashlib
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).parent

SEED_TXNS: list[dict[str, Any]] = [
    {
        "id": "T1",
        "utr": "633612904821",
        "amount": 4800,
        "date": "2026-10-03",
        "payer": "ra***@upi",
        "merchant": "Ramesh Mobile Accessories (fictional)",
        "items": "",
        "bill_total": None,
        "handover_note": "",
        "serial_or_ref": "",
        "proof_filename": "",
        "proof_sha256": "",
        "proof_captured_at": "",
        "is_seed": 1,
    },
    {
        "id": "T2",
        "utr": "633612907755",
        "amount": 4800,
        "date": "2026-10-05",
        "payer": "su***@upi",
        "merchant": "Ramesh Mobile Accessories (fictional)",
        "items": "",
        "bill_total": None,
        "handover_note": "",
        "serial_or_ref": "",
        "proof_filename": "",
        "proof_sha256": "",
        "proof_captured_at": "",
        "is_seed": 1,
    },
    {
        "id": "T3",
        "utr": "633698113310",
        "amount": 900,
        "date": "2026-11-12",
        "payer": "an***@upi",
        "merchant": "Ramesh Mobile Accessories (fictional)",
        "items": "",
        "bill_total": None,
        "handover_note": "",
        "serial_or_ref": "",
        "proof_filename": "",
        "proof_sha256": "",
        "proof_captured_at": "",
        "is_seed": 1,
    },
]


def get_db_path() -> Path:
    """Return configured SQLite database path (supports SABOOT_DB_PATH for tests)."""
    override = os.getenv("SABOOT_DB_PATH")
    return Path(override) if override else ROOT / "saboot.db"


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(get_db_path())
    conn.row_factory = sqlite3.Row
    return conn


def _now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def init_db() -> None:
    """Create tables if missing and seed default synthetic transactions once."""
    with _connect() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS txns (
                id TEXT PRIMARY KEY,
                utr TEXT NOT NULL,
                amount INTEGER NOT NULL,
                date TEXT NOT NULL,
                payer TEXT NOT NULL,
                merchant TEXT NOT NULL DEFAULT 'Ramesh Mobile Accessories (fictional)',
                items TEXT NOT NULL DEFAULT '',
                bill_total INTEGER,
                handover_note TEXT NOT NULL DEFAULT '',
                serial_or_ref TEXT NOT NULL DEFAULT '',
                proof_filename TEXT NOT NULL DEFAULT '',
                proof_sha256 TEXT NOT NULL DEFAULT '',
                proof_captured_at TEXT NOT NULL DEFAULT '',
                is_seed INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS cases (
                case_id TEXT PRIMARY KEY,
                merchant TEXT NOT NULL,
                txn_id TEXT,
                amount INTEGER NOT NULL,
                utr_last4 TEXT NOT NULL,
                balance INTEGER NOT NULL,
                blocked INTEGER NOT NULL,
                extra_blocked INTEGER NOT NULL,
                bill_total INTEGER,
                items TEXT NOT NULL DEFAULT '',
                handover_proof TEXT NOT NULL DEFAULT '',
                police_ref TEXT NOT NULL DEFAULT '',
                ordering_authority TEXT NOT NULL DEFAULT '',
                complaint_date TEXT NOT NULL,
                bank_upload_date TEXT,
                status TEXT NOT NULL DEFAULT 'draft',
                officer_name TEXT NOT NULL DEFAULT '',
                reviewer_note TEXT NOT NULL DEFAULT '',
                reviewed_at TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS case_events (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                case_id TEXT NOT NULL,
                actor TEXT NOT NULL,
                action TEXT NOT NULL,
                detail TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            );
            """
        )
        existing = conn.execute("SELECT COUNT(*) FROM txns").fetchone()[0]
        if existing == 0:
            _seed_txns(conn)


def _seed_txns(conn: sqlite3.Connection) -> None:
    for t in SEED_TXNS:
        conn.execute(
            """
            INSERT INTO txns (
                id, utr, amount, date, payer, merchant, items, bill_total,
                handover_note, serial_or_ref, proof_filename, proof_sha256,
                proof_captured_at, is_seed
            ) VALUES (
                :id, :utr, :amount, :date, :payer, :merchant, :items, :bill_total,
                :handover_note, :serial_or_ref, :proof_filename, :proof_sha256,
                :proof_captured_at, :is_seed
            )
            """,
            t,
        )


def reset_demo_data() -> None:
    """Reset SQLite tables back to the clean synthetic seed state."""
    init_db()
    with _connect() as conn:
        conn.execute("DELETE FROM case_events")
        conn.execute("DELETE FROM cases")
        conn.execute("DELETE FROM txns")
        _seed_txns(conn)


def list_txns() -> list[dict[str, Any]]:
    """Return all synthetic transactions ordered by date descending."""
    init_db()
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM txns ORDER BY date DESC, id ASC").fetchall()
        return [dict(r) for r in rows]


def get_txn(txn_id: str) -> dict[str, Any] | None:
    init_db()
    with _connect() as conn:
        row = conn.execute("SELECT * FROM txns WHERE id = ?", (txn_id,)).fetchone()
        return dict(row) if row else None


def create_sale(
    *,
    amount: int,
    utr: str,
    sale_date: str,
    payer: str,
    merchant: str = "Ramesh Mobile Accessories (fictional)",
    items: str = "",
    bill_total: int | None = None,
    handover_note: str = "",
    serial_or_ref: str = "",
    proof_bytes: bytes | None = None,
    proof_filename: str = "",
) -> dict[str, Any]:
    """Create a synthetic sale record, optionally capturing sale-time proof."""
    init_db()
    with _connect() as conn:
        count = conn.execute("SELECT COUNT(*) FROM txns").fetchone()[0]
        txn_id = f"T{count + 1}"
        while conn.execute("SELECT 1 FROM txns WHERE id = ?", (txn_id,)).fetchone():
            count += 1
            txn_id = f"T{count + 1}"

        proof_sha256 = ""
        captured_at = ""
        if proof_bytes:
            proof_sha256 = hashlib.sha256(proof_bytes).hexdigest()
            captured_at = _now_iso()
        elif handover_note or serial_or_ref or bill_total is not None:
            payload = f"{utr}|{amount}|{sale_date}|{items}|{bill_total}|{handover_note}|{serial_or_ref}"
            proof_sha256 = hashlib.sha256(payload.encode("utf-8")).hexdigest()
            captured_at = _now_iso()

        conn.execute(
            """
            INSERT INTO txns (
                id, utr, amount, date, payer, merchant, items, bill_total,
                handover_note, serial_or_ref, proof_filename, proof_sha256,
                proof_captured_at, is_seed
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 0)
            """,
            (
                txn_id,
                utr.strip(),
                amount,
                sale_date,
                payer.strip() or "cu***@upi",
                merchant.strip() or "Ramesh Mobile Accessories (fictional)",
                items.strip(),
                bill_total,
                handover_note.strip(),
                serial_or_ref.strip(),
                proof_filename.strip(),
                proof_sha256,
                captured_at,
            ),
        )
        row = conn.execute("SELECT * FROM txns WHERE id = ?", (txn_id,)).fetchone()
        return dict(row)


def attach_sale_proof(
    txn_id: str,
    *,
    items: str = "",
    bill_total: int | None = None,
    handover_note: str = "",
    serial_or_ref: str = "",
    proof_bytes: bytes | None = None,
    proof_filename: str = "",
) -> dict[str, Any] | None:
    """Attach or update sale-time proof for an existing synthetic transaction."""
    init_db()
    with _connect() as conn:
        existing = conn.execute("SELECT * FROM txns WHERE id = ?", (txn_id,)).fetchone()
        if not existing:
            return None
        new_items = items.strip() or existing["items"]
        new_bill = bill_total if bill_total is not None else existing["bill_total"]
        new_note = handover_note.strip() or existing["handover_note"]
        new_serial = serial_or_ref.strip() or existing["serial_or_ref"]
        new_filename = proof_filename.strip() or existing["proof_filename"]
        if proof_bytes:
            new_hash = hashlib.sha256(proof_bytes).hexdigest()
        else:
            payload = f"{existing['utr']}|{existing['amount']}|{existing['date']}|{new_items}|{new_bill}|{new_note}|{new_serial}"
            new_hash = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        captured_at = _now_iso()
        conn.execute(
            """
            UPDATE txns
            SET items = ?, bill_total = ?, handover_note = ?, serial_or_ref = ?,
                proof_filename = ?, proof_sha256 = ?, proof_captured_at = ?
            WHERE id = ?
            """,
            (new_items, new_bill, new_note, new_serial, new_filename, new_hash, captured_at, txn_id),
        )
        row = conn.execute("SELECT * FROM txns WHERE id = ?", (txn_id,)).fetchone()
        return dict(row)


def save_case(data: dict[str, Any], *, actor: str = "merchant", action: str = "Case saved") -> dict[str, Any]:
    """Insert a new case into SQLite and log an audit event."""
    init_db()
    now = _now_iso()
    with _connect() as conn:
        count = conn.execute("SELECT COUNT(*) FROM cases").fetchone()[0]
        case_id = f"CASE-{count + 1:03d}"
        while conn.execute("SELECT 1 FROM cases WHERE case_id = ?", (case_id,)).fetchone():
            count += 1
            case_id = f"CASE-{count + 1:03d}"

        conn.execute(
            """
            INSERT INTO cases (
                case_id, merchant, txn_id, amount, utr_last4, balance, blocked, extra_blocked,
                bill_total, items, handover_proof, police_ref, ordering_authority,
                complaint_date, bank_upload_date, status, officer_name, reviewer_note,
                reviewed_at, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                case_id,
                data["merchant"],
                data.get("txn_id"),
                data["amount"],
                data["utr_last4"],
                data["balance"],
                data["blocked"],
                data["extra_blocked"],
                data.get("bill_total"),
                data.get("items", ""),
                data.get("handover_proof", ""),
                data.get("police_ref", ""),
                data.get("ordering_authority", ""),
                data["complaint_date"],
                data.get("bank_upload_date"),
                data.get("status", "submitted_to_bank"),
                data.get("officer_name", ""),
                data.get("reviewer_note", ""),
                data.get("reviewed_at", ""),
                now,
                now,
            ),
        )
        conn.execute(
            "INSERT INTO case_events (case_id, actor, action, detail, created_at) VALUES (?, ?, ?, ?, ?)",
            (case_id, actor, action, f"Status: {data.get('status', 'submitted_to_bank')}", now),
        )
    return get_case(case_id)  # type: ignore[return-value]


def list_cases() -> list[dict[str, Any]]:
    init_db()
    with _connect() as conn:
        rows = conn.execute("SELECT * FROM cases ORDER BY updated_at DESC, case_id DESC").fetchall()
        return [dict(r) for r in rows]


def get_case(case_id: str) -> dict[str, Any] | None:
    init_db()
    with _connect() as conn:
        row = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
        if not row:
            return None
        events = conn.execute(
            "SELECT actor, action, detail, created_at FROM case_events WHERE case_id = ? ORDER BY id ASC",
            (case_id,),
        ).fetchall()
        result = dict(row)
        result["events"] = [dict(e) for e in events]
        return result


def update_case_review(
    case_id: str,
    *,
    status: str,
    officer_name: str,
    reviewer_note: str,
    bank_upload_date: str | None,
    police_ref: str,
    ordering_authority: str,
) -> dict[str, Any] | None:
    """Apply bank reviewer update to a saved case and append an audit event."""
    init_db()
    now = _now_iso()
    with _connect() as conn:
        existing = conn.execute("SELECT * FROM cases WHERE case_id = ?", (case_id,)).fetchone()
        if not existing:
            return None
        new_upload = bank_upload_date if bank_upload_date is not None else existing["bank_upload_date"]
        new_police_ref = police_ref.strip() or existing["police_ref"]
        new_authority = ordering_authority.strip() or existing["ordering_authority"]
        conn.execute(
            """
            UPDATE cases
            SET status = ?, officer_name = ?, reviewer_note = ?, bank_upload_date = ?,
                police_ref = ?, ordering_authority = ?, reviewed_at = ?, updated_at = ?
            WHERE case_id = ?
            """,
            (
                status,
                officer_name.strip(),
                reviewer_note.strip(),
                new_upload,
                new_police_ref,
                new_authority,
                now,
                now,
                case_id,
            ),
        )
        detail = f"Status -> {status}"
        if reviewer_note.strip():
            detail += f" | {reviewer_note.strip()}"
        conn.execute(
            "INSERT INTO case_events (case_id, actor, action, detail, created_at) VALUES (?, ?, ?, ?, ?)",
            (case_id, f"bank_officer ({officer_name.strip() or 'Branch Reviewer'})", "Review updated", detail, now),
        )
    return get_case(case_id)
