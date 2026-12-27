"""Every Windows KakaoTalk screen identifier: fix this one file when an update breaks the screen."""

KAKAOTALK_PROCESS_NAME = "KakaoTalk.exe"
# The chat list window and every chat window share this class. So does the file send window after files are dropped
# on a chat: no title (its words are drawn), no message box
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
# The send window lists a file KakaoTalk does not take (.exe) with a warning mark and name in this colour, and its
# button sends only the others, or only closes when there are none. Seen on the light theme only
REFUSED_FILE_COLOUR = (244, 85, 30)
REFUSED_FILE_COLOUR_TOLERANCE = 8
REFUSED_FILE_SMALLEST_AREA = 12
# Left of this are the file icons and thumbnails (100% scale)
REFUSED_FILE_LEFT = 60
# Never refused: photos and videos (their thumbnails may hold any colour) and zip, so a refusal never names them
NEVER_REFUSED_SUFFIXES = (".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".heic", ".mp4", ".mov", ".avi", ".wmv", ".zip")
# The one-time notice "send photos as one bundle" that comes up after the send window of two or more photos, before
# anything is sent. Its words are drawn, so only its size (100% scale) tells it apart. Enter is its OK, with bundling on
PHOTO_BUNDLE_NOTICE_SIZE = (262, 220)
# The untitled "save result" window that comes up when every file of a download is done (100% scale)
SAVE_RESULT_WINDOW_SIZE = (300, 200)
# Pixels a window may differ from its 100% size times the display scale, from rounding
WINDOW_SIZE_TOLERANCE = 3
# The chat room drawer (photos, videos, files)
DRAWER_WINDOW_TITLE = "채팅방 서랍"
# Left of this is the drawer's list of other rooms, which is never captured
DRAWER_CONTENT_LEFT = 248
DRAWER_PHOTOS_TAB_POINT = (320, 196)
# Items are only clicked between the tabs and the download bar
DRAWER_ITEMS_TOP = 224
DRAWER_BOTTOM_BAR_HEIGHT = 60
# The check circle in a thumbnail's top left corner, from that corner. Only a click there adds to the selection:
# a click elsewhere on the thumbnail selects it alone
DRAWER_CHECK_CIRCLE_OFFSET = (15, 15)
DRAWER_CHECK_CIRCLE_RADIUS = 9
# The x that clears the selection, from the left of the items and the bottom of the drawer
DRAWER_CLEAR_SELECTION_OFFSET = (28, 31)
# Scroll bar and window edge on the right, beside the items
DRAWER_SCROLL_BAR_WIDTH = 16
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
