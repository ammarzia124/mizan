"use strict";
// Mizan dashboard. All data text is set with textContent (never innerHTML).

const API_URL = "http://127.0.0.1:8000/api/run";
const REPLAY_URL = "data/run.json";
const STATUS_TEXT = { fine: "✓ Fine", recheck: "⟳ Re-check", escalated: "⚠ Escalated" };
const ZONES = ["head", "middle", "tail"];

const state = { data: null, week: 1, showOff: false, selected: null, timer: null, chart: null };
const $ = (id) => document.getElementById(id);

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}

const pct = (v) => (typeof v === "number" ? `${Math.round(v * 100)}%` : "–");
const num = (v, d = 2) => (typeof v === "number" ? v.toFixed(d) : "–");

async function fetchJson(url, timeoutMs) {
  const ctrl = new AbortController();
  const t = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(url, { signal: ctrl.signal, cache: "no-store" });
    if (!res.ok) throw new Error(`HTTP ${res.status}`);
    return await res.json();
  } finally {
    clearTimeout(t);
  }
}

async function load() {
  const badge = $("source-badge");
  try {
    state.data = await fetchJson(API_URL, 2000);
    badge.textContent = "LIVE";
    badge.className = "pill pill-live";
  } catch (_) {
    try {
      state.data = await fetchJson(REPLAY_URL, 5000);
      badge.textContent = "REPLAY";
      badge.className = "pill pill-replay";
    } catch (err) {
      badge.textContent = "NO DATA";
      const e = $("load-error");
      e.hidden = false;
      e.textContent = "Could not load run data. Run `make eval`, then reload.";
      return;
    }
  }
  $("kpi-mode").textContent = state.data.meta.label || state.data.meta.mode;
  renderResults();
  render();
}

function currentWeeks() {
  return state.showOff ? state.data.rain_check_off.weeks : state.data.weeks;
}

function render() {
  const w = state.week;
  const weekMain = state.data.weeks[w - 1];
  const tiles = currentWeeks()[w - 1].tiles;
  $("week").value = String(w);
  $("week-label").textContent = `Week ${w} / 12`;
  $("kpi-week").textContent = String(w);
  $("kpi-fair").textContent = typeof weekMain.fairness_score === "number" ? weekMain.fairness_score.toFixed(0) : "–";
  $("kpi-esc").textContent = String(tiles.filter((t) => t.status === "escalated").length);
  $("kpi-rec").textContent = String(tiles.filter((t) => t.status === "recheck").length);
  $("view-note").hidden = !state.showOff;
  renderCanal(tiles);
  renderLog(weekMain);
  renderReports(weekMain);
  if (state.selected) renderDrawer(state.selected);
}

function extraAlarms() {
  const set = new Set();
  if (!state.showOff) return set;
  const mainEsc = new Set(state.data.weeks[state.week - 1].tiles.filter((t) => t.status === "escalated").map((t) => t.wc_id));
  const shortfalls = new Set(state.data.answer_key.shortfalls.map((s) => s.wc_id));
  for (const t of state.data.rain_check_off.weeks[state.week - 1].tiles) {
    if (t.status === "escalated" && !mainEsc.has(t.wc_id) && !shortfalls.has(t.wc_id)) set.add(t.wc_id);
  }
  return set;
}

function renderCanal(tiles) {
  const byId = Object.fromEntries(tiles.map((t) => [t.wc_id, t]));
  const extra = extraAlarms();
  for (const zone of ZONES) {
    const box = $(`zone-${zone}`);
    box.replaceChildren();
    for (const wc of state.data.watercourses.filter((x) => x.zone === zone)) {
      const t = byId[wc.wc_id];
      const btn = el("button", `tile ${t.status}${extra.has(wc.wc_id) ? " extra-alarm" : ""}`);
      btn.type = "button";
      btn.setAttribute("aria-label", `${wc.wc_id}: ${t.status}, confidence ${pct(t.confidence)}`);
      const top = el("div", "t-top");
      top.append(el("span", "t-id", wc.wc_id), el("span", "t-ndvi", `NDVI ${t.ndvi === null ? "☁ cloud" : num(t.ndvi)}`));
      btn.append(top, el("div", "t-status", STATUS_TEXT[t.status]),
        el("div", "t-conf", `confidence ${pct(t.confidence)}${wc.crop_type !== "wheat" ? ` · ${wc.crop_type}` : ""}`));
      btn.addEventListener("click", () => openDrawer(wc.wc_id));
      box.append(btn);
    }
  }
}

