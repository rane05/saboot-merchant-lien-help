# Architecture

```mermaid
flowchart LR
  UI[Multi-view Web UI] --> E[/extract/{kind}: Gemini or exact sample/]
  UI --> V[/voice-parse: Hindi/Marathi/English/]
  UI --> S[/sales + /sales/{id}/proof: Sale-time SHA-256 capture/]
  E --> UI
  V --> UI
  UI --> C[/case & /cases: Deterministic rules + SQLite/]
  S --> DB[(SQLite saboot.db)]
  DB --> C
  C --> UI
  C --> R[/cases/{id}/review: Bank Officer Review + Audit Log/]
  R --> DB
  C --> P[/pack & /cases/{id}/pack: ReportLab PDF/]
```

## Design Principles

- **AI reads inputs; rules decide outcomes:** Gemini (when `GEMINI_API_KEY` is set) only extracts fields from uploaded images or voice transcripts. The merchant confirms or edits every field.
- **Deterministic rules (`rules.py`):** Payment matching, over-block calculation (`max(blocked - amount, 0)`), bill mismatch flags, missing-proof detection, and MHA SOP (2 Jan 2026, para 10) deadlines are plain Python code.
- **Grounded output (`build_pack_pdf`):** Every fact cites its source (`Payment record`, `Uploaded bill`, `Sale-time proof capture`, `Bank / grievance record`). No single matched payment means no evidence pack (`422`).
- **Tamper-evident sale-time proof (`db.py`):** Capturing a bill/handover artifact at the time of a UPI sale computes a SHA-256 hash and UTC timestamp stored in SQLite.
- **Synthetic only:** No external connections to Paytm, banks, NCRP, or police. No user login/authentication yet.
