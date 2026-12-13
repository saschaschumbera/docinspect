import { ForensicWebGLStage } from "./webgl-stage.js";

const $ = (id) => document.getElementById(id);
const esc = (s) =>
  String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

const eur = (v) =>
  v == null ? "–" : Number(v).toLocaleString("de-DE", { style: "currency", currency: "EUR" });

const eurPlain = (v) =>
  v == null ? "" : Number(v).toLocaleString("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 2 });

const VERDICT_META = {
  RED: {
    pill: "ROT · Manipulation oder Fehler",
    title: "Mindestens ein harter Befund erkannt",
    desc: "Rechnerisch, formal oder forensisch unmögliche Abweichung — Nachweis nicht freigeben.",
  },
  YELLOW: {
    pill: "GELB · Manuelle Prüfung",
    title: "Auffälligkeiten zur Sichtprüfung",
    desc: "Hinweise, die ein Sachbearbeiter vor der Entscheidung bewerten sollte.",
  },
  GREEN: {
    pill: "GRÜN · Unauffällig",
    title: "Alle Prüfungen bestanden",
    desc: "Rechnung, Abgaben, Kennungen und PDF-Struktur sind in sich schlüssig.",
  },
};

const STEP_ORDER = ["read_pdf", "pseudonymize", "extract", "rules", "employer"];

const state = {
  file: null,
  sampleId: null,
  runMode: "live", // 'live' | 'demo'
  samples: [],
  visual: null,
  report: null,
  activeTab: "findings",
  timerHandle: null,
  startedAt: 0,
};

const stage = new ForensicWebGLStage($("gl-canvas"));

// --- Top Breadcrumb Helper ---
function setBreadcrumb(activeKey) {
  const keys = ["intake", "privacy", "forensics", "verdict"];
  const idx = keys.indexOf(activeKey);
  document.querySelectorAll(".flow-crumb").forEach((el) => {
    const k = el.dataset.crumb;
    const i = keys.indexOf(k);
    el.classList.toggle("active", i === idx);
    el.classList.toggle("done", i < idx);
  });
}

// --- Stage Controls ---
function updateStageControls(visual, revealed = false) {
  const xrayCount =
    revealed && visual
      ? (visual.covered?.length || 0) +
        (visual.invisible?.length || 0) +
        (visual.font_outliers?.length || 0) +
        (visual.geometry_outliers?.length || 0)
      : 0;

  const badge = $("xray-badge-count");
  if (xrayCount > 0) {
    badge.textContent = String(xrayCount);
    badge.hidden = false;
  } else {
    badge.hidden = true;
  }

  const metaEl = $("stage-meta");
  if (visual && visual.page_count) {
    const tag = visual.is_scan ? "Scan (OCR)" : `${visual.content_streams || 1} Stream(s)`;
    metaEl.textContent = `${visual.page_count} S. · ${tag}`;
  } else {
    metaEl.textContent = "A4 · Vorschau";
  }
}

function setStageViewMode(mode) {
  stage.setMode(mode);
  document.querySelectorAll("[data-view-mode]").forEach((btn) => {
    btn.classList.toggle("active", btn.dataset.viewMode === mode);
  });
  const isXray = mode === "xray";
  $("explode-wrap").hidden = !isXray;
  $("xray-legend").classList.toggle("visible", isXray && Boolean(state.visual));
  $("stage-badge").textContent = isXray ? "Röntgen 3D" : "3D WebGL";
}

document.querySelectorAll("[data-view-mode]").forEach((btn) => {
  btn.addEventListener("click", () => setStageViewMode(btn.dataset.viewMode));
});

$("explode-slider").addEventListener("input", (e) => {
  stage.setExplode(Number(e.target.value));
});

$("btn-orbit").addEventListener("click", () => {
  const next = !stage.autoOrbit;
  stage.setAutoOrbit(next);
  $("btn-orbit").classList.toggle("active", next);
});

$("btn-reset-cam").addEventListener("click", () => {
  stage.setAutoOrbit(false);
  $("btn-orbit").classList.remove("active");
  stage.resetCamera();
});

// --- Run Mode Switch ---
function setRunMode(mode) {
  state.runMode = mode;
  $("applicant-name").readOnly = mode === "demo";
  $("web-toggle").disabled = mode === "demo";
  $("web-toggle").closest("label").hidden = mode === "demo";
  document.querySelectorAll("[data-run-mode]").forEach((b) => {
    b.classList.toggle("active", b.dataset.runMode === mode);
  });
  $("submit-label").textContent =
    mode === "demo" && state.sampleId ? "Muster forensisch prüfen" : "Abrechnung jetzt prüfen";
}

document.querySelectorAll("[data-run-mode]").forEach((btn) => {
  btn.addEventListener("click", () => {
    if (btn.dataset.runMode === "demo" && !state.sampleId) {
      $("samples-section").scrollIntoView({ block: "center" });
      $("sample-grid").querySelector("button")?.focus({ preventScroll: true });
      return;
    }
    setRunMode(btn.dataset.runMode);
  });
});

// --- File Selection & Instant 3D Preview ---
async function selectFile(file, opts = {}) {
  if (!file) return;
  if (state.sampleId && !opts.sampleId) $("applicant-name").value = "";
  state.visual = null;
  stage.setIdleState();
  setStageViewMode("flat");
  updateStageControls(null);
  state.file = file;
  state.sampleId = opts.sampleId || null;

  if (!state.sampleId) {
    setRunMode("live");
    document.querySelectorAll(".sample-btn").forEach((b) => b.classList.remove("selected"));
  }

  $("dropzone").classList.add("has-file");
  $("drop-empty").hidden = true;
  $("drop-filled").hidden = false;
  $("selected-filename").textContent = file.name;
  $("selected-filemeta").textContent = `${(file.size / 1024).toFixed(1)} KB · PDF geladen`;
  $("stage-filename").textContent = file.name;

  // Fetch immediate visual preview (clean PDF texture without spoiling verdict layers yet)
  try {
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch("/api/preview", { method: "POST", body: fd });
    if (res.ok) {
      const vis = await res.json();
      if (state.file !== file || $("view-intake").hidden) return;
      state.visual = vis;
      // Show clean PDF surface before inspection runs
      await stage.setVisual({
        ...vis,
        covered: [],
        white_covers: [],
        invisible: [],
        font_outliers: [],
        geometry_outliers: [],
      });
      setStageViewMode("flat");
      updateStageControls(vis, false);
      if (vis.producer) {
        $("selected-filemeta").textContent = `${(file.size / 1024).toFixed(1)} KB · ${vis.page_count} Seite(n) · ${vis.producer}`;
      }
    }
  } catch (err) {
    console.warn("Preview failed:", err);
  }
}

const dropzone = $("dropzone");
const fileInput = $("file-input");

fileInput.addEventListener("change", () => {
  if (fileInput.files?.[0]) selectFile(fileInput.files[0]);
});

["dragenter", "dragover"].forEach((ev) => {
  dropzone.addEventListener(ev, (e) => {
    e.preventDefault();
    dropzone.classList.add("dragover");
  });
});

["dragleave", "drop"].forEach((ev) => {
  dropzone.addEventListener(ev, (e) => {
    e.preventDefault();
    dropzone.classList.remove("dragover");
  });
});

dropzone.addEventListener("drop", (e) => {
  const file = e.dataTransfer?.files?.[0];
  if (file) selectFile(file);
});

// --- Load Curated Synthetic Samples ---
async function initSamples() {
  try {
    const res = await fetch("/api/samples");
    if (!res.ok) return;
    const samples = await res.json();
    if (!samples.length) return;
    state.samples = samples;
    $("samples-section").hidden = false;
    $("mode-switch").hidden = false;

    const grid = $("sample-grid");
    grid.innerHTML = samples
      .map(
        (s) => `
      <button type="button" class="sample-btn" data-sample-id="${esc(s.id)}">
        <div class="sample-top">
          <span class="sample-title">${esc(s.title)}</span>
          <span class="tag-pill tag-${esc(s.tag)}">${esc(s.tag)}</span>
        </div>
        <div class="sample-desc">${esc(s.summary)}</div>
      </button>`,
      )
      .join("");

    grid.querySelectorAll(".sample-btn").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const sample = state.samples.find((x) => x.id === btn.dataset.sampleId);
        if (!sample) return;
        grid.querySelectorAll(".sample-btn").forEach((b) => b.classList.remove("selected"));
        btn.classList.add("selected");

        const pdfRes = await fetch(`/api/samples/${encodeURIComponent(sample.id)}/pdf`);
        if (!pdfRes.ok) {
          btn.classList.remove("selected");
          return;
        }
        const blob = await pdfRes.blob();
        if (!btn.classList.contains("selected") || $("view-intake").hidden) return;
        const file = new File([blob], sample.filename, { type: "application/pdf" });
        $("applicant-name").value = sample.employee_name || "";
        setRunMode("demo");
        await selectFile(file, { sampleId: sample.id });
      });
    });
  } catch {
    // No samples available — keep cleanly hidden
  }
}

