/** @jsx React.createElement */
/** @jsxFrag React.Fragment */
const { useState, useEffect, useRef, useCallback, useMemo } = React;

// ── Global SocketIO + Metrics Store ──────────────────────────────────────────
const socket = io();
let metricsListeners = [];

function subscribeMetrics(fn) {
  metricsListeners.push(fn);
  return () => { metricsListeners = metricsListeners.filter(l => l !== fn); };
}

socket.on("metrics", (m) => {
  metricsListeners.forEach(fn => fn(m));
});

// ── Constants ────────────────────────────────────────────────────────────────
const LEVEL_COLORS  = ["#00ff99", "#ffc93c", "#ff7b2f", "#ff2d4b"];
const LEVEL_CLASSES = ["normal", "warning", "danger", "critical"];
const LEVEL_LABELS  = ["NORMAL", "WARNING", "DANGER", "CRITICAL"];
const CIRCUMFERENCE = 2 * Math.PI * 80;
const MAX_PTS = 80;

// ── Chart Defaults ───────────────────────────────────────────────────────────
Chart.defaults.color = "#4a6080";
Chart.defaults.font.family = "'Inter', sans-serif";

const CHART_OPTS = {
  animation: false, responsive: true,
  plugins: { legend: { display: false } },
  scales: {
    x: { display: false },
    y: { grid: { color: "rgba(0,255,153,0.04)" }, ticks: { color: "#4a6080", font: { size: 9 } } },
  },
};

// ══════════════════════════════════════════════════════════════════════════════
// COMPONENTS
// ══════════════════════════════════════════════════════════════════════════════

// ── TickerBar ────────────────────────────────────────────────────────────────
function TickerBar({ alerts }) {
  const defaultItems = [
    { text: "⚡ NeuroGuard v2.0 Monitoring Active", level: 0 },
    { text: "📡 Real-time EAR · MAR · Head Pose · Gaze tracking", level: 0 },
    { text: "🧠 AI Fatigue Score: Weighted ensemble model", level: 0 },
    { text: "🔒 All data stored locally — no cloud uploads", level: 0 },
  ];
  const items = alerts.length > 0 ? [...alerts, ...defaultItems] : [...defaultItems, ...defaultItems];

  return (
    <div id="ticker-bar">
      <div id="ticker-inner">
        {items.map((item, i) => (
          <span key={i} className={`ticker-item${item.level > 0 ? ` lv${item.level}` : ''}`}>
            {item.text}
          </span>
        ))}
      </div>
    </div>
  );
}

// ── Header ───────────────────────────────────────────────────────────────────
function Header({ connected, level, fps, sessionTime, blinks, yawns, driverId }) {
  return (
    <header>
      <div className="logo">NEUROGUARD <span className="ver">v2.0</span></div>
      <div className="nav-links">
        <a href="/team" className="nav-link">👥 Team</a>
      </div>
      <div id="conn-dot" className={connected ? 'live' : ''} title={connected ? 'Connected' : 'Disconnected'}></div>
      <div id="status-badge" className={`badge ${LEVEL_CLASSES[level] || 'normal'}`}>
        {LEVEL_LABELS[level] || 'NORMAL'}
      </div>
      <div id="driver-pill">👤 driver: {driverId}</div>

      <div className="header-right">
        <div className="header-stat">
          <span className="hs-label">FPS</span>
          <span className="hs-val">{fps || '--'}</span>
        </div>
        <div className="header-stat">
          <span className="hs-label">Session</span>
          <span className="hs-val">{sessionTime}</span>
        </div>
        <div className="header-stat">
          <span className="hs-label">Blinks</span>
          <span className="hs-val">{blinks}</span>
        </div>
        <div className="header-stat">
          <span className="hs-label">Yawns</span>
          <span className="hs-val">{yawns}</span>
        </div>
      </div>
    </header>
  );
}

// ── MetricCard ───────────────────────────────────────────────────────────────
function MetricCard({ id, icon, label, value, sub, barPct, barColor, alertGlow, delay }) {
  return (
    <div className={`card fade-in fade-in-delay-${delay}${alertGlow ? ' alert-glow' : ''}`} id={id}>
      <div className="card-icon">{icon}</div>
      <div className="card-label">{label}</div>
      <div className="card-value">{value}</div>
      <div className="card-sub">{sub}</div>
      <div className="card-bar">
        <div className="card-bar-fill" style={{ width: `${Math.min(100, Math.max(0, barPct))}%`, background: barColor || 'var(--accent)' }}></div>
      </div>
    </div>
  );
}

