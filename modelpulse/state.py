"""Thread-safe state store, phase classifier, and snapshot builder for ModelPulse."""

from __future__ import annotations

import collections
import threading
import time
from typing import Any, Callable

STAGES = ("load", "encode", "prep", "condition", "sample", "decode", "save")

_STAGE_RULES: list[tuple[str, tuple[str, ...]]] = [
    ("sample", (
        "ksampler", "samplercustom", "sampler", "dualpcsampler", "guider",
        "basicguider", "cfgguider", "samplerselect", "splitssigmas", "sigmas",
    )),
    ("decode", (
        "vaedecode", "decode", "tileddecode",
    )),
    ("save", (
        "saveimage", "previewimage", "videocombine", "save", "export", "vhs_",
    )),
    ("condition", (
        "controlnet", "contextwindow", "dualpc", "ipadapter", "conditioning",
        "stylemodel", "gligen", "lora", "sageattention", "lowvramattention",
        "patch", "hooks", "guidance",
    )),
    ("encode", (
        "cliptextencode", "clipencode", "textencode", "remoteclip", "clipvision",
        "qwen", "t5", "florence", "ollama", "whisper", "encode",
    )),
    ("load", (
        "loader", "loadmodel", "checkpoint", "unetloader", "vaeloader",
        "remotevae", "dualpcmodelspec", "cliploader", "loraloader", "modelpatch",
    )),
    ("prep", (
        "emptylatent", "vaeencode", "loadimage", "loadvideo", "rebatch", "mask",
        "sam3", "segmentation", "resize", "upscale", "crop", "stitch", "batch",
        "image", "latent", "video", "noise",
    )),
]


def classify_stage(class_type: str | None) -> str:
    """Classify a ComfyUI node class_type into a high-level workflow stage."""
    if not class_type:
        return "prep"
    name = class_type.lower().replace(" ", "")
    # Exact/high-priority overrides first
    if "remotevae" in name or "vaeloader" in name:
        return "load"
    if "vaedecode" in name:
        return "decode"
    if "vaeencode" in name:
        return "prep"
    if "dualpcmodelspec" in name:
        return "load"
    if "dualpcsampler" in name:
        return "sample"
    if "dualpc" in name:
        return "condition"
    for stage, keywords in _STAGE_RULES:
        for kw in keywords:
            if kw in name:
                return stage
    return "prep"


def _now_ms() -> int:
    return int(time.time() * 1000)


def _new_stages_map() -> dict[str, dict[str, Any]]:
    return {
        s: {
            "id": s,
            "state": "idle",  # idle | active | done | error
            "total_ms": 0.0,
            "count": 0,
            "last_node": None,
            "last_ts": None,
        }
        for s in STAGES
    }


def _new_call_flow() -> dict[str, dict[str, Any]]:
    nodes = (
        "executor",
        "node",
        "model_load",
        "cfg_guider",
        "sampling_fn",
        "calc_cond_batch",
        "cond_branch",
        "uncond_branch",
        "controlnet",
        "context_window",
        "cfg_combine",
        "denoiser_step",
    )
    return {
        n: {
            "id": n,
            "active": False,
            "calls": 0,
            "last_ms": 0.0,
            "avg_ms": 0.0,
            "last_ts": None,
            "detail": "",
        }
        for n in nodes
    }


