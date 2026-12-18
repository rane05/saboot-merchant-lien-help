const $ = (id) => document.getElementById(id);
const esc = (s) =>
  String(s ?? '').replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

let selectedReviewCaseId = null;

function switchTab(tabId) {
  document.querySelectorAll('nav.tabs button').forEach((b) => {
    b.classList.toggle('active', b.dataset.tab === tabId);
  });
  document.querySelectorAll('.view').forEach((v) => {
    v.classList.toggle('active', v.id === 'view-' + tabId);
  });
  if (tabId === 'sales') loadSales();
  if (tabId === 'review') loadReviewQueue();
  if (tabId === 'tracker') loadTracker();
}

async function loadHealth() {
  try {
    const r = await (await fetch('/health')).json();
    $('api-status').textContent = r.gemini_configured
      ? 'Gemini API configured (synthetic data)'
      : 'Offline sample/local mode (no API key set)';
  } catch {
    $('api-status').textContent = 'Server check failed';
  }
}

async function readDoc(kind, file) {
  if (!file) return;
  const f = new FormData();
  f.append('file', file);
  const img = $('i-' + kind);
  img.src = URL.createObjectURL(file);
  img.classList.add('visible');
  $('s-' + kind).textContent = 'Reading...';

  const fieldMap = {
    notice: ['amount', 'utr_last4', 'balance', 'blocked'],
    bill: ['bill_total', 'items'],
    handover: ['handover_proof', 'items'],
  };
  for (const k of fieldMap[kind]) {
    if (k !== 'items' || kind === 'bill') $(k).value = '';
  }
  $('out').hidden = true;

  const res = await fetch('/extract/' + kind, { method: 'POST', body: f });
  const r = await res.json();
  $('s-' + kind).textContent = r.source || r.detail || 'Done';
  for (const [k, v] of Object.entries(r.fields || {})) {
    if ($(k) && v !== null && v !== undefined) {
      if (k === 'items' && kind === 'handover' && $('items').value) continue;
      $(k).value = v;
    }
  }
}

async function useSampleDoc(kind) {
  const b = await (await fetch('/samples/' + kind + '.png')).blob();
  await readDoc(kind, new File([b], kind + '.png', { type: 'image/png' }));
}

async function loadFullRameshDemo() {
  await useSampleDoc('notice');
  await useSampleDoc('bill');
  $('merchant').value = 'Ramesh Mobile Accessories (fictional)';
  $('complaint_date').value = '2026-12-17';
  $('bank_upload_date').value = '2026-12-21';
  $('handover_proof').value = '';
  $('police_ref').value = '';
  $('ordering_authority').value = '';
  await checkCase();
}

function casePayload() {
  const keys = [
    'merchant',
    'amount',
    'utr_last4',
    'balance',
    'blocked',
    'bill_total',
    'items',
    'handover_proof',
    'police_ref',
    'ordering_authority',
    'complaint_date',
    'bank_upload_date',
  ];
  const o = {};
  for (const k of keys) {
    const v = $(k).value;
    if (v !== '') o[k] = v;
  }
  return o;
}