// ── VideoFeed ────────────────────────────────────────────────────────────────
function VideoFeed() {
  return (
    <div className="video-panel">
      <div className="panel-title">📹 Live Camera Feed</div>
      <img id="cam-feed" src="/video_feed" alt="Live camera feed"
        style={{ width: '100%', borderRadius: 'var(--radius-sm)', border: '1px solid var(--border)', display: 'block', background: '#000', minHeight: 200, objectFit: 'cover' }}
      />
    </div>
  );
}

// ── SessionStats ─────────────────────────────────────────────────────────────
function SessionStats({ stats }) {
  const rows = [
    { label: 'Duration',      val: stats.duration },
    { label: 'Avg Fatigue',   val: stats.avgFatigue },
    { label: 'Total Blinks',  val: stats.blinks },
    { label: 'Yawn Count',    val: stats.yawns },
    { label: 'Drowsy Events', val: stats.drowsy },
    { label: 'Alerts Fired',  val: stats.alerts },
    { label: 'Microsleeps',   val: stats.micro },
  ];
  return (
    <div className="panel">
      <div className="panel-title">📊 Session Statistics</div>
      {rows.map((r, i) => (
        <div className="stat-row" key={i}>
          <span className="stat-label">{r.label}</span>
          <span className="stat-val">{r.val}</span>
        </div>
      ))}
    </div>
  );
}

// ── AlertLog ─────────────────────────────────────────────────────────────────
function AlertLog({ logs, sessionId }) {
  const downloadReport = useCallback(() => {
    if (!sessionId) {
      alert("No active session report yet. Drive for a while first!");
      return;
    }
    const link = document.createElement("a");
    link.href = `/api/report/${sessionId}`;
    link.download = `neuroguard_report_${sessionId}.png`;
    link.click();
  }, [sessionId]);

  return (
    <div className="panel log-panel">
      <div className="panel-title">🚨 Alert Log</div>
      <ul id="alert-log">
        {logs.map((log, i) => (
          <li key={i} className={`lv${log.level}`}>{log.text}</li>
        ))}
      </ul>
      <button id="report-btn" onClick={downloadReport}>⬇ Download Session Report</button>
    </div>
  );
}

// ── ChartPanel ───────────────────────────────────────────────────────────────
function ChartPanel({ id, title, color, bgColor, yMin, yMax }) {
  const canvasRef = useRef(null);
  const chartRef  = useRef(null);
  const dataRef   = useRef({ labels: [], datasets: [{ label: title, data: [], borderColor: color, backgroundColor: bgColor, borderWidth: 2, tension: 0.4, fill: true, pointRadius: 0 }] });

  useEffect(() => {
    if (!canvasRef.current) return;
    const opts = { ...CHART_OPTS, scales: { ...CHART_OPTS.scales, y: { ...CHART_OPTS.scales.y, min: yMin, max: yMax } } };
    chartRef.current = new Chart(canvasRef.current, { type: 'line', data: dataRef.current, options: opts });
    return () => { if (chartRef.current) chartRef.current.destroy(); };
  }, []);

  useEffect(() => {
    const unsub = subscribeMetrics((m) => {
      let val = 0;
      if (id === 'fatigueChart')   val = +(m.fatigue_score || 0);
      if (id === 'attentionChart') val = m.attention !== undefined ? +m.attention : null;
      if (id === 'blinkChart')     val = +(m.blink_rate || 0);
      if (val === null) return;

      const d = dataRef.current;
      const now = new Date().toLocaleTimeString("en-GB", { hour12: false });
      d.labels.push(now);
      d.datasets[0].data.push(val);
      if (d.labels.length > MAX_PTS) { d.labels.shift(); d.datasets[0].data.shift(); }
      if (chartRef.current) chartRef.current.update("none");
    });
    return unsub;
  }, [id]);

  return (
    <div className="panel chart-panel">
      <div className="panel-title">{title}</div>
      <canvas ref={canvasRef} id={id}></canvas>
    </div>
  );
}