class PulseState:
    """Central telemetry store for ComfyUI-ModelPulse."""

    def __init__(self, max_events: int = 240, max_steps: int = 300) -> None:
        self._lock = threading.RLock()
        self.enabled: bool = True
        self.max_events = max_events
        self.max_steps = max_steps
        self._emit_cb: Callable[[dict[str, Any]], None] | None = None
        self._reset_locked(keep_enabled=True)

    def set_emitter(self, cb: Callable[[dict[str, Any]], None] | None) -> None:
        with self._lock:
            self._emit_cb = cb

    def _reset_locked(self, keep_enabled: bool = True) -> None:
        if not keep_enabled:
            self.enabled = True
        self.run_id: str | None = None
        self.status: str = "idle"  # idle | running | sampling | done | error
        self.started_at: float | None = None
        self.finished_at: float | None = None
        self.current_node_id: str | None = None
        self.current_node_class: str | None = None
        self.current_node_stage: str | None = None
        self.current_node_started_at: float | None = None
        self.node_map: dict[str, dict[str, Any]] = {}  # id -> {class_type, title, stage}
        self.node_timings: list[dict[str, Any]] = []
        self.stages: dict[str, dict[str, Any]] = _new_stages_map()
        self.call_flow: dict[str, dict[str, Any]] = _new_call_flow()
        self.events: collections.deque[dict[str, Any]] = collections.deque(maxlen=self.max_events)
        self.steps: collections.deque[dict[str, Any]] = collections.deque(maxlen=self.max_steps)
        self.active_sample: dict[str, Any] = {
            "active": False,
            "step": 0,
            "total_steps": 0,
            "sigma": None,
            "sigmas": [],
            "cfg": None,
            "sampler": None,
            "latent_shape": None,
            "dtype": None,
            "device": None,
            "has_mask": False,
            "has_controlnet": False,
            "has_context_windows": False,
            "has_wrapper": False,
            "wrapper_name": None,
            "model_class": None,
            "seed": None,
            "started_at": None,
            "last_step_ms": None,
        }
        self.vram: dict[str, Any] = {
            "used_mb": 0.0,
            "free_mb": 0.0,
            "total_mb": 0.0,
            "torch_alloc_mb": 0.0,
            "torch_reserved_mb": 0.0,
            "device": "",
        }
        self.vram_history: collections.deque[dict[str, Any]] = collections.deque(maxlen=120)
        self.seq: int = 0
        self.last_error: str | None = None
        self.prompt_node_count: int = 0
        self.completed_node_count: int = 0

    def clear(self) -> dict[str, Any]:
        with self._lock:
            self._reset_locked(keep_enabled=True)
            snap = self._snapshot_locked()
        self._emit({"kind": "clear", "seq": snap["seq"], "ts": _now_ms()})
        return snap

    def set_enabled(self, enabled: bool) -> dict[str, Any]:
        with self._lock:
            self.enabled = bool(enabled)
            self.seq += 1
            payload = {"kind": "config", "enabled": self.enabled, "seq": self.seq, "ts": _now_ms()}
        self._emit(payload)
        return {"enabled": self.enabled}

    def set_prompt_graph(self, prompt_dict: dict[str, Any] | None) -> None:
        if not isinstance(prompt_dict, dict):
            return
        with self._lock:
            self.node_map = {}
            for nid, spec in prompt_dict.items():
                if isinstance(spec, dict):
                    ctype = str(spec.get("class_type") or "")
                    title = ""
                    meta = spec.get("_meta")
                    if isinstance(meta, dict):
                        title = str(meta.get("title") or "")
                    self.node_map[str(nid)] = {
                        "class_type": ctype,
                        "title": title or ctype,
                        "stage": classify_stage(ctype),
                    }
            self.prompt_node_count = len(self.node_map)

    def _emit(self, payload: dict[str, Any]) -> None:
        cb = self._emit_cb
        if cb is None:
            return
        try:
            cb(payload)
        except Exception:
            pass

    def _push_event_locked(self, category: str, title: str, detail: str = "", data: dict[str, Any] | None = None) -> dict[str, Any]:
        self.seq += 1
        ev = {
            "seq": self.seq,
            "ts": _now_ms(),
            "rel_ms": int((time.perf_counter() - self.started_at) * 1000) if self.started_at else 0,
            "category": category,  # run | node | sample | model | error | info
            "title": title,
            "detail": detail,
        }
        if data:
            ev["data"] = data
        self.events.append(ev)
        return ev

    def _touch_flow_locked(self, flow_id: str, active: bool | None = None, duration_ms: float | None = None, detail: str | None = None) -> None:
        node = self.call_flow.get(flow_id)
        if node is None:
            return
        if active is not None:
            node["active"] = active
        if duration_ms is not None:
            node["calls"] += 1
            node["last_ms"] = round(duration_ms, 2)
            prev = node["avg_ms"]
            n = node["calls"]
            node["avg_ms"] = round(prev + (duration_ms - prev) / min(n, 20), 2)
        node["last_ts"] = _now_ms()
        if detail is not None:
            node["detail"] = detail

    def _finish_current_node_locked(self, errored: bool = False) -> None:
        if self.current_node_id is None:
            return
        now = time.perf_counter()
        dur_ms = (now - self.current_node_started_at) * 1000.0 if self.current_node_started_at else 0.0
        stage_id = self.current_node_stage or "prep"
        st = self.stages.get(stage_id)
        if st:
            st["total_ms"] = round(st["total_ms"] + dur_ms, 2)
            st["count"] += 1
            st["state"] = "error" if errored else "done"
            st["last_ts"] = _now_ms()
        self.node_timings.append({
            "id": self.current_node_id,
            "class_type": self.current_node_class or self.current_node_id,
            "stage": stage_id,
            "ms": round(dur_ms, 1),
            "errored": errored,
        })
        if len(self.node_timings) > 120:
            self.node_timings = self.node_timings[-120:]
        self._touch_flow_locked("node", active=False, duration_ms=dur_ms, detail=self.current_node_class or "")
        self.completed_node_count += 1
        self.current_node_id = None
        self.current_node_class = None
        self.current_node_stage = None
        self.current_node_started_at = None

    def update_vram(self, vram_info: dict[str, Any]) -> None:
        with self._lock:
            self.vram = vram_info
            self.vram_history.append({
                "ts": _now_ms(),
                "used_mb": round(float(vram_info.get("used_mb", 0.0)), 1),
                "total_mb": round(float(vram_info.get("total_mb", 0.0)), 1),
                "torch_alloc_mb": round(float(vram_info.get("torch_alloc_mb", 0.0)), 1),
            })

    # ----- Lifecycle handlers -----

    def on_execution_start(self, prompt_id: str | None) -> None:
        if not self.enabled:
            return
        with self._lock:
            node_map = self.node_map
            self._reset_locked(keep_enabled=True)
            self.node_map = node_map
            self.prompt_node_count = len(node_map)
            self.run_id = str(prompt_id or _now_ms())
            self.status = "running"
            self.started_at = time.perf_counter()
            self._touch_flow_locked("executor", active=True, detail=f"prompt {self.run_id[:8]}")
            ev = self._push_event_locked("run", "Workflow started", f"Prompt {self.run_id[:8]} ({self.prompt_node_count} nodes)")
            snap = self._compact_status_locked()
        self._emit({"kind": "event", "event": ev, "state": snap})

    def on_executing(self, node_id: str | None) -> None:
        if not self.enabled:
            return
        with self._lock:
            self._finish_current_node_locked(errored=False)
            if node_id is None:
                self.status = "done"
                self.finished_at = time.perf_counter()
                self.active_sample["active"] = False
                self._touch_flow_locked("executor", active=False, detail="complete")
                elapsed = round((self.finished_at - self.started_at) * 1000.0, 1) if self.started_at else 0.0
                ev = self._push_event_locked("run", "Workflow finished", f"Completed in {elapsed / 1000.0:.2f}s")
                snap = self._compact_status_locked()
                self._emit({"kind": "event", "event": ev, "state": snap})
                return

            nid = str(node_id)
            meta = self.node_map.get(nid, {})
            ctype = meta.get("class_type") or f"Node {nid}"
            title = meta.get("title") or ctype
            stage_id = meta.get("stage") or classify_stage(ctype)

            self.current_node_id = nid
            self.current_node_class = ctype
            self.current_node_stage = stage_id
            self.current_node_started_at = time.perf_counter()
            if self.status != "sampling":
                self.status = "running"

            st = self.stages.get(stage_id)
            if st:
                st["state"] = "active"
                st["last_node"] = title
                st["last_ts"] = _now_ms()

            self._touch_flow_locked("node", active=True, detail=f"[{nid}] {title}")
            ev = self._push_event_locked("node", f"[{nid}] {title}", f"Stage: {stage_id}", {"node_id": nid, "class_type": ctype, "stage": stage_id})
            snap = self._compact_status_locked()
        self._emit({"kind": "event", "event": ev, "state": snap})

    def on_execution_error(self, node_id: str | None, node_type: str | None, message: str) -> None:
        if not self.enabled:
            return
        with self._lock:
            self._finish_current_node_locked(errored=True)
            self.status = "error"
            self.last_error = str(message)[:400]
            self.finished_at = time.perf_counter()
            self.active_sample["active"] = False
            self._touch_flow_locked("executor", active=False, detail="error")
            ev = self._push_event_locked(
                "error",
                f"Error in [{node_id}] {node_type or 'node'}",
                self.last_error,
            )
            snap = self._compact_status_locked()
        self._emit({"kind": "event", "event": ev, "state": snap})

    def on_execution_success(self) -> None:
        if not self.enabled:
            return
        with self._lock:
            self._finish_current_node_locked(errored=False)
            self.status = "done"
            self.finished_at = time.perf_counter()
            self.active_sample["active"] = False
            self._touch_flow_locked("executor", active=False, detail="done")
            snap = self._compact_status_locked()
        self._emit({"kind": "state", "state": snap})

    def on_model_load(self, models_summary: list[str], duration_ms: float, mem_req_mb: float) -> None:
        if not self.enabled:
            return
        with self._lock:
            label = ", ".join(models_summary[:3]) if models_summary else "model"
            if len(models_summary) > 3:
                label += f" (+{len(models_summary) - 3})"
            self._touch_flow_locked("model_load", active=False, duration_ms=duration_ms, detail=label)
            ev = self._push_event_locked(
                "model",
                f"Loaded to GPU: {label}",
                f"{duration_ms:.0f} ms · req {mem_req_mb:.0f} MB",
                {"models": models_summary, "ms": round(duration_ms, 1), "req_mb": round(mem_req_mb, 1)},
            )
            snap = self._compact_status_locked()
        self._emit({"kind": "event", "event": ev, "state": snap})

    def on_sample_start(self, info: dict[str, Any]) -> None:
        if not self.enabled:
            return
        with self._lock:
            self.status = "sampling"
            self.steps.clear()
            self.active_sample = {
                "active": True,
                "step": 0,
                "total_steps": int(info.get("total_steps") or 0),
                "sigma": info.get("sigmas", [None])[0] if info.get("sigmas") else None,
                "sigmas": info.get("sigmas") or [],
                "cfg": info.get("cfg"),
                "sampler": info.get("sampler"),
                "latent_shape": info.get("latent_shape"),
                "dtype": info.get("dtype"),
                "device": info.get("device"),
                "has_mask": bool(info.get("has_mask")),
                "has_controlnet": bool(info.get("has_controlnet")),
                "has_context_windows": bool(info.get("has_context_windows")),
                "has_wrapper": bool(info.get("has_wrapper")),
                "wrapper_name": info.get("wrapper_name"),
                "model_class": info.get("model_class"),
                "seed": info.get("seed"),
                "started_at": _now_ms(),
                "last_step_ms": None,
            }
            st = self.stages.get("sample")
            if st:
                st["state"] = "active"
            self._touch_flow_locked("cfg_guider", active=True, detail=f"{info.get('sampler')} · cfg={info.get('cfg')}")
            if info.get("has_controlnet"):
                self._touch_flow_locked("controlnet", active=True, detail="attached")
            if info.get("has_context_windows"):
                self._touch_flow_locked("context_window", active=True, detail="enabled")
            ev = self._push_event_locked(
                "sample",
                f"Sampling start ({info.get('total_steps')} steps)",
                f"{info.get('sampler')} · cfg={info.get('cfg')} · {info.get('latent_shape')} · {info.get('dtype')}",
                info,
            )
            snap = self._compact_status_locked()
        self._emit({"kind": "sample_start", "event": ev, "state": snap, "sample": dict(self.active_sample)})

    def on_sample_end(self, duration_ms: float) -> None:
        if not self.enabled:
            return
        with self._lock:
            self.active_sample["active"] = False
            if self.status == "sampling":
                self.status = "running"
            self._touch_flow_locked("cfg_guider", active=False, duration_ms=duration_ms)
            self._touch_flow_locked("sampling_fn", active=False)
            self._touch_flow_locked("calc_cond_batch", active=False)
            self._touch_flow_locked("cond_branch", active=False)
            self._touch_flow_locked("uncond_branch", active=False)
            self._touch_flow_locked("controlnet", active=False)
            self._touch_flow_locked("context_window", active=False)
            self._touch_flow_locked("cfg_combine", active=False)
            self._touch_flow_locked("denoiser_step", active=False)
            ev = self._push_event_locked(
                "sample",
                "Sampling complete",
                f"{len(self.steps)} evals in {duration_ms / 1000.0:.2f}s",
            )
            snap = self._compact_status_locked()
        self._emit({"kind": "sample_end", "event": ev, "state": snap})

    def on_flow_phase(self, flow_id: str, active: bool, duration_ms: float | None = None, detail: str | None = None) -> None:
        if not self.enabled:
            return
        with self._lock:
            self._touch_flow_locked(flow_id, active=active, duration_ms=duration_ms, detail=detail)

    def on_sampling_step(self, step_data: dict[str, Any]) -> None:
        if not self.enabled:
            return
        with self._lock:
            step_num = len(self.steps) + 1
            step_data["index"] = step_num
            step_data["ts"] = _now_ms()
            self.steps.append(step_data)
            self.active_sample["step"] = step_num
            self.active_sample["sigma"] = step_data.get("sigma")
            self.active_sample["last_step_ms"] = step_data.get("ms")
            if step_data.get("has_controlnet"):
                self._touch_flow_locked("controlnet", active=False, detail="active")
            if step_data.get("has_context_windows"):
                self._touch_flow_locked("context_window", active=False, detail="active")
            self._touch_flow_locked("sampling_fn", active=False, duration_ms=step_data.get("ms"))
            self._touch_flow_locked("cfg_combine", active=False, detail=f"cfg={step_data.get('cfg')}")
            self._touch_flow_locked("denoiser_step", active=False, duration_ms=step_data.get("ms"), detail=f"σ={step_data.get('sigma')}")
            if step_data.get("cond_active"):
                self._touch_flow_locked("cond_branch", active=False, detail="evaluated")
            if step_data.get("uncond_active"):
                self._touch_flow_locked("uncond_branch", active=False, detail="evaluated")

            cfg_delta = step_data.get("cfg_delta")
            detail_parts = [f"σ={step_data.get('sigma')}", f"{step_data.get('ms')} ms"]
            if cfg_delta is not None:
                detail_parts.append(f"Δcfg={cfg_delta}")
            if step_data.get("cos_sim") is not None:
                detail_parts.append(f"cos={step_data.get('cos_sim')}")
            ev = self._push_event_locked("sample", f"Step {step_num}", " · ".join(detail_parts))
            snap = self._compact_status_locked()
        self._emit({"kind": "step", "step": step_data, "event": ev, "state": snap})

    def _compact_status_locked(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "enabled": self.enabled,
            "status": self.status,
            "run_id": self.run_id,
            "elapsed_ms": round(((self.finished_at or time.perf_counter()) - self.started_at) * 1000.0, 1) if self.started_at else 0.0,
            "current_node_id": self.current_node_id,
            "current_node_class": self.current_node_class,
            "current_node_stage": self.current_node_stage,
            "prompt_node_count": self.prompt_node_count,
            "completed_node_count": self.completed_node_count,
            "stages": [dict(self.stages[s]) for s in STAGES],
            "call_flow": {k: dict(v) for k, v in self.call_flow.items()},
            "active_sample": dict(self.active_sample),
            "vram": dict(self.vram),
            "last_error": self.last_error,
        }

    def _snapshot_locked(self) -> dict[str, Any]:
        snap = self._compact_status_locked()
        snap["steps"] = list(self.steps)
        snap["events"] = list(self.events)
        snap["node_timings"] = list(self.node_timings)
        snap["vram_history"] = list(self.vram_history)
        return snap

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return self._snapshot_locked()


STATE = PulseState()
