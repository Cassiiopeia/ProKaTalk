"""Draw the README banner (assets/banner.png and banner.ko.png) from the page texts, in the site's look.

The English README shows banner.png and the Korean one banner.ko.png. Run it after changing the hero texts.
Usage: python site/render_banner.py <folder with Pretendard-Regular/Medium/SemiBold/Bold/Black.otf>
Needs Pillow.
"""

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw
from render_social import ASSETS, CHAT, CHATS, GREEN, INK, PAPER, QUIET, SITE, YELLOW, Painter, px

WIDTH, HEIGHT = 1280, 360
OUTPUTS = {"en": "banner.png", "ko": "banner.ko.png"}


def wrap(painter: Painter, text: str, weight: str, size: float, width: float) -> list[str]:
    lines, current = [], ""
    for word in text.split(" "):
        attempt = f"{current} {word}".strip()
        if painter.width(attempt, weight, size) > width and current:
            lines.append(current)
            current = word
        else:
            current = attempt
    lines.append(current)
    return lines


def paint(language: str, fonts: Path) -> Painter:
    texts = json.loads((SITE / f"texts.{language}.json").read_text(encoding="utf-8"))
    chat = CHATS[language]
    painter = Painter(fonts, (WIDTH, HEIGHT))

    # 왼쪽: 로고와 한 줄 소개, 큰 제목, 설명
    painter.mark((64, 44), 40)
    name_width = painter.text((116, 49), "ProKaTalk", "Bold", 27, spacing=-0.02)
    tag = texts["tag"]
    tag_left = 116 + name_width + 22
    tag_width = painter.width(tag, "SemiBold", 16)
    painter.box((tag_left, 46, tag_left + tag_width + 52, 82), 18, PAPER, outline=INK, width=2)
    painter.draw.ellipse([px(tag_left + 17), px(59), px(tag_left + 27), px(69)], fill=GREEN)
    painter.text((tag_left + 36, 54), tag, "SemiBold", 16)

    size = 66 if language == "ko" else 60
    top = 110
    hero_2_width = painter.width(texts["hero_2"], "Black", size, spacing=-0.04)
    painter.text((64, top), texts["hero_1"], "Black", size, spacing=-0.04)
    top += size * 1.1
    painter.box((60, top + size * 0.62, 60 + hero_2_width + 8, top + size * 0.98), 5, YELLOW)
    painter.text((64, top), f"{texts['hero_2']} {texts['hero_3']}", "Black", size, spacing=-0.04)
    top += size * 1.1 + 18
    for line in wrap(painter, texts["hero_lead"], "Medium", 19, 600)[:2]:
        painter.text((64, top), line, "Medium", 19, fill=QUIET)
        top += 29

    # 오른쪽: 대화방에서 물어보면 에이전트가 정리해 주는 장면
    room = (790, 32, 1216, 328)
    painter.shadow(room, 32)
    painter.box(room, 32, "#ffffff")
    painter.box((room[0] + 9, room[1] + 9, room[2] - 9, room[3] - 9), 26, CHAT)
    painter.text((room[0] + 32, room[1] + 28), chat["room"], "Bold", 20)
    painter.text((room[0] + 36 + painter.width(chat["room"], "Bold", 20), room[1] + 28), "8", "SemiBold", 20, fill=QUIET)
    ask = chat["ask"]
    ask_width = painter.width(ask, "SemiBold", 17)
    painter.box((room[2] - 30 - ask_width - 28, room[1] + 62, room[2] - 30, room[1] + 100), 14, YELLOW)
    painter.text((room[2] - 30 - ask_width - 14, room[1] + 71), ask, "SemiBold", 17)

    card = (room[0] + 30, room[1] + 116, room[2] - 30, room[3] - 28)
    painter.box(card, 18, "#ffffff")
    painter.mark((card[0] + 18, card[1] + 16), 26)
    painter.text((card[0] + 54, card[1] + 18), "Agent" if language == "en" else "에이전트", "Bold", 17)
    top = card[1] + 54
    for item in chat["answer"]:
        painter.draw.ellipse([px(card[0] + 22), px(top + 8), px(card[0] + 31), px(top + 17)], fill=INK)
        painter.text((card[0] + 44, top), item, "SemiBold", 18)
        top += 30
    return painter


def save(painter: Painter, path: Path) -> None:
    """Save at twice the size with rounded corners, so it stays sharp and sits well on light and dark pages."""
    picture = painter.image.convert("RGBA")
    mask = Image.new("L", (px(WIDTH) * 2, px(HEIGHT) * 2), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, px(WIDTH) * 2 - 1, px(HEIGHT) * 2 - 1], px(48), fill=255)
    picture.putalpha(mask.resize(picture.size, Image.LANCZOS))
    picture.save(path, optimize=True)


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    fonts = Path(sys.argv[1])
    for language, name in OUTPUTS.items():
        save(paint(language, fonts), ASSETS / name)
        print(f"wrote assets/{name}")


if __name__ == "__main__":
    main()
