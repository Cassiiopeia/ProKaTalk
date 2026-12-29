"""Forward messages with KakaoTalk's own share function: one yes, one picker row proven to be the room, then the
target room's database has to show each new message."""

import time
from dataclasses import dataclass

from pro_katalk.core.chat_models import PENDING_LOG_ID
from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_database_provider import ChatDatabase
from pro_katalk.platform.chat_screen import ROOM_KIND_SELF, SHARED_KIND_PHOTO
from pro_katalk.platform.platform_selection import select_chat_screen_provider
from pro_katalk.services.automatic_login import log_in_if_asked
from pro_katalk.services.chat_preferences import SendPreferences, load_chat_preferences, load_send_preferences
from pro_katalk.services.chat_reading import _open_chat_database, resolve_chat_id
from pro_katalk.services.chat_selection import pick_room_by_chat_id
from pro_katalk.services.confirmation_policy import ACTION_FORWARD, load_confirmation_policy
from pro_katalk.services.confirmation_token import CONFIRMATION_LIFETIME_SECONDS, claim_token, issue_token
from pro_katalk.services.forward_record import find_already_shared, forget_shared, record_shared
from pro_katalk.services.forward_selection import (
    KIND_BY_TYPE,
    SourceMessage,
    load_source_messages,
    pick_by_log_ids,
    pick_in_period,
    pick_last_bundle,
    to_preview_items,
)
from pro_katalk.services.room_identity import RoomDirectory, RoomIdentity, find_nickname_room, load_room_directory
from pro_katalk.services.screen_lock import hold_screen_lock
from pro_katalk.services.share_target import choose_share_target

PURPOSE = "forward"
OTHER_CONTENT_CODE = "forward_other_content_arrived"
# How long KakaoTalk gets to write the shared message into the target room
DELIVERY_WAIT_SECONDS = 20.0
DELIVERY_POLL_SECONDS = 0.5


@dataclass(frozen=True)
class ForwardRequest:
    source_chat: str | None  # None with is_from_me
    is_from_me: bool
    log_ids: list[int]
    is_last_bundle: bool
    since: str | None
    until: str | None
    sender: str | None
    to_name: str | None
    is_to_me: bool
    to_chat_id: int | None
    is_dry_run: bool
    is_ask_only: bool
    is_repeat: bool
    confirm_token: str | None


@dataclass(frozen=True)
class Target:
    room: RoomIdentity
    rivals: list[RoomIdentity]
    should_confirm: bool


def forward_messages(request: ForwardRequest) -> CommandResult:
    """Resolve both rooms > pick messages > refuse repeats > (dry run stops) > the user's yes > share one by one"""
    _refuse_unclear_request(request)
    database = _open_chat_database()
    directory = load_room_directory()
    if directory is None:
        raise ProKaTalkError("forward_needs_database", "Forwarding needs the local chat database (macOS); nothing was shared")
    preferences = load_send_preferences()
    source = _find_source(request, directory, database)
    target = _find_target(request, directory, preferences)
    messages = _select_messages(request, database, source.chat_id)
    log_ids = [message.log_id for message in messages]
    repeated = [] if request.is_repeat else find_already_shared(log_ids, target.room.chat_id)
    if repeated:
        raise ProKaTalkError(
            "already_shared", "Some of these were already shared to this room; nothing was shared",
            ["Tell the user. Only if they want it again: add --again"], data={"already_shared": repeated},
        )
    plan = {
        "from": {"chat": source.name, "room": source.to_shown_dict()},
        "to": {"chat": target.room.name, "room": target.room.to_shown_dict()},
        "messages": to_preview_items(messages),
        "photo_count": sum(m.line.photo_count for m in messages if m.line.kind == SHARED_KIND_PHOTO),
    }
    if request.is_dry_run:
        plan["needs_confirmation"] = target.should_confirm
        return CommandResult(is_ok=True, code="dry_run", summary="Both rooms were found; nothing was shared", data=plan)
    # The yes covers what was shown: an edited message needs a new one
    contents = [[m.log_id, m.line.kind, m.line.photo_count, m.line.text, m.size_bytes] for m in messages]
    shown = [source.chat_id, contents, target.room.chat_id]
    if request.confirm_token is not None:
        if not claim_token(PURPOSE, request.confirm_token, shown):
            raise ProKaTalkError(
                "confirmation_invalid", "The confirmation is unknown, used, expired or for something else; nothing was shared",
                ["Run forward without --confirm, show the user the new preview and ask again"],
            )
    elif target.should_confirm:
        plan["is_always_confirm"] = load_confirmation_policy().is_always_confirm(
            target.room.name, target.room.kind == ROOM_KIND_SELF)
        return _ask(plan, issue_token(PURPOSE, shown))
    delivered = _share_all(database, source, target, messages, preferences)
    return CommandResult(
        is_ok=True, code="forwarded", summary=f"Forwarded {len(messages)} message(s), each found in the target room",
        data={**plan, "delivered": delivered},
    )


