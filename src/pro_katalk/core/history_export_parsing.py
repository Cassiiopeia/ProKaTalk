"""KakaoTalk for Windows' text export: date lines, "[sender] [time] text" lines and their continuations."""

import re
from dataclasses import dataclass

DATE_LINE = re.compile(r"^-{5,} (\d{4})년 (\d{1,2})월 (\d{1,2})일.*-{5,}$")
MESSAGE_LINE = re.compile(r"^\[(.+?)\] \[(오전|오후) (\d{1,2}):(\d{2})\] ?(.*)$")
# A photo message is only these words in the export; several photos carry their number
PHOTO_TEXT = re.compile(r"^사진(?: (\d+)장)?$")
NOTICE_LINE = re.compile(r"^.+님이 (?:들어왔습니다|나갔습니다|.+님을 (?:초대했습니다|내보냈습니다))\.$")


@dataclass
class ExportedMessage:
    date: str  # YYYY-MM-DD
    time: str  # HH:MM, empty for the app's own notices
    sender: str
    text: str

    def to_json_dict(self) -> dict[str, str]:
        return {"date": self.date, "time": self.time, "sender": self.sender, "text": self.text}


def count_photos(text: str) -> int:
    """0 when the message is not a photo message"""
    match = PHOTO_TEXT.match(text.strip())
    return int(match.group(1) or 1) if match else 0


def count_drawer_items(text: str) -> int:
    """Items the message adds to the drawer's photo tab, which also holds videos"""
    return 1 if text.strip() == "동영상" else count_photos(text)


def parse_history_export(content: str) -> list[ExportedMessage]:
    """Oldest first. Lines before the first date or message are the file's header."""
    messages: list[ExportedMessage] = []
    date = ""
    can_continue = False
    pending_notice_count = 0  # notice-like lines right after a message, possibly its own text
    for line in content.splitlines():
        date_match = DATE_LINE.match(line)
        if date_match:
            year, month, day = (int(part) for part in date_match.groups())
            date, can_continue = f"{year:04d}-{month:02d}-{day:02d}", False
            pending_notice_count = 0
            continue
        message_match = MESSAGE_LINE.match(line)
        if message_match:
            sender, half, hour, minute, text = message_match.groups()
            hour_of_day = int(hour) % 12 + (12 if half == "오후" else 0)
            messages.append(ExportedMessage(date, f"{hour_of_day:02d}:{minute}", sender, text))
            can_continue, pending_notice_count = True, 0
        elif date and NOTICE_LINE.search(line):
            if can_continue or pending_notice_count:
                pending_notice_count += 1
            messages.append(ExportedMessage(date, "", "", line))
            can_continue = False
        elif pending_notice_count:
            # A notice is never followed by a bare line, so those were lines of the message before them
            notices = messages[-pending_notice_count:]
            del messages[-pending_notice_count:]
            messages[-1].text += "".join("\n" + notice.text for notice in notices) + "\n" + line
            can_continue, pending_notice_count = True, 0
        elif can_continue:
            messages[-1].text += "\n" + line
    return messages
