"""Draw the link preview pictures (assets/social-preview.png and .ko.png) from the page texts.

A shared link shows this 1200x630 picture, so it uses the site's look: paper, KakaoTalk yellow, Pretendard
and a made-up chat. Run it after changing the hero texts.
Pretendard (SIL Open Font License 1.1) comes from https://github.com/orioncactus/pretendard/releases
Usage: python site/render_social.py <folder with Pretendard-Regular/SemiBold/Bold/Black.otf>
Needs Pillow.
"""

import json
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

SITE = Path(__file__).resolve().parent
ASSETS = SITE.parent / "assets"
WIDTH, HEIGHT = 1200, 630
SCALE = 2  # 2배로 그린 뒤 줄여서 글자와 둥근 모서리를 부드럽게 함
PAPER, INK, QUIET, LINE = "#fbf9f3", "#191919", "#55555c", "#e2ded3"
YELLOW, CHAT, GREEN = "#fee500", "#bacee0", "#1f9d55"
OUTPUTS = {"en": "social-preview.png", "ko": "social-preview.ko.png"}
# 미리보기 속 대화: 사이트 첫 화면과 같은 지어낸 주말 모임방
CHATS = {
    "en": {
        "room": "Weekend crew",
        "friend": "Mina",
        "friend_line": "Lunch at 12:30, reply today!",
        "ask": "What did the weekend crew decide?",
        "answer": ["Saturday, 12:30", "Noodle place by the lake", "Reply by today"],
        "unread": "296 unread",
    },
    "ko": {
        "room": "주말 모임",
        "friend": "민아",
        "friend_line": "12시 반! 오늘까지 참석 알려 줘",
        "ask": "주말 모임방에서 뭐 정했어?",
        "answer": ["토요일 낮 12시 반", "호수공원 앞 칼국수집", "오늘까지 참석 답장하기"],
        "unread": "안 읽은 메시지 296개",
    },
}


def px(value: float) -> int:
    return round(value * SCALE)


class Painter:
    def __init__(self, fonts: Path, size: tuple[int, int] = (WIDTH, HEIGHT)) -> None:
        self.fonts = fonts
        self.size = size
        self.image = Image.new("RGB", (px(size[0]), px(size[1])), PAPER)
        self.draw = ImageDraw.Draw(self.image)

    def font(self, weight: str, size: float) -> ImageFont.FreeTypeFont:
        return ImageFont.truetype(str(self.fonts / f"Pretendard-{weight}.otf"), px(size))

    def text(self, xy, text, weight, size, fill=INK, spacing=0.0) -> float:
        """Write one line at (x, top) and return its width in picture points."""
        font = self.font(weight, size)
        x, y = px(xy[0]), px(xy[1])
        tracking = spacing * px(size)
        for letter in text:
            self.draw.text((x, y), letter, font=font, fill=fill)
            x += font.getlength(letter) + tracking
        return (x - px(xy[0]) - tracking) / SCALE

    def width(self, text, weight, size, spacing=0.0) -> float:
        font = self.font(weight, size)
        return (sum(font.getlength(letter) for letter in text) + spacing * px(size) * (len(text) - 1)) / SCALE

    def box(self, rect, radius, fill, outline=None, width=0) -> None:
        self.draw.rounded_rectangle([px(v) for v in rect], px(radius), fill=fill, outline=outline, width=px(width))

    def shadow(self, rect, radius) -> None:
        layer = Image.new("L", self.image.size, 0)
        x0, y0, x1, y1 = rect
        ImageDraw.Draw(layer).rounded_rectangle([px(x0), px(y0 + 18), px(x1), px(y1 + 18)], px(radius), fill=90)
        layer = layer.filter(ImageFilter.GaussianBlur(px(22)))
        self.image.paste(Image.new("RGB", self.image.size, INK), mask=layer)
        self.draw = ImageDraw.Draw(self.image)

    def avatar(self, name: str, xy, size: float) -> None:
        face = Image.open(SITE / "images" / f"{name}.webp").convert("RGB").resize((px(size), px(size)))
        mask = Image.new("L", face.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, face.size[0] - 1, face.size[1] - 1], px(size * 0.36), fill=255)
        self.image.paste(face, (px(xy[0]), px(xy[1])), mask)

    def mark(self, xy, size: float) -> None:
        """The brand mark: a yellow tile with three lines, as in the page header."""
        x, y = xy
        unit = size / 32
        self.box((x, y, x + size, y + size), 9 * unit, YELLOW)
        stroke = px(3 * unit)
        for left, top, right in ((7, 10, 25), (7, 15, 25), (7, 20, 18)):
            self.draw.line(
                [(px(x + left * unit), px(y + top * unit)), (px(x + right * unit), px(y + top * unit))], fill=INK, width=stroke
            )
        self.draw.line([(px(x + 18 * unit), px(y + 20 * unit)), (px(x + 14 * unit), px(y + 24 * unit))], fill=INK, width=stroke)

    def save(self, path: Path) -> None:
        self.image.resize(self.size, Image.LANCZOS).save(path, optimize=True)


