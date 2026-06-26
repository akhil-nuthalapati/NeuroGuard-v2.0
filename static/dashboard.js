/* NeuroGuard v2.0 — Premium Dashboard JavaScript */
"use strict";

// ── SocketIO ───────────────────────────────────────────────────────────────────
const socket = io();
let _sessionId = null;
let _sessionAlerts = 0;
let _sessionDrowsy = 0;
let _sessionMicro  = 0;
let _fatigueSamples = [];

// Connection status
socket.on("connect",    () => connDot(true));
socket.on("disconnect", () => connDot(false));

function connDot(live) {
  const el = document.getElementById("conn-dot");
  el.className = live ? "live" : "";
  el.title = live ? "Connected" : "Disconnected";
}

// ── Chart defaults ─────────────────────────────────────────────────────────────
Chart.defaults.color = "#4a6080";
Chart.defaults.font.family = "'Inter', sans-serif";

const CHART_OPTS = {
  animation: false,
  responsive: true,
  plugins: { legend: { display: false } },
  scales: {
    x: { display: false },
    y: {
      grid:  { color: "rgba(0,255,153,0.04)" },
      ticks: { color: "#4a6080", font: { size: 9 } },
    },
  },
};

const MAX_PTS = 80;

// ── Fatigue Chart ──────────────────────────────────────────────────────────────
const fatigueData = {
  labels: [],
  datasets: [{
    label: "Fatigue %",
    data: [],
    borderColor: "#00ff99",
    backgroundColor: "rgba(0,255,153,0.06)",
    borderWidth: 2,
    tension: 0.4,
    fill: true,
    pointRadius: 0,
  }],
};
const fatigueChart = new Chart(document.getElementById("fatigueChart"), {
  type: "line",
  data: fatigueData,
  options: { ...CHART_OPTS, scales: { ...CHART_OPTS.scales, y: { ...CHART_OPTS.scales.y, min: 0, max: 100 } } },
});

// ── Attention Chart ────────────────────────────────────────────────────────────
const attnData = {
  labels: [],
  datasets: [{
    label: "Attention",
    data: [],
    borderColor: "#00c8ff",
    backgroundColor: "rgba(0,200,255,0.05)",
    borderWidth: 2,
    tension: 0.4,
    fill: true,
    pointRadius: 0,
  }],
};
const attentionChart = new Chart(document.getElementById("attentionChart"), {
  type: "line",
  data: attnData,
  options: { ...CHART_OPTS, scales: { ...CHART_OPTS.scales, y: { ...CHART_OPTS.scales.y, min: 0, max: 1 } } },
});

// ── Blink Rate Chart ───────────────────────────────────────────────────────────
const blinkData = {
  labels: [],
  datasets: [{
    label: "Blinks/min",
    data: [],
    borderColor: "#7b5fff",
    backgroundColor: "rgba(123,95,255,0.05)",
    borderWidth: 2,
    tension: 0.3,
    fill: true,
    pointRadius: 0,
  }],
};
const blinkChart = new Chart(document.getElementById("blinkChart"), {
  type: "line",
  data: blinkData,
  options: { ...CHART_OPTS, scales: { ...CHART_OPTS.scales, y: { ...CHART_OPTS.scales.y, min: 0 } } },
});

// ── Gaze Radar Canvas ─────────────────────────────────────────────────────────
const gazeCanvas = document.getElementById("gazeCanvas");
const gazeCtx    = gazeCanvas.getContext("2d");
let _gazeX = 0, _gazeY = 0;

function drawGaze(gx, gy) {
  const W = gazeCanvas.width, H = gazeCanvas.height;
  const cx = W / 2, cy = H / 2, r = W / 2 - 4;
  gazeCtx.clearRect(0, 0, W, H);

  // Background rings
  for (let i = 3; i >= 1; i--) {
    gazeCtx.beginPath();
    gazeCtx.arc(cx, cy, r * i / 3, 0, Math.PI * 2);
    gazeCtx.strokeStyle = "rgba(0,255,153,0.07)";
    gazeCtx.lineWidth = 1;
    gazeCtx.stroke();
  }
  // Crosshair
  gazeCtx.strokeStyle = "rgba(0,255,153,0.1)";
  gazeCtx.lineWidth = 1;
  gazeCtx.beginPath(); gazeCtx.moveTo(cx, 4);  gazeCtx.lineTo(cx, H - 4); gazeCtx.stroke();
  gazeCtx.beginPath(); gazeCtx.moveTo(4, cy);  gazeCtx.lineTo(W - 4, cy); gazeCtx.stroke();

  // Gaze dot (gx/gy are -0.5..0.5)
  const px = cx + gx * r * 2;
  const py = cy + gy * r * 2;
  const deviation = Math.sqrt(gx * gx + gy * gy);
  const dotColor = deviation > 0.25 ? "#ff2d4b" : "#00ff99";

  // Trail
  gazeCtx.beginPath();
  gazeCtx.arc(px, py, 12, 0, Math.PI * 2);
  gazeCtx.fillStyle = deviation > 0.25 ? "rgba(255,45,75,0.1)" : "rgba(0,255,153,0.08)";
  gazeCtx.fill();

  // Dot
  gazeCtx.beginPath();
  gazeCtx.arc(px, py, 5, 0, Math.PI * 2);
  gazeCtx.fillStyle = dotColor;
  gazeCtx.shadowColor = dotColor;
  gazeCtx.shadowBlur = 10;
  gazeCtx.fill();
  gazeCtx.shadowBlur = 0;
}

