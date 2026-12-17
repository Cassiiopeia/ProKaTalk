"""Every Windows KakaoTalk screen identifier: fix this one file when an update breaks the screen."""

KAKAOTALK_PROCESS_NAME = "KakaoTalk.exe"
# The chat list window and every chat window share this class
WINDOW_CLASS_NAME = "EVA_Window_Dblclk"
MAIN_WINDOW_TITLE = "카카오톡"
# The message box of a chat window
MESSAGE_INPUT_CLASS_NAME = "RICHEDIT50W"
# An empty message box reports this as its text
MESSAGE_INPUT_PLACEHOLDERS = ("", "메시지 입력")

# The main window's left bar: the chats tab, where the search box finds rooms (pixels at 100% scale)
CHAT_TAB_POINT = (33, 118)
# The chat list and the chat messages are custom-drawn lists with no readable items
LIST_CONTROL_CLASS_NAME = "EVA_VH_ListControl_Dblclk"
# Height of one search result, at 100% scale
SEARCH_RESULT_HEIGHT = 72
# File send confirm window after a file is pasted into the message box (title NOT seen on a real PC yet)
FILE_SEND_DIALOG_TITLES = ("파일 전송", "Send File")
# The chat room drawer (photos, videos, files)
DRAWER_WINDOW_TITLE = "채팅방 서랍"
# Left of this is the drawer's list of other rooms, which is never captured
DRAWER_CONTENT_LEFT = 248
DRAWER_PHOTOS_TAB_POINT = (320, 196)
# Items are only clicked between the tabs and the download bar
DRAWER_ITEMS_TOP = 224
DRAWER_BOTTOM_BAR_HEIGHT = 60
# Download button, measured from the drawer's bottom right corner
DRAWER_DOWNLOAD_OFFSET = (40, 30)
# Windows save dialog: class and control ids
SAVE_DIALOG_CLASS_NAME = "#32770"
SAVE_DIALOG_FILE_NAME_ID = 1001
SAVE_DIALOG_SAVE_BUTTON_ID = 1
# Where KakaoTalk puts downloaded files, inside the Documents folder
RECEIVED_FILES_FOLDER_NAME = "카카오톡 받은 파일"

# Login screen: its window has the main title but another class than the chat list; the form is two Edit controls
# (login id, then password). A lock screen has no login id field, so two fields are what makes the login screen certain.
LOGIN_EDIT_CLASS_NAME = "Edit"
# Texts of the dialog "logged in on another device: log it out and log in here?" (seen in Korean only)
OTHER_DEVICE_LOGIN_TEXTS = ("다른 기기에서 로그인", "logged in on another device", "他のPCでログイン中")