def headline_lines(texts: dict) -> list[tuple[str, bool]]:
    """The hero in two lines, the middle words marked as in the page."""
    return [(texts["hero_1"], False), (f"{texts['hero_2']} {texts['hero_3']}", True)]


def paint(language: str, fonts: Path) -> Painter:
    texts = json.loads((SITE / f"texts.{language}.json").read_text(encoding="utf-8"))
    chat = CHATS[language]
    painter = Painter(fonts)

    # 왼쪽: 로고, 한 줄 소개, 큰 제목, 설명
    painter.mark((64, 58), 44)
    painter.text((120, 64), "ProKaTalk", "Bold", 30, spacing=-0.02)
    tag = texts["tag"]
    tag_width = painter.width(tag, "SemiBold", 19)
    painter.box((64, 140, 64 + tag_width + 64, 184), 22, PAPER, outline=INK, width=2)
    painter.draw.ellipse([px(86), px(156), px(98), px(168)], fill=GREEN)
    painter.text((108, 149), tag, "SemiBold", 19)

    size = 84 if language == "ko" else 74
    top = 214
    hero_2_width = painter.width(texts["hero_2"], "Black", size, spacing=-0.04)
    for line, marked in headline_lines(texts):
        if marked:
            # 사이트처럼 가운데 말에 노란 밑줄
            painter.box((60, top + size * 0.62, 60 + hero_2_width + 8, top + size * 0.98), 6, YELLOW)
        painter.text((64, top), line, "Black", size, spacing=-0.04)
        top += size * 1.12
    lead_size = 23
    words, lines, current = texts["hero_lead"].split(" "), [], ""
    for word in words:
        attempt = f"{current} {word}".strip()
        if painter.width(attempt, "Medium", lead_size) > 610 and current:
            lines.append(current)
            current = word
        else:
            current = attempt
    lines.append(current)
    top += 22
    for line in lines[:3]:
        painter.text((64, top), line, "Medium", lead_size, fill=QUIET)
        top += lead_size * 1.5

    # 오른쪽: 카카오톡 대화방과 에이전트의 요약
    room = (720, 46, 1136, 584)
    painter.shadow(room, 40)
    painter.box(room, 40, "#ffffff")
    painter.box((room[0] + 10, room[1] + 10, room[2] - 10, room[3] - 10), 32, CHAT)
    painter.text((room[0] + 40, room[1] + 34), chat["room"], "Bold", 24)
    painter.text((room[0] + 44 + painter.width(chat["room"], "Bold", 24), room[1] + 34), "8", "SemiBold", 24, fill=QUIET)
    unread = chat["unread"]
    unread_width = painter.width(unread, "SemiBold", 16)
    middle = (room[0] + room[2]) / 2
    painter.box((middle - unread_width / 2 - 16, room[1] + 84, middle + unread_width / 2 + 16, room[1] + 114), 15, "#9fb3c6")
    painter.text((middle - unread_width / 2, room[1] + 89), unread, "SemiBold", 16, fill="#ffffff")

    painter.avatar("mina", (room[0] + 32, room[1] + 140), 52)
    painter.text((room[0] + 98, room[1] + 138), chat["friend"], "Medium", 17, fill=QUIET)
    line = chat["friend_line"]
    line_width = painter.width(line, "Medium", 19)
    painter.box((room[0] + 98, room[1] + 164, room[0] + 98 + line_width + 32, room[1] + 208), 16, "#ffffff")
    painter.text((room[0] + 114, room[1] + 175), line, "Medium", 19)

    ask = chat["ask"]
    ask_width = painter.width(ask, "SemiBold", 19)
    painter.box((room[2] - 32 - ask_width - 32, room[1] + 236, room[2] - 32, room[1] + 280), 16, YELLOW)
    painter.text((room[2] - 32 - ask_width - 16, room[1] + 247), ask, "SemiBold", 19)

    card = (room[0] + 32, room[1] + 306, room[2] - 32, room[3] - 36)
    painter.box(card, 22, "#ffffff")
    painter.mark((card[0] + 22, card[1] + 20), 30)
    painter.text((card[0] + 62, card[1] + 23), "Agent" if language == "en" else "에이전트", "Bold", 19)
    top = card[1] + 70
    for item in chat["answer"]:
        painter.draw.ellipse([px(card[0] + 26), px(top + 9), px(card[0] + 36), px(top + 19)], fill=INK)
        painter.text((card[0] + 50, top), item, "SemiBold", 21)
        top += 40
    return painter


def main() -> None:
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    fonts = Path(sys.argv[1])
    for language, name in OUTPUTS.items():
        paint(language, fonts).save(ASSETS / name)
        print(f"wrote assets/{name}")


if __name__ == "__main__":
    main()