function renderAnalysisHtml(r, opts = {}) {
  const showActions = opts.showActions ?? true;
  let html = `<h2>${r.matched ? 'Payment matched (' + esc(r.matched.id) + ')' : 'No matching payment'}</h2>`;
  if (r.extra_blocked) {
    html += `<div class="banner warn"><b>Rs ${r.extra_blocked.toLocaleString('en-IN')}</b> is blocked beyond the reported amount. Ask the bank why.</div>`;
  }
  if (!r.matched) {
    html += `<div class="banner danger">Saboot will not generate a branch pack without a single matched payment.</div>`;
  }
  html += r.flags.map((x) => `<div class="banner warn">${esc(x)}</div>`).join('');
  html += '<h3>Facts (tap any fact to see the source)</h3>';
  html += r.claims
    .map(
      (c) =>
        `<div class="claim" onclick="this.classList.toggle('open')">${esc(c.text)}<div class="src">Source: ${esc(c.source)}</div></div>`
    )
    .join('');

  html += '<h3>Still needed / points to check</h3>';
  if (r.gaps.length) {
    html += '<ul>' + r.gaps.map((g) => `<li>${esc(g)}</li>`).join('') + '</ul>';
  } else {
    html += '<div class="banner ok">All key evidence fields recorded for branch review.</div>';
  }

  html += '<h3>Deadlines (MHA SOP, 2 January 2026)</h3><table><thead><tr><th>Step</th><th>Date</th><th>Ref</th></tr></thead><tbody>';
  html += r.timeline
    .map((t) => `<tr><td>${esc(t.step)}</td><td><b>${esc(t.date)}</b></td><td class="tag">${esc(t.ref)}</td></tr>`)
    .join('');
  html += '</tbody></table>';

  if (showActions && r.matched) {
    html += `<div class="actions" style="margin-top:12px">
      <button onclick="downloadPack()">Download evidence pack (PDF)</button>
      <button class="alt" onclick="submitCaseToBank()">Submit to Bank Review Queue</button>
    </div>`;
  }
  return html;
}

async function checkCase() {
  const res = await fetch('/case', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(casePayload()),
  });
  const o = $('out');
  o.hidden = false;
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    o.innerHTML = `<div class="banner danger">${esc(err.detail || 'Check the amounts, UTR and dates.')}</div>`;
    return;
  }
  const r = await res.json();
  o.innerHTML = renderAnalysisHtml(r, { showActions: true });
  o.scrollIntoView({ behavior: 'smooth' });
}

async function downloadPack() {
  const res = await fetch('/pack', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(casePayload()),
  });
  if (!res.ok) return;
  const b = await res.blob();
  const a = document.createElement('a');
  a.href = URL.createObjectURL(b);
  a.download = 'saboot-pack.pdf';
  a.click();
}

async function submitCaseToBank() {
  const res = await fetch('/cases', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(casePayload()),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    $('save-status').innerHTML = `<div class="banner danger">${esc(err.detail || 'Could not save case.')}</div>`;
    return;
  }
  const data = await res.json();
  selectedReviewCaseId = data.case.case_id;
  $('save-status').innerHTML = `<div class="banner ok">Saved as <b>${esc(data.case.case_id)}</b> (${esc(data.case.status)}). Open the <b>Bank Officer Review</b> tab to inspect and process it.</div>`;
}

// Voice input (Hindi / Marathi / English)
function startSpeechRecognition() {
  const SpeechRec = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRec) {
    $('voice-status').textContent = 'Browser Web Speech API is unavailable here. Type or load a sample Hindi/Marathi transcript below.';
    return;
  }
  const rec = new SpeechRec();
  rec.lang = $('voice-lang').value === 'auto' ? 'hi-IN' : $('voice-lang').value;
  rec.interimResults = false;
  rec.maxAlternatives = 1;
  $('voice-status').textContent = `Listening (${rec.lang})... speak now.`;
  rec.onresult = (ev) => {
    const text = ev.results[0][0].transcript;
    $('voice-transcript').value = text;
    $('voice-status').textContent = 'Captured speech. Click "Parse voice into form".';
  };
  rec.onerror = (ev) => {
    $('voice-status').textContent = `Mic error (${ev.error}). You can still type or test the sample Hindi/Marathi phrases.`;
  };
  rec.start();
}

function fillSampleVoice(lang) {
  if (lang === 'hi') {
    $('voice-lang').value = 'hi-IN';
    $('voice-transcript').value = 'मेरा पेमेंट 4800 रुपये रिपोर्ट हुआ है, यूटीआर आखिरी 4821, खाते का बैलेंस 1 लाख 86 हजार है और पूरा 1,86,000 रुपये ब्लॉक है, बिल 4800 रुपये का है';
  } else {
    $('voice-lang').value = 'mr-IN';
    $('voice-transcript').value = 'माझे पेमेंट 4800 रुपये रिपोर्ट झाले आहे, यूटीआर शेवटचे 4821, खात्यात शिल्लक 1 लाख 86 हजार आहे आणि 1,86,000 रुपये ब्लॉक केले आहेत, बिल 4800 रुपये आहे';
  }
  $('voice-status').textContent = 'Sample transcript loaded. Click "Parse voice into form".';
}