drawGaze(0, 0); // initial

// ── SVG Gauge Ring ─────────────────────────────────────────────────────────────
const CIRCUMFERENCE = 2 * Math.PI * 80; // r=80
const gaugeFill = document.getElementById("gauge-fill");
const gaugePct  = document.getElementById("gauge-pct");

function updateGauge(pct) {
  const clamped = Math.min(100, Math.max(0, pct));
  const offset  = CIRCUMFERENCE * (1 - clamped / 100);
  gaugeFill.style.strokeDashoffset = offset;

  // Color zones
  if (clamped < 30)       { gaugeFill.style.stroke = "#00ff99"; gaugePct.style.color = "#00ff99"; }
  else if (clamped < 55)  { gaugeFill.style.stroke = "#ffc93c"; gaugePct.style.color = "#ffc93c"; }
  else if (clamped < 75)  { gaugeFill.style.stroke = "#ff7b2f"; gaugePct.style.color = "#ff7b2f"; }
  else                    { gaugeFill.style.stroke = "#ff2d4b"; gaugePct.style.color = "#ff2d4b"; }

  gaugePct.textContent = clamped.toFixed(0) + "%";
}

// ── Level helpers ──────────────────────────────────────────────────────────────
const LEVEL_COLORS  = ["#00ff99", "#ffc93c", "#ff7b2f", "#ff2d4b"];
const LEVEL_CLASSES = ["normal", "warning", "danger", "critical"];
const LEVEL_LABELS  = ["NORMAL", "WARNING", "DANGER", "CRITICAL"];

function applyLevel(level) {
  const badge = document.getElementById("status-badge");
  badge.textContent = LEVEL_LABELS[level] || "NORMAL";
  badge.className   = `badge ${LEVEL_CLASSES[level] || "normal"}`;
}

// ── Progress bar helper ────────────────────────────────────────────────────────
function setBar(id, pct, colorVar) {
  const el = document.getElementById(id);
  if (!el) return;
  el.style.width = Math.min(100, Math.max(0, pct)) + "%";
  if (colorVar) el.style.background = colorVar;
}

// ── setText helper ─────────────────────────────────────────────────────────────
function setText(id, val) {
  const el = document.getElementById(id);
  if (el) el.textContent = val;
}

// ── Push data to chart ─────────────────────────────────────────────────────────
function pushChart(chartData, chart, val) {
  const now = new Date().toLocaleTimeString("en-GB", { hour12: false });
  chartData.labels.push(now);
  chartData.datasets[0].data.push(val);
  if (chartData.labels.length > MAX_PTS) {
    chartData.labels.shift();
    chartData.datasets[0].data.shift();
  }
  chart.update("none");
}

// ── Alert log ─────────────────────────────────────────────────────────────────
let _lastAlertTs = 0;

function appendAlert(level, m) {
  const now = Date.now();
  if (now - _lastAlertTs < 3000 && level === _lastLevel) return;
  _lastAlertTs = now;
  _lastLevel   = level;

  const ul  = document.getElementById("alert-log");
  const li  = document.createElement("li");
  const ts  = new Date().toLocaleTimeString();
  li.className   = `lv${level}`;
  li.textContent = `${ts}  [${LEVEL_LABELS[level]}]  FAT=${(m.fatigue_score||0).toFixed(0)}%  EAR=${(m.ear_avg||0).toFixed(3)}`;
  ul.prepend(li);
  while (ul.children.length > 30) ul.removeChild(ul.lastChild);

  // Ticker
  addTicker(level, `[${LEVEL_LABELS[level]}] FAT=${(m.fatigue_score||0).toFixed(0)}%`, ts);
}
let _lastLevel = 0;

function addTicker(level, msg, ts) {
  const inner = document.getElementById("ticker-inner");
  const span  = document.createElement("span");
  span.className   = `ticker-item lv${level}`;
  span.textContent = `${ts} ${msg}`;
  inner.prepend(span);
  // keep at most 20 ticker items per half (the ticker is doubled)
  const items = inner.querySelectorAll(".ticker-item");
  if (items.length > 20) items[items.length - 1].remove();
}

// ── Session stats trackers ─────────────────────────────────────────────────────
let _sessionStart = null;

