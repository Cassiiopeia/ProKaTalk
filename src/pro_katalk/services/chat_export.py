"""Export one chat to CSV or Excel, row by row so a very large chat never sits in memory."""

import csv
import os
import tempfile
from datetime import datetime
from pathlib import Path

from pro_katalk.core.chat_models import ChatMessage
from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.file_modes import OWNER_ONLY_FILE_MODE
from pro_katalk.core.history_export_parsing import count_photos
from pro_katalk.core.platform_names import PLATFORM_WINDOWS
from pro_katalk.platform.platform_selection import current_platform_name
from pro_katalk.services.chat_reading import stream_messages
from pro_katalk.services.room_reading import read_history

COLUMN_NAMES = ["sent_at", "sender", "type", "text"]
# A cell starting with one of these runs as a formula in spreadsheet programs
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


# Most text an Excel cell can hold
EXCEL_CELL_MAX_CHARACTERS = 32767


def _safe_cell(text: str) -> str:
    return f"'{text}" if text.startswith(FORMULA_PREFIXES) else text


def _to_excel_cell(text: str) -> tuple[str, bool]:
    """Text Excel accepts: control characters removed, cut at the cell limit (text, was_cut)"""
    from openpyxl.cell.cell import ILLEGAL_CHARACTERS_RE

    # Checked again after cleaning: a control character in front would hide the formula sign
    cleaned = _safe_cell(ILLEGAL_CHARACTERS_RE.sub("", text))
    return cleaned[:EXCEL_CELL_MAX_CHARACTERS], len(cleaned) > EXCEL_CELL_MAX_CHARACTERS


def _to_row(message: ChatMessage) -> list[str]:
    sent_at = datetime.fromtimestamp(message.sent_at).isoformat(sep=" ")
    return [sent_at, _safe_cell(message.sender_name), message.type_label, _safe_cell(message.text)]


def _to_history_row(message: dict) -> list[str]:
    """One line of the app's own export (Windows): minutes only, and no type beyond what the text says"""
    text = message["text"]
    if not message["time"]:
        kind = "notice"
    elif count_photos(text):
        kind = "photo"
    else:
        kind = "video" if text.strip() == "동영상" else "text"
    sent_at = f"{message['date']} {message['time'] or '00:00'}:00"
    return [sent_at, _safe_cell(message["sender"]), kind, _safe_cell(text)]


def _write_csv(path: Path, rows) -> tuple[int, int]:
    """(rows written, cells cut): CSV cuts nothing"""
    count = 0
    # utf-8-sig: Excel shows Korean correctly only with the byte order mark
    with open(path, "w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(COLUMN_NAMES)
        for row in rows:
            writer.writerow(row)
            count += 1
    return count, 0


def _write_excel(path: Path, rows) -> tuple[int, int]:
    try:
        from openpyxl import Workbook
    except ImportError as error:
        raise ProKaTalkError(
            "excel_support_missing", "Excel export needs openpyxl", ["Reinstall pro-katalk, or export to .csv"]
        ) from error
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("messages")
    sheet.append(COLUMN_NAMES)
    count = 0
    cut_cell_count = 0
    for source_row in rows:
        row = []
        for cell_text in source_row:
            cell, was_cut = _to_excel_cell(cell_text)
            row.append(cell)
            cut_cell_count += was_cut
        sheet.append(row)
        count += 1
    workbook.save(path)
    return count, cut_cell_count


WRITER_BY_SUFFIX = {".csv": _write_csv, ".xlsx": _write_excel}


def _write_then_replace(path: Path, writer, rows) -> tuple[int, int]:
    """A failed export leaves no empty or half file, and keeps the file --force would replace."""
    # mkstemp creates the file readable by the owner only: it holds chat content
    handle, temporary_name = tempfile.mkstemp(dir=path.parent, suffix=path.suffix)
    os.close(handle)
    temporary_path = Path(temporary_name)
    try:
        written = writer(temporary_path, rows)
        os.chmod(temporary_path, OWNER_ONLY_FILE_MODE)
        os.replace(temporary_path, path)
    finally:
        temporary_path.unlink(missing_ok=True)
    return written


def export_chat(chat_selector: str, output: str, since: str | None, until: str | None, is_overwrite: bool) -> CommandResult:
    path = Path(output).expanduser().resolve()
    writer = WRITER_BY_SUFFIX.get(path.suffix.lower())
    if writer is None:
        raise ProKaTalkError("unsupported_format", "The output must end in .csv or .xlsx", ["pro-katalk export --help"])
    if path.exists() and not is_overwrite:
        raise ProKaTalkError("output_exists", "The output file already exists", ["Pick another name or add --force"])
    if not path.parent.is_dir():
        raise ProKaTalkError(
            "output_folder_missing",
            f"The output folder does not exist: {path.parent}",
            ["Create the folder or pick another path"],
        )
    from pro_katalk.core.local_time import parse_time_range

    parse_time_range(since, until)
    hints = []
    if current_platform_name() == PLATFORM_WINDOWS:
        # No database access: the app's own export of the opened room, so only what the app holds
        history = read_history(chat_selector, 0, since, until)
        rows = (_to_history_row(message) for message in history.data["messages"])
        hints.append("Written from the app's own export: it holds what KakaoTalk keeps on this PC, and the room is now read")
    else:
        rows = (_to_row(message) for message in stream_messages(chat_selector, since, until))
    count, cut_cell_count = _write_then_replace(path, writer, rows)
    data = {"path": str(path), "message_count": count}
    if cut_cell_count:
        data["cut_cell_count"] = cut_cell_count
        hints.append(
            f"{cut_cell_count} cell(s) were longer than {EXCEL_CELL_MAX_CHARACTERS} characters and were cut; "
            "export to .csv to keep the full text"
        )
    return CommandResult(is_ok=True, code="exported", summary=f"{count} message(s) written", data=data, hints=hints)
