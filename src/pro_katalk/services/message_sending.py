"""Send text or files: pick exactly one chat by name, or send nothing and name the close ones."""

import contextlib
import shlex
from pathlib import Path

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_screen import ROOM_KIND_SELF
from pro_katalk.platform.platform_selection import select_chat_screen_provider
from pro_katalk.services.assistant_grants import recall_screen_title, remember_screen_title, update_grant
from pro_katalk.services.automatic_login import log_in_if_asked
from pro_katalk.services.chat_directory import open_database
from pro_katalk.services.chat_preferences import load_send_preferences
from pro_katalk.services.chat_selection import pick_room, pick_room_by_chat_id
from pro_katalk.services.confirmation_policy import (
    ACTION_REACT,
    ACTION_REPLY,
    ACTION_SEND_FILE,
    ACTION_SEND_TEXT,
    load_confirmation_policy,
)
from pro_katalk.services.file_sending import STATE_SENT, send_files_by_kind
from pro_katalk.services.outgoing_files import OutgoingFiles, prepare_outgoing_files
from pro_katalk.services.quote_reply import check_quoted, plan_quote
from pro_katalk.services.reaction_target import recall_title_for
from pro_katalk.services.reply_reaction import plan_reply_reaction, press_reply_reaction
from pro_katalk.services.room_identity import find_nickname_room, load_room_directory
from pro_katalk.services.screen_lock import hold_screen_lock
from pro_katalk.services.screen_title_room import pick_room_by_screen_title
from pro_katalk.services.send_confirmation import consume_confirmation, request_confirmation
from pro_katalk.services.sent_message_check import prepare_sent_message_check


def _files_sent_but_not_text(file_paths: list[str], error: Exception) -> ProKaTalkError:
    """Saying "nothing was sent" here would make the retry send the files a second time."""
    reason = error.code if isinstance(error, ProKaTalkError) else type(error).__name__
    # Unconfirmed means Enter was pressed: the text may or may not be in the chat
    text_state = "unknown" if reason == "send_not_confirmed" else "not_sent"
    return ProKaTalkError(
        "partly_sent",
        f"{len(file_paths)} file(s) were sent; the text was {'not confirmed' if text_state == 'unknown' else 'not sent'}",
        ["Tell the user, and check the chat", "To send the text, run send again WITHOUT --file, so no file goes twice"],
        data={"sent_files": file_paths, "text_state": text_state, "reason": reason},
    )


def _name_originals(data: dict, outgoing: OutgoingFiles) -> None:
    """The window works on the zips; the answer names the files the caller gave"""
    original_by_send_path = {file.send_path: file.original_path for file in outgoing.files}
    for key in ("sent_files", "uncertain_files", "not_sent_files", "refused_files"):
        if key in data:
            data[key] = [original_by_send_path.get(path, path) for path in data[key]]


def _send_outgoing_files(chat, outgoing: OutgoingFiles, identity) -> dict:
    """One paste per kind > proof in the database. The zips stay until the upload is seen finished"""
    outgoing.is_upload_pending = bool(outgoing.zipped)
    try:
        files_state, unconfirmed, outgoing.unproven_paths = send_files_by_kind(
            chat, outgoing.send_paths, identity.chat_id if identity else None)
    except ProKaTalkError as error:
        is_something_handed_over = bool(error.data.get("sent_files") or error.data.get("uncertain_files"))
        outgoing.is_upload_pending = outgoing.is_upload_pending and is_something_handed_over
        _name_originals(error.data, outgoing)
        raise
    outgoing.is_upload_pending = outgoing.is_upload_pending and files_state != STATE_SENT
    delivery = {"files_state": files_state}
    if unconfirmed:
        delivery["uncertain_files"] = unconfirmed
        _name_originals(delivery, outgoing)
    return delivery


