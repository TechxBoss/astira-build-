import asyncio
import sys
import unittest
from unittest import mock

from dashboard.server import DashboardServer, _make_uvicorn_config


class DashboardServerStartupTests(unittest.TestCase):
    def _server(self, status_messages):
        dashboard = object.__new__(DashboardServer)
        dashboard._server_ready = False
        dashboard._startup_error = ""
        dashboard._status_callback = status_messages.append
        return dashboard

    def test_new_key_invalidates_previous_unexpired_keys(self) -> None:
        dashboard = object.__new__(DashboardServer)
        dashboard._pending_keys = {"OLDKEY00": float("inf")}

        key = dashboard.new_key()

        self.assertNotEqual(key, "OLDKEY00")
        self.assertEqual(set(dashboard._pending_keys), {key})

    def test_uvicorn_config_does_not_require_console_streams(self) -> None:
        async def app(scope, receive, send):
            return None

        with mock.patch.object(sys, "stdout", None), mock.patch.object(sys, "stderr", None):
            config = _make_uvicorn_config(app, host="127.0.0.1", port=0)

        self.assertIsNone(config.log_config)

    def test_preflight_error_is_reported_instead_of_lost(self) -> None:
        messages = []
        dashboard = self._server(messages)

        async def fail_before_binding(_dashboard):
            raise OSError("test preflight failure")

        with mock.patch.object(DashboardServer, "_serve", fail_before_binding):
            asyncio.run(dashboard.serve())

        self.assertFalse(dashboard._server_ready)
        self.assertIn("test preflight failure", dashboard._startup_error)
        self.assertEqual(messages, [f"ERR: {dashboard._startup_error}"])

    def test_startup_error_is_reported_and_server_stays_unready(self) -> None:
        messages = []
        dashboard = self._server(messages)

        class FailingServer:
            started = False

            async def serve(self):
                raise OSError("test bind failure")

        with mock.patch("dashboard.server.uvicorn.Server", return_value=FailingServer()):
            asyncio.run(dashboard._serve_uvicorn(object()))

        self.assertFalse(dashboard._server_ready)
        self.assertIn("failed to start", dashboard._startup_error)
        self.assertIn("test bind failure", dashboard._startup_error)
        self.assertEqual(messages, [f"ERR: {dashboard._startup_error}"])

    def test_ready_status_is_reported_only_after_server_starts(self) -> None:
        messages = []
        dashboard = self._server(messages)
        dashboard.get_url = lambda: "http://127.0.0.1:8000"

        class StartingServer:
            started = False

            async def serve(self):
                self.started = True
                await asyncio.sleep(0)

        with mock.patch("dashboard.server.uvicorn.Server", return_value=StartingServer()):
            asyncio.run(dashboard._serve_uvicorn(object()))

        self.assertEqual(
            messages,
            ["SYS: Phone dashboard ready at http://127.0.0.1:8000."],
        )
        self.assertFalse(dashboard._server_ready)


if __name__ == "__main__":
    unittest.main()