function updateSessionStats(m) {
  if (!_sessionStart) _sessionStart = Date.now();
  const sec = Math.round((Date.now() - _sessionStart) / 1000);
  const min = Math.floor(sec / 60);
  const durStr = min > 0 ? `${min}m ${sec % 60}s` : `${sec}s`;

  _fatigueSamples.push(+(m.fatigue_score || 0));
  if (m.alert_level > 0) _sessionAlerts++;
  if (m.is_drowsy) _sessionDrowsy++;

  const avgFat = _fatigueSamples.length
    ? (_fatigueSamples.reduce((a, b) => a + b, 0) / _fatigueSamples.length).toFixed(1)
    : 0;

  setText("st-duration", durStr);
  setText("st-avgfat",   avgFat + "%");
  setText("st-blinks",   m.blink_count || 0);
  setText("st-yawns",    m.yawn_count  || 0);
  setText("st-drowsy",   _sessionDrowsy);
  setText("st-alerts",   _sessionAlerts);
  setText("st-micro",    _sessionMicro);

  // Header quick stats
  setText("hdr-blinks", m.blink_count || 0);
  setText("hdr-yawns",  m.yawn_count  || 0);
}

// ── Main SocketIO handler ─────────────────────────────────────────────────────
socket.on("metrics", (m) => {
  const fatigue = +(m.fatigue_score || 0);
  const level   = +(m.alert_level  || 0);

  // Metric card values
  const ear  = +(m.ear_avg || 0);
  const mar  = +(m.mar     || 0);
  const pitch= +(m.pitch   || 0);
  const blink= +(m.blink_rate || 0);
  const yawn = +(m.yawn_count  || 0);
  const attn = m.attention !== undefined ? +m.attention : null;

  setText("val-ear",   ear.toFixed(3));
  setText("val-mar",   mar.toFixed(3));
  setText("val-pitch", Math.abs(pitch).toFixed(1) + "°");
  setText("val-blink", blink.toFixed(1));
  setText("val-yawn",  yawn);
  setText("val-attn",  attn !== null ? attn.toFixed(2) : "–");

  // Header
  setText("fps-val",      (m.fps || 0) + " fps");
  setText("session-time", Math.round(m.session_time || 0) + "s");

  // Progress bars
  setBar("bar-ear",   (ear  / 0.45) * 100);
  setBar("bar-mar",   (mar  / 1.0)  * 100, mar > 0.7 ? "var(--danger)" : "var(--accent2)");
  setBar("bar-pitch", (Math.abs(pitch) / 30) * 100, Math.abs(pitch) > 20 ? "var(--warn)" : "var(--accent3)");
  setBar("bar-blink", (blink / 25)    * 100);
  setBar("bar-yawn",  Math.min(yawn * 10, 100), "var(--warn)");
  if (attn !== null) setBar("bar-attn", attn * 100, attn < 0.4 ? "var(--critical)" : "var(--accent)");

  // Card glow on alert
  document.querySelectorAll(".card").forEach(c => c.classList.remove("alert-glow"));
  if (level >= 3) {
    ["card-ear", "card-pitch"].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.classList.add("alert-glow");
    });
    document.body.classList.add("microsleep");
    setTimeout(() => document.body.classList.remove("microsleep"), 800);
    _sessionMicro++;
  }

  // Gauge ring
  updateGauge(fatigue);

  // Badge
  applyLevel(level);

  // Gaze radar
  if (m.gaze_x !== undefined) {
    _gazeX = +m.gaze_x;
    _gazeY = +m.gaze_y;
    drawGaze(_gazeX, _gazeY);
    setText("gaze-x", _gazeX.toFixed(3));
    setText("gaze-y", _gazeY.toFixed(3));
    const away = Math.sqrt(_gazeX * _gazeX + _gazeY * _gazeY) > 0.25;
    const status = document.getElementById("gaze-status");
    if (status) {
      status.textContent = away ? "⚠ looking away" : "centered";
      status.style.color = away ? "var(--danger)" : "var(--accent)";
    }
  }

  // Fatigue prediction
  if (m.minutes_to_fatigue !== undefined) {
    const mins = +m.minutes_to_fatigue;
    setText("pred-time", mins < 0 ? "Not enough data" : mins === 0 ? "⚠ NOW" : mins + " min");
    setText("pred-conf", m.confidence !== undefined ? (+m.confidence * 100).toFixed(0) + "%" : "–");
    setText("pred-rec",  m.recommendation || "");
  }

  // Charts
  pushChart(fatigueData, fatigueChart, fatigue);
  if (attn !== null) pushChart(attnData, attentionChart, attn);
  pushChart(blinkData, blinkChart, blink);

  // Alert log + ticker
  if (level > 0) appendAlert(level, m);

  // Session stats
  updateSessionStats(m);

  // Store session id if available
  if (m.session_id) _sessionId = m.session_id;
});

// ── Report Download ────────────────────────────────────────────────────────────
function downloadReport() {
  if (!_sessionId) {
    alert("No active session report yet. Drive for a while first!");
    return;
  }
  const link = document.createElement("a");
  link.href = `/api/report/${_sessionId}`;
  link.download = `neuroguard_report_${_sessionId}.png`;
  link.click();
}
