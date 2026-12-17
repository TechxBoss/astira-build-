import unittest
from datetime import datetime

from actions.current_time import TOOL, get_current_time


class CurrentTimeActionTests(unittest.TestCase):
    def test_reads_current_local_time_with_timezone(self) -> None:
        before = datetime.now().astimezone().timestamp()
        result = get_current_time({})
        after = datetime.now().astimezone().timestamp()

        timestamp = result.partition("ISO 8601: ")[2].rstrip(".")
        self.assertTrue(timestamp)
        reported = datetime.fromisoformat(timestamp)
        self.assertIsNotNone(reported.tzinfo)
        self.assertGreaterEqual(reported.timestamp(), before - 1)
        self.assertLessEqual(reported.timestamp(), after + 1)
        self.assertIn("Read from the computer clock now:", result)
        self.assertRegex(result, r"\bat \d{2}:\d{2}:\d{2} (?:AM|PM) \(")

    def test_tool_is_available_without_arguments(self) -> None:
        self.assertEqual(TOOL["name"], "get_current_time")
        self.assertEqual(TOOL["parameters"]["type"], "OBJECT")
        self.assertEqual(TOOL["parameters"]["properties"], {})
        self.assertIn("session-start timestamp", TOOL["description"])


if __name__ == "__main__":
    unittest.main()
