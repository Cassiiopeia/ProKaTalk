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
# The file dialog lists a refused type under this text, with one acknowledge button; seen in Korean only
REFUSED_FILE_TEXTS = ("지원하지 않는 형식",)
# Heads the list of the files the dialog would still send, after the refused ones
ACCEPTED_FILE_LIST_PREFIX = "전송할 파일"
# Message menu item that opens the reaction picker: the exact title only (neighbors delete and hide messages)
REACTION_MENU_TITLE = "리액션"
# Menu and bars of one message (Korean KakaoTalk)
REPLY_MENU_TITLE = "답장"
REPLY_BAR_SUFFIX = "답장"
EDIT_MENU_TITLE = "수정"
EDIT_BAR_LABEL = "메시지 수정"
EDIT_BUTTON_TITLE = "수정"
CLOSE_BAR_BUTTON_TITLE = "닫기"
DELETE_HERE_MENU_TITLE = "나에게서만 삭제"
# Deletes at once: KakaoTalk asks nothing, so the tool has asked before this is pressed
DELETE_EVERYONE_MENU_TITLE = "모두에게서 삭제"
# What stays in the list where a message was deleted for everyone: a centered text row that is no message
DELETED_NOTICE_TEXT = "메시지가 삭제되었습니다."
SELECTION_CONFIRM_TITLE = "확인"
SELECTION_CANCEL_TITLE = "취소"
DIALOG_ACKNOWLEDGE_TITLES = ("확인", "OK")
DELETE_SHEET_TITLE = "나에게서만 삭제"
DELETE_BUTTON_TITLE = "삭제"
# Message menu item that opens the share picker: the exact title only ("공유…" is the macOS share menu)
SHARE_MENU_TITLE = "공유"
# Share picker: a popover with this title, tabs, a search field, one row per chat
SHARE_PICKER_TITLES = ("공유 대상 선택",)
SHARE_CHATS_TAB_LABEL = "채팅"
SHARE_CONFIRM_TITLES = ("확인",)
SHARE_CANCEL_TITLES = ("취소",)
SHARE_SELF_BADGE = "badge me"
# Check mark of a picker row while it is not chosen; a chosen one carries another image name
SHARE_CHECK_PREFIX = "common btn "
# The name begins so while unchosen; dark mode adds " dark"
SHARE_UNCHECKED_IMAGE = "common btn checkoff"
# How message rows describe their attachment (Korean KakaoTalk UI, checked on 26.10.0)
PHOTO_DESCRIPTION_PATTERN = r"사진( \d+/(\d+))?"
VIDEO_DESCRIPTION = "동영상"
FILE_DESCRIPTION = "파일"
RETRY_UPLOAD_DESCRIPTION = "다시 시도"
# Picker section that repeats reactions of the other sets
RECENT_REACTION_SET_LABELS = ("최근 사용", "Recently Used")
# Text shown on a history row whose upload did not finish
UPLOAD_FAILED_TEXTS = ("업로드 실패", "Upload Failed")
# Login screen: logo or window title proves it
LOGIN_LOGO = "Logo"
LOGIN_WINDOW_TITLES = ("log in", "로그인")
LOGIN_BUTTON_TITLES = ("로그인", "Log In", "Login")
