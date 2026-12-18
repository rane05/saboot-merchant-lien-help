# Saboot: freeze the fraud, not the shop

Helps a merchant prove a genuine sale when a UPI payment leads to a bank lien, and gives a branch officer a structured review queue.
Built for the Paytm Build for India AI Hackathon, Mumbai (Payments track).

> **Prototype notice:** All payment, merchant, bank notice, and review data is synthetic. Saboot is not connected to Paytm, any bank, NCRP, or the police, and is not legal advice.

## What is built

1. **Merchant Case Builder (`1. Merchant Case Builder`)**
   - Upload or load sample bank hold notice, bill, and handover slip images (`POST /extract/{kind}`).
   - **Hindi, Marathi, and English voice input** (`POST /voice-parse`): browser Web Speech API (`hi-IN`, `mr-IN`, `en-IN`) + sample Hindi/Marathi phrases + deterministic Indian-number/Devanagari parser (or Gemini when `GEMINI_API_KEY` is set).
   - **Deterministic matching & over-block check** (`POST /case`): matches amount + 4-digit UTR against the SQLite synthetic ledger, calculates excess blocked beyond the reported amount, tags every claim with its source, and lists missing proof.
   - **MHA SOP deadlines & ReportLab PDF pack** (`POST /pack`): computes 7-day bank upload, 15-day police SLA, and 90-day contested-hold dates (explicitly noting 90 days is not automatic release). Refuses to build a pack without a unique payment match.

2. **Proof Capture at Sale (`2. Proof Capture at Sale`)**
   - Paytm for Business concept demo (`GET /sales`, `POST /sales`, `POST /sales/{txn_id}/proof`).
   - Attaches invoice/items, serial/IMEI, handover note, and optional proof file at sale time with a **SHA-256 hash and UTC timestamp** stored in SQLite (`saboot.db`).

3. **Bank Officer Review & Case Tracker (`3. Bank Officer Review`, `4. Cases & Deadlines`)**
   - Persistent SQLite case queue (`POST /cases`, `GET /cases`, `GET /cases/{case_id}`).
   - Branch officer workbench (`POST /cases/{case_id}/review`) to record NCRP Grievance Redressal Module upload date, police reference, ordering authority, status (`uploaded_to_ncrp`, `hold_limited`, `more_proof_requested`, `escalated`, `closed`), reviewer notes, audit trail, and download updated branch PDF (`GET /cases/{case_id}/pack`).

## Run

```bash
pip install -r requirements.txt
python scripts/make_samples.py
uvicorn app:app --reload
```

Open `http://127.0.0.1:8000` and click **Load Ramesh Sample Case (One Click)**.

## Test

```bash
pip install -r requirements-dev.txt
python -m pytest -v
```

## AI reading & evaluation (optional, requires `GEMINI_API_KEY`)

Set `GEMINI_API_KEY` in your shell to enable live Gemini Flash extraction on uploaded images and voice transcripts (see `.env.example`). Without it:
- Image extraction only fills values for exact byte matches of `samples/notice.png`, `samples/bill.png`, and `samples/handover.png`.
- Voice parsing uses the deterministic Hindi/Marathi/English parser in `voice.py`.

To evaluate Gemini extraction accuracy on varied synthetic images (only runs when `GEMINI_API_KEY` is set):

```bash
python scripts/make_samples.py
python scripts/eval_gemini.py
```

## Status & Limits

| Works (with synthetic data) | Not integrated / needs checking |
|---|---|
| Image & voice field extraction, payment matching, over-block check, MHA SOP deadlines, source-linked claims, sale-time SHA-256 proof capture, SQLite persistence, Bank Officer Review queue & audit log, ReportLab PDF pack | Live Paytm / bank / NCRP / police APIs, user login/auth, live Gemini accuracy benchmark (requires `GEMINI_API_KEY`), legal review of SOP reading |

## Layout

```text
app.py              FastAPI endpoints and document extraction
db.py               SQLite persistence (synthetic ledger, sale proofs, cases, audit events)
rules.py            Deterministic matching, over-block check, MHA SOP timeline, ReportLab PDF
voice.py            Hindi, Marathi, and English voice transcript parser
static/             Multi-view web UI (index.html, styles.css, app.js)
samples/            Synthetic sample images + samples/eval/ evaluation set
scripts/            Sample image generator and live Gemini evaluation script
tests/              Automated pytest suite
docs/               Pitch PDF, architecture notes, and judge Q&A
```

## Rules source

[MHA SOP for NCRP-CFCFRMS, 2 January 2026](https://cdnbbsr.s3waas.gov.in/s3ec03936824c0191953647ec609b4f49b/uploads/2026/06/2026061955.pdf), para 10. Reading has not been verified by a lawyer.