// ── FatigueGauge ─────────────────────────────────────────────────────────────
function FatigueGauge({ fatigue }) {
  const clamped = Math.min(100, Math.max(0, fatigue));
  const offset  = CIRCUMFERENCE * (1 - clamped / 100);

  let strokeColor, textColor;
  if (clamped < 30)      { strokeColor = '#00ff99'; textColor = '#00ff99'; }
  else if (clamped < 55) { strokeColor = '#ffc93c'; textColor = '#ffc93c'; }
  else if (clamped < 75) { strokeColor = '#ff7b2f'; textColor = '#ff7b2f'; }
  else                   { strokeColor = '#ff2d4b'; textColor = '#ff2d4b'; }

  return (
    <div className="panel gauge-panel">
      <div className="panel-title">🧠 Fatigue Score</div>
      <div className="gauge-wrap">
        <svg id="gauge-svg" viewBox="0 0 180 180">
          <circle id="gauge-track" cx="90" cy="90" r="80" />
          <circle id="gauge-fill" cx="90" cy="90" r="80"
            style={{ strokeDashoffset: offset, stroke: strokeColor, filter: `drop-shadow(0 0 8px ${strokeColor})` }} />
        </svg>
        <div className="gauge-center">
          <div id="gauge-pct" style={{ color: textColor }}>{clamped.toFixed(0)}%</div>
          <div id="gauge-label">FATIGUE</div>
        </div>
      </div>
      <div className="gauge-zones">
        <span style={{ color: 'var(--accent)' }}>0 Normal</span>
        <span style={{ color: 'var(--warn)' }}>55 Warn</span>
        <span style={{ color: 'var(--critical)' }}>75 Crit</span>
      </div>
    </div>
  );
}

// ── GazeRadar ────────────────────────────────────────────────────────────────
function GazeRadar({ gazeX, gazeY }) {
  const canvasRef = useRef(null);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const W = canvas.width, H = canvas.height;
    const cx = W / 2, cy = H / 2, r = W / 2 - 4;
    ctx.clearRect(0, 0, W, H);

    for (let i = 3; i >= 1; i--) {
      ctx.beginPath();
      ctx.arc(cx, cy, r * i / 3, 0, Math.PI * 2);
      ctx.strokeStyle = "rgba(0,255,153,0.07)";
      ctx.lineWidth = 1;
      ctx.stroke();
    }
    ctx.strokeStyle = "rgba(0,255,153,0.1)";
    ctx.lineWidth = 1;
    ctx.beginPath(); ctx.moveTo(cx, 4); ctx.lineTo(cx, H - 4); ctx.stroke();
    ctx.beginPath(); ctx.moveTo(4, cy); ctx.lineTo(W - 4, cy); ctx.stroke();

    const px = cx + gazeX * r * 2;
    const py = cy + gazeY * r * 2;
    const deviation = Math.sqrt(gazeX * gazeX + gazeY * gazeY);
    const dotColor = deviation > 0.25 ? "#ff2d4b" : "#00ff99";

    ctx.beginPath();
    ctx.arc(px, py, 12, 0, Math.PI * 2);
    ctx.fillStyle = deviation > 0.25 ? "rgba(255,45,75,0.1)" : "rgba(0,255,153,0.08)";
    ctx.fill();

    ctx.beginPath();
    ctx.arc(px, py, 5, 0, Math.PI * 2);
    ctx.fillStyle = dotColor;
    ctx.shadowColor = dotColor;
    ctx.shadowBlur = 10;
    ctx.fill();
    ctx.shadowBlur = 0;
  }, [gazeX, gazeY]);

  const deviation = Math.sqrt(gazeX * gazeX + gazeY * gazeY);
  const away = deviation > 0.25;

  return (
    <div className="panel gaze-panel">
      <div className="panel-title">👁 Gaze Tracker</div>
      <canvas ref={canvasRef} id="gazeCanvas" width="200" height="200"></canvas>
      <div style={{ marginTop: '0.5rem', fontSize: '0.65rem', color: 'var(--muted)', textAlign: 'center' }}>
        X: <span style={{ color: 'var(--accent2)' }}>{gazeX.toFixed(3)}</span>
        &nbsp;&nbsp;Y: <span style={{ color: 'var(--accent2)' }}>{gazeY.toFixed(3)}</span>
        &nbsp;&nbsp;<span style={{ color: away ? 'var(--danger)' : 'var(--accent)' }}>
          {away ? '⚠ looking away' : 'centered'}
        </span>
      </div>
    </div>
  );
}

// ── FatiguePrediction ────────────────────────────────────────────────────────
function FatiguePrediction({ prediction }) {
  const { minutes, confidence, recommendation } = prediction;
  let timeStr = '--';
  if (minutes !== undefined && minutes !== null) {
    timeStr = minutes < 0 ? 'Not enough data' : minutes === 0 ? '⚠ NOW' : minutes + ' min';
  }

  return (
    <div className="panel">
      <div className="panel-title">⏱ Fatigue Prediction</div>
      <div className="stat-row">
        <span className="stat-label">Est. time to fatigue</span>
        <span className="stat-val">{timeStr}</span>
      </div>
      <div className="stat-row">
        <span className="stat-label">Confidence</span>
        <span className="stat-val">{confidence || '--'}</span>
      </div>
      <div style={{ marginTop: '0.7rem', fontSize: '0.68rem', color: 'var(--muted)', lineHeight: 1.5 }}>
        {recommendation || 'Collecting data...'}
      </div>
    </div>
  );
}