// --- Scanning Pipeline Telemetry ---
function startScanUI(withWeb) {
  $("view-intake").hidden = true;
  $("view-report").hidden = true;
  $("view-scanning").hidden = false;
  $("mode-switch").hidden = true;
  $("run-label").hidden = state.runMode !== "demo";
  $("scan-headline").textContent = state.runMode === "demo" ? "Lokaler Muster-Lauf …" : "Forensische Prüfung läuft …";
  $("scan-timer").textContent = "0,0 s";
  $("view-scanning").scrollIntoView({ block: "start" });
  $("btn-new-check").hidden = true;

  const employerLi = document.querySelector('[data-step="employer"]');
  if (employerLi) employerLi.hidden = !withWeb;

  document.querySelectorAll(".pipeline-step").forEach((li, i) => {
    li.classList.remove("active", "done");
    li.querySelector(".step-dot").textContent = String(i + 1);
    const badge = li.querySelector(".step-live-badge");
    badge.hidden = true;
    badge.textContent = "";
  });

  $("scan-bar-fill").style.width = "10%";
  setBreadcrumb("privacy");
  stage.setScanning(true);

  state.startedAt = performance.now();
  clearInterval(state.timerHandle);
  state.timerHandle = setInterval(() => {
    const sec = (performance.now() - state.startedAt) / 1000;
    $("scan-timer").textContent = `${sec.toFixed(1).replace(".", ",")} s`;
  }, 100);
}

