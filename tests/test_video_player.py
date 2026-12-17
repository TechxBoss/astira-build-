import unittest
from pathlib import Path
import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from actions.video_player import (
    _cache_youtube_audio, _play_youtube, _resolve_youtube, _show_local,
    video_player,
)


class FakePlayer:
    def __init__(self, playing: bool) -> None:
        self.playing = playing
        self.muted = None
        self.video = None

    def video_is_playing(self) -> bool:
        return self.playing

    def set_video_muted(self, muted: bool) -> None:
        self.muted = muted

    def show_video(self, source: str, title: str, **kwargs) -> None:
        self.video = (source, title, kwargs)


class VideoPlayerTests(unittest.TestCase):
    def test_local_video_starts_with_sound_on(self) -> None:
        player = FakePlayer(playing=False)

        result = _show_local(player, Path("clip.mp4"))

        self.assertIn("sound=on", result)
        self.assertFalse(player.video[2]["muted"])

    def test_direct_video_url_starts_with_sound_on(self) -> None:
        player = FakePlayer(playing=False)

        result = video_player(
            {"source": "https://example.com/clip.mp4"}, player=player)

        self.assertIn("sound=on", result)
        self.assertFalse(player.video[2]["muted"])

    def test_youtube_stream_starts_with_sound_on(self) -> None:
        player = FakePlayer(playing=False)
        with patch("actions.video_player._resolve_youtube",
                   return_value=("video-url", "140", "title", "", "m4a",
                                 "youtube-url")), \
             patch("actions.video_player._cache_youtube_audio",
                   return_value="cached-audio.m4a") as cache, \
             patch("actions.video_player._still_wanted", return_value=True):
            _play_youtube(player, "query", 1)

        self.assertFalse(player.video[2]["muted"])
        self.assertEqual(player.video[2]["audio_source"], "cached-audio.m4a")
        cache.assert_called_once_with(
            "youtube-url", "140", "m4a", 1)

    def test_youtube_audio_is_cached_as_a_complete_local_file(self) -> None:
        class FakeYoutubeDL:
            options = None
            sources = None

            def __init__(self, options) -> None:
                self.options = options

            def __enter__(self):
                return self

            def __exit__(self, *exception_info) -> None:
                self.exception_info = exception_info
                return None

            def download(self, sources) -> int:
                self.__class__.options = self.options
                self.__class__.sources = sources
                Path(self.options["outtmpl"]).write_bytes(b"complete audio")
                return 0

        with patch.dict("sys.modules", {
            "yt_dlp": SimpleNamespace(YoutubeDL=FakeYoutubeDL),
        }), patch("actions.video_player._still_wanted", return_value=True):
            audio_path = _cache_youtube_audio(
                "https://youtube.com/watch?v=test", "140", "m4a", 1)

        try:
            path = Path(audio_path)
            self.assertEqual(path.read_bytes(), b"complete audio")
            self.assertTrue(path.name.startswith("jarvis-video-audio-"))
            self.assertEqual(path.suffix, ".m4a")
            self.assertEqual(FakeYoutubeDL.sources,
                             ["https://youtube.com/watch?v=test"])
            self.assertEqual(FakeYoutubeDL.options["format"], "140")
            self.assertTrue(FakeYoutubeDL.options["noprogress"])
        finally:
            Path(audio_path).unlink(missing_ok=True)

    def test_incomplete_youtube_audio_is_discarded(self) -> None:
        class FakeYoutubeDL:
            def __init__(self, options) -> None:
                self.options = options

            def __enter__(self):
                return self

            def __exit__(self, *exception_info) -> None:
                self.exception_info = exception_info
                return None

            def download(self, sources) -> int:
                self.sources = sources
                Path(self.options["outtmpl"]).write_bytes(b"partial")
                return 1

        real_named_temp_file = tempfile.NamedTemporaryFile

        with tempfile.TemporaryDirectory() as temp_dir:
            with patch("actions.video_player.tempfile.NamedTemporaryFile",
                       side_effect=lambda **kwargs: real_named_temp_file(
                           dir=temp_dir, **kwargs)), \
                 patch.dict("sys.modules", {
                     "yt_dlp": SimpleNamespace(YoutubeDL=FakeYoutubeDL),
                 }), \
                 patch("actions.video_player._still_wanted",
                       return_value=True):
                with self.assertRaisesRegex(OSError, "complete audio file"):
                    _cache_youtube_audio(
                        "https://youtube.com/watch?v=test", "140", "m4a", 1)

            self.assertEqual(list(Path(temp_dir).iterdir()), [])

    def test_youtube_resolver_skips_segmented_audio_urls(self) -> None:
        formats = [
            {"protocol": "https", "url": "av1-video-url", "vcodec": "av01.0.08M.08",
             "acodec": "none", "ext": "mp4", "height": 720, "tbr": 300},
            {"protocol": "https", "url": "video-url", "vcodec": "avc1",
             "acodec": "none", "ext": "mp4", "height": 720, "tbr": 150},
            {"protocol": "https", "url": "audio-url", "vcodec": "none",
             "acodec": "mp4a.40.2", "ext": "m4a", "tbr": 100,
             "format_id": "140"},
            {"protocol": "http_dash_segments", "url": "segmented-audio-url",
             "vcodec": "none", "acodec": "mp4a.40.2", "ext": "m4a",
             "tbr": 200},
        ]
        calls = []

        class FakeYoutubeDL:
            def __init__(self, options) -> None:
                self.options = options

            def __enter__(self):
                return self

            def __exit__(self, *exception_info) -> None:
                self.exception_info = exception_info

            def extract_info(self, query, download=False):
                calls.append((query, download))
                return {"formats": formats, "title": "test"}

        with patch.dict("sys.modules", {
            "yt_dlp": SimpleNamespace(YoutubeDL=FakeYoutubeDL),
        }):
            (video_url, audio_url, title, error,
             audio_ext, page_url) = _resolve_youtube(
                "https://youtube.com/watch?v=test")

        self.assertEqual(video_url, "video-url")
        self.assertEqual(audio_url, "140")
        self.assertEqual(title, "test")
        self.assertFalse(error)
        self.assertEqual(audio_ext, "m4a")
        self.assertEqual(page_url, "https://youtube.com/watch?v=test")
        self.assertEqual(calls, [("https://youtube.com/watch?v=test", False)])

    def test_youtube_resolver_falls_back_to_av1_without_h264(self) -> None:
        class FakeYoutubeDL:
            def __init__(self, options) -> None:
                self.options = options

            def __enter__(self):
                return self

            def __exit__(self, *exception_info) -> None:
                self.exception_info = exception_info

            def extract_info(self, query, download=False):
                self.query = query
                self.download = download
                return {"formats": [
                    {"protocol": "https", "url": "av1-video-url",
                     "vcodec": "av01.0.08M.08", "acodec": "none",
                     "ext": "mp4", "height": 720},
                ], "title": "test"}

        with patch.dict("sys.modules", {
            "yt_dlp": SimpleNamespace(YoutubeDL=FakeYoutubeDL),
        }):
            result = _resolve_youtube("https://youtube.com/watch?v=test")

        self.assertEqual(result[0], "av1-video-url")
        self.assertFalse(result[3])

    def test_unmute_requests_hud_audio(self) -> None:
        player = FakePlayer(playing=True)

        result = video_player({"action": "unmute"}, player=player)

        self.assertFalse(player.muted)
        self.assertIn("sound on", result)

    def test_browser_audio_is_not_reported_as_unmuted_by_hud_action(self) -> None:
        player = FakePlayer(playing=False)

        result = video_player({"action": "unmute"}, player=player)

        self.assertIn("browser", result)
        self.assertIn("YouTube", result)
        self.assertIsNone(player.muted)


if __name__ == "__main__":
    unittest.main()