// ══════════════════════════════════════════════════════════════════════════════
// APP — Main Dashboard
// ══════════════════════════════════════════════════════════════════════════════
function App() {
  const [connected, setConnected] = useState(false);
  const [level, setLevel]         = useState(0);
  const [fps, setFps]             = useState(0);
  const [sessionTime, setSessionTime] = useState('0s');
  const [driverId]                = useState('default');

  // Metrics
  const [ear, setEar]       = useState(0);
  const [mar, setMar]       = useState(0);
  const [pitch, setPitch]   = useState(0);
  const [blink, setBlink]   = useState(0);
  const [yawnCount, setYawnCount] = useState(0);
  const [attn, setAttn]     = useState(null);
  const [fatigue, setFatigue] = useState(0);
  const [gazeX, setGazeX]   = useState(0);
  const [gazeY, setGazeY]   = useState(0);
  const [sessionId, setSessionId] = useState(null);

  // Prediction
  const [prediction, setPrediction] = useState({ minutes: null, confidence: null, recommendation: null });

  // Session stats
  const sessionStartRef = useRef(null);
  const fatigueSamplesRef = useRef([]);
  const alertCountRef = useRef(0);
  const drowsyCountRef = useRef(0);
  const microCountRef  = useRef(0);

  const [sessionStats, setSessionStats] = useState({
    duration: '0s', avgFatigue: '0%', blinks: 0, yawns: 0, drowsy: 0, alerts: 0, micro: 0,
  });

  // Alert logs
  const [alertLogs, setAlertLogs] = useState([]);
  const [tickerAlerts, setTickerAlerts] = useState([]);
  const lastAlertRef = useRef({ ts: 0, level: 0 });

  // Connection
  useEffect(() => {
    socket.on("connect",    () => setConnected(true));
    socket.on("disconnect", () => setConnected(false));
    return () => { socket.off("connect"); socket.off("disconnect"); };
  }, []);

  // Main metrics handler
  useEffect(() => {
    const unsub = subscribeMetrics((m) => {
      const f = +(m.fatigue_score || 0);
      const l = +(m.alert_level || 0);

      setLevel(l);
      setFatigue(f);
      setFps((m.fps || 0) + ' fps');
      setEar(+(m.ear_avg || 0));
      setMar(+(m.mar || 0));
      setPitch(+(m.pitch || 0));
      setBlink(+(m.blink_rate || 0));
      setYawnCount(+(m.yawn_count || 0));
      setAttn(m.attention !== undefined ? +m.attention : null);

      const st = Math.round(m.session_time || 0);
      const min = Math.floor(st / 60);
      setSessionTime(min > 0 ? `${min}m ${st % 60}s` : `${st}s`);

      if (m.gaze_x !== undefined) { setGazeX(+m.gaze_x); setGazeY(+m.gaze_y); }

      if (m.minutes_to_fatigue !== undefined) {
        setPrediction({
          minutes: +m.minutes_to_fatigue,
          confidence: m.confidence !== undefined ? (+m.confidence * 100).toFixed(0) + '%' : null,
          recommendation: m.recommendation || null,
        });
      }

      if (m.session_id) setSessionId(m.session_id);

      // Session stats
      if (!sessionStartRef.current) sessionStartRef.current = Date.now();
      fatigueSamplesRef.current.push(f);
      if (l > 0) alertCountRef.current++;
      if (m.is_drowsy) drowsyCountRef.current++;

      // Microsleep
      if (l >= 3) {
        microCountRef.current++;
        document.body.classList.add('microsleep');
        setTimeout(() => document.body.classList.remove('microsleep'), 800);
      }

      const sec = Math.round((Date.now() - sessionStartRef.current) / 1000);
      const durMin = Math.floor(sec / 60);
      const durStr = durMin > 0 ? `${durMin}m ${sec % 60}s` : `${sec}s`;
      const avgFat = fatigueSamplesRef.current.length
        ? (fatigueSamplesRef.current.reduce((a, b) => a + b, 0) / fatigueSamplesRef.current.length).toFixed(1)
        : 0;

      setSessionStats({
        duration: durStr, avgFatigue: avgFat + '%',
        blinks: m.blink_count || 0, yawns: m.yawn_count || 0,
        drowsy: drowsyCountRef.current, alerts: alertCountRef.current, micro: microCountRef.current,
      });

      // Alert log
      if (l > 0) {
        const now = Date.now();
        if (now - lastAlertRef.current.ts > 3000 || l !== lastAlertRef.current.level) {
          lastAlertRef.current = { ts: now, level: l };
          const ts = new Date().toLocaleTimeString();
          const logText = `${ts}  [${LEVEL_LABELS[l]}]  FAT=${f.toFixed(0)}%  EAR=${ear.toFixed(3)}`;
          setAlertLogs(prev => [{ level: l, text: logText }, ...prev].slice(0, 30));
          setTickerAlerts(prev => [{ text: `${ts} [${LEVEL_LABELS[l]}] FAT=${f.toFixed(0)}%`, level: l }, ...prev].slice(0, 10));
        }
      }
    });
    return unsub;
  }, [ear]);

  // Derived card values
  const marColor = mar > 0.7 ? 'var(--danger)' : 'var(--accent2)';
  const pitchColor = Math.abs(pitch) > 20 ? 'var(--warn)' : 'var(--accent3)';
  const attnColor = attn !== null && attn < 0.4 ? 'var(--critical)' : 'var(--accent)';
  const isAlertGlow = level >= 3;

  return (
    <React.Fragment>
      <TickerBar alerts={tickerAlerts} />
      <Header connected={connected} level={level} fps={fps} sessionTime={sessionTime}
              blinks={sessionStats.blinks} yawns={sessionStats.yawns} driverId={driverId} />

      <main>
        {/* LEFT COLUMN */}
        <div className="video-col">
          <VideoFeed />
          <SessionStats stats={sessionStats} />
          <AlertLog logs={alertLogs} sessionId={sessionId} />
        </div>

        {/* CENTER TOP: Metric Cards */}
        <section className="metrics-grid">
          <MetricCard id="card-ear" icon="👁️" label="EAR" value={ear.toFixed(3)} sub="Eye Aspect Ratio"
            barPct={(ear / 0.45) * 100} alertGlow={isAlertGlow} delay={1} />
          <MetricCard id="card-mar" icon="👄" label="MAR" value={mar.toFixed(3)} sub="Mouth Aspect Ratio"
            barPct={(mar / 1.0) * 100} barColor={marColor} delay={2} />
          <MetricCard id="card-pitch" icon="🧭" label="PITCH" value={Math.abs(pitch).toFixed(1) + '°'} sub="Head Tilt"
            barPct={(Math.abs(pitch) / 30) * 100} barColor={pitchColor} alertGlow={isAlertGlow} delay={3} />
          <MetricCard id="card-blink" icon="⚡" label="BLINK RATE" value={blink.toFixed(1)} sub="blinks / min"
            barPct={(blink / 25) * 100} delay={4} />
          <MetricCard id="card-yawn" icon="🥱" label="YAWNS" value={yawnCount} sub="Total yawns"
            barPct={Math.min(yawnCount * 10, 100)} barColor="var(--warn)" delay={5} />
          <MetricCard id="card-attn" icon="🎯" label="ATTENTION" value={attn !== null ? attn.toFixed(2) : '–'} sub="Score 0 – 1"
            barPct={attn !== null ? attn * 100 : 80} barColor={attnColor} delay={6} />
        </section>

        {/* CENTER BOTTOM: Charts */}
        <div className="charts-col">
          <ChartPanel id="fatigueChart" title="📈 Fatigue Timeline" color="#00ff99" bgColor="rgba(0,255,153,0.06)" yMin={0} yMax={100} />
          <div className="chart-row">
            <ChartPanel id="attentionChart" title="🎯 Attention Score" color="#00c8ff" bgColor="rgba(0,200,255,0.05)" yMin={0} yMax={1} />
            <ChartPanel id="blinkChart" title="👁 Blink Rate" color="#7b5fff" bgColor="rgba(123,95,255,0.05)" yMin={0} />
          </div>
        </div>

        {/* RIGHT COLUMN */}
        <div className="right-col">
          <FatigueGauge fatigue={fatigue} />
          <GazeRadar gazeX={gazeX} gazeY={gazeY} />
          <FatiguePrediction prediction={prediction} />
        </div>
      </main>
    </React.Fragment>
  );
}

// ── Mount ────────────────────────────────────────────────────────────────────
const root = ReactDOM.createRoot(document.getElementById('root'));
root.render(<App />);