async function parseVoice() {
  const transcript = $('voice-transcript').value.trim();
  if (!transcript) return;
  $('voice-status').textContent = 'Parsing transcript...';
  const res = await fetch('/voice-parse', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ transcript, language: $('voice-lang').value }),
  });
  const data = await res.json();
  $('voice-status').textContent = data.source || 'Parsed.';
  for (const [k, v] of Object.entries(data.fields || {})) {
    if ($(k) && v !== null && v !== undefined) $(k).value = v;
  }
}

// Proof capture at sale
async function loadSales() {
  const data = await (await fetch('/sales')).json();
  const rows = data.sales || [];
  $('sales-body').innerHTML = rows
    .map(
      (s) => `<tr>
      <td><b>${esc(s.id)}</b></td>
      <td class="mono">${esc(s.utr)}</td>
      <td>Rs ${Number(s.amount).toLocaleString('en-IN')}</td>
      <td>${esc(s.date)}</td>
      <td>${esc(s.payer)}</td>
      <td>${
        s.proof_sha256
          ? `<span class="badge ok">Proof captured</span><br><span class="tag">${esc(s.handover_note || s.items)}</span><br><span class="mono tag">${esc(s.proof_sha256.slice(0, 14))}...</span>`
          : `<span class="badge warn">No sale-time proof</span><br><button class="alt" style="margin-top:4px;padding:4px 8px;font-size:12px" onclick="prefillProofTarget('${esc(s.id)}')">Attach proof to ${esc(s.id)}</button>`
      }</td>
    </tr>`
    )
    .join('');
}

function prefillProofTarget(txnId) {
  $('attach-txn-id').value = txnId;
  $('attach-note').value = 'Customer Ramesh verified at counter; Earphones + Charger handed over';
  $('attach-serial').value = 'IMEI/SN-RM4821';
  $('attach-bill').value = '4800';
  $('attach-items').value = 'Earphones, charger';
  $('attach-card').scrollIntoView({ behavior: 'smooth' });
}

async function attachProofToExisting() {
  const txnId = $('attach-txn-id').value.trim();
  if (!txnId) return;
  const f = new FormData();
  f.append('items', $('attach-items').value);
  if ($('attach-bill').value) f.append('bill_total', $('attach-bill').value);
  f.append('handover_note', $('attach-note').value);
  f.append('serial_or_ref', $('attach-serial').value);
  if ($('attach-file').files[0]) f.append('proof_file', $('attach-file').files[0]);

  const res = await fetch('/sales/' + encodeURIComponent(txnId) + '/proof', { method: 'POST', body: f });
  if (!res.ok) {
    $('attach-status').innerHTML = '<div class="banner danger">Could not attach proof. Check transaction ID.</div>';
    return;
  }
  const d = await res.json();
  $('attach-status').innerHTML = `<div class="banner ok">Proof attached to <b>${esc(d.sale.id)}</b>. SHA-256: <span class="mono">${esc(d.sale.proof_sha256.slice(0, 18))}...</span></div>`;
  await loadSales();
}

async function createNewSale() {
  const f = new FormData();
  f.append('amount', $('sale-amount').value);
  f.append('utr', $('sale-utr').value);
  f.append('sale_date', $('sale-date').value);
  f.append('payer', $('sale-payer').value || 'cu***@upi');
  f.append('items', $('sale-items').value);
  if ($('sale-bill').value) f.append('bill_total', $('sale-bill').value);
  f.append('handover_note', $('sale-handover').value);
  f.append('serial_or_ref', $('sale-serial').value);
  if ($('sale-file').files[0]) f.append('proof_file', $('sale-file').files[0]);

  const res = await fetch('/sales', { method: 'POST', body: f });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    $('sale-create-status').innerHTML = `<div class="banner danger">${esc(err.detail || 'Invalid sale details.')}</div>`;
    return;
  }
  const d = await res.json();
  $('sale-create-status').innerHTML = `<div class="banner ok">Recorded synthetic sale <b>${esc(d.sale.id)}</b> (UTR ${esc(d.sale.utr)}).</div>`;
  await loadSales();
}

