"""Which of two rooms of one title an open window is: rows only the wanted room has ever had, or nothing."""

import time
from bisect import bisect_right
from datetime import datetime

from pro_katalk.core.chat_models import DELETED_FOR_EVERYONE_TYPE_FLAG, TEXT_MESSAGE_TYPES, not_deleted_here_condition
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.platform.chat_screen import (
    MINIMUM_PROOF_ROWS,
    MINIMUM_PROOF_TEXTS,
    MessageLine,
    OpenedChat,
    ShownMessage,
    is_same_clock,
)

# Newest text messages a reaction target is looked for in
HISTORY_LIMIT = 150
# Rows on screen that no other chat of the title has, needed before anything is sent
MINIMUM_OWN_ROWS = 3
# A window just opened may not have drawn its rows yet: looked again this long before refusing
ROOM_DRAW_WAIT_SECONDS = 5.0
ROOM_DRAW_POLL_SECONDS = 0.5


def load_text_history(database: ChatDatabase, chat_id: int, limit: int = HISTORY_LIMIT) -> list[tuple[int, MessageLine]]:
    """(log id, line) of the newest text messages still on this computer, oldest first; limit -1 reads them all"""
    rows = database.connection.execute(
        f"SELECT logId, message, authorId, sentAt FROM NTChatMessage WHERE chatId = ? AND type IN {TEXT_MESSAGE_TYPES} "
        f"AND {not_deleted_here_condition()} ORDER BY logId DESC LIMIT ?",
        (chat_id, limit),
    ).fetchall()[::-1]
    deleted_counts = _count_deleted_below(database, chat_id, [row[0] for row in rows])
    return [
        (row[0], MessageLine(row[1] or "", row[2] == database.own_user_id, row[3] or 0, deleted_count))
        for row, deleted_count in zip(rows, deleted_counts, strict=True)
    ]


def _count_deleted_below(database: ChatDatabase, chat_id: int, log_ids: list[int]) -> list[int]:
    """For each text message (oldest first): how many messages deleted for everyone follow it before the next one.
    Each leaves a notice row on screen, so a screen ahead of or behind the database shows other counts"""
    counts = [0] * len(log_ids)
    if not log_ids:
        return counts
    deleted = database.connection.execute(
        f"SELECT logId FROM NTChatMessage WHERE chatId = ? AND logId > ? AND (type & {DELETED_FOR_EVERYONE_TYPE_FLAG}) != 0 "
        f"AND {not_deleted_here_condition()}",
        (chat_id, log_ids[0]),
    ).fetchall()
    for (log_id,) in deleted:
        counts[bisect_right(log_ids, log_id) - 1] += 1
    return counts


def has_enough_to_prove(history: list[MessageLine]) -> bool:
    recent = history[-MINIMUM_PROOF_ROWS:]
    return len(recent) == MINIMUM_PROOF_ROWS and len({line.text for line in recent}) >= MINIMUM_PROOF_TEXTS


def _is_shown_message(shown: ShownMessage, line: MessageLine) -> bool:
    """Same side and text; the time on a row that shows one, the day when a divider is on screen"""
    return (
        shown.is_own == line.is_own
        and shown.text.rstrip() == line.text.rstrip()
        and (not shown.clock_label or is_same_clock(shown.clock_label, line.sent_at))
        and (shown.day is None or shown.day == datetime.fromtimestamp(line.sent_at).date())
    )


def is_window_of(shown: list[ShownMessage], wanted: list[MessageLine]) -> bool:
    """The bottom rows run in order into the newest messages, and no row on screen is foreign to this chat.
    Unique rows alone are not enough: another chat's window can hold a few of them among its own"""
    if len(shown) < MINIMUM_PROOF_ROWS or len(wanted) < MINIMUM_PROOF_ROWS:
        return False
    bottom = zip(shown[-MINIMUM_PROOF_ROWS:], wanted[-MINIMUM_PROOF_ROWS:], strict=True)
    return all(_is_shown_message(row, line) for row, line in bottom) and all(
        any(_is_shown_message(row, line) for line in wanted) for row in shown
    )


def count_own_rows(shown: list[ShownMessage], wanted: list[MessageLine], rivals: list[list[MessageLine]]) -> int:
    """Different rows on screen that the wanted chat has and no other chat ever had.
    "Does not match the other chat" is no proof: its database may lag, or its window may be scrolled or loading"""
    rival_lines = [line for history in rivals for line in history]
    return len({
        (row.is_own, row.text.rstrip(), row.clock_label, row.day)
        for row in shown
        # A row without a time proves nothing by itself
        if row.clock_label
        and any(_is_shown_message(row, line) for line in wanted)
        and not any(_is_shown_message(row, line) for line in rival_lines)
    })


class SharedTitleProof:
    """The wanted room among the rooms of one title"""

    def __init__(self, open_database, chat_id: int, rival_chat_ids: list[int]):
        self._open_database = open_database
        self._chat_ids = [chat_id, *rival_chat_ids]

    def _histories(self) -> list[list[MessageLine]]:
        """Whole histories, wanted chat first: an old row of another chat must be recognized as its own"""
        database = self._open_database()
        return [[line for _, line in load_text_history(database, chat_id, -1)] for chat_id in self._chat_ids]

    def ensure_provable(self) -> None:
        """Before the user is asked: a chat with little history cannot be compared, this one or another"""
        if not all(has_enough_to_prove(history) for history in self._histories()):
            raise ProKaTalkError(
                "chat_id_not_proven",
                f"Another chat has this title, and one of them has too few messages in this computer's database to be "
                f"told apart ({MINIMUM_PROOF_ROWS} text messages with {MINIMUM_PROOF_TEXTS} different texts); "
                "nothing was sent",
                ["Ask the user to send this in KakaoTalk, or to rename one of the two chats"],
            )

    def verify(self, chat: OpenedChat) -> None:
        """Read the window first, then the database: opening synced the room"""
        shown = chat.shown_messages()
        wanted, *rivals = self._histories()
        if not is_window_of(shown, wanted) or count_own_rows(shown, wanted, rivals) < MINIMUM_OWN_ROWS:
            raise ProKaTalkError(
                "chat_id_not_proven",
                "The open window could not be proven to be this chat id; nothing was sent",
                ["Try again: run without --confirm (a message arriving while the window was read also causes this)",
                 "If it repeats, ask the user to open that chat, scrolled to the newest message"],
            )


class ScreenTitleProof(SharedTitleProof):
    """A title the database does not know: no other chat can be compared, so the rows alone prove the room"""

    def __init__(self, open_database, chat_id: int):
        super().__init__(open_database, chat_id, [])

    def verify(self, chat: OpenedChat) -> None:
        deadline = time.monotonic() + ROOM_DRAW_WAIT_SECONDS
        while not is_window_of(chat.shown_messages(), self._histories()[0]):
            if time.monotonic() < deadline:
                time.sleep(ROOM_DRAW_POLL_SECONDS)
                continue
            raise ProKaTalkError(
                "chat_id_not_proven",
                "The open window could not be proven to be this chat id; nothing was sent",
                ["Check the title and the chat id, then run without --confirm again"],
            )
