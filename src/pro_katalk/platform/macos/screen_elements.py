"""Every identifier and label of the KakaoTalk screen: a KakaoTalk update changes this file only."""

# Checked on KakaoTalk 26.10.0
MAIN_WINDOW = "Main Window"
CHATS_TAB = "chatrooms"
SEARCH_BUTTON_LABELS = ("검색", "Search")
SEARCH_FIELD = "_NS:20"
# Chat name label in a list row: _NS:40 (25.x and later), _NS:18 (older)
CHAT_NAME_LABELS = ("_NS:40", "_NS:18")
# The list label starts with the chat kind; the window title does not
CHAT_KIND_PREFIXES = ("오픈채팅, ", "팀채팅, ", "나와의 채팅, ")
SELF_CHAT_PREFIX = "나와의 채팅, "
# File confirm sheet: one of these titles, a cancel button and one send button
FILE_SHEET_TITLES = ("파일 전송", "Send File", "사진 전송", "동영상 전송")
CANCEL_BUTTON_TITLES = ("취소", "Cancel")
# Text shown on a history row whose upload did not finish
UPLOAD_FAILED_TEXTS = ("업로드 실패", "Upload Failed")
# Login screen: logo or window title proves it
LOGIN_LOGO = "Logo"
LOGIN_WINDOW_TITLES = ("log in", "로그인")
LOGIN_BUTTON_TITLES = ("로그인", "Log In", "Login")
