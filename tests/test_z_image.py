import json
from pathlib import Path
import unittest

from content_system.providers import image_workflow_path


class ZImageWorkflowTests(unittest.TestCase):
    def test_bundled_text_workflow_uses_local_weights(self):
        graph = json.loads(image_workflow_path("z-image").read_text(encoding="utf-8"))
        self.assertEqual(graph["1"]["inputs"]["unet_name"], "z_image_turbo_nvfp4.safetensors")
        self.assertEqual(graph["2"]["inputs"]["clip_name"], "qwen_3_4b_fp4_mixed.safetensors")
        self.assertEqual(graph["3"]["inputs"]["vae_name"], "ae.safetensors")
        self.assertEqual(graph["4"]["inputs"]["text"], "{{PROMPT}}")
        self.assertEqual(graph["7"]["inputs"]["width"] * 16, graph["7"]["inputs"]["height"] * 9)

    def test_custom_workflow_path_is_preserved(self):
        self.assertEqual(image_workflow_path("custom.json"), Path("custom.json"))