def _send_files_then_text(chat, outgoing: OutgoingFiles, text: str | None, identity) -> dict:
    """Files > text > find the text in the database; the answer is what was found there"""
    file_paths = [file.original_path for file in outgoing.files]
    delivery = {}
    if file_paths:
        try:
            delivery = _send_outgoing_files(chat, outgoing, identity)
        except ProKaTalkError as error:
            if text:
                error.data["text_state"] = "not_sent"
                error.next_steps.append("The text was not sent")
            raise
    if not text:
        return delivery
    # Taken before Enter, so only a newer message counts as proof
    check = prepare_sent_message_check(identity.chat_id) if identity else None
    try:
        chat.send_text(text)
        return {**delivery, **(check.find(text) if check else {})}
    except Exception as error:
        if not file_paths:
            raise
        raise _files_sent_but_not_text(file_paths, error) from error


def _zipped_send_command(
    chat_name: str | None, chat_id: int | None, text: str | None, file_paths: list[str],
) -> str:
    """The same send with every file zipped, ready to run"""
    target = [chat_name] if chat_name is not None else (["--chat-id", str(chat_id)] if chat_id is not None else ["--me"])
    words = ["pro-katalk", "send", *target, *([text] if text else [])]
    for path in file_paths:
        words += ["--file", path]
    return shlex.join([*words, "--zip"])


def _with_done_reaction(error: Exception, reaction_result: dict | None) -> Exception:
    """A send that fails after the reaction says so, or the retry would react again"""
    if not reaction_result or "reaction" not in reaction_result:
        return error
    if not isinstance(error, ProKaTalkError):
        error = ProKaTalkError(
            "send_not_confirmed", "The reaction is on the message; the reply may not be in the chat",
            ["Check the chat before sending again"], data={"reason": type(error).__name__},
        )
    error.data["reaction"] = reaction_result
    error.next_steps.append("The reaction is already on the message: when sending again, leave out --reply-to")
    return error


def _would_ask(
    actions: list[str], chat_name: str | None, chat_id: int | None, preferences, granted_actions: tuple[str, ...] = ()
) -> bool:
    """Known before the app is looked at, from the name alone"""
    alias = preferences.find_room_alias(chat_name) if chat_name is not None else None
    title = alias.title if alias else (chat_name or "")
    if chat_name is not None and alias is None and chat_id is None:
        nickname_room = find_nickname_room(chat_name, load_room_directory())
        if nickname_room:
            title, chat_id = nickname_room.name, nickname_room.chat_id
    is_self_chat = (chat_name is None and chat_id is None) or bool(alias and alias.is_self_chat)
    policy = load_confirmation_policy().allowing(chat_id, is_self_chat, granted_actions)
    return any(
        policy.needs_confirmation(action, title, is_self_chat, alias is not None, chat_id=chat_id) for action in actions)


BYTES_PER_MEGABYTE = 1024 * 1024


def _refuse_files_over_limit(file_paths: list[str], maximum_megabytes: int) -> None:
    """Files above the limit (config max-file-size) are refused before any chat is opened"""
    too_large = [path for path in file_paths if Path(path).stat().st_size > maximum_megabytes * BYTES_PER_MEGABYTE]
    if too_large:
        raise ProKaTalkError(
            "file_too_large",
            f"A file is larger than {maximum_megabytes} MB; nothing was sent",
            ["Send a smaller file, or raise the limit with: pro-katalk config max-file-size <megabytes>"],
            data={"too_large": too_large, "maximum_megabytes": maximum_megabytes},
        )


def _recall_title(chat_id: int) -> str | None:
    """Windows and a closed database have nothing to recall"""
    if recall_screen_title(chat_id) is None:
        return None
    try:
        return recall_title_for(open_database(), chat_id)
    except ProKaTalkError:
        return None


