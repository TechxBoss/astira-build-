import asyncio
import unittest
from types import SimpleNamespace

import main


class FakeSession:
    def __init__(self) -> None:
        self.closed = False

    async def __aenter__(self):
        return self

    async def __aexit__(self, *_) -> None:
        self.closed = True

    async def receive(self):
        yield SimpleNamespace(
            session_resumption_update=SimpleNamespace(
                resumable=True, new_handle="latest-handle"),
            go_away=SimpleNamespace(time_left="20s"),
        )


class FakeUI:
    def __init__(self) -> None:
        self.messages = []

    def write_log(self, message: str) -> None:
        self.messages.append(message)


class LiveSessionTests(unittest.TestCase):
    def test_go_away_closes_session_and_requests_context_preserving_reconnect(self) -> None:
        live = object.__new__(main.JarvisLive)
        session = FakeSession()
        live.session = session
        live.ui = FakeUI()
        live._resume_handle = None
        live._clear_stall = lambda: None

        async def run_receive_task():
            try:
                async with session:
                    async with asyncio.TaskGroup() as tasks:
                        tasks.create_task(live._receive_audio())
            except BaseException as error:
                return error
            return None

        error = asyncio.run(run_receive_task())

        self.assertTrue(session.closed)
        self.assertEqual(live._resume_handle, "latest-handle")
        self.assertTrue(main._is_reconnect_signal(error))
        self.assertTrue(main._keep_context_of(error))
        self.assertIn("preserving the conversation", live.ui.messages[0])


if __name__ == "__main__":
    unittest.main()