function advancePipeline(stageId, payload = {}) {
  const idx = STEP_ORDER.indexOf(stageId);
  if (idx < 0) return;

  const visibleSteps = STEP_ORDER.filter((id) => {
    const el = document.querySelector(`[data-step="${id}"]`);
    return el && !el.hidden;
  });
  const pct = Math.min(94, Math.round(((idx + 0.65) / visibleSteps.length) * 100));
  $("scan-bar-fill").style.width = `${pct}%`;

  STEP_ORDER.forEach((id, i) => {
    const el = document.querySelector(`[data-step="${id}"]`);
    if (!el || el.hidden) return;
    const dot = el.querySelector(".step-dot");
    if (i < idx) {
      el.classList.remove("active");
      el.classList.add("done");
      dot.textContent = "✓";
    } else if (i === idx) {
      el.classList.add("active");
      el.classList.remove("done");
      dot.textContent = "●";
    }
  });

  if (stageId === "extract" && payload.replaced != null) {
    const prev = document.querySelector('[data-step="pseudonymize"] .step-live-badge');
    if (prev) {
      prev.textContent = `${payload.replaced} Werte geschwärzt`;
      prev.hidden = false;
    }
  }
  if (stageId === "rules") {
    setBreadcrumb("forensics");
  }
  if (stageId === "employer" && payload.employer) {
    const badge = document.querySelector('[data-step="employer"] .step-live-badge');
    if (badge) {
      badge.textContent = payload.employer.slice(0, 26);
      badge.hidden = false;
    }
  }
}