def _refuse_unclear_request(request: ForwardRequest) -> None:
    choices = [bool(request.log_ids), request.is_last_bundle, bool(request.since or request.until)]
    if bool(request.source_chat) == request.is_from_me:
        raise ProKaTalkError("chat_missing", "Give the source chat or --from-me, one of them", ["pro-katalk forward --help"])
    if sum(choices) != 1:
        raise ProKaTalkError(
            "messages_missing", "Choose the messages one way: log ids, --last, or --since/--until",
            ["pro-katalk forward --help"],
        )
    if sum([request.to_name is not None, request.is_to_me, request.to_chat_id is not None]) != 1:
        raise ProKaTalkError("target_missing", "Give one of: --to, --me, --to-chat-id", ["pro-katalk forward --help"])
    if request.to_name is not None and not request.to_name.strip():
        raise ProKaTalkError("chat_missing", "The room name is empty; nothing was shared", ["pro-katalk forward --help"])


def _find_source(request: ForwardRequest, directory: RoomDirectory, database: ChatDatabase) -> RoomIdentity:
    if request.is_from_me:
        room = directory.find_self()
    else:
        room = directory.find_by_id(resolve_chat_id(request.source_chat, database))
    if room is None:
        raise ProKaTalkError("chat_not_found", "The source chat was not found; nothing was shared", ["pro-katalk chats"])
    if room.chat_id in load_chat_preferences().excluded_chat_ids:
        raise ProKaTalkError("chat_excluded", "The source chat is on the exclude list; nothing was shared")
    return room


def _find_target(request: ForwardRequest, directory: RoomDirectory, preferences: SendPreferences) -> Target:
    """--me, an id, an alias or an exact title; a title of two rooms needs the id"""
    alias = preferences.find_room_alias(request.to_name) if request.to_name else None
    if request.is_to_me or (alias and alias.is_self_chat):
        matches = [directory.find_self()]
    elif request.to_chat_id is not None:
        matches = [directory.find_by_id(request.to_chat_id)]
    else:
        nickname_room = None if alias else find_nickname_room(request.to_name, directory)
        matches = [nickname_room] if nickname_room else directory.find_named(alias.title if alias else request.to_name)
    matches = [room for room in matches if room is not None]
    if not matches:
        raise ProKaTalkError(
            "chat_not_found", "No chat has this name or id; nothing was shared", ["Take the id from: pro-katalk chats"]
        )
    if len(matches) > 1:
        raise ProKaTalkError(
            "chat_name_ambiguous", f"{len(matches)} chats have this name; nothing was shared",
            ["Ask the user which one (kind, member count, last message), then use --to-chat-id"],
            data={"candidates": [{"chat_id": room.chat_id, **room.to_shown_dict()} for room in matches]},
        )
    room = matches[0]
    if room.chat_id in load_chat_preferences().excluded_chat_ids:
        raise ProKaTalkError("chat_excluded", "The target chat is on the exclude list; nothing was shared")
    is_self = room.kind == ROOM_KIND_SELF
    rivals = [] if is_self else [other for other in directory.find_named(room.name) if other.chat_id != room.chat_id]
    should_confirm = request.is_ask_only or load_confirmation_policy().needs_confirmation(
        ACTION_FORWARD, room.name, is_self, is_title_shared=bool(rivals), chat_id=room.chat_id,
        member_count=room.member_count or None, room_kind=room.kind)
    return Target(room, rivals, should_confirm)


def _select_messages(request: ForwardRequest, database: ChatDatabase, source_chat_id: int) -> list[SourceMessage]:
    messages = load_source_messages(database, str(source_chat_id), request.since, request.until)
    if request.log_ids:
        return pick_by_log_ids(messages, request.log_ids)
    if request.is_last_bundle:
        return pick_last_bundle(messages, request.sender)
    return pick_in_period(messages, request.sender)


def _ask(plan: dict, token: str) -> CommandResult:
    return CommandResult(
        is_ok=False, code="confirmation_required",
        summary="Nothing was shared: the user has to confirm the room and the messages first",
        data={**plan, "confirm_token": token, "expires_in_seconds": CONFIRMATION_LIFETIME_SECONDS},
        next_steps=[
            "Show the user both rooms and what will be shared; wait for their yes",
            f"Then run the same forward command with --confirm {token}",
        ],
        hints=["Add --confirm only with the user's yes to this preview, or their order in this request that already "
               "named these rooms and messages (see the skill)"],
    )


def _share_all(
    database: ChatDatabase, source: RoomIdentity, target: Target, messages: list[SourceMessage],
    preferences: SendPreferences,
) -> list[dict]:
    """One share per message, oldest first; a failure stops and names what went, what may have and what did not"""
    delivered: list[dict] = []
    log_in_if_asked()
    with hold_screen_lock(), select_chat_screen_provider().connect() as screen:
        if not getattr(screen, "can_share_messages", False):
            raise ProKaTalkError("forward_not_supported", "Forwarding works on macOS only; nothing was shared")
        picked = pick_room_by_chat_id(screen, source.chat_id, preferences)
        with screen.open_chat(picked.row) as chat:
            if picked.shared_title_proof:
                picked.shared_title_proof.verify(chat)
            for position, message in enumerate(messages):
                pressed: list[bool] = []
                try:
                    delivered.append(_share_one(database, chat, source.chat_id, target, message, pressed))
                except Exception as error:
                    if not pressed and not delivered:
                        raise
                    not_started = messages[position + 1 if pressed else position:]
                    raise _stopped_midway(
                        error, len(messages), delivered, [message.log_id] if pressed else [],
                        [other.log_id for other in not_started]) from error
    return delivered


