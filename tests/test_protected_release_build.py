import ast
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest import mock


BUILD_SCRIPT = Path(__file__).resolve().parents[1] / "protected-release" / "build.py"
SPEC = importlib.util.spec_from_file_location("astira_release_build", BUILD_SCRIPT)
if SPEC is None or SPEC.loader is None:
    raise RuntimeError("Could not load protected-release/build.py")
build = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(build)


class PlaywrightBrowserBuildTests(unittest.TestCase):
    def test_installs_browsers_when_cache_is_missing(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            env = {}
            with mock.patch.object(build.subprocess, "run") as run:
                build._browser_build_environment(env, Path(temp))

        self.assertIn("PLAYWRIGHT_BROWSERS_PATH", env)
        run.assert_called_once()
        self.assertEqual(
            run.call_args.args[0][-3:],
            ["install", "chromium", "firefox"],
        )

    def test_reuses_cache_with_both_browsers(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            cache = Path(temp) / "browsers"
            cache.mkdir()
            (cache / "chromium-1234").mkdir()
            (cache / "firefox-5678").mkdir()
            with mock.patch.object(build.subprocess, "run") as run:
                build._browser_build_environment(
                    {"PLAYWRIGHT_BROWSERS_PATH": str(cache)}, Path(temp)
                )

        run.assert_not_called()


class BrowserRuntimeCopyTests(unittest.TestCase):
    def test_copies_browsers_beside_executable_on_windows(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "browser-cache"
            source.mkdir()
            (source / "browser.txt").write_text("browser", encoding="utf-8")
            dist = root / "dist"
            (dist / "Astira").mkdir(parents=True)

            build._copy_browser_runtime(dist, source, "windows-x64")

            copied = dist / "Astira" / "playwright-browsers" / "browser.txt"
            self.assertEqual(copied.read_text(encoding="utf-8"), "browser")

    def test_copies_browsers_into_macos_executable_directory(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "browser-cache"
            source.mkdir()
            (source / "browser.txt").write_text("browser", encoding="utf-8")
            executable_dir = root / "dist" / "Astira.app" / "Contents" / "MacOS"
            executable_dir.mkdir(parents=True)

            build._copy_browser_runtime(root / "dist", source, "macos-arm64")

            copied = executable_dir / "playwright-browsers" / "browser.txt"
            self.assertEqual(copied.read_text(encoding="utf-8"), "browser")


class FrozenDashboardImportsTests(unittest.TestCase):
    def test_pyinstaller_collects_uvicorn_submodules(self) -> None:
        spec_path = BUILD_SCRIPT.parent / "Astira.spec"
        tree = ast.parse(spec_path.read_text(encoding="utf-8"))
        package_loop = next(
            node for node in tree.body
            if isinstance(node, ast.For)
            and isinstance(node.target, ast.Name)
            and node.target.id == "package"
        )
        packages = [item.value for item in package_loop.iter.elts]

        self.assertIn("uvicorn", packages)


if __name__ == "__main__":
    unittest.main()
