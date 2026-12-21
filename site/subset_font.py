"""Cut Pretendard down to the letters the built pages use, so the page loads one small font file.

Run it after changing the texts. Pretendard (SIL Open Font License 1.1) comes from https://github.com/orioncactus/pretendard/releases
Usage: python site/subset_font.py <PretendardVariable.woff2> <built site folder>
Needs fonttools and brotli: pip install fonttools brotli
"""

import html
import re
import string
import sys
from pathlib import Path

from fontTools import subset

SITE = Path(__file__).resolve().parent


def letters(built: Path) -> str:
    """Every character a visitor can see on either page, plus plain ASCII for anything typed later."""
    text = string.printable + "“”‘’·…→↗↓↑✓×"
    for page in ("index.html", "ko.html"):
        source = (built / page).read_text(encoding="utf-8")
        source = re.sub(r"<(script|style)\b.*?</\1>", "", source, flags=re.S)
        text += html.unescape(re.sub(r"<[^>]+>", " ", source))
    text += (SITE / "style.css").read_text(encoding="utf-8")
    return "".join(sorted(set(text)))


def main() -> None:
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    options = subset.Options()
    options.flavor = "woff2"
    options.layout_features = ["*"]
    options.name_IDs = ["*"]
    font = subset.load_font(sys.argv[1], options)
    subsetter = subset.Subsetter(options)
    subsetter.populate(text=letters(Path(sys.argv[2])))
    subsetter.subset(font)
    subset.save_font(font, str(SITE / "fonts" / "pretendard.woff2"), options)


if __name__ == "__main__":
    main()
