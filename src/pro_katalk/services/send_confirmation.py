"""The user's yes before a send: a one-time token tied to exactly what was shown."""

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.services.confirmation_token import CONFIRMATION_LIFETIME_SECONDS, claim_token, issue_token
from pro_katalk.services.outgoing_files import OutgoingFiles

PURPOSE = "send"


def _shown(
    room_name: str, text: str | None, outgoing: OutgoingFiles, room_key: int | None, reaction: dict | None,
    quote: dict | None,
) -> list:
    """What the token stands for: a changed room, text, file, reaction or quoted message needs a new yes."""
    files = [file.confirmation_mark() for file in outgoing.files]
    return [room_name, room_key, text, files, reaction, quote]


def request_confirmation(
    room_name: str, text: str | None, outgoing: OutgoingFiles, room_key: int | None, room: dict | None,
    is_always_confirm: bool, reaction: dict | None = None, quote: dict | None = None,
) -> CommandResult:
    """Nothing is sent: answer with what would be, and the token that sends it."""
    token = issue_token(PURPOSE, _shown(room_name, text, outgoing, room_key, reaction, quote))
    return CommandResult(
        is_ok=False,
        code="confirmation_required",
        summary="Nothing was sent: the user has to confirm the room and the content first",
        data={
            "chat": room_name,
            # kind, member count and last message: how the user tells rooms of one title apart
            "room": room,
            "text": text,
            "files": [file.original_path for file in outgoing.files],
            # The files that leave as a zip, and the name the receiver sees
            "zipped_files": outgoing.zipped,
            # The reaction that goes on the answered message first, or why none does
            "reaction": reaction,
            # The message this one quotes, or none
            "quote": quote,
            # The user wants to see every send to this room: their order alone is not the yes
            "is_always_confirm": is_always_confirm,
            "confirm_token": token,
            "expires_in_seconds": CONFIRMATION_LIFETIME_SECONDS,
        },
        next_steps=[
            "Show the user the room (with its kind, member count and last message) and the content; wait for their yes",
            f"Then run the same send command with --confirm {token}",
        ],
        hints=[
            "Add --confirm only with the user's yes to this exact message: their answer to this preview, or their "
            "order in this request that already named this room and these exact contents (see the skill)",
            "Never turn confirmation off to get a send through",
        ],
    )


def consume_confirmation(
    token: str, room_name: str, text: str | None, outgoing: OutgoingFiles, room_key: int | None,
    reaction: dict | None = None, quote: dict | None = None,
) -> None:
    """Accept a token once, for the same room and content, or raise."""
    if not claim_token(PURPOSE, token, _shown(room_name, text, outgoing, room_key, reaction, quote)):
        raise ProKaTalkError(
            "confirmation_invalid",
            "The confirmation is unknown, used, expired or for something else; nothing was sent",
            ["Run send without --confirm, show the user the new preview and ask again"],
        )