function stopScanUI() {
  clearInterval(state.timerHandle);
  stage.setScanning(false);
}

// --- SSE Stream Reader ---
async function consumeSSE(response, handlers) {
  const reader = response.body.getReader();
  const decoder = new TextDecoder("utf-8");
  let buffer = "";

  while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true });

    let sep;
    while ((sep = buffer.indexOf("\n\n")) !== -1) {
      const block = buffer.slice(0, sep);
      buffer = buffer.slice(sep + 2);
      let ev = "message";
      let dataStr = "";
      for (const line of block.split("\n")) {
        if (line.startsWith("event:")) ev = line.slice(6).trim();
        else if (line.startsWith("data:")) dataStr += line.slice(5).trim();
      }
      if (!dataStr) continue;
      const parsed = JSON.parse(dataStr);
      if (handlers[ev]) await handlers[ev](parsed);
    }
  }
}

// --- Report Rendering ---
function classifyPlaceholder(token) {
  if (/SVNR|STEUERID|ID/.test(token)) return "t-id";
  if (/DATUM|GEBURT/.test(token)) return "t-date";
  if (/STRASSE|ADR/.test(token)) return "t-addr";
  if (/IBAN|KONTO|BLZ/.test(token)) return "t-bank";
  return "";
}

function findBBoxForRule(ruleId) {
  const v = state.visual;
  if (!v) return null;
  if (ruleId === "PDF_VERDECKT" && v.covered?.length) {
    return { bbox: v.covered[0].bbox, label: `Verdeckt: ${v.covered[0].text}`, xray: true };
  }
  if (ruleId === "PDF_UNSICHTBAR" && v.invisible?.length) {
    return { bbox: v.invisible[0].bbox, label: "Unsichtbarer Text", xray: true };
  }
  if (ruleId === "PDF_SCHRIFT" && v.font_outliers?.length) {
    const f = v.font_outliers[0];
    return { bbox: f.bbox, label: `Fremdschrift: ${f.font}`, xray: true };
  }
  if (ruleId === "PDF_GEOMETRIE" && v.geometry_outliers?.length) {
    const g = v.geometry_outliers[0];
    return { bbox: g.bbox, label: g.issue, xray: true };
  }
  return null;
}

function findBBoxForAmount(val) {
  const v = state.visual;
  if (!v?.amounts?.length || val == null) return null;
  const formatted = eurPlain(val);
  const match = v.amounts.find((a) => a.text === formatted);
  return match ? match.bbox : null;
}

function renderFindingCard(f, idx) {
  const sevClass = f.passed ? "ok" : f.severity;
  const sevLabel = f.passed ? "Bestanden" : f.severity === "hard" ? "Harter Befund" : "Hinweis · Prüfen";
  const focusInfo = !f.passed ? findBBoxForRule(f.rule_id) : null;

  const compareHtml =
    !f.passed && (f.expected || f.actual)
      ? `<div class="compare-strip">
          ${f.expected ? `<span class="cmp-chip">Soll: <strong>${esc(f.expected)}</strong></span>` : ""}
          ${f.actual ? `<span class="cmp-chip ${f.severity === "hard" ? "ist-bad" : ""}">Ist: <strong>${esc(f.actual)}</strong></span>` : ""}
        </div>`
      : "";

  const jumpBtn = focusInfo
    ? `<button type="button" class="xray-jump-btn" data-jump-rule="${esc(f.rule_id)}">
        <svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.3"><path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z"/><circle cx="12" cy="12" r="3"/></svg>
        Im 3D-Röntgen zeigen
      </button>`
    : "";

  return `
    <article class="finding-card ${sevClass} animate-in" style="--delay:${Math.min(idx * 45, 240)}ms">
      <div class="finding-top">
        <div class="finding-badges">
          <span class="sev-badge sev-${sevClass}">${sevLabel}</span>
          <span class="rule-code">${esc(f.rule_id)}</span>
        </div>
        ${jumpBtn}
      </div>
      <div class="finding-msg">Prüfregel: ${esc(f.message)}</div>
      ${compareHtml}
    </article>`;
}

