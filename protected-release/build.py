"""Build a no-source, per-platform Astira distribution with PyInstaller."""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
RELEASE_DIR = Path(__file__).resolve().parent
REQUIRED_PATHS = (
    "assets",
    "models",
    "locales",
    "agents",
    "dashboard/static",
    "config/jarvis.ico",
    "core/face_model.obj",
    "core/prompt.txt",
)


def _assigned_names(target: ast.expr) -> set[str]:
    if isinstance(target, ast.Name):
        return {target.id}
    if isinstance(target, (ast.Tuple, ast.List)):
        names: set[str] = set()
        for item in target.elts:
            names.update(_assigned_names(item))
        return names
    return set()


def action_module_names(root: Path = ROOT) -> list[str]:
    """Find action modules from their module-level TOOL declarations."""
    names = []
    for path in sorted((root / "actions").glob("*.py")):
        if path.name.startswith("_"):
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        declares_tool = False
        for node in tree.body:
            if isinstance(node, ast.Assign):
                declares_tool = any("TOOL" in _assigned_names(t) for t in node.targets)
            elif isinstance(node, ast.AnnAssign):
                declares_tool = "TOOL" in _assigned_names(node.target)
            if declares_tool:
                break
        if declares_tool:
            names.append(path.stem)
    return names


def platform_tag() -> str:
    system = platform.system()
    machine = platform.machine().lower()
    if system == "Windows" and machine in ("amd64", "x86_64"):
        return "windows-x64"
    if system == "Linux" and machine in ("amd64", "x86_64"):
        return "linux-x64"
    if system == "Darwin":
        if machine in ("arm64", "aarch64"):
            return "macos-arm64"
        if machine in ("amd64", "x86_64"):
            return "macos-x64"
    raise RuntimeError(f"Unsupported build platform: {system} {machine}")


def _check_inputs() -> None:
    missing = [relative for relative in REQUIRED_PATHS if not (ROOT / relative).exists()]
    if missing:
        raise FileNotFoundError("Required packaged files are missing: " + ", ".join(missing))


def _browser_build_environment(env: dict[str, str], work: Path) -> dict[str, str]:
    cache = env.get("PLAYWRIGHT_BROWSERS_PATH") or str(work / "playwright-browsers")
    env["PLAYWRIGHT_BROWSERS_PATH"] = cache
    browser_dir = Path(cache)
    installed = (
        {path.name.split("-", 1)[0] for path in browser_dir.iterdir()}
        if browser_dir.is_dir() else set()
    )
    if not {"chromium", "firefox"}.issubset(installed):
        subprocess.run(
            [sys.executable, "-m", "playwright", "install", "chromium", "firefox"],
            cwd=ROOT, env=env, check=True,
        )
    return env


def _archive_directory(source: Path, destination: Path, archive_root: str) -> None:
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=6) as archive:
        for path in sorted(source.rglob("*")):
            if path.is_file():
                relative = path.relative_to(source).as_posix()
                archive.write(path, f"{archive_root}/{relative}")


def _copy_browser_runtime(dist_dir: Path, browser_cache: Path, tag: str) -> None:
    if tag.startswith("macos-"):
        destination = dist_dir / "Astira.app" / "Contents" / "MacOS" / "playwright-browsers"
    else:
        destination = dist_dir / "Astira" / "playwright-browsers"
    if not browser_cache.is_dir():
        raise FileNotFoundError(f"Playwright browser cache is missing: {browser_cache}")
    shutil.copytree(browser_cache, destination)


def _write_artifact(dist_dir: Path, output_dir: Path, tag: str) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    if tag.startswith("macos-"):
        app = dist_dir / "Astira.app"
        if not app.is_dir():
            raise FileNotFoundError(f"PyInstaller did not create the macOS app bundle: {app}")
        artifact = output_dir / f"Astira-{tag}.zip"
        _archive_directory(app, artifact, "Astira.app")
        return artifact

    app = dist_dir / "Astira"
    if not app.is_dir():
        raise FileNotFoundError(f"PyInstaller did not create the app directory: {app}")
    if tag == "linux-x64":
        artifact = output_dir / f"Astira-{tag}.tar.gz"
        with tarfile.open(artifact, "w:gz") as archive:
            archive.add(app, arcname="Astira")
        return artifact

    artifact = output_dir / f"Astira-{tag}.zip"
    _archive_directory(app, artifact, "Astira")
    return artifact


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true",
                        help="validate build inputs and print the bundled action list")
    args = parser.parse_args()

    _check_inputs()
    modules = action_module_names()
    if not modules:
        raise RuntimeError("No built-in action modules with TOOL declarations were found.")

    if args.check:
        print(f"Build inputs are present; {len(modules)} actions will be bundled.")
        return 0

    tag = platform_tag()
    output_dir = RELEASE_DIR / "dist"
    with tempfile.TemporaryDirectory(prefix="astira-build-") as temp:
        work = Path(temp)
        manifest = work / "actions.json"
        manifest.write_text(json.dumps(modules, indent=2) + "\n", encoding="utf-8")
        dist_dir = work / "dist"
        env = _browser_build_environment(os.environ.copy(), work)
        env["ASTIRA_ACTION_MANIFEST"] = str(manifest)

        subprocess.run(
            [
                sys.executable, "-m", "PyInstaller",
                "--noconfirm", "--clean",
                "--distpath", str(dist_dir),
                "--workpath", str(work / "work"),
                str(RELEASE_DIR / "Astira.spec"),
            ],
            cwd=ROOT, env=env, check=True,
        )
        _copy_browser_runtime(
            dist_dir, Path(env["PLAYWRIGHT_BROWSERS_PATH"]), tag
        )
        artifact = _write_artifact(dist_dir, output_dir, tag)

    digest = hashlib.sha256(artifact.read_bytes()).hexdigest()
    print(f"Built {artifact.name}")
    print(f"SHA256 {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
