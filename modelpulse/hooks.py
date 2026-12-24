"""Non-invasive runtime hooks for ComfyUI-ModelPulse.

All hooks catch exceptions internally and never alter return values or break
workflow execution.
"""

from __future__ import annotations

import logging
import time
from typing import Any

from .state import STATE

logger = logging.getLogger("ModelPulse")

_INSTALLED = False


def _sample_vram() -> dict[str, Any]:
    info: dict[str, Any] = {
        "used_mb": 0.0,
        "free_mb": 0.0,
        "total_mb": 0.0,
        "torch_alloc_mb": 0.0,
        "torch_reserved_mb": 0.0,
        "device": "",
    }
    try:
        import torch
        import comfy.model_management as mm

        dev = mm.get_torch_device()
        info["device"] = str(dev)
        if torch.cuda.is_available() and getattr(dev, "type", "") == "cuda":
            free_b, total_b = torch.cuda.mem_get_info(dev)
            info["free_mb"] = round(free_b / (1024 * 1024), 1)
            info["total_mb"] = round(total_b / (1024 * 1024), 1)
            info["used_mb"] = round((total_b - free_b) / (1024 * 1024), 1)
            info["torch_alloc_mb"] = round(torch.cuda.memory_allocated(dev) / (1024 * 1024), 1)
            info["torch_reserved_mb"] = round(torch.cuda.memory_reserved(dev) / (1024 * 1024), 1)
    except Exception:
        pass
    return info


def _first_tensor(obj: Any) -> Any:
    """Return a plain torch.Tensor from a Tensor or ComfyUI NestedTensor."""
    if obj is None:
        return None
    if getattr(obj, "is_nested", False):
        try:
            parts = obj.unbind()
            return parts[0] if parts else None
        except Exception:
            return None
    return obj