function renderPayslipDetails(p) {
  if (!p) {
    return `<div class="empty-state">Keine strukturierten Abrechnungsfelder extrahiert.</div>`;
  }
  const brutto = Number(p.brutto) || 0;
  const netto = Number(p.netto) || 0;
  const tax = (Number(p.lohnsteuer) || 0) + (Number(p.soli) || 0) + (Number(p.kirchensteuer) || 0);
  const sv = (Number(p.kv_an) || 0) + (Number(p.pv_an) || 0) + (Number(p.rv_an) || 0) + (Number(p.av_an) || 0);
  const total = Math.max(brutto, netto + tax + sv, 1);

  const pNet = Math.max(0, Math.round((netto / total) * 100));
  const pTax = Math.max(0, Math.round((tax / total) * 100));
  const pSv = Math.max(0, Math.round((sv / total) * 100));
  const pOther = Math.max(0, 100 - pNet - pTax - pSv);

  const rows = [
    ["Steuerklasse / Bundesland", `Klasse ${p.steuerklasse}${p.bundesland ? ` · ${p.bundesland}` : ""}`],
    ["Gesamtbrutto", eur(p.brutto)],
    ["Lohnsteuer", eur(p.lohnsteuer)],
    ["Solidaritätszuschlag / Kirchensteuer", `${eur(p.soli)} / ${eur(p.kirchensteuer)}`],
    ["Krankenversicherung (AN)", eur(p.kv_an)],
    ["Pflegeversicherung (AN)", eur(p.pv_an)],
    ["Rentenversicherung (AN)", eur(p.rv_an)],
    ["Arbeitslosenversicherung (AN)", eur(p.av_an)],
    ["Nettoverdienst", eur(p.netto)],
    ["Sonstige Netto-Abzüge", eur(p.sonstige_abzuege)],
    ["Auszahlungsbetrag", eur(p.auszahlung)],
    ["Jahresbrutto (YTD)", eur(p.ytd_brutto)],
  ];

  return `
    <div class="ratio-bar" aria-label="Zusammensetzung des Bruttos">
      <div class="ratio-seg net" style="width:${pNet}%"></div>
      <div class="ratio-seg tax" style="width:${pTax}%"></div>
      <div class="ratio-seg sv" style="width:${pSv}%"></div>
      <div class="ratio-seg other" style="width:${pOther}%"></div>
    </div>
    <div class="ratio-legend">
      <span><i style="background:var(--green)"></i>Netto ${pNet}%</span>
      <span><i style="background:var(--accent)"></i>Steuern ${pTax}%</span>
      <span><i style="background:#6366f1"></i>Sozialabgaben ${pSv}%</span>
    </div>
    <table class="detail-table">
      <tbody>
        ${rows.map(([k, v]) => `<tr><th>${esc(k)}</th><td>${esc(v)}</td></tr>`).join("")}
      </tbody>
    </table>`;
}

