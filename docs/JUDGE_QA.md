# Judge Q&A (Saboot)

Honest, grounded answers for the Paytm Build for India AI Hackathon (Mumbai, Payments track). All data in the prototype is synthetic and no legal or bank-acceptance claims are overstated.

---

## 1. How do you stop merchants from uploading fake bills?
- **Saboot never treats an uploaded bill as standalone proof.** First, `/case` and `/pack` refuse to generate an evidence pack unless the reported amount and 4-digit UTR uniquely match a payment record in the ledger.
- **Merchant confirmation vs verified record:** Every claim in the pack is tagged with its exact source (`Payment record T1 (synthetic)` vs `Uploaded bill, confirmed by merchant`), so a bank officer immediately sees what came from the payment rail and what came from the merchant.
- **Sale-time proof capture:** In the "Proof Capture at Sale" flow, a merchant attaches an invoice/handover photo or serial number at the time of the UPI sale, generating a **SHA-256 hash and timestamp** before any future complaint occurs. A post-dated or edited bill cannot match an earlier sale-time hash.
- **Limits:** A hackathon prototype cannot stop someone from photographing a false invoice at sale time without GST/POS integration; Saboot surfaces discrepancies (e.g., bill total != payment amount) and leaves final acceptance to the bank and police.

## 2. Could a fraudster misuse Saboot to unfreeze illicit funds?
- **Saboot cannot lift a bank lien or unlock an account.** Only the bank and investigating police/cyber cell can do that under the MHA SOP (2 January 2026, para 10).
- **No blind approvals:** Saboot does not use an LLM to decide eligibility or draft persuasive legal arguments. Matching, over-block calculation, and SLA dates are deterministic Python rules.
- **Strict gating & gap disclosure:** If there is no unique payment match, Saboot refuses to generate a pack (`422`). Missing items (e.g., handover proof, police reference, ordering authority) and bill mismatches are explicitly printed under **Points to check** in both the UI and the PDF pack, as well as in the **Bank Officer Review** queue.

## 3. How is Saboot different from Munshi AI?
- Munshi AI (`github.com/23f3003609/munshi-ai-Paytm-hackathon`) drafts a freeze evidence pack and letter.
- **Saboot's differentiation:**
  1. **Source-linked provenance, not freeform AI prose:** Every factual sentence in the UI and PDF is tied to a concrete source (`Payment record`, `Bank message`, `Sale-time proof capture`), and missing items are explicitly separated from verified facts.
  2. **Deterministic over-block detection:** Automatically quantifies how much money is unusable beyond the disputed UPI transaction (e.g., Rs 1,81,200 extra blocked out of Rs 1,86,000 when the disputed sale is Rs 4,800) and asks the branch to clarify hold-vs-suspension.
  3. **MHA SOP (2 Jan 2026, para 10) SLA tracking:** Computes the 7-day bank upload window, 15-day police response window, and 90-day contested-hold milestone (explicitly noting it is not automatic release).
  4. **End-to-end two-sided workflow:** Includes **Proof Capture at Sale** (Paytm for Business concept), **Hindi/Marathi/English voice input**, and a **Bank Officer Review** workbench with an audit log.

## 4. Would banks actually accept this PDF pack?
- **Current status:** Not yet tested with a real bank branch, Paytm merchant ops, or a lawyer. We do not claim bank acceptance.
- **Why the format is practical:** Instead of a generic AI essay, the PDF pack mirrors what a branch grievance officer needs under **para 10 of the MHA SOP (2 January 2026)**: unique UTR match, reported amount vs unusable balance, structured list of facts with sources, explicit missing fields (`Police reference and ordering authority`), and exact SOP dates.
- **Next real-world validation step:** Run a pilot with branch grievance officers and Paytm merchants to measure whether the structured pack reduces back-and-forth during the 7-day NCRP-CFCFRMS upload window.
