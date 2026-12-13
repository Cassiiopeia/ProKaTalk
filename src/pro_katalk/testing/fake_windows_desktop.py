"""A made-up Windows desktop of chat windows, so the send checks run on any OS."""

from pro_katalk.platform.windows import screen_elements

# A chat window's message box handle is its window handle plus this
INPUT_HANDLE_OFFSET = 1000


class FakeWindowsDesktop:
    def __init__(self, room_names: list[str]):
        self.titles = dict(enumerate(room_names, start=1))
        self.texts = {handle + INPUT_HANDLE_OFFSET: "" for handle in self.titles}
        self.sent: list[tuple[str, str]] = []
        self.foreground = 0
        self.focused = 0
        self.can_take_foreground = True

    def list_kakaotalk_windows(self) -> list[int]:
        return list(self.titles)

    def list_child_controls(self, window_handle: int, class_name: str) -> list[int]:
        return [window_handle + INPUT_HANDLE_OFFSET]

    def window_class(self, window_handle: int) -> str:
        return screen_elements.WINDOW_CLASS_NAME

    def window_title(self, window_handle: int) -> str:
        return self.titles[window_handle]

    def foreground_window(self) -> int:
        return self.foreground

    def focused_control(self, window_handle: int) -> int:
        return self.focused

    def focus_control(self, window_handle: int, control_handle: int) -> None:
        if self.can_take_foreground:
            self.foreground, self.focused = window_handle, control_handle

    def control_text(self, control_handle: int) -> str:
        return self.texts[control_handle]

    def set_control_text(self, control_handle: int, text: str) -> None:
        self.texts[control_handle] = text

    def press_enter(self) -> None:
        self.sent.append((self.titles[self.foreground], self.texts[self.focused]))
        self.texts[self.focused] = ""
