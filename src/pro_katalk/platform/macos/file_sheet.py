"""The file confirm dialog of a chat window: press send only on the expected one, close a refusal."""

import unicodedata
from pathlib import Path

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.macos import screen_elements
from pro_katalk.platform.macos.accessibility import children_of, find_child, press, read_attribute, wait_until
from pro_katalk.platform.macos.kakaotalk_application import nothing_sent_error

# Large videos take a while to be read into the confirm sheet
FILE_SHEET_WAIT_SECONDS = 20.0
# A second dialog for the accepted files, after the refusal is acknowledged
FOLLOW_UP_SHEET_WAIT_SECONDS = 2.0
# How deep the file dialog nests its texts
FILE_SHEET_TEXT_DEPTH = 6


def _texts_under(element, depth: int) -> list[str]:
    texts = [value for value in (read_attribute(element, name) for name in ("AXValue", "AXTitle")) if isinstance(value, str)]
    for child in children_of(element) if depth > 0 else []:
        texts += _texts_under(child, depth - 1)
    return texts


def _refused_type_error(file_paths: list[str], sheet_texts: list[str]) -> ProKaTalkError:
    """Names the refused files when the dialog lists them, otherwise every file of this send"""
    prefix = screen_elements.ACCEPTED_FILE_LIST_PREFIX
    end = next((index for index, text in enumerate(sheet_texts) if text.startswith(prefix)), len(sheet_texts))
    shown = unicodedata.normalize("NFC", " ".join(sheet_texts[:end]))
    listed = [path for path in file_paths if unicodedata.normalize("NFC", Path(path).name) in shown]
    return ProKaTalkError(
        "file_type_not_supported",
        "KakaoTalk does not accept this file type; nothing was sent",
        ["Tell the user which files were refused"],
        data={"refused_files": listed or file_paths, "sent_files": [], "is_nothing_pressed": True},
    )


def _is_sheet_cancelled(window, sheet) -> bool:
    """True only when its cancel button was pressed and the sheet went away"""
    buttons = children_of(sheet, "AXButton")
    cancel_buttons = [b for b in buttons if read_attribute(b, "AXTitle") in screen_elements.CANCEL_BUTTON_TITLES]
    if len(cancel_buttons) != 1:
        return False
    press(cancel_buttons[0])
    return wait_until(lambda: find_child(window, "AXSheet") is None, FILE_SHEET_WAIT_SECONDS) is not None


def _close_refusal_sheet(window, sheet, file_paths: list[str], texts: list[str]) -> None:
    """Title and refusal text matched: acknowledge or cancel so the next send works, then raise. Nothing is sent"""
    buttons = [button for button in children_of(sheet, "AXButton") if read_attribute(button, "AXTitle")]
    cancel_buttons = [b for b in buttons if read_attribute(b, "AXTitle") in screen_elements.CANCEL_BUTTON_TITLES]
    if cancel_buttons:
        press(cancel_buttons[0])
    elif len(buttons) == 1 and read_attribute(buttons[0], "AXTitle") in screen_elements.DIALOG_ACKNOWLEDGE_TITLES:
        press(buttons[0])
        # A dialog for the files it does accept would send only a part of them: cancelled
        follow_up = wait_until(lambda: find_child(window, "AXSheet"), FOLLOW_UP_SHEET_WAIT_SECONDS)
        if follow_up is not None and not _is_sheet_cancelled(window, follow_up):
            raise ProKaTalkError(
                "send_not_confirmed",
                "KakaoTalk refused a file and then showed another dialog that could not be cancelled",
                ["Check the chat window and the chat before sending anything again"],
            )
    raise _refused_type_error(file_paths, texts)


def confirm_file_sheet(window, sheet, file_paths: list[str]) -> None:
    texts = _texts_under(sheet, FILE_SHEET_TEXT_DEPTH)
    buttons = children_of(sheet, "AXButton")
    cancel_buttons = [b for b in buttons if read_attribute(b, "AXTitle") in screen_elements.CANCEL_BUTTON_TITLES]
    # Untitled buttons (an extra control in newer KakaoTalk sheets) are not send buttons
    send_buttons = [b for b in buttons if b not in cancel_buttons and read_attribute(b, "AXTitle")]
    is_file_sheet = any(text in screen_elements.FILE_SHEET_TITLES for text in texts)
    is_refusing = any(known in text for text in texts for known in screen_elements.REFUSED_FILE_TEXTS)
    if is_file_sheet and is_refusing:
        _close_refusal_sheet(window, sheet, file_paths, texts)
    if not is_file_sheet or len(cancel_buttons) != 1 or len(send_buttons) != 1:
        for button in cancel_buttons:
            press(button)
        raise nothing_sent_error("unexpected_file_dialog", "The file dialog looks different than expected")
    press(send_buttons[0])
    if wait_until(lambda: find_child(window, "AXSheet") is None, FILE_SHEET_WAIT_SECONDS) is None:
        raise ProKaTalkError("send_not_confirmed", "The file dialog did not close", ["Check the chat window"])
