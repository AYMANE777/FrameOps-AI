import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch


class CheckpointTests(unittest.TestCase):
    def test_rollover_keeps_previous_state_and_exact_task(self):
        script = Path(__file__).resolve().parents[1] / "scripts/checkpoint.py"
        spec = importlib.util.spec_from_file_location("checkpoint", script)
        tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(tool)
        with tempfile.TemporaryDirectory() as td:
            tool.ROOT = root = Path(td)
            state = root / "PROJECT_STATE.md"
            state.write_text("# Original checkpoint")
            tasks = root / "TASKS.md"
            tasks.write_text("- [ ] Render\n- [ ] Render twice\n")
            for message in ("first", "second"):
                with patch("sys.argv", ["checkpoint", "--summary", message, "--complete", "Render"]):
                    tool.main()
            history = (root / "history/PROJECT_STATE.md").read_text()
            self.assertIn("Original checkpoint", history)
            self.assertIn("first", history)
            self.assertNotIn("first", state.read_text())
            self.assertIn("second", state.read_text())
            self.assertEqual(tasks.read_text(), "- [ ] Render twice\n")
            self.assertEqual((root / "history/TASKS.md").read_text(), "- [x] Render\n")