// Bank Officer Review
async function loadReviewQueue() {
  const data = await (await fetch('/cases')).json();
  const cases = data.cases || [];
  if (!cases.length) {
    $('review-list').innerHTML = '<div class="tag">No submitted cases yet. Go to <b>Merchant Case Builder</b> and click <b>Submit to Bank Review Queue</b>.</div>';
    $('review-detail').innerHTML = '<div class="tag">Select a case on the left to review.</div>';
    return;
  }
  if (!selectedReviewCaseId || !cases.some((c) => c.case_id === selectedReviewCaseId)) {
    selectedReviewCaseId = cases[0].case_id;
  }
  $('review-list').innerHTML = cases
    .map(
      (c) => `<div class="case-list-item ${c.case_id === selectedReviewCaseId ? 'selected' : ''}" onclick="selectReviewCase('${esc(c.case_id)}')">
      <div style="display:flex;justify-content:space-between;align-items:center">
        <b>${esc(c.case_id)}</b>
        <span class="badge ${c.status === 'hold_limited' || c.status === 'uploaded_to_ncrp' ? 'ok' : 'warn'}">${esc(c.status)}</span>
      </div>
      <div class="tag">${esc(c.merchant)}</div>
      <div style="font-size:13px;margin-top:4px">Reported: <b>Rs ${Number(c.amount).toLocaleString('en-IN')}</b> · Unusable: <b>Rs ${Number(c.blocked).toLocaleString('en-IN')}</b></div>
      ${c.extra_blocked ? `<div class="tag" style="color:#8a5a00">Excess blocked: Rs ${Number(c.extra_blocked).toLocaleString('en-IN')}</div>` : ''}
    </div>`
    )
    .join('');

  await selectReviewCase(selectedReviewCaseId, false);
}

