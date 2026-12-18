from pathlib import Path
import pytest
from fastapi.testclient import TestClient

import db
from app import app

ROOT = Path(__file__).parent.parent
CASE = {
    "amount": 4800,
    "utr_last4": "4821",
    "balance": 186000,
    "blocked": 186000,
    "bill_total": 4800,
    "complaint_date": "2026-12-17",
    "bank_upload_date": "2026-12-21",
}


@pytest.fixture(autouse=True)
def isolated_db(tmp_path, monkeypatch):
    db_file = tmp_path / "test_saboot.db"
    monkeypatch.setenv("SABOOT_DB_PATH", str(db_file))
    db.init_db()
    yield


@pytest.fixture()
def client():
    with TestClient(app) as c:
        yield c


def test_match_overblock_and_deadlines(client):
    r = client.post("/case", json=CASE).json()
    assert r["matched"]["id"] == "T1" and r["extra_blocked"] == 181200
    assert [t["date"] for t in r["timeline"][1:]] == ["24 Dec 2026", "05 Jan 2027", "21 Mar 2027"]


def test_no_match_means_no_pack(client):
    assert client.post("/pack", json={**CASE, "utr_last4": "0000"}).status_code == 422


def test_bill_mismatch_is_flagged(client):
    r = client.post("/case", json={**CASE, "bill_total": 4000}).json()
    assert r["flags"] and not r["ready"]


def test_impossible_dates_rejected(client):
    assert client.post("/case", json={**CASE, "bank_upload_date": "2026-12-01"}).status_code == 422


def test_pack_is_pdf(client):
    assert client.post("/pack", json=CASE).content.startswith(b"%PDF")


def test_sample_values_need_the_real_sample(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    real = (ROOT / "samples" / "notice.png").read_bytes()
    send = lambda data: client.post("/extract/notice", files={"file": ("notice.png", data, "image/png")}).json()
    assert send(real)["fields"]["amount"] == 4800
    assert send(b"another image")["fields"] == {}


def test_handover_sample_extraction(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    real = (ROOT / "samples" / "handover.png").read_bytes()
    res = client.post("/extract/handover", files={"file": ("handover.png", real, "image/png")}).json()
    assert "Signed delivery slip" in res["fields"]["handover_proof"]


def test_sale_time_proof_capture_closes_handover_gap(client):
    # Attach proof to synthetic transaction T1
    r = client.post(
        "/sales/T1/proof",
        data={
            "items": "Earphones, charger",
            "bill_total": "4800",
            "handover_note": "Handed over at shop counter",
            "serial_or_ref": "RM-4821",
        },
        files={"proof_file": ("receipt.txt", b"signed-receipt-bytes", "text/plain")},
    )
    assert r.status_code == 200
    sale = r.json()["sale"]
    assert len(sale["proof_sha256"]) == 64

    # Subsequent /case call should include sale-time proof claim and remove handover gap
    analysis = client.post("/case", json=CASE).json()
    assert "Delivery or handover proof." not in analysis["gaps"]
    assert any("Sale-time handover proof recorded" in c["text"] for c in analysis["claims"])


def test_create_new_sale_and_match(client):
    r = client.post(
        "/sales",
        data={
            "amount": "12500",
            "utr": "633655119988",
            "sale_date": "2026-12-17",
            "payer": "vi***@upi",
            "items": "Wireless speaker",
            "bill_total": "12500",
            "handover_note": "Signed bill at counter",
        },
    )
    assert r.status_code == 200
    txn = r.json()["sale"]
    assert txn["id"] == "T4"

    check = client.post(
        "/case",
        json={
            "amount": 12500,
            "utr_last4": "9988",
            "balance": 60000,
            "blocked": 60000,
            "bill_total": 12500,
            "complaint_date": "2026-12-17",
        },
    ).json()
    assert check["matched"]["id"] == "T4"
    assert check["extra_blocked"] == 47500


def test_voice_parse_hindi_and_marathi(client, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    hi = (
        "मेरा पेमेंट 4800 रुपये रिपोर्ट हुआ है, यूटीआर आखिरी 4821, "
        "खाते का बैलेंस 1 लाख 86 हजार है और 1,86,000 रुपये ब्लॉक है, बिल 4800 रुपये का है"
    )
    r_hi = client.post("/voice-parse", json={"transcript": hi, "language": "hi-IN"}).json()
    assert r_hi["fields"]["amount"] == 4800
    assert r_hi["fields"]["utr_last4"] == "4821"
    assert r_hi["fields"]["balance"] == 186000
    assert r_hi["fields"]["blocked"] == 186000
    assert r_hi["fields"]["bill_total"] == 4800

    mr = (
        "माझे पेमेंट ४८०० रुपये रिपोर्ट झाले आहे, यूटीआर शेवटचे ४८२१, "
        "खात्यात शिल्लक १ लाख ८६ हजार आहे आणि १,८६,००० रुपये ब्लॉक केले आहेत"
    )
    r_mr = client.post("/voice-parse", json={"transcript": mr, "language": "mr-IN"}).json()
    assert r_mr["fields"]["amount"] == 4800
    assert r_mr["fields"]["utr_last4"] == "4821"
    assert r_mr["fields"]["balance"] == 186000
    assert r_mr["fields"]["blocked"] == 186000


def test_case_submission_and_bank_officer_review(client):
    created = client.post("/cases", json=CASE)
    assert created.status_code == 200
    case_id = created.json()["case"]["case_id"]
    assert created.json()["case"]["status"] == "submitted_to_bank"

    # Bank officer reviews, uploads to NCRP, adds police ref, limits hold
    reviewed = client.post(
        f"/cases/{case_id}/review",
        json={
            "status": "hold_limited",
            "officer_name": "A. Deshmukh",
            "reviewer_note": "Verified UTR and bill; hold limited to Rs 4,800 pending police reply.",
            "bank_upload_date": "2026-12-21",
            "police_ref": "NCRP-MH-2026-9041",
            "ordering_authority": "Cyber Cell, Mumbai",
        },
    )
    assert reviewed.status_code == 200
    body = reviewed.json()
    assert body["case"]["status"] == "hold_limited"
    assert len(body["case"]["events"]) == 2
    assert "Police reference and ordering authority (ask the bank)." not in body["analysis"]["gaps"]

    # Saved case PDF download works
    pdf_res = client.get(f"/cases/{case_id}/pack")
    assert pdf_res.status_code == 200
    assert pdf_res.content.startswith(b"%PDF")


def test_bank_review_rejects_invalid_date(client):
    created = client.post("/cases", json=CASE).json()
    case_id = created["case"]["case_id"]
    bad = client.post(
        f"/cases/{case_id}/review",
        json={"status": "uploaded_to_ncrp", "bank_upload_date": "2026-12-01"},
    )
    assert bad.status_code == 422
