"""The names of the people in a room: an assistant may not be called by one of them."""

import re
import sqlite3

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.services.chat_reading import read_member_ids

NAMES_SQL = "SELECT friendNickName, displayName, nickName FROM NTUser WHERE userId IN ({marks})"
WRITER_IDS_SQL = "SELECT DISTINCT authorId FROM NTChatMessage WHERE chatId = ? AND authorId != ?"
MEMBER_IDS_SQL = "SELECT displayMemberIds FROM NTChatRoom WHERE chatId = ?"


def normalize_name(name: str) -> str:
    return "".join(name.split()).casefold()


def _list_forms(name: str) -> set[str]:
    """A Korean full name is also called without the surname: 김지훈 > 지훈"""
    plain = normalize_name(name)
    forms = {plain}
    if re.fullmatch("[가-힣]{3,4}", plain):
        forms |= {plain[1:], plain[-2:]}
    return forms


def list_member_names(database: ChatDatabase, chat_id: int) -> set[str]:
    """Everybody who wrote here and everybody the room lists, the silent ones too; normalized"""
    ids = {row[0] for row in database.connection.execute(WRITER_IDS_SQL, (chat_id, database.own_user_id))}
    try:
        row = database.connection.execute(MEMBER_IDS_SQL, (chat_id,)).fetchone()
    except sqlite3.Error:
        row = None
    ids |= set(read_member_ids(row[0]) if row else ()) - {database.own_user_id}
    if not ids:
        return set()
    rows = database.connection.execute(NAMES_SQL.format(marks=",".join("?" * len(ids))), tuple(ids)).fetchall()
    return {form for names in rows for name in names if name for form in _list_forms(name)}


def find_taken_words(database: ChatDatabase, chat_id: int, words: list[str]) -> list[str]:
    """Calling words somebody in the room also has"""
    taken = list_member_names(database, chat_id)
    return [word for word in words if normalize_name(word) in taken]


def refuse_name_of_a_member(database: ChatDatabase, chat_id: int, names: list[str]) -> None:
    """A name somebody in the room also has would be a call for either"""
    taken = list_member_names(database, chat_id)
    for name in names:
        if normalize_name(name) in taken:
            raise ProKaTalkError(
                "assistant_name_taken",
                "Somebody in this room has this name, so a call cannot be told apart; nothing was changed",
                ['Choose another name: pro-katalk style set assistant_name "<name>" --room <chat>'],
                data={"name": name},
            )
