import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

from core.action_loader import discover_actions


class FrozenActionLoaderTests(unittest.TestCase):
    def test_loads_packaged_actions_from_manifest(self) -> None:
        module_name = "actions.packaged_test_action"
        module = types.ModuleType(module_name)
        module.TOOL = {
            "name": "packaged_test_action",
            "description": "Test action from the frozen manifest.",
            "parameters": {"type": "OBJECT", "properties": {}},
            "handler": lambda parameters: "loaded",
        }
        sys.modules[module_name] = module
        try:
            with tempfile.TemporaryDirectory() as temp:
                root = Path(temp)
                manifest = root / "actions.json"
                manifest.write_text(json.dumps(["packaged_test_action"]), encoding="utf-8")
                actions_dir = root / "actions"

                with mock.patch.object(sys, "frozen", True, create=True), \
                        mock.patch("core.action_loader.resource", return_value=manifest):
                    registry = discover_actions(actions_dir, logger=lambda _message: None)

                self.assertEqual(registry.run("packaged_test_action", {}), "loaded")
                self.assertFalse(actions_dir.exists())
        finally:
            sys.modules.pop(module_name, None)

    def test_missing_manifest_is_reported(self) -> None:
        logs: list[str] = []
        with tempfile.TemporaryDirectory() as temp:
            missing = Path(temp) / "missing-actions.json"
            with mock.patch.object(sys, "frozen", True, create=True), \
                    mock.patch("core.action_loader.resource", return_value=missing):
                registry = discover_actions(Path(temp) / "actions", logger=logs.append)

        self.assertFalse(registry.names())
        self.assertTrue(any("manifest could not be loaded" in message for message in logs))


if __name__ == "__main__":
    unittest.main()
