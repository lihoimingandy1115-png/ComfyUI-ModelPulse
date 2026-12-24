<div align="center">
  <img src="assets/banner.jpg" alt="ComfyUI-ModelPulse Banner" width="100%" />

  <h1>ComfyUI-ModelPulse</h1>
  <p><strong>Live visual execution, call-flow, and sampling telemetry for ComfyUI.</strong></p>

  <p>
    <img alt="Version" src="https://img.shields.io/badge/version-0.1.0-8b5cf6?style=flat-square" />
    <img alt="Dependencies" src="https://img.shields.io/badge/pip%20deps-zero-34d399?style=flat-square" />
    <img alt="ComfyUI" src="https://img.shields.io/badge/ComfyUI-custom%20node-38bdf8?style=flat-square" />
    <img alt="License" src="https://img.shields.io/badge/license-MIT-94a3b8?style=flat-square" />
  </p>
</div>

Watch **what ComfyUI is actually doing inside the model** while your workflow runs — from model loading and conditioning through every denoiser step, CFG branch, and latent update — right inside a sleek sidebar tab or draggable floating HUD.

<p align="center">
  <img src="assets/features.jpg" alt="ComfyUI-ModelPulse Features" width="100%" />
</p>

---

## Features

- **Workflow Pipeline Strip** — Live stage tracker across `Load → Encode → Prep → Cond → Sample → Decode → Save` with active pulse, per-stage duration, completed node progress, and a live VRAM usage bar.
- **Animated Model Call-Flow Graph** — Real-time SVG call diagram showing how ComfyUI's runtime triggers the model:
  - `Executor → Active Node → load_models_gpu`
  - `CFGGuider.sample → sampling_function → calc_cond_batch`
  - Parallel branch indicators for `cond`, `uncond` (automatically dimmed when `cfg == 1.0`), `ControlNet`, and `Ctx Window`
  - Displays call counts, per-call latency, and active `model_function_wrapper` badges
- **HiDPI Sampling Telemetry Charts**
  - **Sigma / Noise Schedule** curve with live playhead showing current denoising progress
  - **Step Latency (ms)** bar chart highlighting slow steps or stalls
  - **CFG Steering & Latent Energy** (`Δcfg = rms(cond - uncond)` and latent `std`, toggleable to `cos(cond, uncond)`)
- **Filterable Live Trace** — Filter events by `All`, `Sample`, `Model`, `Nodes`, or `Errors` with relative timestamps and instant `On / Paused` + `Clear` controls.
- **Sidebar Tab + Floating HUD** — Docked **ModelPulse** tab in ComfyUI's sidebar, plus a subtle bottom-right status pill that opens a draggable, resizable floating HUD right over your graph.
- **Optional `ModelPulse Tap` Node** — Zero-overhead passthrough node (`utils/modelpulse`) to mark checkpoints inside any workflow and log tensor/latent shapes.
- **Zero External Dependencies** — Pure Python stdlib + PyTorch + ComfyUI's built-in WebSocket and PromptServer. No `pip install` needed.

---

## Installation

Clone into your ComfyUI `custom_nodes` directory and restart ComfyUI:

```bash
cd ComfyUI/custom_nodes
git clone https://github.com/lihoimingandy1115-png/ComfyUI-ModelPulse.git
```

Then restart ComfyUI and refresh your browser tab.

---

## Usage

1. Open the **ModelPulse** tab (⚡) in the left sidebar — or click the **ModelPulse** pill at the bottom-right to open the floating HUD.
2. Queue any image, video, or inpainting workflow.
3. Watch the pipeline stages, call-flow diagram, sigma curve, step timings, and CFG steering update live.
4. *(Optional)* Insert a **ModelPulse Tap** node (`utils/modelpulse`) anywhere in your graph to log tensor/latent shapes at that point.

### Controls

| Control | Description |
| --- | --- |
| **On / Paused** | Temporarily pause telemetry collection with zero overhead |
| **Clear** | Reset the current timeline, charts, and event buffer |
| **HUD** | Pop out a draggable, resizable floating window over your canvas |
| **Δcfg / std ↔ cos(c,u)** | Toggle steering chart between CFG delta/latent energy and `cond`/`uncond` cosine similarity |

---

## How It Works

```
PromptServer.send_sync ─┐
prompt_queue.put ───────┼─► PulseState (thread-safe ring buffer) ─► WebSocket: modelpulse.event ─► Sidebar / Floating HUD
load_models_gpu ────────┤
CFGGuider.sample ───────┤
calc_cond_batch ────────┤
sampling_function ──────┘
```

All hooks are **non-invasive and fault-isolated**:
- Every hook wraps execution in `try/except` and never modifies return values or breaks a render.
- Handles `NestedTensor` (e.g., audio+video latents) and `cfg == 1.0` workflows cleanly.
- Large latent tensors are strided to at most 65,536 elements for scalar stats under `torch.no_grad()` so overhead stays negligible.
- Zero changes to ComfyUI core files or other custom nodes.

### HTTP Endpoints

| Endpoint | Method | Description |
| --- | --- | --- |
| `/modelpulse/snapshot` | `GET` | Full snapshot (state, stages, call flow, steps, events, VRAM) |
| `/modelpulse/status` | `GET` | Compact live status payload |
| `/modelpulse/toggle` | `POST` | Enable/disable telemetry (`{"enabled": true\|false}`) |
| `/modelpulse/clear` | `POST` | Clear the current trace buffer |

---

## Development & Tests

```bash
python custom_nodes/ComfyUI-ModelPulse/tests/test_modelpulse.py -v
node --check custom_nodes/ComfyUI-ModelPulse/web/modelpulse.js
```

---

## License

[MIT](LICENSE)
