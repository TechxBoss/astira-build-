# PyInstaller spec for the protected Astira app.
from pathlib import Path
import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = Path(SPECPATH).parent.parent
manifest = Path(os.environ["ASTIRA_ACTION_MANIFEST"])

datas = []
for source, destination in (
    ("assets", "assets"),
    ("models", "models"),
    ("locales", "locales"),
    ("agents", "agents"),
    ("dashboard/static", "dashboard/static"),
):
    datas.append((str(ROOT / source), destination))

for source, destination in (
    ("config/jarvis.ico", "config"),
    ("core/face_model.obj", "core"),
    ("core/prompt.txt", "core"),
):
    datas.append((str(ROOT / source), destination))

datas.append((str(manifest), "."))
datas.append((str(ROOT / "LICENSE"), "licenses"))
datas.extend(collect_data_files("playwright"))

browser_cache = os.environ.get("PLAYWRIGHT_BROWSERS_PATH")
if browser_cache and Path(browser_cache).is_dir():
    datas.append((browser_cache, "playwright-browsers"))

hiddenimports = []
for package in (
    "actions",
    "config",
    "core",
    "dashboard",
    "gui",
    "memory",
    "plugins",
    "providers",
):
    hiddenimports.extend(collect_submodules(package))
hiddenimports = sorted(set(hiddenimports))

a = Analysis(
    [str(ROOT / "main.py")],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Astira",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(ROOT / "config" / "jarvis.ico") if sys.platform == "win32" else None,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="Astira",
)

if sys.platform == "darwin":
    app = BUNDLE(
        coll,
        name="Astira.app",
        icon=None,
        bundle_identifier="com.fatihmakes.astira",
        info_plist={
            "NSMicrophoneUsageDescription": "Astira uses the microphone for voice interaction.",
            "NSCameraUsageDescription": "Astira uses the camera when you enable camera features.",
        },
    )