async function selectReviewCase(caseId, refreshList = true) {
  selectedReviewCaseId = caseId;
  if (refreshList) {
    document.querySelectorAll('.case-list-item').forEach((el) => {
      el.classList.toggle('selected', el.textContent.includes(caseId));
    });
  }
  const data = await (await fetch('/cases/' + encodeURIComponent(caseId))).json();
  const c = data.case;
  const r = data.analysis;

  $('review-detail').innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:8px">
      <h2 style="margin:0">${esc(c.case_id)} · ${esc(c.merchant)}</h2>
      <a href="/cases/${esc(c.case_id)}/pack" target="_blank"><button class="alt">Download Branch PDF Pack</button></a>
    </div>
    <div class="grid-4" style="margin:12px 0">
      <div class="banner ok" style="margin:0"><div class="tag">Reported Amount</div><b>Rs ${Number(c.amount).toLocaleString('en-IN')}</b></div>
      <div class="banner warn" style="margin:0"><div class="tag">Amount Unusable</div><b>Rs ${Number(c.blocked).toLocaleString('en-IN')}</b></div>
      <div class="banner ${c.extra_blocked ? 'danger' : 'ok'}" style="margin:0"><div class="tag">Excess Blocked</div><b>Rs ${Number(c.extra_blocked).toLocaleString('en-IN')}</b></div>
      <div class="banner ok" style="margin:0"><div class="tag">Matched UTR</div><b class="mono">${esc(r.matched ? r.matched.utr : 'Unmatched')}</b></div>
    </div>
    ${renderAnalysisHtml(r, { showActions: false })}
    <hr style="border:0;border-top:1px solid var(--border);margin:16px 0">
    <h3>Branch Grievance Officer Action</h3>
    <div class="grid-2">
      <label>Review Decision / Status
        <select id="rev-status">
          <option value="submitted_to_bank">submitted_to_bank</option>
          <option value="uploaded_to_ncrp">uploaded_to_ncrp (NCRP Grievance Module)</option>
          <option value="hold_limited">hold_limited (Limit hold to reported amount)</option>
          <option value="more_proof_requested">more_proof_requested</option>
          <option value="escalated">escalated</option>
          <option value="closed">closed</option>
        </select>
      </label>
      <label>Officer Name (synthetic)<input id="rev-officer" value="${esc(c.officer_name || 'A. Deshmukh (Branch Officer)')}"></label>
      <label>Bank NCRP Upload Date<input id="rev-upload-date" type="date" value="${esc(c.bank_upload_date || '')}"></label>
      <label>Police / NCRP Reference<input id="rev-police-ref" value="${esc(c.police_ref || '')}" placeholder="e.g. NCRP-MH-2026-9041"></label>
      <label>Ordering Authority<input id="rev-authority" value="${esc(c.ordering_authority || '')}" placeholder="e.g. Cyber Cell, Mumbai"></label>
    </div>
    <label style="margin-top:8px">Reviewer Note<textarea id="rev-note">${esc(c.reviewer_note || '')}</textarea></label>
    <div class="actions" style="margin-top:10px">
      <button onclick="saveReview('${esc(c.case_id)}')">Save Officer Decision</button>
    </div>
    <div id="rev-msg"></div>
    <h3>Audit Trail</h3>
    <ul>${(c.events || []).map((e) => `<li><b>${esc(e.action)}</b> by ${esc(e.actor)} (${esc(e.created_at)}) — ${esc(e.detail)}</li>`).join('')}</ul>
  `;
  $('rev-status').value = c.status;
}

async function saveReview(caseId) {
  const payload = {
    status: $('rev-status').value,
    officer_name: $('rev-officer').value,
    reviewer_note: $('rev-note').value,
    bank_upload_date: $('rev-upload-date').value || null,
    police_ref: $('rev-police-ref').value,
    ordering_authority: $('rev-authority').value,
  };
  const res = await fetch('/cases/' + encodeURIComponent(caseId) + '/review', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    $('rev-msg').innerHTML = `<div class="banner danger">${esc(err.detail || 'Update failed.')}</div>`;
    return;
  }
  await loadReviewQueue();
  $('rev-msg').innerHTML = '<div class="banner ok">Review saved and audit trail updated.</div>';
}

// Tracker
async function loadTracker() {
  const data = await (await fetch('/cases')).json();
  const cases = data.cases || [];
  if (!cases.length) {
    $('tracker-body').innerHTML = '<tr><td colspan="7" class="tag">No saved cases yet.</td></tr>';
    return;
  }
  $('tracker-body').innerHTML = cases
    .map((c) => {
      const tl = c.analysis.timeline || [];
      return `<tr>
        <td><b>${esc(c.case_id)}</b><br><span class="tag">${esc(c.merchant)}</span></td>
        <td><span class="badge">${esc(c.status)}</span></td>
        <td>Rs ${Number(c.amount).toLocaleString('en-IN')}<br><span class="tag">Excess: Rs ${Number(c.extra_blocked).toLocaleString('en-IN')}</span></td>
        <td>${esc(tl[1]?.date || '-')}</td>
        <td>${esc(tl[2]?.date || '-')}</td>
        <td>${esc(tl[3]?.date || '-')}</td>
        <td><a href="/cases/${esc(c.case_id)}/pack" target="_blank">PDF</a> · <a href="#" onclick="selectedReviewCaseId='${esc(c.case_id)}';switchTab('review');return false;">Review</a></td>
      </tr>`;
    })
    .join('');
}

async function resetDemo() {
  await fetch('/demo/reset', { method: 'POST' });
  selectedReviewCaseId = null;
  $('save-status').innerHTML = '<div class="banner ok">Synthetic demo database reset to initial state.</div>';
  await loadTracker();
}

window.addEventListener('DOMContentLoaded', () => {
  loadHealth();
});
