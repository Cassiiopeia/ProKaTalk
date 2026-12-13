"""Render site/demo.html into assets/demo.png and assets/demo.gif with a headless Chromium browser.

Usage: python site/render_demo.py [path to msedge or chrome]. Needs Pillow.
"""

import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
DEMO_PAGE = ROOT / "site" / "demo.html"
WIDTH, HEIGHT = 1100, 700
SCENE_COUNT = 5
# Milliseconds each scene stays in the GIF; the last one is read longest
SCENE_DURATIONS = [1400, 3200, 1400, 3000, 4000]
BROWSER_CANDIDATES = (
    "msedge",
    "chrome",
    "chromium",
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
)


def find_browser() -> str:
    for candidate in sys.argv[1:] + list(BROWSER_CANDIDATES):
        if shutil.which(candidate) or Path(candidate).is_file():
            return candidate
    raise SystemExit("No Chromium browser found: pass its path as an argument")


def capture(browser: str, scene: int, folder: Path) -> Image.Image:
    path = folder / f"scene-{scene}.png"
    subprocess.run(
        [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            f"--window-size={WIDTH},{HEIGHT}",
            f"--user-data-dir={folder / 'profile'}",
            f"--screenshot={path}",
            f"{DEMO_PAGE.as_uri()}?scene={scene}",
        ],
        check=True,
        capture_output=True,
        timeout=60,
    )
    return Image.open(path).convert("RGB")


def main() -> None:
    browser = find_browser()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        scenes = [capture(browser, scene, Path(temporary)) for scene in range(1, SCENE_COUNT + 1)]
        scenes[3].save(ROOT / "assets" / "demo.png", optimize=True)
        frames = [scene.resize((WIDTH * 3 // 4, HEIGHT * 3 // 4), Image.LANCZOS) for scene in scenes]
        frames[0].save(
            ROOT / "assets" / "demo.gif",
            save_all=True,
            append_images=frames[1:],
            duration=SCENE_DURATIONS,
            loop=0,
            optimize=True,
        )


if __name__ == "__main__":
    main()