def _stopped_midway(
    error: Exception, total: int, delivered: list[dict], unknown_log_ids: list[int], remaining_log_ids: list[int]
) -> ProKaTalkError:
    reason = error.code if isinstance(error, ProKaTalkError) else type(error).__name__
    next_steps = ["Tell the user, and check the target chat"]
    if unknown_log_ids:
        next_steps.append("unknown_log_ids may have arrived: never send them again unless the user saw they did not")
    if remaining_log_ids:
        next_steps.append("Only remaining_log_ids were not tried")
    code = "partly_sent" if delivered else "forward_not_confirmed"
    summary = (f"{len(delivered)} of {total} message(s) were proven in the target chat"
               + (f", {len(unknown_log_ids)} may have been sent" if unknown_log_ids else ""))
    data = {"delivered": delivered, "unknown_log_ids": unknown_log_ids,
            "remaining_log_ids": remaining_log_ids, "reason": reason}
    # The one failure the user has to act on at once keeps its own code and words
    if reason == OTHER_CONTENT_CODE:
        code, summary = reason, f"Something else arrived in the target chat, check it now. {summary}"
        next_steps = [*error.next_steps, *next_steps]
        data["other_log_ids"] = error.data["other_log_ids"]
    return ProKaTalkError(code, summary, next_steps, data=data)


def _share_one(
    database: ChatDatabase, chat, source_chat_id: int, target: Target, message: SourceMessage, pressed: list[bool]
) -> dict:
    """pressed is filled once confirm may have been pressed: any failure after that is "unknown", not "not sent" """
    # Read again each time: a share into the source chat adds a newer message
    history = [item for item in load_source_messages(database, str(source_chat_id), None, None) if item.line]
    index = next((position for position, item in enumerate(history) if item.log_id == message.log_id), None)
    if index is None or history[index].line != message.line:
        raise ProKaTalkError("message_changed", "The message changed or is gone; nothing was shared")
    newest_before: list[int] = []
    recorded: list[dict] = []

    def before_press() -> None:
        newest_before.append(database.connection.execute(
            "SELECT coalesce(max(logId), 0) FROM NTChatMessage WHERE chatId = ? AND logId < ?",
            (target.room.chat_id, PENDING_LOG_ID),
        ).fetchone()[0])
        # Written before the press: if it cannot be written, nothing is pressed
        recorded.append(record_shared(message.log_id, target.room.chat_id))
        pressed.append(True)

    def forget_press() -> None:
        forget_shared(recorded.pop())
        pressed.clear()

    with chat.open_share_picker([item.line for item in history], index, target.room.name) as picker:
        rows = picker.search(target.room.name, target.room.kind == ROOM_KIND_SELF)
        row = choose_share_target(
            rows, target.room, target.rivals, database, load_chat_preferences().excluded_chat_ids)
        try:
            picker.send_to(row, before_press, forget_press)
        except ProKaTalkError as error:
            # The app answered an error to the press itself: the database decides
            if error.code != "share_may_have_been_sent":
                raise
    log_id = _wait_for_delivery(database, target.room.chat_id, newest_before[0], message)
    return {"source_log_id": message.log_id, "log_id": log_id}


def _wait_for_delivery(database: ChatDatabase, chat_id: int, newest_before: int, message: SourceMessage) -> int:
    """A new own message with the same kind, photo count, text and attachment. Any other new own message is
    reported as such: it may be the wrong one, or one the user sent meanwhile"""
    deadline = time.monotonic() + DELIVERY_WAIT_SECONDS
    while True:
        new_own = [item for item in load_source_messages(database, str(chat_id), None, None)
                   if item.log_id > newest_before and item.author_id == database.own_user_id]
        for item in new_own:
            if (item.line and KIND_BY_TYPE.get(item.type_code) == message.line.kind
                    and item.line.photo_count == message.line.photo_count
                    and item.line.text == message.line.text and item.fingerprint == message.fingerprint):
                return item.log_id
        if time.monotonic() >= deadline:
            if new_own:
                raise ProKaTalkError(
                    OTHER_CONTENT_CODE,
                    "Something other than the shared message arrived in the target chat: check it now",
                    ["Ask the user to look at those messages there, and to delete them if they did not send them"],
                    data={"log_id": message.log_id, "other_log_ids": [item.log_id for item in new_own]},
                )
            raise ProKaTalkError(
                "forward_not_confirmed", "Confirm was pressed but the message is not in the target chat yet",
                ["Check the target chat before trying again: it may still arrive"],
                data={"log_id": message.log_id},
            )
        time.sleep(DELIVERY_POLL_SECONDS)
