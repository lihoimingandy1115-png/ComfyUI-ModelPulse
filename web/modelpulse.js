import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

const STYLE_ID = "modelpulse-styles";
const STAGE_LABELS = {
  load: "Load",
  encode: "Encode",
  prep: "Prep",
  condition: "Cond",
  sample: "Sample",
  decode: "Decode",
  save: "Save",
};

const CAT_COLORS = {
  run: "#38bdf8",
  node: "#94a3b8",
  sample: "#a78bfa",
  model: "#fbbf24",
  error: "#f87171",
  info: "#34d399",
};

function esc(s) {
  return String(s ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

function fmtMs(ms) {
  const v = Number(ms || 0);
  if (!Number.isFinite(v) || v <= 0) return "—";
  if (v >= 1000) return `${(v / 1000).toFixed(2)}s`;
  return `${Math.round(v)}ms`;
}

function fmtGb(mb) {
  const v = Number(mb || 0);
  if (!Number.isFinite(v) || v <= 0) return "0.0";
  return (v / 1024).toFixed(1);
}

function injectStyles() {
  if (document.getElementById(STYLE_ID)) return;
  const style = document.createElement("style");
  style.id = STYLE_ID;
  style.textContent = `
    .mp-root {
      --mp-bg: #0b0f17;
      --mp-surface: #111827;
      --mp-surface-2: #172033;
      --mp-border: rgba(148, 163, 184, 0.16);
      --mp-text: #e2e8f0;
      --mp-muted: #94a3b8;
      --mp-accent: #8b5cf6;
      --mp-cyan: #38bdf8;
      --mp-green: #34d399;
      --mp-amber: #fbbf24;
      --mp-red: #f87171;
      font-family: ui-sans-serif, system-ui, -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif;
      color: var(--mp-text);
      background: var(--mp-bg);
      display: flex;
      flex-direction: column;
      gap: 10px;
      padding: 10px;
      height: 100%;
      overflow-y: auto;
      box-sizing: border-box;
      font-size: 12px;
      line-height: 1.35;
    }
    .mp-root * { box-sizing: border-box; }
    .mp-header {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      padding: 8px 10px;
      background: var(--mp-surface);
      border: 1px solid var(--mp-border);
      border-radius: 10px;
    }
    .mp-title-row { display: flex; align-items: center; gap: 8px; min-width: 0; }
    .mp-dot {
      width: 9px; height: 9px; border-radius: 50%;
      background: #64748b; flex: 0 0 auto;
      box-shadow: 0 0 0 0 rgba(139, 92, 246, 0);
    }
    .mp-dot.running { background: var(--mp-cyan); animation: mp-pulse 1.4s infinite; }
    .mp-dot.sampling { background: var(--mp-accent); animation: mp-pulse 0.9s infinite; }
    .mp-dot.done { background: var(--mp-green); }
    .mp-dot.error { background: var(--mp-red); }
    @keyframes mp-pulse {
      0% { box-shadow: 0 0 0 0 rgba(139, 92, 246, 0.7); }
      70% { box-shadow: 0 0 0 7px rgba(139, 92, 246, 0); }
      100% { box-shadow: 0 0 0 0 rgba(139, 92, 246, 0); }
    }
    .mp-brand { font-weight: 700; font-size: 13px; letter-spacing: 0.01em; }
    .mp-status-pill {
      font-size: 10px; font-weight: 700; text-transform: uppercase;
      letter-spacing: 0.06em; padding: 2px 7px; border-radius: 999px;
      background: rgba(148, 163, 184, 0.14); color: var(--mp-muted);
    }
    .mp-status-pill.sampling { background: rgba(139, 92, 246, 0.22); color: #c4b5fd; }
    .mp-status-pill.running { background: rgba(56, 189, 248, 0.2); color: #7dd3fc; }
    .mp-status-pill.done { background: rgba(52, 211, 153, 0.2); color: #6ee7b7; }
    .mp-status-pill.error { background: rgba(248, 113, 113, 0.22); color: #fca5a5; }
    .mp-actions { display: flex; align-items: center; gap: 4px; flex: 0 0 auto; }
    .mp-btn {
      background: var(--mp-surface-2);
      border: 1px solid var(--mp-border);
      color: var(--mp-text);
      border-radius: 6px;
      padding: 4px 8px;
      font-size: 11px;
      cursor: pointer;
      transition: background 0.15s, border-color 0.15s;
    }
    .mp-btn:hover { background: #1e293b; border-color: rgba(148, 163, 184, 0.35); }
    .mp-btn.active { background: rgba(139, 92, 246, 0.25); border-color: rgba(139, 92, 246, 0.6); color: #ddd6fe; }

    .mp-card {
      background: var(--mp-surface);
      border: 1px solid var(--mp-border);
      border-radius: 10px;
      padding: 9px 10px;
      display: flex;
      flex-direction: column;
      gap: 7px;
    }
    .mp-card-hd {
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 8px;
      font-size: 10px;
      font-weight: 700;
      text-transform: uppercase;
      letter-spacing: 0.08em;
      color: var(--mp-muted);
    }
    .mp-vram-row { display: flex; align-items: center; gap: 8px; font-size: 11px; color: var(--mp-muted); }
    .mp-bar {
      flex: 1; height: 7px; border-radius: 999px;
      background: rgba(148, 163, 184, 0.14); overflow: hidden;
    }
    .mp-bar-fill {
      height: 100%; border-radius: 999px;
      background: linear-gradient(90deg, #38bdf8, #8b5cf6);
      transition: width 0.25s ease;
    }
    .mp-pipeline {
      display: grid;
      grid-template-columns: repeat(7, minmax(0, 1fr));
      gap: 4px;
    }
    .mp-stage {
      display: flex; flex-direction: column; align-items: center; gap: 2px;
      padding: 6px 2px;
      border-radius: 7px;
      border: 1px solid var(--mp-border);
      background: rgba(15, 23, 42, 0.7);
      text-align: center;
      transition: all 0.2s ease;
    }
    .mp-stage-name { font-size: 10px; font-weight: 600; color: var(--mp-muted); }
    .mp-stage-ms { font-size: 9px; color: #64748b; font-variant-numeric: tabular-nums; }
    .mp-stage.active {
      border-color: rgba(139, 92, 246, 0.85);
      background: rgba(139, 92, 246, 0.2);
      box-shadow: 0 0 12px rgba(139, 92, 246, 0.25);
    }
    .mp-stage.active .mp-stage-name { color: #ede9fe; }
    .mp-stage.done { border-color: rgba(52, 211, 153, 0.45); background: rgba(16, 185, 129, 0.1); }
    .mp-stage.done .mp-stage-name { color: #a7f3d0; }
    .mp-stage.error { border-color: rgba(248, 113, 113, 0.65); background: rgba(248, 113, 113, 0.14); }
    .mp-stage.error .mp-stage-name { color: #fecaca; }

    .mp-meta-grid {
      display: grid;
      grid-template-columns: repeat(3, minmax(0, 1fr));
      gap: 6px;
    }
    .mp-stat {
      background: rgba(15, 23, 42, 0.7);
      border: 1px solid var(--mp-border);
      border-radius: 7px;
      padding: 5px 7px;
    }
    .mp-stat-k { font-size: 9px; text-transform: uppercase; letter-spacing: 0.06em; color: #64748b; }
    .mp-stat-v {
      font-size: 12px; font-weight: 700; color: var(--mp-text);
      font-variant-numeric: tabular-nums;
      white-space: nowrap; overflow: hidden; text-overflow: ellipsis;
    }

    .mp-svg-wrap {
      width: 100%;
      background: rgba(2, 6, 23, 0.55);
      border: 1px solid var(--mp-border);
      border-radius: 8px;
      overflow: hidden;
    }
    .mp-svg { width: 100%; height: auto; display: block; }
    .mp-edge {
      fill: none; stroke: rgba(148, 163, 184, 0.24); stroke-width: 1.6;
      transition: stroke 0.2s;
    }
    .mp-edge.active {
      stroke: #a78bfa; stroke-width: 2.2;
      stroke-dasharray: 5 4;
      animation: mp-dash 0.7s linear infinite;
    }
    @keyframes mp-dash { to { stroke-dashoffset: -18; } }
    .mp-node-box {
      fill: #0f172a; stroke: rgba(148, 163, 184, 0.28); stroke-width: 1.2;
      transition: all 0.2s;
    }
    .mp-node-box.active { fill: rgba(139, 92, 246, 0.24); stroke: #a78bfa; stroke-width: 1.8; }
    .mp-node-box.warm { fill: rgba(56, 189, 248, 0.12); stroke: rgba(56, 189, 248, 0.5); }
    .mp-node-box.dim { opacity: 0.42; }
    .mp-node-lbl { fill: #e2e8f0; font-size: 9.5px; font-weight: 600; text-anchor: middle; }
    .mp-node-sub { fill: #94a3b8; font-size: 8px; text-anchor: middle; font-variant-numeric: tabular-nums; }

    .mp-canvas-wrap {
      width: 100%; height: 92px; position: relative;
      background: rgba(2, 6, 23, 0.55);
      border: 1px solid var(--mp-border);
      border-radius: 7px;
      overflow: hidden;
    }
    .mp-canvas { width: 100%; height: 100%; display: block; }
    .mp-chart-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; }
    @media (max-width: 340px) { .mp-chart-grid { grid-template-columns: 1fr; } }

    .mp-tabs { display: flex; gap: 4px; flex-wrap: wrap; }
    .mp-tab {
      font-size: 10px; padding: 2px 7px; border-radius: 999px;
      border: 1px solid var(--mp-border); background: transparent;
      color: var(--mp-muted); cursor: pointer;
    }
    .mp-tab.active {
      background: rgba(56, 189, 248, 0.18);
      border-color: rgba(56, 189, 248, 0.55);
      color: #bae6fd;
    }

    .mp-events {
      display: flex; flex-direction: column; gap: 3px;
      max-height: 220px; overflow-y: auto;
      padding-right: 2px;
    }
    .mp-ev {
      display: grid;
      grid-template-columns: 46px 8px minmax(0, 1fr);
      gap: 6px;
      align-items: start;
      padding: 4px 6px;
      border-radius: 6px;
      background: rgba(15, 23, 42, 0.55);
      border: 1px solid rgba(148, 163, 184, 0.08);
      font-size: 11px;
    }
    .mp-ev-t { color: #64748b; font-size: 10px; font-variant-numeric: tabular-nums; text-align: right; }
    .mp-ev-dot { width: 7px; height: 7px; border-radius: 50%; margin-top: 4px; }
    .mp-ev-body { min-width: 0; }
    .mp-ev-title { font-weight: 600; color: var(--mp-text); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    .mp-ev-detail { color: var(--mp-muted); font-size: 10px; word-break: break-word; }

    .mp-floating {
      position: fixed; right: 16px; bottom: 54px;
      width: 440px; height: 640px; max-width: calc(100vw - 24px); max-height: calc(100vh - 80px);
      z-index: 9999; border-radius: 12px;
      border: 1px solid rgba(139, 92, 246, 0.45);
      box-shadow: 0 20px 50px rgba(0, 0, 0, 0.65);
      overflow: hidden; resize: both;
      display: flex; flex-direction: column;
      background: #0b0f17;
    }
    .mp-float-bar {
      display: flex; align-items: center; justify-content: space-between;
      padding: 6px 10px; background: #111827;
      border-bottom: 1px solid rgba(148, 163, 184, 0.16);
      cursor: move; user-select: none; color: #e2e8f0; font-size: 11px; font-weight: 700;
    }
    .mp-pill-toggle {
      position: fixed; right: 16px; bottom: 14px; z-index: 9998;
      display: flex; align-items: center; gap: 7px;
      padding: 6px 11px; border-radius: 999px;
      background: rgba(17, 24, 39, 0.92);
      border: 1px solid rgba(139, 92, 246, 0.45);
      color: #e2e8f0; font-size: 11px; font-weight: 600;
      cursor: pointer; backdrop-filter: blur(8px);
      box-shadow: 0 6px 20px rgba(0, 0, 0, 0.45);
    }
    .mp-pill-toggle:hover { border-color: #a78bfa; }
  `;
  document.head.appendChild(style);
}

// Shared reactive store inside the browser tab
const store = {
  state: null,
  steps: [],
  events: [],
  filter: "all",
  chartMode: "cfg", // cfg | cos
  listeners: new Set(),
  rafPending: false,
  subscribe(fn) {
    this.listeners.add(fn);
    return () => this.listeners.delete(fn);
  },
  notify() {
    if (this.rafPending) return;
    this.rafPending = true;
    requestAnimationFrame(() => {
      this.rafPending = false;
      for (const fn of this.listeners) {
        try {
          fn();
        } catch (e) {
          console.error("[ModelPulse] render error:", e);
        }
      }
    });
  },
  applySnapshot(snap) {
    this.state = snap;
    this.steps = Array.isArray(snap.steps) ? snap.steps : [];
    this.events = Array.isArray(snap.events) ? snap.events : [];
    this.notify();
  },
  applyMessage(msg) {
    if (!msg) return;
    if (msg.kind === "clear") {
      this.steps = [];
      this.events = [];
      if (this.state) {
        this.state.status = "idle";
        this.state.active_sample = { active: false, step: 0, total_steps: 0, sigmas: [] };
        this.state.current_node_class = null;
        this.state.current_node_id = null;
        this.state.completed_node_count = 0;
        this.state.elapsed_ms = 0;
        this.state.last_error = null;
        if (Array.isArray(this.state.stages)) {
          for (const st of this.state.stages) {
            st.state = "idle";
            st.total_ms = 0;
            st.count = 0;
          }
        }
      }
      this.notify();
      return;
    }
    if (msg.state) this.state = msg.state;
    if (msg.kind === "sample_start") {
      this.steps = [];
    } else if (msg.kind === "step" && msg.step) {
      this.steps.push(msg.step);
      if (this.steps.length > 300) this.steps.shift();
    }
    if (msg.event) {
      this.events.push(msg.event);
      if (this.events.length > 240) this.events.shift();
    }
    this.notify();
  },
};

async function loadSnapshot() {
  try {
    const r = await api.fetchApi("/modelpulse/snapshot");
    if (r.ok) {
      const snap = await r.json();
      store.applySnapshot(snap);
    }
  } catch (e) {
    console.warn("[ModelPulse] failed to fetch snapshot:", e);
  }
}

function drawCanvas(canvas, drawFn) {
  if (!canvas) return;
  const rect = canvas.getBoundingClientRect();
  if (rect.width < 10 || rect.height < 10) return;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const w = Math.floor(rect.width * dpr);
  const h = Math.floor(rect.height * dpr);
  if (canvas.width !== w || canvas.height !== h) {
    canvas.width = w;
    canvas.height = h;
  }
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.clearRect(0, 0, rect.width, rect.height);
  drawFn(ctx, rect.width, rect.height);
}

function drawSigmaChart(canvas, sample, steps) {
  drawCanvas(canvas, (ctx, w, h) => {
    const sigmas = sample?.sigmas || [];
    const pad = { l: 8, r: 8, t: 10, b: 14 };
    const pw = w - pad.l - pad.r;
    const ph = h - pad.t - pad.b;

    if (sigmas.length < 2) {
      ctx.fillStyle = "#64748b";
      ctx.font = "10px system-ui, sans-serif";
      ctx.fillText("Waiting for sampling schedule…", pad.l, h / 2 + 3);
      return;
    }

    const maxS = Math.max(...sigmas, 1e-6);
    const minS = Math.min(...sigmas, 0);
    const span = Math.max(maxS - minS, 1e-6);
    const xOf = (i) => pad.l + (i / (sigmas.length - 1)) * pw;
    const yOf = (v) => pad.t + (1 - (v - minS) / span) * ph;

    // Area fill
    const grad = ctx.createLinearGradient(0, pad.t, 0, h - pad.b);
    grad.addColorStop(0, "rgba(139, 92, 246, 0.35)");
    grad.addColorStop(1, "rgba(139, 92, 246, 0.02)");
    ctx.beginPath();
    ctx.moveTo(xOf(0), h - pad.b);
    sigmas.forEach((s, i) => ctx.lineTo(xOf(i), yOf(s)));
    ctx.lineTo(xOf(sigmas.length - 1), h - pad.b);
    ctx.closePath();
    ctx.fillStyle = grad;
    ctx.fill();

    // Curve
    ctx.beginPath();
    sigmas.forEach((s, i) => (i === 0 ? ctx.moveTo(xOf(i), yOf(s)) : ctx.lineTo(xOf(i), yOf(s))));
    ctx.strokeStyle = "#a78bfa";
    ctx.lineWidth = 2;
    ctx.stroke();

    // Playhead
    const curIdx = Math.min(Math.max(steps.length - 1, 0), sigmas.length - 1);
    if (steps.length > 0) {
      const px = xOf(curIdx);
      const py = yOf(sigmas[curIdx]);
      ctx.beginPath();
      ctx.moveTo(px, pad.t);
      ctx.lineTo(px, h - pad.b);
      ctx.strokeStyle = "rgba(56, 189, 248, 0.45)";
      ctx.setLineDash([3, 3]);
      ctx.stroke();
      ctx.setLineDash([]);
      ctx.beginPath();
      ctx.arc(px, py, 4, 0, Math.PI * 2);
      ctx.fillStyle = "#38bdf8";
      ctx.fill();
    }

    ctx.fillStyle = "#94a3b8";
    ctx.font = "9px system-ui, sans-serif";
    ctx.fillText(`σ ${maxS.toFixed(2)}`, pad.l, pad.t + 6);
    ctx.textAlign = "right";
    ctx.fillText(`${minS.toFixed(2)}`, w - pad.r, h - 3);
    ctx.textAlign = "left";
  });
}

function drawTimingChart(canvas, steps) {
  drawCanvas(canvas, (ctx, w, h) => {
    const pad = { l: 6, r: 6, t: 10, b: 14 };
    const pw = w - pad.l - pad.r;
    const ph = h - pad.t - pad.b;

    if (!steps.length) {
      ctx.fillStyle = "#64748b";
      ctx.font = "10px system-ui, sans-serif";
      ctx.fillText("No step timings yet", pad.l, h / 2 + 3);
      return;
    }

    const vals = steps.map((s) => Number(s.ms || 0));
    const maxV = Math.max(...vals, 1);
    const barW = Math.max(2, pw / vals.length - 2);
    vals.forEach((v, i) => {
      const bh = Math.max(2, (v / maxV) * ph);
      const x = pad.l + i * (pw / vals.length);
      const y = h - pad.b - bh;
      ctx.fillStyle = i === vals.length - 1 ? "#38bdf8" : "rgba(167, 139, 250, 0.72)";
      ctx.fillRect(x, y, barW, bh);
    });

    const avg = vals.reduce((a, b) => a + b, 0) / vals.length;
    ctx.fillStyle = "#94a3b8";
    ctx.font = "9px system-ui, sans-serif";
    ctx.fillText(`max ${Math.round(maxV)}ms · avg ${Math.round(avg)}ms`, pad.l, h - 3);
  });
}

function drawSteeringChart(canvas, steps, mode) {
  drawCanvas(canvas, (ctx, w, h) => {
    const pad = { l: 8, r: 8, t: 12, b: 14 };
    const pw = w - pad.l - pad.r;
    const ph = h - pad.t - pad.b;

    if (!steps.length) {
      ctx.fillStyle = "#64748b";
      ctx.font = "10px system-ui, sans-serif";
      ctx.fillText("No latent / CFG telemetry yet", pad.l, h / 2 + 3);
      return;
    }

    const plotLine = (series, color, fixedRange) => {
      const valid = series.map((v, i) => (Number.isFinite(v) ? { i, v } : null)).filter(Boolean);
      if (!valid.length) return false;
      const minV = fixedRange ? fixedRange[0] : Math.min(...valid.map((p) => p.v));
      const maxV = fixedRange ? fixedRange[1] : Math.max(...valid.map((p) => p.v));
      const span = Math.max(maxV - minV, 1e-5);
      const xOf = (i) => pad.l + (steps.length === 1 ? pw / 2 : (i / (steps.length - 1)) * pw);
      const yOf = (v) => pad.t + (1 - (v - minV) / span) * ph;
      ctx.beginPath();
      valid.forEach((p, idx) => (idx === 0 ? ctx.moveTo(xOf(p.i), yOf(p.v)) : ctx.lineTo(xOf(p.i), yOf(p.v))));
      ctx.strokeStyle = color;
      ctx.lineWidth = 1.8;
      ctx.stroke();
      return true;
    };

    if (mode === "cos") {
      const ok = plotLine(steps.map((s) => s.cos_sim), "#34d399", [-1, 1]);
      ctx.fillStyle = "#94a3b8";
      ctx.font = "9px system-ui, sans-serif";
      ctx.fillText(ok ? "cos(cond, uncond)  [-1..1]" : "cos_sim requires cfg > 1.0 (uncond branch)", pad.l, h - 3);
    } else {
      const hasDelta = plotLine(steps.map((s) => s.cfg_delta), "#fbbf24");
      const hasStd = plotLine(steps.map((s) => s.x_std), "#38bdf8");
      ctx.fillStyle = "#94a3b8";
      ctx.font = "9px system-ui, sans-serif";
      const parts = [];
      if (hasDelta) parts.push("■ Δcfg");
      if (hasStd) parts.push("■ latent std");
      ctx.fillText(parts.join("  ") || "Waiting for stats…", pad.l, h - 3);
    }
  });
}

function buildCallFlowSvg(flow, sample) {
  const cf = flow || {};
  const isAct = (id) => !!cf[id]?.active;
  const isWarm = (id) => !isAct(id) && (cf[id]?.calls || 0) > 0;
  const cls = (id, dim = false) =>
    `mp-node-box ${isAct(id) ? "active" : isWarm(id) ? "warm" : ""} ${dim ? "dim" : ""}`;
  const sub = (id, fallback = "") => {
    const n = cf[id];
    if (!n) return esc(fallback);
    if (n.calls > 0 && n.last_ms > 0) return esc(`${fmtMs(n.last_ms)} · ${n.calls}×`);
    return esc(n.detail || fallback);
  };
  const eCls = (ids) => `mp-edge ${ids.some((id) => isAct(id)) ? "active" : ""}`;
  const cfgVal = Number(sample?.cfg ?? 1);
  const uncondDim = !isAct("uncond_branch") && !isWarm("uncond_branch") && cfgVal <= 1.001;
  const cnDim = !sample?.has_controlnet && !isAct("controlnet") && !isWarm("controlnet");
  const cwDim = !sample?.has_context_windows && !isAct("context_window") && !isWarm("context_window");

  return `
  <svg class="mp-svg" viewBox="0 0 380 232" xmlns="http://www.w3.org/2000/svg">
    <!-- Edges -->
    <path class="${eCls(["executor", "node"])}" d="M78,28 L112,28" />
    <path class="${eCls(["model_load"])}" d="M168,45 L168,62 L274,62 L274,45" />
    <path class="${eCls(["cfg_guider"])}" d="M168,45 L168,72" />
    <path class="${eCls(["sampling_fn"])}" d="M168,104 L168,120" />
    <path class="${eCls(["calc_cond_batch"])}" d="M168,150 L168,164" />
    <!-- Fan out from calc_cond_batch -->
    <path class="${eCls(["cond_branch"])}" d="M112,179 L52,179 L52,192" />
    <path class="${eCls(["uncond_branch"])}" d="M140,192 L134,192" />
    <path class="${eCls(["controlnet"])}" d="M224,179 L246,179 L246,192" />
    <path class="${eCls(["context_window"])}" d="M224,179 L328,179 L328,192" />
    <!-- Row 1: Executor -> Node -> Model Load -->
    <g>
      <rect class="${cls("executor")}" x="8" y="10" width="70" height="36" rx="7" />
      <text class="mp-node-lbl" x="43" y="25">Executor</text>
      <text class="mp-node-sub" x="43" y="38">${sub("executor", "idle")}</text>
    </g>
    <g>
      <rect class="${cls("node")}" x="112" y="10" width="112" height="36" rx="7" />
      <text class="mp-node-lbl" x="168" y="25">Active Node</text>
      <text class="mp-node-sub" x="168" y="38">${sub("node", "—")}</text>
    </g>
    <g>
      <rect class="${cls("model_load")}" x="242" y="10" width="130" height="36" rx="7" />
      <text class="mp-node-lbl" x="307" y="25">load_models_gpu</text>
      <text class="mp-node-sub" x="307" y="38">${sub("model_load", "VRAM loader")}</text>
    </g>

    <!-- Row 2: CFGGuider.sample -->
    <g>
      <rect class="${cls("cfg_guider")}" x="76" y="72" width="184" height="32" rx="7" />
      <text class="mp-node-lbl" x="168" y="86">CFGGuider.sample</text>
      <text class="mp-node-sub" x="168" y="98">${sub("cfg_guider", sample?.sampler ? `${sample.sampler} · cfg=${sample.cfg}` : "entry")}</text>
    </g>

    <!-- Row 3: sampling_function -->
    <g>
      <rect class="${cls("sampling_fn")}" x="76" y="120" width="184" height="30" rx="7" />
      <text class="mp-node-lbl" x="168" y="133">sampling_function</text>
      <text class="mp-node-sub" x="168" y="144">${sub("sampling_fn", "per step")}</text>
    </g>

    <!-- Row 4: calc_cond_batch -->
    <g>
      <rect class="${cls("calc_cond_batch")}" x="108" y="164" width="120" height="22" rx="6" />
      <text class="mp-node-lbl" x="168" y="178">calc_cond_batch</text>
    </g>

    <!-- Row 5: Branches -->
    <g>
      <rect class="${cls("cond_branch")}" x="8" y="192" width="84" height="32" rx="6" />
      <text class="mp-node-lbl" x="50" y="206">cond</text>
      <text class="mp-node-sub" x="50" y="218">${isAct("cond_branch") || isWarm("cond_branch") ? "forward" : "idle"}</text>
    </g>
    <g>
      <rect class="${cls("uncond_branch", uncondDim)}" x="100" y="192" width="84" height="32" rx="6" />
      <text class="mp-node-lbl" x="142" y="206">uncond</text>
      <text class="mp-node-sub" x="142" y="218">${uncondDim ? "skipped (cfg=1)" : "CFG branch"}</text>
    </g>
    <g>
      <rect class="${cls("controlnet", cnDim)}" x="196" y="192" width="84" height="32" rx="6" />
      <text class="mp-node-lbl" x="238" y="206">ControlNet</text>
      <text class="mp-node-sub" x="238" y="218">${sample?.has_controlnet ? "attached" : "none"}</text>
    </g>
    <g>
      <rect class="${cls("context_window", cwDim)}" x="288" y="192" width="84" height="32" rx="6" />
      <text class="mp-node-lbl" x="330" y="206">Ctx Window</text>
      <text class="mp-node-sub" x="330" y="218">${sample?.has_context_windows ? "active" : "none"}</text>
    </g>
  </svg>`;
}

let floatingWin = null;
let destroyFloating = null;

function openFloatingHud() {
  if (floatingWin) {
    floatingWin.style.display = "flex";
    return;
  }
  const win = document.createElement("div");
  win.className = "mp-floating";
  const bar = document.createElement("div");
  bar.className = "mp-float-bar";
  bar.innerHTML = `<span>⚡ ModelPulse Live HUD</span>`;
  const closeBtn = document.createElement("button");
  closeBtn.className = "mp-btn";
  closeBtn.textContent = "Close";
  closeBtn.onclick = () => {
    win.style.display = "none";
  };
  bar.appendChild(closeBtn);
  const body = document.createElement("div");
  body.style.flex = "1";
  body.style.minHeight = "0";
  body.style.overflow = "hidden";
  win.appendChild(bar);
  win.appendChild(body);
  document.body.appendChild(win);

  // Simple drag
  let dragging = false, sx = 0, sy = 0, ox = 0, oy = 0;
  bar.addEventListener("pointerdown", (e) => {
    if (e.target === closeBtn) return;
    dragging = true;
    const r = win.getBoundingClientRect();
    sx = e.clientX; sy = e.clientY;
    ox = r.left; oy = r.top;
    win.style.right = "auto";
    win.style.bottom = "auto";
    win.style.left = `${ox}px`;
    win.style.top = `${oy}px`;
    bar.setPointerCapture(e.pointerId);
  });
  bar.addEventListener("pointermove", (e) => {
    if (!dragging) return;
    win.style.left = `${Math.max(4, ox + (e.clientX - sx))}px`;
    win.style.top = `${Math.max(4, oy + (e.clientY - sy))}px`;
  });
  bar.addEventListener("pointerup", () => { dragging = false; });

  floatingWin = win;
  destroyFloating = mountPanel(body, { isFloating: true });
}

function mountPanel(container, opts = {}) {
  injectStyles();
  const root = document.createElement("div");
  root.className = "mp-root";
  root.innerHTML = `
    <div class="mp-header">
      <div class="mp-title-row">
        <span class="mp-dot" data-role="dot"></span>
        <span class="mp-brand">ModelPulse</span>
        <span class="mp-status-pill" data-role="status">IDLE</span>
      </div>
      <div class="mp-actions">
        <button class="mp-btn" data-role="toggle" title="Pause / Resume telemetry">On</button>
        <button class="mp-btn" data-role="clear" title="Clear trace">Clear</button>
        ${opts.isFloating ? "" : `<button class="mp-btn" data-role="popout" title="Open floating HUD">HUD</button>`}
      </div>
    </div>

    <div class="mp-card">
      <div class="mp-card-hd">
        <span>Workflow Pipeline</span>
        <span data-role="progress">—</span>
      </div>
      <div class="mp-pipeline" data-role="pipeline"></div>
      <div class="mp-vram-row">
        <span>VRAM</span>
        <div class="mp-bar"><div class="mp-bar-fill" data-role="vram-fill" style="width:0%"></div></div>
        <span data-role="vram-txt" style="font-variant-numeric:tabular-nums">—</span>
      </div>
    </div>

    <div class="mp-card">
      <div class="mp-card-hd">
        <span>Model Call Flow</span>
        <span data-role="wrapper-badge"></span>
      </div>
      <div class="mp-svg-wrap" data-role="svg-wrap"></div>
      <div class="mp-meta-grid" data-role="sample-meta"></div>
    </div>

    <div class="mp-card">
      <div class="mp-card-hd">
        <span>Sampling Telemetry</span>
        <span data-role="step-badge">0 / 0</span>
      </div>
      <div class="mp-chart-grid">
        <div>
          <div class="mp-stat-k" style="margin-bottom:3px">Sigma Schedule</div>
          <div class="mp-canvas-wrap"><canvas class="mp-canvas" data-role="sigma-cv"></canvas></div>
        </div>
        <div>
          <div class="mp-stat-k" style="margin-bottom:3px">Step Latency (ms)</div>
          <div class="mp-canvas-wrap"><canvas class="mp-canvas" data-role="time-cv"></canvas></div>
        </div>
      </div>
      <div>
        <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:3px">
          <span class="mp-stat-k">CFG Steering &amp; Latent Energy</span>
          <div class="mp-tabs">
            <button class="mp-tab active" data-chart="cfg">Δcfg / std</button>
            <button class="mp-tab" data-chart="cos">cos(c,u)</button>
          </div>
        </div>
        <div class="mp-canvas-wrap"><canvas class="mp-canvas" data-role="steer-cv"></canvas></div>
      </div>
    </div>

    <div class="mp-card">
      <div class="mp-card-hd">
        <span>Live Trace</span>
        <div class="mp-tabs" data-role="filter-tabs">
          <button class="mp-tab active" data-filter="all">All</button>
          <button class="mp-tab" data-filter="sample">Sample</button>
          <button class="mp-tab" data-filter="model">Model</button>
          <button class="mp-tab" data-filter="node">Nodes</button>
          <button class="mp-tab" data-filter="error">Errors</button>
        </div>
      </div>
      <div class="mp-events" data-role="events"></div>
    </div>
  `;
  container.innerHTML = "";
  container.appendChild(root);

  const q = (sel) => root.querySelector(sel);
  const elDot = q('[data-role="dot"]');
  const elStatus = q('[data-role="status"]');
  const elToggle = q('[data-role="toggle"]');
  const elClear = q('[data-role="clear"]');
  const elPopout = q('[data-role="popout"]');
  const elProgress = q('[data-role="progress"]');
  const elPipeline = q('[data-role="pipeline"]');
  const elVramFill = q('[data-role="vram-fill"]');
  const elVramTxt = q('[data-role="vram-txt"]');
  const elSvgWrap = q('[data-role="svg-wrap"]');
  const elWrapper = q('[data-role="wrapper-badge"]');
  const elMeta = q('[data-role="sample-meta"]');
  const elStepBadge = q('[data-role="step-badge"]');
  const cvSigma = q('[data-role="sigma-cv"]');
  const cvTime = q('[data-role="time-cv"]');
  const cvSteer = q('[data-role="steer-cv"]');
  const elEvents = q('[data-role="events"]');

  elToggle.onclick = async () => {
    const next = !(store.state?.enabled ?? true);
    const r = await api.fetchApi("/modelpulse/toggle", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ enabled: next }),
    });
    if (r.ok) {
      const d = await r.json();
      if (store.state) store.state.enabled = d.enabled;
      store.notify();
    }
  };
  elClear.onclick = async () => {
    await api.fetchApi("/modelpulse/clear", { method: "POST" });
  };
  if (elPopout) elPopout.onclick = () => openFloatingHud();

  root.querySelectorAll("[data-filter]").forEach((btn) => {
    btn.onclick = () => {
      store.filter = btn.dataset.filter;
      root.querySelectorAll("[data-filter]").forEach((b) => b.classList.toggle("active", b === btn));
      render();
    };
  });
  root.querySelectorAll("[data-chart]").forEach((btn) => {
    btn.onclick = () => {
      store.chartMode = btn.dataset.chart;
      root.querySelectorAll("[data-chart]").forEach((b) => b.classList.toggle("active", b === btn));
      render();
    };
  });

  function render() {
    const st = store.state || {};
    const status = st.status || "idle";
    const enabled = st.enabled !== false;

    elDot.className = `mp-dot ${status}`;
    elStatus.className = `mp-status-pill ${status}`;
    elStatus.textContent = enabled ? status.toUpperCase() : "PAUSED";
    elToggle.textContent = enabled ? "On" : "Paused";
    elToggle.classList.toggle("active", enabled);

    const nodesTotal = st.prompt_node_count || 0;
    const nodesDone = st.completed_node_count || 0;
    elProgress.textContent = nodesTotal > 0 ? `${nodesDone}/${nodesTotal} nodes · ${fmtMs(st.elapsed_ms)}` : fmtMs(st.elapsed_ms);

    const stages = Array.isArray(st.stages) ? st.stages : Object.keys(STAGE_LABELS).map((id) => ({ id, state: "idle", total_ms: 0 }));
    elPipeline.innerHTML = stages
      .map(
        (s) => `
      <div class="mp-stage ${esc(s.state)}" title="${esc(s.last_node || STAGE_LABELS[s.id] || s.id)}">
        <div class="mp-stage-name">${esc(STAGE_LABELS[s.id] || s.id)}</div>
        <div class="mp-stage-ms">${s.total_ms > 0 ? fmtMs(s.total_ms) : "—"}</div>
      </div>`
      )
      .join("");

    const v = st.vram || {};
    const pct = v.total_mb > 0 ? Math.min(100, Math.round((v.used_mb / v.total_mb) * 100)) : 0;
    elVramFill.style.width = `${pct}%`;
    elVramTxt.textContent = v.total_mb > 0 ? `${fmtGb(v.used_mb)} / ${fmtGb(v.total_mb)} GB (${pct}%)` : "—";

    const sample = st.active_sample || {};
    elWrapper.textContent = sample.wrapper_name ? `wrapper: ${sample.wrapper_name.split(".").pop()}` : sample.model_class || "";
    elSvgWrap.innerHTML = buildCallFlowSvg(st.call_flow, sample);

    const lastStep = store.steps.length ? store.steps[store.steps.length - 1] : null;
    elMeta.innerHTML = `
      <div class="mp-stat"><div class="mp-stat-k">Sampler</div><div class="mp-stat-v">${esc(sample.sampler || "—")}</div></div>
      <div class="mp-stat"><div class="mp-stat-k">CFG / Sigma</div><div class="mp-stat-v">${sample.cfg != null ? `${sample.cfg}` : "—"} / ${sample.sigma != null ? Number(sample.sigma).toFixed(3) : "—"}</div></div>
      <div class="mp-stat"><div class="mp-stat-k">Last Step</div><div class="mp-stat-v">${lastStep ? fmtMs(lastStep.ms) : "—"}</div></div>
      <div class="mp-stat"><div class="mp-stat-k">Latent Shape</div><div class="mp-stat-v" title="${esc(sample.latent_shape || "")}">${esc(sample.latent_shape || "—")}</div></div>
      <div class="mp-stat"><div class="mp-stat-k">Dtype</div><div class="mp-stat-v">${esc(sample.dtype || "—")}</div></div>
      <div class="mp-stat"><div class="mp-stat-k">Δcfg / std</div><div class="mp-stat-v">${lastStep?.cfg_delta != null ? lastStep.cfg_delta : "—"} / ${lastStep?.x_std != null ? lastStep.x_std : "—"}</div></div>
    `;

    elStepBadge.textContent = `${sample.step || store.steps.length} / ${sample.total_steps || 0}`;
    drawSigmaChart(cvSigma, sample, store.steps);
    drawTimingChart(cvTime, store.steps);
    drawSteeringChart(cvSteer, store.steps, store.chartMode);

    const filtered = store.events
      .filter((e) => store.filter === "all" || e.category === store.filter)
      .slice(-60)
      .reverse();
    elEvents.innerHTML = filtered.length
      ? filtered
          .map(
            (ev) => `
      <div class="mp-ev">
        <div class="mp-ev-t">+${((ev.rel_ms || 0) / 1000).toFixed(2)}s</div>
        <div class="mp-ev-dot" style="background:${CAT_COLORS[ev.category] || "#94a3b8"}"></div>
        <div class="mp-ev-body">
          <div class="mp-ev-title">${esc(ev.title)}</div>
          ${ev.detail ? `<div class="mp-ev-detail">${esc(ev.detail)}</div>` : ""}
        </div>
      </div>`
          )
          .join("")
      : `<div style="color:#64748b;font-size:11px;padding:6px">Queue a workflow to see live model execution and sampling telemetry.</div>`;
  }

  const unsub = store.subscribe(render);
  const ro = new ResizeObserver(() => store.notify());
  ro.observe(root);
  render();

  return () => {
    unsub();
    ro.disconnect();
  };
}