def _tensor_stats(t: Any) -> dict[str, Any]:
    """Compute lightweight scalar stats without altering gradients/devices."""
    out: dict[str, Any] = {}
    tt = _first_tensor(t)
    if tt is None:
        return out
    try:
        import torch

        with torch.no_grad():
            f = tt.detach()
            if f.is_floating_point() or f.is_complex():
                # Sample at most 65,536 elements for near-zero overhead on huge video latents
                flat = f.reshape(-1)
                if flat.numel() > 65536:
                    step = max(1, flat.numel() // 65536)
                    flat = flat[::step]
                ff = flat.float()
                out["mean"] = round(float(ff.mean().item()), 4)
                out["std"] = round(float(ff.std().item()), 4)
                out["absmax"] = round(float(ff.abs().max().item()), 4)
                out["l2"] = round(float(ff.norm().item()), 3)
    except Exception:
        pass
    return out


def _pair_stats(cond_out: Any, uncond_out: Any) -> dict[str, Any]:
    """Compute CFG steering delta ||cond - uncond|| and cosine similarity."""
    out: dict[str, Any] = {}
    a = _first_tensor(cond_out)
    b = _first_tensor(uncond_out)
    if a is None or b is None:
        return out
    try:
        import torch

        with torch.no_grad():
            fa = a.detach().reshape(-1)
            fb = b.detach().reshape(-1)
            if fa.numel() != fb.numel() or fa.numel() == 0:
                return out
            if fa.numel() > 65536:
                step = max(1, fa.numel() // 65536)
                fa = fa[::step]
                fb = fb[::step]
            fa = fa.float()
            fb = fb.float()
            diff = fa - fb
            out["cfg_delta"] = round(float(diff.norm().item() / max(1.0, fa.numel() ** 0.5)), 4)
            na = float(fa.norm().item())
            nb = float(fb.norm().item())
            if na > 1e-8 and nb > 1e-8:
                out["cos_sim"] = round(float(torch.dot(fa, fb).item() / (na * nb)), 4)
    except Exception:
        pass
    return out


def _describe_shape(t: Any) -> str:
    if t is None:
        return "None"
    if getattr(t, "is_nested", False):
        try:
            parts = t.unbind()
            return "Nested[" + ", ".join(str(tuple(p.shape)) for p in parts[:3]) + "]"
        except Exception:
            return "Nested"
    try:
        return str(tuple(t.shape))
    except Exception:
        return type(t).__name__


def _detect_model_options(model_options: dict[str, Any] | None) -> dict[str, Any]:
    opts = model_options or {}
    wrapper = opts.get("model_function_wrapper")
    wrapper_name = None
    if wrapper is not None:
        wrapper_name = getattr(wrapper, "__qualname__", None) or getattr(wrapper, "__name__", None) or type(wrapper).__name__
    to = opts.get("transformer_options") or {}
    has_ctx = bool(opts.get("context_handler") or opts.get("context_options") or (isinstance(to, dict) and to.get("context_windows")))
    return {
        "has_wrapper": wrapper is not None,
        "wrapper_name": wrapper_name,
        "has_context_windows": has_ctx,
        "has_controlnet": bool(opts.get("control") or opts.get("controlnet")),
    }


def _cond_has_control(cond_list: Any) -> bool:
    if not isinstance(cond_list, (list, tuple)):
        return False
    for item in cond_list:
        if isinstance(item, dict) and item.get("control") is not None:
            return True
    return False


def _extract_sigma(timestep: Any) -> float | None:
    if timestep is None:
        return None
    try:
        if hasattr(timestep, "reshape"):
            return round(float(timestep.detach().reshape(-1)[0].item()), 5)
        return round(float(timestep), 5)
    except Exception:
        return None


def _patch_send_sync(prompt_server: Any) -> None:
    if getattr(prompt_server, "_modelpulse_send_patched", False):
        return
    orig_send_sync = prompt_server.send_sync

    def emitter(payload: dict[str, Any]) -> None:
        orig_send_sync("modelpulse.event", payload)

    STATE.set_emitter(emitter)

    def wrapped_send_sync(event: str, data: Any, sid: Any = None):
        if STATE.enabled and event != "modelpulse.event":
            try:
                if event == "execution_start":
                    pid = data.get("prompt_id") if isinstance(data, dict) else None
                    STATE.update_vram(_sample_vram())
                    STATE.on_execution_start(pid)
                elif event == "executing":
                    if isinstance(data, dict):
                        STATE.update_vram(_sample_vram())
                        STATE.on_executing(data.get("node"))
                elif event == "execution_error":
                    if isinstance(data, dict):
                        STATE.on_execution_error(
                            data.get("node_id"),
                            data.get("node_type"),
                            str(data.get("exception_message") or "Execution error"),
                        )
                elif event == "execution_success":
                    STATE.update_vram(_sample_vram())
                    STATE.on_execution_success()
            except Exception:
                pass
        return orig_send_sync(event, data, sid)

    prompt_server.send_sync = wrapped_send_sync
    prompt_server._modelpulse_send_patched = True


def _patch_prompt_queue(prompt_server: Any) -> None:
    """Capture node class_types when prompts are queued."""
    pq = getattr(prompt_server, "prompt_queue", None)
    if pq is None or getattr(pq, "_modelpulse_patched", False):
        return
    orig_put = pq.put

    def wrapped_put(item: Any):
        try:
            # item = (number, prompt_id, prompt_dict, extra_data, outputs_to_execute, ...)
            if isinstance(item, (tuple, list)) and len(item) >= 3 and isinstance(item[2], dict):
                STATE.set_prompt_graph(item[2])
        except Exception:
            pass
        return orig_put(item)

    pq.put = wrapped_put
    pq._modelpulse_patched = True


def _patch_model_management() -> None:
    import comfy.model_management as mm

    if getattr(mm, "_modelpulse_patched", False):
        return
    orig_load = mm.load_models_gpu

    def wrapped_load_models_gpu(models, memory_required=0, force_patch_weights=False, minimum_memory_required=None, force_full_load=False):
        if not STATE.enabled:
            return orig_load(models, memory_required, force_patch_weights, minimum_memory_required, force_full_load)
        t0 = time.perf_counter()
        try:
            STATE.on_flow_phase("model_load", True)
            return orig_load(models, memory_required, force_patch_weights, minimum_memory_required, force_full_load)
        finally:
            dt_ms = (time.perf_counter() - t0) * 1000.0
            try:
                names = []
                for m in models or []:
                    inner = getattr(m, "model", None) or m
                    names.append(type(inner).__name__)
                STATE.update_vram(_sample_vram())
                STATE.on_model_load(names, dt_ms, float(memory_required or 0) / (1024 * 1024))
            except Exception:
                pass

    mm.load_models_gpu = wrapped_load_models_gpu
    mm._modelpulse_patched = True


def _patch_samplers() -> None:
    import comfy.samplers as cs

    if getattr(cs, "_modelpulse_patched", False):
        return

    # 1) CFGGuider.sample
    orig_guider_sample = cs.CFGGuider.sample

    def wrapped_guider_sample(self, noise, latent_image, sampler, sigmas, denoise_mask=None, callback=None, disable_pbar=False, seed=None):
        if not STATE.enabled:
            return orig_guider_sample(self, noise, latent_image, sampler, sigmas, denoise_mask=denoise_mask, callback=callback, disable_pbar=disable_pbar, seed=seed)
        t0 = time.perf_counter()
        try:
            sigma_list: list[float] = []
            try:
                sigma_list = [round(float(v), 5) for v in sigmas.detach().cpu().reshape(-1).tolist()]
            except Exception:
                pass
            conds = getattr(self, "conds", {}) or {}
            pos = conds.get("positive") or []
            neg = conds.get("negative") or []
            mopts = getattr(self, "model_options", {}) or {}
            mflags = _detect_model_options(mopts)
            mp = getattr(self, "model_patcher", None)
            inner_model = getattr(mp, "model", None) if mp is not None else None
            first_l = _first_tensor(latent_image)
            info = {
                "total_steps": max(0, len(sigma_list) - 1),
                "sigmas": sigma_list,
                "cfg": round(float(getattr(self, "cfg", 1.0)), 3),
                "sampler": type(sampler).__name__,
                "latent_shape": _describe_shape(latent_image),
                "dtype": str(getattr(first_l, "dtype", "")).replace("torch.", ""),
                "device": str(getattr(first_l, "device", "")),
                "has_mask": denoise_mask is not None,
                "has_controlnet": mflags["has_controlnet"] or _cond_has_control(pos) or _cond_has_control(neg),
                "has_context_windows": mflags["has_context_windows"] or bool(getattr(inner_model, "context_handler", None)),
                "has_wrapper": mflags["has_wrapper"],
                "wrapper_name": mflags["wrapper_name"],
                "model_class": type(inner_model).__name__ if inner_model is not None else None,
                "seed": seed,
            }
            STATE.on_sample_start(info)
        except Exception:
            pass
        try:
            return orig_guider_sample(self, noise, latent_image, sampler, sigmas, denoise_mask=denoise_mask, callback=callback, disable_pbar=disable_pbar, seed=seed)
        finally:
            try:
                STATE.update_vram(_sample_vram())
                STATE.on_sample_end((time.perf_counter() - t0) * 1000.0)
            except Exception:
                pass

    cs.CFGGuider.sample = wrapped_guider_sample

    # 2) calc_cond_batch (capture cond vs uncond forward timing & steering)
    _last_batch_meta: dict[str, Any] = {}
    orig_calc_cond_batch = cs.calc_cond_batch

    def wrapped_calc_cond_batch(model, conds, x_in, timestep, model_options):
        if not STATE.enabled:
            return orig_calc_cond_batch(model, conds, x_in, timestep, model_options)
        t0 = time.perf_counter()
        try:
            has_cond = len(conds) > 0 and conds[0] is not None
            has_uncond = len(conds) > 1 and conds[1] is not None
            if has_cond:
                STATE.on_flow_phase("cond_branch", True)
            if has_uncond:
                STATE.on_flow_phase("uncond_branch", True)
            STATE.on_flow_phase("calc_cond_batch", True)
        except Exception:
            has_cond = False
            has_uncond = False

        out = orig_calc_cond_batch(model, conds, x_in, timestep, model_options)

        try:
            dt_ms = (time.perf_counter() - t0) * 1000.0
            STATE.on_flow_phase("calc_cond_batch", False, duration_ms=dt_ms)
            pstats: dict[str, Any] = {}
            if isinstance(out, (list, tuple)) and len(out) >= 2 and out[0] is not None and out[1] is not None:
                pstats = _pair_stats(out[0], out[1])
            _last_batch_meta.clear()
            _last_batch_meta.update({
                "batch_ms": round(dt_ms, 1),
                "cond_active": has_cond,
                "uncond_active": has_uncond,
                **pstats,
            })
        except Exception:
            pass
        return out

    cs.calc_cond_batch = wrapped_calc_cond_batch

    # 3) sampling_function (called once per denoiser evaluation step)
    orig_sampling_fn = cs.sampling_function

    def wrapped_sampling_fn(model, x, timestep, uncond, cond, cond_scale, model_options={}, seed=None):
        if not STATE.enabled:
            return orig_sampling_fn(model, x, timestep, uncond, cond, cond_scale, model_options=model_options, seed=seed)
        t0 = time.perf_counter()
        _last_batch_meta.clear()
        try:
            STATE.on_flow_phase("sampling_fn", True)
        except Exception:
            pass

        result = orig_sampling_fn(model, x, timestep, uncond, cond, cond_scale, model_options=model_options, seed=seed)

        try:
            dt_ms = (time.perf_counter() - t0) * 1000.0
            mflags = _detect_model_options(model_options)
            x_stats = _tensor_stats(x)
            out_stats = _tensor_stats(result)
            STATE.update_vram(_sample_vram())
            step_data: dict[str, Any] = {
                "sigma": _extract_sigma(timestep),
                "cfg": round(float(cond_scale), 3),
                "ms": round(dt_ms, 1),
                "batch_ms": _last_batch_meta.get("batch_ms"),
                "cond_active": _last_batch_meta.get("cond_active", cond is not None),
                "uncond_active": _last_batch_meta.get("uncond_active", uncond is not None),
                "cfg_delta": _last_batch_meta.get("cfg_delta"),
                "cos_sim": _last_batch_meta.get("cos_sim"),
                "x_std": x_stats.get("std"),
                "x_absmax": x_stats.get("absmax"),
                "x_mean": x_stats.get("mean"),
                "out_std": out_stats.get("std"),
                "has_controlnet": mflags["has_controlnet"] or _cond_has_control(cond) or _cond_has_control(uncond),
                "has_context_windows": mflags["has_context_windows"],
                "vram_used_mb": STATE.vram.get("used_mb", 0.0),
            }
            STATE.on_sampling_step(step_data)
        except Exception:
            pass
        return result

    cs.sampling_function = wrapped_sampling_fn
    cs._modelpulse_patched = True


def install_hooks(prompt_server: Any) -> bool:
    """Install all ModelPulse hooks once."""
    global _INSTALLED
    if _INSTALLED:
        return True
    try:
        _patch_send_sync(prompt_server)
        _patch_prompt_queue(prompt_server)
        _patch_model_management()
        _patch_samplers()
        _INSTALLED = True
        logger.info("[ModelPulse] Live execution & sampling hooks installed.")
        return True
    except Exception as exc:
        logger.warning("[ModelPulse] Hook install warning: %s", exc)
        return False
