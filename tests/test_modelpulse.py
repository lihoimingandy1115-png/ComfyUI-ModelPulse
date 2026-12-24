"""Unit tests for ComfyUI-ModelPulse (CPU/no-GPU safe)."""

from __future__ import annotations

import os
import sys
import unittest

os.environ.setdefault("CUDA_VISIBLE_DEVICES", "")

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from modelpulse.state import PulseState, classify_stage  # noqa: E402
from modelpulse import hooks  # noqa: E402


class TestClassifyStage(unittest.TestCase):
    def test_common_nodes(self):
        self.assertEqual(classify_stage("CheckpointLoaderSimple"), "load")
        self.assertEqual(classify_stage("RemoteVAELoader"), "load")
        self.assertEqual(classify_stage("DualPCModelSpec"), "load")
        self.assertEqual(classify_stage("RemoteCLIPLoader"), "encode")
        self.assertEqual(classify_stage("CLIPTextEncode"), "encode")
        self.assertEqual(classify_stage("VAEEncode"), "prep")
        self.assertEqual(classify_stage("RebatchImages"), "prep")
        self.assertEqual(classify_stage("DualPCContextWindowPatch"), "condition")
        self.assertEqual(classify_stage("ControlNetApplyAdvanced"), "condition")
        self.assertEqual(classify_stage("KSampler"), "sample")
        self.assertEqual(classify_stage("DualPCSamplerCustomList"), "sample")
        self.assertEqual(classify_stage("VAEDecodeTiled"), "decode")
        self.assertEqual(classify_stage("VHS_VideoCombine"), "save")
        self.assertEqual(classify_stage("SaveImage"), "save")


class TestPulseState(unittest.TestCase):
    def test_full_lifecycle(self):
        emitted = []
        st = PulseState()
        st.set_emitter(emitted.append)
        st.set_prompt_graph({
            "1": {"class_type": "UNETLoader", "_meta": {"title": "Load UNET"}},
            "2": {"class_type": "KSampler", "_meta": {"title": "Sample"}},
            "3": {"class_type": "VAEDecodeTiled", "_meta": {"title": "Decode"}},
        })
        st.on_execution_start("prompt-12345678")
        st.on_executing("1")
        st.on_model_load(["MiniMaxH3"], 420.5, 4096.0)
        st.on_executing("2")
        st.on_sample_start({
            "total_steps": 4,
            "sigmas": [1.0, 0.75, 0.5, 0.25, 0.0],
            "cfg": 3.5,
            "sampler": "KSAMPLER",
            "latent_shape": "(1, 16, 64, 64)",
            "dtype": "bfloat16",
            "device": "cuda:0",
            "has_controlnet": True,
            "has_context_windows": True,
        })
        st.on_sampling_step({
            "sigma": 1.0,
            "cfg": 3.5,
            "ms": 310.2,
            "cond_active": True,
            "uncond_active": True,
            "cfg_delta": 0.412,
            "cos_sim": 0.781,
            "x_std": 0.998,
        })
        st.on_sample_end(1250.0)
        st.on_executing("3")
        st.on_executing(None)

        snap = st.snapshot()
        self.assertEqual(snap["status"], "done")
        self.assertEqual(snap["completed_node_count"], 3)
        self.assertEqual(len(snap["steps"]), 1)
        self.assertEqual(snap["steps"][0]["cfg_delta"], 0.412)
        self.assertEqual(snap["call_flow"]["model_load"]["calls"], 1)
        self.assertEqual(snap["call_flow"]["cfg_guider"]["calls"], 1)
        self.assertTrue(len(emitted) >= 5)

    def test_clear_and_toggle(self):
        st = PulseState()
        st.on_execution_start("abc")
        st.on_executing("1")
        self.assertEqual(st.snapshot()["status"], "running")
        cleared = st.clear()
        self.assertEqual(cleared["status"], "idle")
        self.assertEqual(len(cleared["events"]), 0)
        res = st.set_enabled(False)
        self.assertFalse(res["enabled"])
        st.on_execution_start("ignored")
        self.assertEqual(st.snapshot()["status"], "idle")

    def test_hook_helpers_safe_on_none(self):
        self.assertEqual(hooks._tensor_stats(None), {})
        self.assertEqual(hooks._pair_stats(None, None), {})
        self.assertEqual(hooks._describe_shape(None), "None")
        self.assertIsNone(hooks._extract_sigma(None))
        flags = hooks._detect_model_options({})
        self.assertFalse(flags["has_wrapper"])
        self.assertFalse(flags["has_context_windows"])


if __name__ == "__main__":
    unittest.main()
