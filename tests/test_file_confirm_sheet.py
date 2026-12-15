"""The file confirm sheet: an untitled extra button must not block sending, and only the send button is pressed."""

from __future__ import annotations

import sys

import pytest

# The macOS screen code imports the Accessibility bindings, which exist on macOS only
pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="needs the macOS Accessibility bindings")


def test_untitled_button_is_not_counted_as_a_send_button(monkeypatch):
    from pro_katalk.platform.macos import chat_window
    from pro_katalk.platform.macos.chat_window import MacosOpenedChat

    # Sheet observed on a real Mac: cancel, "1개 전송", an untitled button, the "파일 전송" label
    sheet_children = {
        "cancel": ("AXButton", "취소"),
        "send": ("AXButton", "1개 전송"),
        "untitled": ("AXButton", ""),
        "label": ("AXStaticText", "파일 전송"),
    }
    pressed: list[str] = []

    def fake_children_of(parent, role=None):
        return [name for name, (kind, _) in sheet_children.items() if role is None or kind == role]

    def fake_read_attribute(element, attribute):
        kind, text = sheet_children[element]
        return text if attribute in ("AXTitle", "AXValue") else None

    monkeypatch.setattr(chat_window, "children_of", fake_children_of)
    monkeypatch.setattr(chat_window, "read_attribute", fake_read_attribute)
    monkeypatch.setattr(chat_window, "press", pressed.append)
    monkeypatch.setattr(chat_window, "wait_until", lambda condition, seconds: True)

    MacosOpenedChat._confirm_file_sheet(object.__new__(MacosOpenedChat), "sheet")

    assert pressed == ["send"]
