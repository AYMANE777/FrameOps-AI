import tempfile
import unittest
from pathlib import Path

from content_system.animation import MODE, compile_plan, keeper_benchmark_plan, revise_animation
from content_system.store import Store
from content_system.webgl import verify_backend


class AnimationStudioTests(unittest.TestCase):
    def test_variable_length_and_prop_continuity(self):
        plan = keeper_benchmark_plan()
        plan["shots"].insert(1, dict(plan["shots"][0], action="observe", camera="medium"))
        shots = compile_plan(plan)["shots"]
        self.assertEqual(len(shots), 5)
        for previous, following in zip(shots, shots[1:]):
            self.assertEqual(previous["to"], following["from"])
        self.assertEqual(shots[2]["to"]["level"], 1)
        self.assertEqual(shots[-1]["from"]["level"], 1)

    def test_rejects_operation_at_a_distance_and_duplicate(self):
        plan = keeper_benchmark_plan()
        plan["shots"] = plan["shots"][1:]
        with self.assertRaises(ValueError):
            compile_plan(plan)
        plan = keeper_benchmark_plan()
        plan["shots"].insert(2, plan["shots"][1])
        with self.assertRaises(ValueError):
            compile_plan(plan)

    def test_rejects_script_and_external_asset_fields(self):
        plan = keeper_benchmark_plan()
        plan["shots"][0]["asset_url"] = "https://example.invalid/anything"
        with self.assertRaises(ValueError):
            compile_plan(plan)

    def test_revision_clears_approval_artifact_and_preserves_other_shots(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            store = Store(root/"test.sqlite")
            try:
                plan = keeper_benchmark_plan()
                jid = store.create("test revision", {"mode": MODE, "plan": plan})
                artifact = root/"cut.mp4"
                artifact.write_bytes(b"test file")
                for state in ("VERIFIED","SCRIPTED","STORYBOARDED","ASSETS_READY","RENDERED",
                              "QC_PASSED","AWAITING_APPROVAL"):
                    store.advance(jid,state,artifact=artifact if state=="RENDERED" else None)
                with self.assertRaises(ValueError):
                    revise_animation(store,jid,2,"arbitrary")
                self.assertEqual(store.get(jid)["state"],"AWAITING_APPROVAL")
                revise_animation(store,jid,2,"medium","surprise")
                job=store.get(jid)
                self.assertEqual(job["state"],"STORYBOARDED")
                self.assertIsNone(job["hash"])
                self.assertIsNone(job["artifact"])
                self.assertEqual(job["data"]["plan"]["shots"][0],plan["shots"][0])
                self.assertEqual(job["data"]["plan"]["shots"][1]["emotion"],"surprise")
            finally:
                store.close()

    def test_hardware_rejects_software_adapter(self):
        self.assertIn("RTX 4060",verify_backend("hardware","NVIDIA GeForce RTX 4060 D3D11"))
        with self.assertRaises(RuntimeError):
            verify_backend("hardware","ANGLE SwiftShader")
        with self.assertRaises(RuntimeError):
            verify_backend("hardware","")
