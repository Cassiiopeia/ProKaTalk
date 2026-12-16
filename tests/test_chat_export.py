"""Excel export keeps real chat text: control characters are removed and a cut is reported, not silent."""

from __future__ import annotations

from pro_katalk.core.chat_models import ChatMessage
from pro_katalk.services import chat_export


def _message(text: str) -> ChatMessage:
    return ChatMessage(1, 1, "Kim", False, "text", text, 1_700_000_000)


def test_excel_export_survives_control_characters_and_reports_cut_cells(tmp_path, monkeypatch):
    long_text = "x" * (chat_export.EXCEL_CELL_MAX_CHARACTERS + 5)
    messages = [_message("line one\x0bline two"), _message(long_text)]
    monkeypatch.setattr(chat_export, "stream_messages", lambda *arguments: iter(messages))
    result = chat_export.export_chat("any", str(tmp_path / "chat.xlsx"), None, None, False)
    assert result.data["message_count"] == 2
    assert result.data["cut_cell_count"] == 1
    assert result.hints
    from openpyxl import load_workbook

    rows = list(load_workbook(tmp_path / "chat.xlsx").active.values)
    assert rows[1][3] == "line oneline two"
    assert len(rows[2][3]) == chat_export.EXCEL_CELL_MAX_CHARACTERS