function createTogglePill() {
  injectStyles();
  if (document.getElementById("mp-pill-toggle")) return;
  const pill = document.createElement("button");
  pill.id = "mp-pill-toggle";
  pill.className = "mp-pill-toggle";
  const dot = document.createElement("span");
  dot.className = "mp-dot";
  const lbl = document.createElement("span");
  lbl.textContent = "ModelPulse";
  pill.appendChild(dot);
  pill.appendChild(lbl);
  pill.onclick = () => openFloatingHud();
  document.body.appendChild(pill);

  store.subscribe(() => {
    const st = store.state || {};
    const status = st.status || "idle";
    dot.className = `mp-dot ${status}`;
    if (status === "sampling") {
      const s = st.active_sample || {};
      lbl.textContent = `Sampling ${s.step || 0}/${s.total_steps || 0}${s.sigma != null ? ` · σ=${Number(s.sigma).toFixed(2)}` : ""}`;
    } else if (status === "running") {
      lbl.textContent = st.current_node_class ? st.current_node_class.slice(0, 22) : "Running…";
    } else if (status === "error") {
      lbl.textContent = "ModelPulse · Error";
    } else {
      lbl.textContent = "ModelPulse";
    }
  });
}

app.registerExtension({
  name: "ComfyUI.ModelPulse",
  setup() {
    loadSnapshot();
    api.addEventListener("modelpulse.event", (ev) => {
      store.applyMessage(ev?.detail);
    });

    try {
      if (typeof app.extensionManager?.registerSidebarTab === "function") {
        let destroyPanel = null;
        app.extensionManager.registerSidebarTab({
          id: "modelpulse-live",
          icon: "pi pi-bolt",
          title: "ModelPulse",
          tooltip: "Live execution & sampling visualizer",
          type: "custom",
          render: (el) => {
            destroyPanel?.();
            destroyPanel = mountPanel(el);
          },
          destroy: () => {
            destroyPanel?.();
            destroyPanel = null;
          },
        });
      }
    } catch (e) {
      console.warn("[ModelPulse] registerSidebarTab unavailable:", e);
    }

    createTogglePill();
  },
});
