# Saboot — Freeze the Fraud, Not the Shop

> **Paytm Build for India AI Hackathon (Mumbai · Payments Track)**  
> Helps an honest merchant prove a genuine sale when a customer's UPI payment is later linked to a fraud complaint and the merchant's bank funds are placed on hold.

> [!IMPORTANT]
> **Prototype Notice:** All transactions, merchant profiles, bank hold notices, bills, and officer reviews in this repository are **synthetic**. Saboot is **not connected** to Paytm, any bank, NCRP-CFCFRMS, or police systems, cannot lift a bank lien, and is **not legal advice**.

---

## Why Saboot

When a fraudster pays a shopkeeper via UPI using tainted funds, the merchant has no way to know at the counter—yet their bank account can face a hold or debit freeze far exceeding the disputed payment (for example, an [Andhra Pradesh High Court, 2026](https://www.medianama.com/2026/07/223-merchants-bank-accounts-frozen-upi-payments-fraudsters-andhra-hc/) case involving Rs 8.26 lakh blocked over a Rs 1,000 UPI transaction).

Under **para 10 of the [MHA SOP for NCRP-CFCFRMS (2 January 2026)](https://cdnbbsr.s3waas.gov.in/s3ec03936824c0191953647ec609b4f49b/uploads/2026/06/2026061955.pdf)**, a bank uploads the merchant's grievance within 7 days and police respond within 15 days. Saboot structures that evidence without letting an LLM guess facts or invent legal claims.

### Design Principle: AI Reads, Rules Decide

| Responsibility | Engine | Behavior |
|---|---|---|
| **Image & Voice Extraction** | Gemini (`gemini-3.5-flash-lite`) or offline sample/local parser | Reads bank notices, bills, handover slips, and spoken Hindi/Marathi/English into structured fields for merchant confirmation. |
| **Matching & Over-Block Check** | Deterministic Python (`rules.py`) | Matches amount + 4-digit UTR against the ledger; calculates excess blocked beyond the reported amount. |
| **Fact Provenance & Gating** | Deterministic Python (`rules.py`) | Every claim cites its source (`Payment record`, `Uploaded bill`, `Sale-time proof capture`, `Bank / grievance record`). **No unique match = no PDF pack (`422`).** |
| **Deadlines & Escalation** | Deterministic Python (`rules.py`) | Calculates 7-day bank upload, 15-day police SLA, and 90-day contested-hold milestone (explicitly noting 90 days is not automatic release). |
| **Tamper-Evident Sale Proof** | SQLite + SHA-256 (`db.py`) | Captures invoice/serial/handover proof at sale time with a SHA-256 hash and UTC timestamp. |

---

## Architecture

```mermaid
flowchart LR
  UI["Multi-View Web UI (static/)"] -->|"Upload notice/bill/handover"| EX["POST /extract/{kind}<br/>Gemini Vision or exact sample"]
  UI -->|"Hindi / Marathi / English"| VO["POST /voice-parse<br/>Gemini or local parser"]
  UI -->|"Sale-time capture"| SA["POST /sales & /sales/{id}/proof<br/>SHA-256 + UTC timestamp"]
  EX --> UI
  VO --> UI
  SA --> DB[("SQLite (saboot.db)")]
  UI -->|"Check & Save"| CA["POST /case & /cases<br/>Deterministic rules"]
  DB --> CA
  CA --> UI
  CA -->|"Branch Review Queue"| RV["POST /cases/{id}/review<br/>Officer decision + audit log"]
  RV --> DB
  CA -->|"Grounded Branch Pack"| PK["POST /pack & GET /cases/{id}/pack<br/>ReportLab PDF"]
```

---

## Features Implemented

### 1. Merchant Case Builder
- **One-click Ramesh sample demo** (`Rs 4,800` reported sale, UTR ending `4821`, `Rs 1,86,000` unusable -> **`Rs 1,81,200` excess blocked**).
- **Document extraction** (`POST /extract/{kind}` for `notice`, `bill`, `handover`): uses Gemini Flash when `GEMINI_API_KEY` is set; falls back to exact byte matching on bundled sample PNGs when offline so real uploads never get fabricated values.
- **Branch Evidence Pack (`saboot-pack.pdf`)**: structured ReportLab PDF with a summary numbers table, source-linked facts, missing items (`Points to check`), sale-time SHA-256 proof hash, and MHA SOP timeline table.

### 2. Hindi, Marathi & English Voice Input
- Browser microphone capture via Web Speech API (`hi-IN`, `mr-IN`, `en-IN`) plus one-click sample Hindi and Marathi transcripts in the UI.
- Server-side extraction (`POST /voice-parse`) supports Devanagari numerals (`०–९`), Indian number phrasing (`1 लाख 86 हजार`, `4800 रुपये`), and Gemini parsing when configured.

### 3. Proof Capture at Time of Sale *(Paytm for Business Concept)*
- View the synthetic UPI ledger (`T1`–`T3`), record new synthetic sales (`POST /sales`), or attach invoices, serial/IMEI numbers, handover notes, and proof files (`POST /sales/{txn_id}/proof`).
- Stores a **SHA-256 hash** and UTC timestamp in SQLite; when matched later, Saboot surfaces the sale-time proof claim and removes `"Delivery or handover proof."` from missing items.

### 4. Bank Officer Review Workbench & Deadlines Tracker
- Branch officer queue (`GET /cases`, `POST /cases/{case_id}/review`) to inspect excess-blocked alerts, verify source-linked claims, record NCRP upload dates, police references, ordering authorities, and status (`uploaded_to_ncrp`, `hold_limited`, `more_proof_requested`, `escalated`, `closed`).
- Maintains an append-only `case_events` audit trail and generates updated branch PDFs (`GET /cases/{case_id}/pack`).

---

## Quick Start

### 1. Install & Run Locally

```bash
pip install -r requirements.txt
python scripts/make_samples.py
uvicorn app:app --reload
```

Open **http://127.0.0.1:8000** in your browser and click **Load Ramesh Sample Case (One Click)**.

### 2. Optional: Enable Live Gemini Extraction

Copy `.env.example` to `.env` (gitignored) and set your key:

```env
GEMINI_API_KEY=your_api_key_here
GEMINI_MODEL=gemini-3.5-flash-lite
```

`app.py` loads `.env` automatically at startup (without overriding already-exported shell variables).

---

## API Endpoints

| Method & Path | Purpose |
|---|---|
| `GET /health` | Server status and whether `GEMINI_API_KEY` is configured |
| `POST /extract/{kind}` | Extract fields from `notice`, `bill`, or `handover` image |
| `POST /voice-parse` | Parse Hindi, Marathi, or English transcript into case fields |
| `GET /sales`, `POST /sales` | List synthetic UPI sales or create a new synthetic sale |
| `POST /sales/{txn_id}/proof` | Attach sale-time proof + SHA-256 hash to a synthetic transaction |
| `POST /case` | Stateless match, over-block check, claims, gaps, and MHA SOP timeline |
| `POST /pack` | Generate `saboot-pack.pdf` (returns `422` if no unique payment match) |
| `GET /cases`, `POST /cases` | List saved cases or persist a new case into the branch queue |
| `GET /cases/{case_id}` | Fetch case details, live recomputed analysis, and audit trail |
| `POST /cases/{case_id}/review` | Record branch officer decision, NCRP upload date, and police reference |
| `GET /cases/{case_id}/pack` | Download updated ReportLab PDF for a saved case |
| `POST /demo/reset` | Reset SQLite tables back to the clean synthetic seed state |

---

## Tests & Observed Evaluation Results

### Automated Test Suite

```bash
pip install -r requirements-dev.txt
python -m pytest -v
```

Observed result: **12 passed, 0 failed** in [tests/test_app.py](tests/test_app.py) (using isolated temporary SQLite databases via `SABOOT_DB_PATH` and testing offline deterministic paths).

### Live Gemini Extraction Evaluation

```bash
python scripts/make_samples.py
python scripts/eval_gemini.py
```

Observed result against the 4 synthetic evaluation images in `samples/eval/` using `gemini-3.5-flash-lite` (`1.10s–2.39s` per image):
- **Exact-match field accuracy:** `10/12` (`83.3%`)
- **Numeric & ID fields (`amount`, `utr_last4`, `balance`, `blocked`, `bill_total`):** `10/10` matched (`notice_sms.png`, `notice_partial_lien.png`, `bill_itemized.png`, plus `items` on `handover_slip.png`).
- **Two exact-string differences:** `bill_itemized.png` returned `'1x Neckband Earphones, 1x Fast Charger 25W'` (added `1x` quantity prefix), and `handover_slip.png` returned `'Customer confirmed at counter on 03 Oct 2026, Serial: RM-4821'` (comma vs parentheses).

---

## Repository Layout

```text
app.py                  FastAPI application, document extraction, case & review routes
db.py                   SQLite persistence (synthetic sales, SHA-256 proofs, cases, events)
rules.py                Deterministic matching, over-block check, MHA SOP dates, PDF pack
voice.py                Hindi, Marathi, and English voice transcript parser
static/                 Multi-view web UI (index.html, styles.css, app.js)
samples/                Synthetic notice, bill, handover PNGs + samples/eval/ benchmark
scripts/                Sample image generator & live Gemini evaluation script
tests/                  Pytest suite (12 tests)
docs/                   ARCHITECTURE.md, JUDGE_QA.md, pitch.pdf
```

---

## Known Limits & What Still Needs Checking

- **No external integrations:** Not connected to Paytm, bank core systems, NCRP-CFCFRMS, or police portals; no login or role-based authentication.
- **Unverified SOP & branch acceptance:** Interpretation of the 2 January 2026 MHA SOP (para 10) has not been checked by a lawyer, and the branch evidence pack has not been pilot-tested with bank grievance officers.
- **Pitch deck vs code:** [docs/pitch.pdf](docs/pitch.pdf) is the earlier 6-slide deck whose final slide still lists the bank reviewer screen, voice input, and sale-time proof capture as upcoming work.
- **Browser UI & mic:** API endpoints and static assets were verified directly, while browser microphone capture (`Web Speech API`) depends on browser support and has not been end-to-end automated in a browser.

## Further Reading
- [Architecture Notes](docs/ARCHITECTURE.md)
- [Judge Q&A (Fake Bills, Misuse, Munshi AI Comparison, Bank Acceptance)](docs/JUDGE_QA.md)
- [MHA SOP for NCRP-CFCFRMS (2 January 2026), para 10](https://cdnbbsr.s3waas.gov.in/s3ec03936824c0191953647ec609b4f49b/uploads/2026/06/2026061955.pdf)