function renderReport(data) {
  state.report = data;
  if (data.visual) {
    state.visual = data.visual;
  }

  $("view-intake").hidden = true;
  $("view-scanning").hidden = true;
  $("view-report").hidden = false;
  $("btn-new-check").hidden = false;
  setBreadcrumb("verdict");

  const vMeta = VERDICT_META[data.verdict] || VERDICT_META.YELLOW;
  const failed = data.findings
    .filter((f) => !f.passed)
    .sort((a, b) => (a.severity === "hard" ? 0 : 1) - (b.severity === "hard" ? 0 : 1));
  const passed = data.findings.filter((f) => f.passed && f.severity !== "info");
  const totalChecked = failed.length + passed.length;
  const passRatio = totalChecked > 0 ? passed.length / totalChecked : 1;
  const circ = 2 * Math.PI * 34;
  const targetOffset = circ * (1 - passRatio);

  const p = data.payslip;
  const deductions = p
    ? (Number(p.lohnsteuer) || 0) +
      (Number(p.soli) || 0) +
      (Number(p.kirchensteuer) || 0) +
      (Number(p.kv_an) || 0) +
      (Number(p.pv_an) || 0) +
      (Number(p.rv_an) || 0) +
      (Number(p.av_an) || 0)
    : null;

  const kpiHtml = p
    ? `
    <div class="card kpi-card animate-in" style="--delay:60ms">
      <div class="kpi-employer-row">
        <div class="kpi-employer">
          ${esc(p.employer_name || "Arbeitgeber nicht erkannt")}
          <small>${esc(p.employer_address || "Keine Anschrift extrahiert")}</small>
        </div>
        <span class="kpi-period-pill">Zeitraum ${String(p.period_month).padStart(2, "0")}/${p.period_year}</span>
      </div>
      <div class="kpi-grid">
        <div class="kpi-tile" data-focus-amount="${esc(p.brutto)}" data-focus-label="Brutto: ${esc(eur(p.brutto))}">
          <span>Brutto</span><b>${eur(p.brutto)}</b>
        </div>
        <div class="kpi-tile" data-focus-amount="${esc(p.lohnsteuer)}" data-focus-label="Lohnsteuer: ${esc(eur(p.lohnsteuer))}">
          <span>Steuern &amp; SV</span><b>${eur(deductions)}</b>
        </div>
        <div class="kpi-tile" data-focus-amount="${esc(p.netto)}" data-focus-label="Netto: ${esc(eur(p.netto))}">
          <span>Netto</span><b>${eur(p.netto)}</b>
        </div>
        <div class="kpi-tile" data-focus-amount="${esc(p.auszahlung)}" data-focus-label="Auszahlung: ${esc(eur(p.auszahlung))}">
          <span>Auszahlung</span><b>${eur(p.auszahlung)}</b>
        </div>
      </div>
    </div>`
    : "";

  const redactedHtml =
    data.redacted_text == null
      ? `<div class="empty-state">Es wurden keine Daten an die KI gesendet.</div>`
      : `
      <div class="privacy-banner">
        <strong>Fail-Closed Pseudonymisierung aktiv</strong>
        <span>${data.replaced} sensible Werte lokal durch Platzhalter ersetzt — Klartext verließ nie den Rechner</span>
      </div>
      <pre class="redacted-box">${esc(data.redacted_text).replace(
        /\[[A-Z]+_\d+\]/g,
        (m) => `<span class="ph-token ${classifyPlaceholder(m)}">${m}</span>`,
      )}</pre>`;

  const countBadgeClass = failed.some((f) => f.severity === "hard")
    ? "danger"
    : failed.length > 0
      ? "warn"
      : "ok";

  $("view-report").innerHTML = `
    <div class="card verdict-card v-${esc(data.verdict)} animate-in">
      <div class="verdict-left">
        <span class="verdict-eyebrow">${esc(vMeta.pill)}</span>
        <h2 class="verdict-headline">${esc(vMeta.title)}</h2>
        <p class="verdict-desc">${esc(vMeta.desc)}</p>
      </div>
      <div class="score-ring-wrap" aria-label="${passed.length} von ${totalChecked} Prüfungen bestanden">
        <svg class="score-ring" viewBox="0 0 82 82">
          <circle class="bg-ring" cx="41" cy="41" r="34"></circle>
          <circle class="fg-ring" cx="41" cy="41" r="34" stroke-dasharray="${circ.toFixed(1)}" stroke-dashoffset="${circ.toFixed(1)}"></circle>
        </svg>
        <div class="score-ring-label">
          <b>${passed.length}/${totalChecked}</b>
          <span>Checks</span>
        </div>
      </div>
    </div>

    ${kpiHtml}

    <div class="card tabs-card animate-in" style="--delay:120ms">
      <div class="tab-bar" role="tablist">
        <button type="button" class="tab-btn active" data-tab="findings">
          Befunde <span class="tab-count ${countBadgeClass}">${failed.length}</span>
        </button>
        <button type="button" class="tab-btn" data-tab="passed">
          Bestanden <span class="tab-count ok">${passed.length}</span>
        </button>
        <button type="button" class="tab-btn" data-tab="privacy">
          KI-Datenschutz <span class="tab-count">${data.replaced}</span>
        </button>
        <button type="button" class="tab-btn" data-tab="details">
          Gehaltsdetails
        </button>
      </div>

      <div class="tab-body">
        <div class="tab-pane" data-pane="findings">
          ${
            failed.length
              ? `<div class="findings-list">${failed.map(renderFindingCard).join("")}</div>`
              : `<div class="empty-state">
                  <b>Keine Auffälligkeiten gefunden</b>
                  Alle ${passed.length} deterministischen Regeln und PDF-Forensikprüfungen wurden bestanden.
                  <div class="domain-chips">
                    <span class="domain-chip">✓ Arithmetik</span>
                    <span class="domain-chip">✓ Sozialversicherung</span>
                    <span class="domain-chip">✓ Lohnsteuer (BMF)</span>
                    <span class="domain-chip">✓ Prüfziffern</span>
                    <span class="domain-chip">✓ PDF-Forensik</span>
                  </div>
                </div>`
          }
        </div>
        <div class="tab-pane" data-pane="passed" hidden>
          <div class="passed-grid">
            ${passed
              .map(
                (f) => `
              <div class="passed-item">
                <span class="passed-check">✓</span>
                <div class="passed-text">${esc(f.message)}<code>${esc(f.rule_id)}</code></div>
              </div>`,
              )
              .join("")}
          </div>
        </div>
        <div class="tab-pane" data-pane="privacy" hidden>
          ${redactedHtml}
        </div>
        <div class="tab-pane" data-pane="details" hidden>
          ${renderPayslipDetails(p)}
        </div>
      </div>
    </div>
  `;

  $("view-report").scrollIntoView({ block: "start" });

  // Animate score ring smoothly after paint
  requestAnimationFrame(() => {
    const fg = document.querySelector(".fg-ring");
    if (fg) fg.style.strokeDashoffset = String(targetOffset.toFixed(1));
  });

  // Tab switching
  const reportRoot = $("view-report");
  reportRoot.querySelectorAll("[data-tab]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const tab = btn.dataset.tab;
      reportRoot.querySelectorAll("[data-tab]").forEach((b) => b.classList.toggle("active", b.dataset.tab === tab));
      reportRoot.querySelectorAll("[data-pane]").forEach((pEl) => {
        pEl.hidden = pEl.dataset.pane !== tab;
      });
    });
  });

  // Jump-to-X-Ray buttons on forensic findings
  reportRoot.querySelectorAll("[data-jump-rule]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const info = findBBoxForRule(btn.dataset.jumpRule);
      if (!info) return;
      setStageViewMode("xray");
      stage.focusBBox(info.bbox, info.label, true);
      document.querySelector(".stage-panel").scrollIntoView({ block: "nearest" });
    });
  });

  // Click KPI tile to spotlight amount on 3D PDF
  reportRoot.querySelectorAll("[data-focus-amount]").forEach((tile) => {
    tile.addEventListener("click", () => {
      const bbox = findBBoxForAmount(tile.dataset.focusAmount);
      if (!bbox) return;
      setStageViewMode("flat");
      stage.focusBBox(bbox, tile.dataset.focusLabel || "", false);
      document.querySelector(".stage-panel").scrollIntoView({ block: "nearest" });
    });
  });

  // Upload full forensic visual layers to WebGL stage
  if (state.visual) {
    stage.setVisual(state.visual).then(() => {
      if (!state.report) return;
      updateStageControls(state.visual, true);
      const hasXrayHits =
        (state.visual.covered?.length || 0) > 0 || (state.visual.font_outliers?.length || 0) > 0;
      setStageViewMode(hasXrayHits ? "xray" : "flat");
    });
  }
}

