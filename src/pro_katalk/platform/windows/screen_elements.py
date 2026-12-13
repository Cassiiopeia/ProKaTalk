"""Every Windows KakaoTalk screen identifier: fix this one file when an update breaks the screen."""

KAKAOTALK_PROCESS_NAME = "KakaoTalk.exe"
# The chat list window and every chat window share this class
WINDOW_CLASS_NAME = "EVA_Window_Dblclk"
MAIN_WINDOW_TITLE = "카카오톡"
# The message box of a chat window
MESSAGE_INPUT_CLASS_NAME = "RICHEDIT50W"
# An empty message box reports this as its text
MESSAGE_INPUT_PLACEHOLDERS = ("", "메시지 입력")
