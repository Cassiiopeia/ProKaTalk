"""Key presses and a clipboard that is put back the way the user left it."""

import time
from contextlib import contextmanager

import AppKit

# Gaps KakaoTalk needs between synthetic key events, typed characters, and after it is brought to the front
KEY_EVENT_GAP_SECONDS = 0.02
TYPED_CHARACTER_GAP_SECONDS = 0.01
FRONT_SWITCH_SETTLE_SECONDS = 0.5
KEY_CODE_RETURN = 36
KEY_CODE_V = 9


def press_key(process_identifier: int, key_code: int, is_command_held: bool = False) -> None:
    """Delivered to one process only, so the user's own app never receives it."""
    import Quartz  # 키 입력 때만 로드

    for is_key_down in (True, False):
        event = Quartz.CGEventCreateKeyboardEvent(None, key_code, is_key_down)
        Quartz.CGEventSetFlags(event, Quartz.kCGEventFlagMaskCommand if is_command_held else 0)
        Quartz.CGEventPostToPid(process_identifier, event)
        time.sleep(KEY_EVENT_GAP_SECONDS)


def type_text(process_identifier: int, text: str) -> None:
    """Real key events: some fields ignore a value set from outside and keep their button disabled."""
    import Quartz  # 키 입력 때만 로드

    for character in text:
        for is_key_down in (True, False):
            event = Quartz.CGEventCreateKeyboardEvent(None, 0, is_key_down)
            Quartz.CGEventSetFlags(event, 0)
            Quartz.CGEventKeyboardSetUnicodeString(event, len(character.encode("utf-16-le")) // 2, character)
            Quartz.CGEventPostToPid(process_identifier, event)
            time.sleep(TYPED_CHARACTER_GAP_SECONDS)


@contextmanager
def brought_to_front(running_application):
    """Menu shortcuts such as paste are disabled in a background app: take the front, then give it back."""
    previous_application = AppKit.NSWorkspace.sharedWorkspace().frontmostApplication()
    running_application.activateWithOptions_(AppKit.NSApplicationActivateIgnoringOtherApps)
    time.sleep(FRONT_SWITCH_SETTLE_SECONDS)
    try:
        yield
    finally:
        if previous_application is not None:
            previous_application.activateWithOptions_(AppKit.NSApplicationActivateIgnoringOtherApps)


@contextmanager
def clipboard_holding_files(file_paths: list[str]):
    pasteboard = AppKit.NSPasteboard.generalPasteboard()
    # Every type of every item, so copied images and files survive too (not only text)
    saved_items = []
    for item in pasteboard.pasteboardItems() or []:
        saved_items.append([(kind, item.dataForType_(kind)) for kind in item.types()])
    try:
        pasteboard.clearContents()
        pasteboard.writeObjects_([AppKit.NSURL.fileURLWithPath_(path) for path in file_paths])
        yield
    finally:
        pasteboard.clearContents()
        restored_items = []
        for saved_item in saved_items:
            item = AppKit.NSPasteboardItem.alloc().init()
            for kind, content in saved_item:
                if content is not None:
                    item.setData_forType_(content, kind)
            restored_items.append(item)
        if restored_items:
            pasteboard.writeObjects_(restored_items)
