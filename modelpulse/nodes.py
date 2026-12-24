"""Optional passthrough node for inspecting ModelPulse right inside a graph."""

from __future__ import annotations

from .state import STATE


class ModelPulseTap:
    """Zero-overhead passthrough node that tags a point in the workflow."""

    @classmethod
    def INPUT_TYPES(cls):
        return {
            "required": {
                "value": ("*",),
                "label": ("STRING", {"default": "checkpoint"}),
            }
        }

    RETURN_TYPES = ("*",)
    RETURN_NAMES = ("value",)
    FUNCTION = "tap"
    CATEGORY = "utils/modelpulse"

    def tap(self, value, label="checkpoint"):
        try:
            shape = None
            if hasattr(value, "shape"):
                shape = str(tuple(value.shape))
            elif isinstance(value, dict) and "samples" in value and hasattr(value["samples"], "shape"):
                shape = f"LATENT {tuple(value['samples'].shape)}"
            elif isinstance(value, (list, tuple)):
                shape = f"{type(value).__name__}[{len(value)}]"
            detail = f"{label}: {shape or type(value).__name__}"
            with STATE._lock:
                ev = STATE._push_event_locked("info", f"Tap · {label}", detail)
            STATE._emit({"kind": "event", "event": ev, "state": STATE.snapshot()})
        except Exception:
            pass
        return (value,)


NODE_CLASS_MAPPINGS = {
    "ModelPulseTap": ModelPulseTap,
}

NODE_DISPLAY_NAME_MAPPINGS = {
    "ModelPulseTap": "ModelPulse Tap",
}
