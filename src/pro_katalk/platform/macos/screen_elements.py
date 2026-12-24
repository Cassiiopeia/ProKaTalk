"""Every identifier and label of the KakaoTalk screen: a KakaoTalk update changes this file only."""

from pro_katalk.platform.chat_screen import ROOM_KIND_OPEN, ROOM_KIND_SELF, ROOM_KIND_TEAM

# Checked on KakaoTalk 26.10.0
MAIN_WINDOW = "Main Window"
CHATS_TAB = "chatrooms"
SEARCH_BUTTON_LABELS = ("검색", "Search")
SEARCH_FIELD = "_NS:20"
# Chat name label in a list row: _NS:40 (25.x and later), _NS:18 (older)
CHAT_NAME_LABELS = ("_NS:40", "_NS:18")
# The list label starts with the chat kind; the window title does not
KIND_BY_LABEL_PREFIX = {"오픈채팅, ": ROOM_KIND_OPEN, "팀채팅, ": ROOM_KIND_TEAM, "나와의 채팅, ": ROOM_KIND_SELF}
SELF_CHAT_PREFIX = "나와의 채팅, "
# A row with a member count is a group chat
MEMBER_COUNT_LABEL = "Count Label"
# File confirm sheet: one of these titles, a cancel button and one send button
FILE_SHEET_TITLES = ("파일 전송", "Send File", "사진 전송", "동영상 전송")
CANCEL_BUTTON_TITLES = ("취소", "Cancel")
# Message menu item that opens the reaction picker: the exact title only (neighbors delete and hide messages)
REACTION_MENU_TITLE = "리액션"
# Picker section that repeats reactions of the other sets
RECENT_REACTION_SET_LABELS = ("최근 사용", "Recently Used")
# Text shown on a history row whose upload did not finish
UPLOAD_FAILED_TEXTS = ("업로드 실패", "Upload Failed")
# Login screen: logo or window title proves it
LOGIN_LOGO = "Logo"
LOGIN_WINDOW_TITLES = ("log in", "로그인")
LOGIN_BUTTON_TITLES = ("로그인", "Log In", "Login")
# Dialog "logged in on another device: log it out and log in here?"
# Texts of Login_Modal_Kickout_Title in the app's own ko/en/ja string resources; the dialog itself was seen in Korean only
OTHER_DEVICE_LOGIN_TEXTS = ("다른 기기에서 로그인", "logged in on another device", "他のPCでログイン中")