function renderLog(weekMain) {
  const box = $("tab-log");
  box.replaceChildren();
  const items = [];
  for (let w = state.week; w >= 1; w--) {
    for (const e of state.data.weeks[w - 1].log) items.push({ week: w, ...e });
  }
  if (!items.length) {
    box.append(el("p", "empty", "No watercourse needed a closer look yet. Triage ignored all 12."));
    return;
  }
  for (const e of items) {
    const row = el("div", "log-item");
    row.append(el("span", "mono", `Week ${e.week}`), el("span", null, e.wc_id),
      el("span", `act act-${e.action}`, `${e.action} ${pct(e.confidence)}`), el("span", "reason", e.reasoning));
    box.append(row);
  }
}

function renderReports() {
  const box = $("tab-reports");
  box.replaceChildren();
  const reports = state.data.weeks[state.week - 1].reports;
  if (!reports.length) {
    box.append(el("p", "empty", "No escalations this week, so no reports."));
    return;
  }
  for (const r of reports) {
    const card = el("div", "report");
    const en = el("div");
    en.append(el("h4", null, `${r.wc_id} · English`), el("p", null, r.report_en));
    const ur = el("div");
    const urText = el("p", "ur", r.report_ur);
    urText.lang = "ur";
    urText.dir = "rtl";
    ur.append(el("h4", null, `${r.wc_id} · اردو`), urText);
    card.append(en, ur);
    box.append(card);
  }
}

function renderResults() {
  const ev = state.data.evaluation;
  const body = $("results-body");
  body.replaceChildren();
  for (const c of Object.values(ev.configs)) {
    const tr = el("tr");
    tr.append(el("td", null, c.label), el("td", null, `${c.caught}/${c.of}`), el("td", null, c.false_alarms),
      el("td", null, c.avg_weeks_to_detect ?? "–"), el("td", null, `${c.tubewell_detected}/${c.seeds} detected`));
    body.append(tr);
  }
  $("results-note").textContent = `Averages over test seeds ${ev.test_seeds.join(", ")}. The tubewell case is a known hard case, scored separately.`;
  const ul = $("findings");
  ul.replaceChildren(...ev.honest_findings.map((f) => el("li", null, f)));

  const off = state.data.rain_check_off.results;
  $("off-note").textContent = off.false_alarms
    ? `On seed ${state.data.meta.seed}, the rain-check OFF run raised ${off.false_alarms} extra false alarm(s), outlined in red.`
    : `On seed ${state.data.meta.seed}, the rain-check OFF run raised no extra false alarms (see the honest findings above).`;

  $("key-seed").textContent = String(state.data.meta.seed);
  const key = $("answer-key");
  key.replaceChildren();
  for (const s of state.data.answer_key.shortfalls) key.append(el("span", "badge b-short", `Shortfall · ${s.wc_id} from week ${s.start_week}`));
  const cls = { rain: "b-rain", crop: "b-crop", tubewell: "b-tube" };
  for (const t of state.data.answer_key.traps) {
    key.append(el("span", `badge ${cls[t.type] || ""}`, `${t.type} trap · ${t.wc_id}${t.week ? ` week ${t.week}` : ""}`));
  }
}

function openDrawer(wc) {
  state.selected = wc;
  renderDrawer(wc);
  $("drawer").classList.add("open");
  $("drawer").setAttribute("aria-hidden", "false");
  $("backdrop").hidden = false;
}

function closeDrawer() {
  state.selected = null;
  $("drawer").classList.remove("open");
  $("drawer").setAttribute("aria-hidden", "true");
  $("backdrop").hidden = true;
}