def send_message(
    chat_name: str | None, text: str | None, file_paths: list[str], is_dry_run: bool, confirm_token: str | None = None,
    is_ask_only: bool = False, chat_id: int | None = None, reply_to_log_id: int | None = None,
    quote_log_id: int | None = None, screen_title: str | None = None, granted_actions: tuple[str, ...] = (),
    is_every_file_zipped: bool = False,
) -> CommandResult:
    """Validate > pick one chat > (dry run stops) > the user's yes > send files, then text > find it in the database.
    None = self chat, unless chat_id names the room."""
    # An empty name matches every room, so it could send to the only open one
    if chat_name is not None and not chat_name.strip():
        raise ProKaTalkError("chat_missing", "The room name is empty; nothing was sent", ["pro-katalk send --help"])
    if not text and not file_paths:
        raise ProKaTalkError("nothing_to_send", "Give a text, --file, or both", ["pro-katalk send --help"])
    resolved_paths = [str(Path(path).expanduser().resolve()) for path in file_paths]
    missing_paths = [path for path in resolved_paths if not Path(path).is_file()]
    if missing_paths:
        raise ProKaTalkError(
            "file_not_found", "A file does not exist; nothing was sent", ["Check the path"], data={"missing": missing_paths}
        )
    if quote_log_id is not None and (resolved_paths or not text):
        raise ProKaTalkError("reply_needs_text", "A quoted reply takes a text only; nothing was sent", ["pro-katalk send --help"])
    preferences = load_send_preferences()
    # Before the preview: what is shown and confirmed is what leaves
    outgoing = prepare_outgoing_files(resolved_paths, preferences.should_zip_refused_files, is_every_file_zipped)
    try:
        _refuse_files_over_limit(outgoing.send_paths, preferences.maximum_file_megabytes)
        if screen_title is None and chat_id is not None:
            screen_title = _recall_title(chat_id)

        # A dry run only looks; a call that will ask first does not log in either
        if not is_dry_run:
            asked_actions = [ACTION_REPLY if quote_log_id is not None else ACTION_SEND_TEXT] if text else []
            asked_actions += [ACTION_SEND_FILE] if resolved_paths else []
            log_in_if_asked(is_only_asking=confirm_token is None and (
                is_ask_only or _would_ask(asked_actions, chat_name, chat_id, preferences, granted_actions)))
        with hold_screen_lock(), select_chat_screen_provider().connect() as screen:
            if resolved_paths and not screen.can_send_files and not preferences.should_try_windows_file_sending:
                raise ProKaTalkError(
                    "files_not_supported_on_windows",
                    "Sending files on Windows was turned off in the settings; nothing was sent",
                    ["Send text only, or turn it back on: pro-katalk config windows-files on"],
                )
            if screen_title is not None:
                picked = pick_room_by_screen_title(screen, chat_id, screen_title, preferences)
            else:
                picked = (pick_room(screen, chat_name, preferences) if chat_id is None
                          else pick_room_by_chat_id(screen, chat_id, preferences))
            row, identity = picked.row, picked.identity
            is_alias = picked.alias is not None
            is_self_chat = row.is_self or bool(identity and identity.kind == ROOM_KIND_SELF)
            policy = load_confirmation_policy().allowing(
                identity.chat_id if identity else None, is_self_chat, granted_actions)
            quote = None if quote_log_id is None else plan_quote(quote_log_id, identity)
            # A quoted reply is its own action
            text_action = ACTION_REPLY if quote else ACTION_SEND_TEXT
            # --ask: the draft of a proposed reply gets its token and is never sent without the user's yes
            needs_confirmation = is_ask_only or picked.should_always_confirm or any(
                policy.needs_confirmation(
                    action, row.name, is_self_chat, is_alias, picked.shared_title_proof is not None,
                    identity.chat_id if identity else None)
                for action, is_included in ((text_action, bool(text)), (ACTION_SEND_FILE, bool(resolved_paths)))
                if is_included
            )
            reaction = None if reply_to_log_id is None else plan_reply_reaction(reply_to_log_id, identity)
            # A reaction that needs a yes makes the whole reply ask, so one yes covers both
            if reaction and reaction.plan:
                needs_confirmation = needs_confirmation or policy.needs_confirmation(
                    ACTION_REACT, row.name, is_self_chat, is_title_shared=picked.shared_title_proof is not None,
                    chat_id=identity.chat_id)
            shown_reaction = reaction.to_shown_dict() if reaction else None
            room = identity.to_shown_dict() if identity else None
            plan = {"chat": row.name, "file_count": len(resolved_paths), "has_text": bool(text), "is_alias": is_alias}
            if room:
                plan["room"] = room
            if outgoing.zipped:
                plan["zipped_files"] = outgoing.zipped
            if shown_reaction:
                plan["reaction"] = shown_reaction
            shown_quote = quote.to_shown_dict() if quote else None
            if shown_quote:
                plan["quote"] = shown_quote
            if is_dry_run:
                plan["needs_confirmation"] = needs_confirmation
                return CommandResult(is_ok=True, code="dry_run", summary="The chat was found; nothing was sent", data=plan)
            room_key = identity.chat_id if identity else None
            # A token that is given is always checked, also when this send would not have asked: it covers one send
            if confirm_token is not None:
                consume_confirmation(confirm_token, row.name, text, outgoing, room_key, shown_reaction, shown_quote)
            elif needs_confirmation:
                return request_confirmation(
                    row.name, text, outgoing, room_key, room, picked.should_always_confirm, shown_reaction, shown_quote)
            with screen.open_chat(row) as chat:
                # Two chats of one title: the window proves which one it is before anything goes into it
                if picked.shared_title_proof:
                    picked.shared_title_proof.verify(chat)
                    if screen_title is not None:
                        remember_screen_title(identity.chat_id, screen_title)
                if reaction:
                    # A reply that cannot go out gets no reaction either
                    if reaction.plan:
                        chat.raise_if_draft_in_input()
                    plan["reaction"] = press_reply_reaction(chat, reaction)
                try:
                    if quote:
                        with chat.quoting(quote.history, quote.index):
                            delivery = _send_files_then_text(chat, OutgoingFiles([]), text, identity)
                        plan["quote"] = check_quoted(quote, delivery)
                    else:
                        delivery = _send_files_then_text(chat, outgoing, text, identity)
                except Exception as error:
                    raise _with_done_reaction(error, plan.get("reaction")) from error
        if identity and delivery.get("log_id") is not None:
            # The text has left: a busy record must not be answered as a failed send
            with contextlib.suppress(ProKaTalkError, OSError):
                update_grant(identity.chat_id, lambda grant: grant.sent_log_ids.append(delivery["log_id"]))
        hints = ["Large files keep uploading in KakaoTalk after this returns: do not quit the app right away"]
        is_proven = delivery.get("is_delivered") or delivery.get("files_state") == STATE_SENT
        summary = "Sent: the message is in the chat" if is_proven else "Handed to KakaoTalk"
        if outgoing.zipped:
            hints.append("Sent as a zip (data.zipped_files): tell the user the receiver has to unzip it")
        if outgoing.unproven_paths:
            plan["check_in_chat_files"] = outgoing.unproven_paths
            hints.append(
                "KakaoTalk may not take this file type (data.check_in_chat_files): do not say it was sent before it is "
                "seen in the chat with read or view"
            )
        if quote and not plan["quote"]["is_quote_confirmed"]:
            return CommandResult(
                is_ok=False, code="quote_not_confirmed",
                summary="The text left, but the database does not show it as a quoted reply", data={**plan, **delivery},
                next_steps=["Do not send it again: ask the user to look at the chat"],
            )
        if delivery.get("uncertain_files"):
            return CommandResult(
                is_ok=False, code="files_not_confirmed",
                summary="Handed to KakaoTalk, but data.uncertain_files are not in the chat yet", data={**plan, **delivery},
                next_steps=["Do not send them again: ask the user to look at the chat (a long video can take a while)"],
            )
        if delivery.get("is_text_changed"):
            summary = "Sent, but the chat holds it with a different text"
            hints.append("Never send this text again: tell the user and let them look at the chat")
        return CommandResult(is_ok=True, code="sent", summary=summary, data={**plan, **delivery}, hints=hints)
    except ProKaTalkError as error:
        if error.code == "file_type_not_supported":
            # Only what did not go: files of an earlier paste must not leave twice
            # An empty list means nothing is certain to be unsent: then no command is offered
            paths_to_send = error.data.get("not_sent_files", resolved_paths)
            if paths_to_send:
                command = _zipped_send_command(chat_name, chat_id, text, paths_to_send)
                error.next_steps.append(f"To send as zip (the receiver has to unzip), after the user agrees: {command}")
        raise
    finally:
        outgoing.discard_zips()
