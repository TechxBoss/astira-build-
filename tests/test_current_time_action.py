import unittest
from datetime import datetime

from actions.current_time import TOOL, get_current_time


class CurrentTimeActionTests(unittest.TestCase):
    def test_reads_current_local_time_with_timezone(self) -> None:
        before = datetime.now().astimezone()
        result = get_current_time({})
        after = datetime.now().astimezone()

        readable_time = result.partition("Read from the computer clock now: ")[2]
        readable_time = readable_time.partition(" (")[0]
        reported = datetime.strptime(
            readable_time, "%A, %B %d, %Y at %I:%M:%S %p"
        ).replace(tzinfo=before.tzinfo)
        self.assertGreaterEqual(reported.timestamp(), before.timestamp() - 1)
        self.assertLessEqual(reported.timestamp(), after.timestamp() + 1)
        self.assertIn("Read from the computer clock now:", result)
        self.assertRegex(result, r"\bat \d{2}:\d{2}:\d{2} (?:AM|PM) \(")
        self.assertNotIn("ISO 8601:", result)

    def test_tool_is_available_without_arguments(self) -> None:
        self.assertEqual(TOOL["name"], "get_current_time")
        self.assertEqual(TOOL["parameters"]["type"], "OBJECT")
        self.assertEqual(TOOL["parameters"]["properties"], {})
        self.assertIn("session-start timestamp", TOOL["description"])


if __name__ == "__main__":
    unittest.main()