function renderDrawer(wc) {
  const info = state.data.watercourses.find((x) => x.wc_id === wc);
  const tile = currentWeeks()[state.week - 1].tiles.find((t) => t.wc_id === wc);
  $("drawer-title").textContent = `${wc} · ${STATUS_TEXT[tile.status]}`;
  $("drawer-meta").textContent = `${info.zone} · ${info.crop_type} · week ${state.week} · confidence ${pct(tile.confidence)} · cause: ${tile.cause}`;
  $("drawer-reasoning").textContent = tile.reasoning || "–";
  const ev = tile.evidence || {};
  const rows = [
    ["NDVI anomaly (z)", typeof ev.z === "number" ? ev.z.toFixed(2) : "no reading"],
    ["Rain explains dip?", ev.rain_explains === undefined || ev.rain_explains === null ? "not checked" : ev.rain_explains ? "Yes" : "No"],
    ["Crop type explains?", ev.crop_explains === undefined || ev.crop_explains === null ? "not checked" : ev.crop_explains ? "Yes" : "No"],
    ["Soil moisture", ev.soil_status || "not checked"],
    ["Decided by", tile.decided_by],
  ];
  $("drawer-evidence").replaceChildren(...rows.map(([k, v]) => {
    const li = el("li");
    li.append(el("span", "muted", k), el("span", "mono", v));
    return li;
  }));
  drawChart(wc);
}

function drawChart(wc) {
  if (typeof Chart === "undefined") return;
  const s = state.data.series[wc];
  const labels = Array.from({ length: 12 }, (_, i) => `W${i + 1}`);
  const cut = (arr) => arr.map((v, i) => (i < state.week ? v : null));
  const data = {
    labels,
    datasets: [
      { type: "line", label: "NDVI", data: cut(s.ndvi), borderColor: "#2DD4BF", backgroundColor: "#2DD4BF", tension: .3, spanGaps: true, yAxisID: "y" },
      { type: "line", label: "Peer expected", data: cut(s.peer_expected), borderColor: "#93A3BD", borderDash: [5, 4], pointRadius: 0, tension: .3, spanGaps: true, yAxisID: "y" },
      { type: "bar", label: "Rain (mm)", data: cut(s.rainfall), backgroundColor: "rgba(56,189,248,.45)", yAxisID: "y2" },
    ],
  };
  const grid = { color: "rgba(147,163,189,.12)" };
  const ticks = { color: "#93A3BD" };
  if (state.chart) {
    state.chart.data = data;
    state.chart.update();
    return;
  }
  state.chart = new Chart($("drawer-chart"), {
    data,
    options: {
      responsive: true, maintainAspectRatio: false, animation: { duration: 200 },
      plugins: { legend: { labels: { color: "#E6EDF7", boxWidth: 12 } } },
      scales: {
        x: { grid, ticks },
        y: { min: 0, max: 1, grid, ticks, title: { display: true, text: "NDVI", color: "#93A3BD" } },
        y2: { position: "right", min: 0, suggestedMax: 80, grid: { display: false }, ticks, title: { display: true, text: "Rain mm", color: "#93A3BD" } },
      },
    },
  });
}

function setWeek(w) {
  state.week = Math.min(12, Math.max(1, w));
  render();
}

function togglePlay() {
  const btn = $("play");
  if (state.timer) {
    clearInterval(state.timer);
    state.timer = null;
    btn.textContent = "▶ Play";
    return;
  }
  if (state.week >= 12) setWeek(1);
  btn.textContent = "❚❚ Pause";
  state.timer = setInterval(() => {
    if (state.week >= 12) return togglePlay();
    setWeek(state.week + 1);
  }, 1500);
}

function initControls() {
  $("week").addEventListener("input", (e) => setWeek(Number(e.target.value)));
  $("play").addEventListener("click", togglePlay);
  $("drawer-close").addEventListener("click", closeDrawer);
  $("backdrop").addEventListener("click", closeDrawer);
  $("toggle-off").addEventListener("change", (e) => { state.showOff = e.target.checked; render(); });
  document.addEventListener("keydown", (e) => {
    if (!state.data) return;
    if (e.key === "Escape") closeDrawer();
    if (e.target.tagName === "INPUT" && e.target.type === "range") return; // the slider handles its own arrows
    if (e.key === "ArrowRight") setWeek(state.week + 1);
    if (e.key === "ArrowLeft") setWeek(state.week - 1);
  });
  for (const tab of document.querySelectorAll(".tab")) {
    tab.addEventListener("click", () => {
      for (const t of document.querySelectorAll(".tab")) t.classList.toggle("active", t === tab);
      for (const p of document.querySelectorAll(".tab-panel")) p.hidden = p.id !== `tab-${tab.dataset.tab}`;
    });
  }
}

initControls();
load();
