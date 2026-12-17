import sys
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from core import audio_devices


class AudioDeviceVolumeTests(unittest.TestCase):
    def test_set_output_volume_initializes_com_on_worker_thread(self) -> None:
        com_state = threading.local()
        value_seen = []
        lifecycle = []

        def co_initialize() -> None:
            com_state.initialized = True
            lifecycle.append("initialize")

        def co_uninitialize() -> None:
            com_state.initialized = False
            lifecycle.append("uninitialize")

        class Endpoint:
            def SetMasterVolumeLevelScalar(self, value, _context) -> None:
                self.assert_initialized = getattr(com_state, "initialized", False)
                self.context = _context
                value_seen.append(value)

        endpoint = Endpoint()
        result = []
        fake_comtypes = SimpleNamespace(
            CoInitialize=co_initialize,
            CoUninitialize=co_uninitialize,
        )

        def set_volume() -> None:
            result.append(audio_devices.set_output_volume(35, "Speakers"))

        with patch.object(audio_devices, "_platform_is", return_value="Windows"), \
             patch.object(audio_devices, "_endpoint_for", return_value=endpoint), \
             patch.dict(sys.modules, {"comtypes": fake_comtypes}):
            worker = threading.Thread(target=set_volume)
            worker.start()
            worker.join()

        self.assertEqual(result, [True])
        self.assertEqual(value_seen, [0.35])
        self.assertTrue(endpoint.assert_initialized)
        self.assertIsNone(endpoint.context)
        self.assertEqual(lifecycle, ["initialize", "uninitialize"])


if __name__ == "__main__":
    unittest.main()