// --- Submit Handler ---
$("check-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!state.file) {
    $("dropzone").style.borderColor = "var(--red)";
    setTimeout(() => ($("dropzone").style.borderColor = ""), 900);
    return;
  }
  const name = $("applicant-name").value.trim();
  if (!name) return;

  const isDemo = state.runMode === "demo" && Boolean(state.sampleId);
  const withWeb = isDemo ? false : $("web-toggle").checked;
  startScanUI(withWeb);

  try {
    let res;
    if (isDemo) {
      res = await fetch(`/api/demo-stream/${encodeURIComponent(state.sampleId)}`, { method: "POST" });
    } else {
      const fd = new FormData();
      fd.append("file", state.file);
      fd.append("name", name);
      fd.append("web", String(withWeb));
      res = await fetch("/api/check-stream", { method: "POST", body: fd });
    }

    if (!res.ok) {
      let detail = res.statusText;
      try {
        const errJson = await res.json();
        detail = errJson.detail || detail;
      } catch {
        // ignore
      }
      throw new Error(detail);
    }

    let finalResult = null;
    await consumeSSE(res, {
      visual: async (vis) => {
        state.visual = vis;
        await stage.setVisual({
          ...vis,
          covered: [],
          white_covers: [],
          invisible: [],
          font_outliers: [],
          geometry_outliers: [],
        });
      },
      stage: (ev) => {
        advancePipeline(ev.stage, ev);
      },
      result: (payload) => {
        finalResult = payload;
      },
      error: (err) => {
        throw new Error(err.detail || "Unbekannter Prüffehler");
      },
    });

    stopScanUI();
    if (!finalResult) throw new Error("Verbindung vor dem Prüfergebnis beendet. Bitte erneut prüfen.");
    renderReport(finalResult);
  } catch (err) {
    stopScanUI();
    $("view-scanning").hidden = true;
    $("view-report").hidden = false;
    $("btn-new-check").hidden = false;
    $("view-report").innerHTML = `<div class="error-banner animate-in">Fehler bei der Prüfung: ${esc(err.message)}</div>`;
  }
});

// --- Reset / New Check ---
$("btn-new-check").addEventListener("click", () => {
  state.report = null;
  $("view-report").hidden = true;
  $("view-scanning").hidden = true;
  $("view-intake").hidden = false;
  $("btn-new-check").hidden = true;
  setBreadcrumb("intake");
  stage.setAutoOrbit(false);
  $("btn-orbit").classList.remove("active");
  state.file = state.sampleId = state.visual = null;
  $("check-form").reset();
  $("explode-slider").value = "1";
  stage.setExplode(1);
  $("view-report").replaceChildren();
  $("dropzone").classList.remove("has-file");
  $("drop-empty").hidden = false;
  $("drop-filled").hidden = true;
  $("selected-filename").textContent = "";
  $("selected-filemeta").textContent = "";
  $("stage-filename").textContent = "Bereit für PDF-Dokument";
  document.querySelector(".sample-btn.selected")?.classList.remove("selected");
  $("mode-switch").hidden = !state.samples.length;
  $("run-label").hidden = true;
  setRunMode("live");
  stage.setIdleState();
  setStageViewMode("flat");
  updateStageControls(null);
  window.scrollTo(0, 0);
});

initSamples();
