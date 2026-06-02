"""PyInstaller build script for FreeFlow Windows.

Usage:
    python build.py

Produces:
    dist/FreeFlow.exe   (single-file, windowed, ~60-80 MB)

Requirements:
    pip install pyinstaller pillow
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parent
SRC = ROOT / "src"
ASSETS = SRC / "freeflow" / "ui" / "assets"
DIST = ROOT / "dist"
BUILD = ROOT / "build"
ICON_PATH = ROOT / "freeflow.ico"


# ---------------------------------------------------------------------------
# Step 1: Generate .ico from existing PNG tray icons
# ---------------------------------------------------------------------------

def make_ico() -> Path:
    """Convert icon_idle.png → freeflow.ico with multiple sizes."""
    try:
        from PIL import Image

        source = ASSETS / "icon_idle.png"
        if not source.exists():
            print(f"[build] Warning: {source} not found — skipping .ico generation")
            return ICON_PATH

        img = Image.open(source).convert("RGBA")
        sizes = [(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
        imgs = [img.resize(s, Image.LANCZOS) for s in sizes]

        imgs[0].save(
            ICON_PATH,
            format="ICO",
            sizes=sizes,
            append_images=imgs[1:],
        )
        print(f"[build] Created {ICON_PATH}")
    except Exception as exc:
        print(f"[build] Warning: could not create .ico: {exc}")

    return ICON_PATH


# ---------------------------------------------------------------------------
# Step 2: Run PyInstaller
# ---------------------------------------------------------------------------

def run_pyinstaller(ico: Path) -> None:
    entry_point = SRC / "freeflow" / "main.py"

    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--onefile",
        "--windowed",
        "--name",
        "FreeFlow",
        "--distpath",
        str(DIST),
        "--workpath",
        str(BUILD),
        "--specpath",
        str(ROOT),
        # Assets folder (tray icons, etc.)
        "--add-data",
        f"{ASSETS}{os.pathsep}freeflow/ui/assets",
        # Windows-specific hidden imports
        "--hidden-import",
        "win32api",
        "--hidden-import",
        "win32con",
        "--hidden-import",
        "win32gui",
        "--hidden-import",
        "win32clipboard",
        "--hidden-import",
        "pywintypes",
        "--hidden-import",
        "comtypes.client",
        "--hidden-import",
        "comtypes.gen",
        "--hidden-import",
        "comtypes.gen.UIAutomationClient",
        "--hidden-import",
        "keyboard",
        "--hidden-import",
        "sounddevice",
        "--hidden-import",
        "PIL.ImageGrab",
        "--hidden-import",
        "PIL.Image",
        "--hidden-import",
        "httpx",
        "--hidden-import",
        "platformdirs",
        # Exclude large packages we don't need at runtime
        "--exclude-module", "tkinter",
        "--exclude-module", "matplotlib",
        "--exclude-module", "notebook",
        "--exclude-module", "IPython",
        "--exclude-module", "pandas",
        "--exclude-module", "test",
        "--exclude-module", "pytest",
        # Heavy ML libraries bundled in the global env — not used by FreeFlow
        "--exclude-module", "torch",
        "--exclude-module", "torchvision",
        "--exclude-module", "torchaudio",
        "--exclude-module", "tensorflow",
        "--exclude-module", "keras",
        "--exclude-module", "onnxruntime",
        "--exclude-module", "onnx",
        "--exclude-module", "transformers",
        "--exclude-module", "diffusers",
        "--exclude-module", "accelerate",
        "--exclude-module", "sklearn",
        "--exclude-module", "cv2",
        "--exclude-module", "scipy",
        "--exclude-module", "lxml",
        "--exclude-module", "jinja2",
        "--exclude-module", "docutils",
        "--exclude-module", "pygments",
        "--exclude-module", "pycparser",
        "--exclude-module", "fsspec",
        "--exclude-module", "langchain",
        "--exclude-module", "langsmith",
        "--exclude-module", "openai",
        "--exclude-module", "anthropic",
        "--noconfirm",
    ]

    if ico.exists():
        args += ["--icon", str(ico)]

    args.append(str(entry_point))

    print("[build] Running PyInstaller…")
    print("  " + " ".join(args[2:5]) + " …")

    result = subprocess.run(args, cwd=ROOT)
    if result.returncode != 0:
        print(f"[build] PyInstaller failed (exit {result.returncode})")
        sys.exit(result.returncode)


# ---------------------------------------------------------------------------
# Step 3: Report
# ---------------------------------------------------------------------------

def report() -> None:
    exe = DIST / "FreeFlow.exe"
    if not exe.exists():
        print("[build] ERROR: dist/FreeFlow.exe was not created!")
        sys.exit(1)

    size_mb = exe.stat().st_size / (1024 * 1024)
    print(f"\n[build] OK  dist/FreeFlow.exe  ({size_mb:.1f} MB)")

    if size_mb > 80:
        print(f"[build] WARNING: size {size_mb:.1f} MB exceeds 80 MB target.")
    else:
        print(f"[build] Size is within 80 MB target.")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main() -> None:
    print("[build] FreeFlow Windows — PyInstaller build")
    print(f"[build] Root: {ROOT}")

    # Clean previous build artefacts
    for d in (DIST, BUILD):
        if d.exists():
            shutil.rmtree(d)
            print(f"[build] Cleaned {d}")

    ico = make_ico()
    run_pyinstaller(ico)
    report()


if __name__ == "__main__":
    main()
