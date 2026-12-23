"""Render site/demo.html with a headless Chromium browser.

Writes demo.png, demo.gif (English), demo.ko.gif and their vertical *.tall.gif to assets/.
With --clips it also writes, for each language,
demo-<language>.mp4 (wide) and demo-<language>-vertical.mp4 to that folder: they are release assets, not kept
in the repository.

The page uses the fonts and images of the site. Its font file only holds the letters of the site, so give
the full Pretendard with --font to draw every letter of the demo in it.

Usage: python site/render_demo.py [--browser PATH] [--clips FOLDER] [--font PretendardVariable.woff2].
Needs Pillow and ffmpeg.
"""

import argparse
import shutil
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
ASSETS = ROOT / "assets"
LANGUAGES = ("en", "ko")
GIF_NAMES = {"en": "demo.gif", "ko": "demo.ko.gif"}
# 폰 너비의 사이트용 세로 GIF
TALL_GIF_NAMES = {"en": "demo.tall.gif", "ko": "demo.ko.tall.gif"}
LAYOUT_SIZES = {"wide": (1280, 720), "tall": (720, 1280)}
# 영상 해상도 배율 (1280x720 > 1920x1080)
CLIP_SCALE = 1.5
GIF_WIDTH = 880
TALL_GIF_WIDTH = 480
FRAMES_PER_SECOND = 30
FADE_FRAMES = 4
TYPING_SECONDS = 0.09
TYPING_STEPS = 8
# 장면 번호 > 머무는 초: 1 밀린 방, 2 제안, 3 응, 4 읽는 중, 5 급한 것, 6 그렇게 보내, 7 전송, 8 정리, 9 끝 카드
SCENE_SECONDS = {1: 2.0, 2: 1.9, 3: 0.8, 4: 0.7, 5: 5.0, 6: 1.2, 7: 2.4, 8: 2.4, 9: 3.0}
# 내 말풍선 장면: 글자가 입력되는 연출
TYPED_SCENES = (6,)
POSTER_SCENE = 5
BROWSER_CANDIDATES = (
    "msedge",
    "chrome",
    "chromium",
    "C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe",
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
)


def find_browser(preferred: str | None) -> str:
    for candidate in ([preferred] if preferred else []) + list(BROWSER_CANDIDATES):
        if shutil.which(candidate) or Path(candidate).is_file():
            return candidate
    raise SystemExit("No Chromium browser found: pass --browser")


def stage_page(folder: Path, font: Path | None) -> Path:
    """A copy of the page and the site parts it uses, so the full font can sit where the style looks for it."""
    for name in ("demo.html", "style.css"):
        shutil.copy2(ROOT / "site" / name, folder / name)
    for name in ("images", "fonts"):
        shutil.copytree(ROOT / "site" / name, folder / name)
    if font:
        shutil.copy2(font, folder / "fonts" / "pretendard.woff2")
    return folder / "demo.html"


def capture(browser: str, folder: Path, language: str, layout: str, scene: int, typed: float) -> Image.Image:
    name = f"{language}-{layout}-{scene}-{round(typed * 100)}"
    path = folder / f"{name}.png"
    width, height = LAYOUT_SIZES[layout]
    subprocess.run(
        [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            f"--window-size={width},{height}",
            f"--force-device-scale-factor={CLIP_SCALE}",
            f"--user-data-dir={folder / ('profile-' + name)}",
            f"--screenshot={path}",
            f"{(folder / 'demo.html').as_uri()}?lang={language}&layout={layout}&step={scene}&typed={typed}",
        ],
        check=True,
        capture_output=True,
        timeout=90,
    )
    return Image.open(path).convert("RGB")


def shots(language: str, layout: str) -> list[tuple[str, str, int, float]]:
    listed = []
    for scene in SCENE_SECONDS:
        if scene in TYPED_SCENES:
            listed += [(language, layout, scene, step / TYPING_STEPS) for step in range(1, TYPING_STEPS)]
        listed.append((language, layout, scene, 1.0))
    return listed


