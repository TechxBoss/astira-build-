import unittest

from core.viseme import VisemeStream


class VisemeStreamTests(unittest.TestCase):
    def test_expired_transcript_closure_returns_to_audio_shape(self) -> None:
        stream = VisemeStream()
        stream.feed_text("m")

        frames = stream.frames([(0.8, 0.9, 0.3)] * 30, hop=0.02)

        self.assertTrue(any(0.1 < frame[1] < 0.4 for frame in frames))
        self.assertAlmostEqual(frames[-1][1], 0.9)


if __name__ == "__main__":
    unittest.main()