def write_clip(target: Path, listed: list, pictures: dict, folder: Path) -> None:
    """Typing frames are short, every new line fades in over the previous picture."""
    entries, previous = [], None
    for index, shot in enumerate(listed):
        _, _, scene, typed = shot
        picture = pictures[shot]
        seconds = SCENE_SECONDS[scene] if typed == 1.0 else TYPING_SECONDS
        # 입력 중 프레임과 그 완성 프레임은 페이드 없이 바로 이어 붙임
        is_new_scene = previous is not None and listed[index - 1][2] != scene
        if is_new_scene:
            for step in range(1, FADE_FRAMES + 1):
                path = folder / f"{target.stem}-{index}-fade-{step}.png"
                Image.blend(previous, picture, step / (FADE_FRAMES + 1)).save(path)
                entries.append((path, 1 / FRAMES_PER_SECOND))
        path = folder / f"{target.stem}-{index}.png"
        picture.save(path)
        entries.append((path, seconds))
        previous = picture
    total_seconds = sum(seconds for _, seconds in entries)
    # concat 형식은 마지막 장을 한 번 더 적어야 마지막 길이가 적용됨
    lines = [f"file '{path.as_posix()}'\nduration {seconds:.4f}" for path, seconds in entries]
    playlist = folder / f"{target.stem}.txt"
    playlist.write_text("\n".join(lines) + f"\nfile '{entries[-1][0].as_posix()}'\n", encoding="utf-8")
    subprocess.run(
        ["ffmpeg", "-y", "-f", "concat", "-safe", "0", "-i", str(playlist), "-vf", f"fps={FRAMES_PER_SECOND},format=yuv420p",
         # 반복해 적은 마지막 장이 끝 카드를 두 배로 늘리지 않게 길이를 자름
         "-t", f"{total_seconds:.3f}",
         "-c:v", "libx264", "-preset", "slow", "-crf", "26", "-movflags", "+faststart", str(target)],
        check=True,
        capture_output=True,
    )


def write_gif(target: Path, listed: list, pictures: dict, width: int) -> None:
    finished = [shot for shot in listed if shot[3] == 1.0]
    frames = []
    for shot in finished:
        picture = pictures[shot]
        frames.append(picture.resize((width, width * picture.height // picture.width), Image.LANCZOS))
    frames[0].save(
        target,
        save_all=True,
        append_images=frames[1:],
        duration=[int(SCENE_SECONDS[shot[2]] * 1000) for shot in finished],
        loop=0,
        optimize=True,
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--browser")
    parser.add_argument("--clips", type=Path, help="also write the video clips to this folder")
    parser.add_argument("--font", type=Path, help="full Pretendard woff2")
    arguments = parser.parse_args()
    browser = find_browser(arguments.browser)
    layouts = list(LAYOUT_SIZES)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        folder = Path(temporary)
        stage_page(folder, arguments.font)
        every_shot = [shot for language in LANGUAGES for layout in layouts for shot in shots(language, layout)]
        with ThreadPoolExecutor(max_workers=6) as pool:
            pictures = dict(zip(every_shot, pool.map(lambda shot: capture(browser, folder, *shot), every_shot), strict=True))
        if arguments.clips:
            arguments.clips.mkdir(parents=True, exist_ok=True)
            for language in LANGUAGES:
                write_clip(arguments.clips / f"demo-{language}.mp4", shots(language, "wide"), pictures, folder)
                write_clip(arguments.clips / f"demo-{language}-vertical.mp4", shots(language, "tall"), pictures, folder)
        poster = pictures[("en", "wide", POSTER_SCENE, 1.0)]
        poster.resize(LAYOUT_SIZES["wide"], Image.LANCZOS).save(ASSETS / "demo.png", optimize=True)
        for language, name in GIF_NAMES.items():
            write_gif(ASSETS / name, shots(language, "wide"), pictures, GIF_WIDTH)
        for language, name in TALL_GIF_NAMES.items():
            write_gif(ASSETS / name, shots(language, "tall"), pictures, TALL_GIF_WIDTH)


if __name__ == "__main__":
    main()
