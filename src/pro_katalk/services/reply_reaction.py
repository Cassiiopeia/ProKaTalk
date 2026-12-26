"""The reaction put on the message being answered, before an assistant reply goes out. It never stops the reply."""

from dataclasses import dataclass

from pro_katalk.core.assistant_calls import CALL_SURE, judge_call
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.platform.chat_screen import ROOM_KIND_SELF
from pro_katalk.services.assistant_judging import read_voice
from pro_katalk.services.chat_directory import open_database
from pro_katalk.services.chat_preferences import load_chat_preferences
from pro_katalk.services.message_reacting import ReactionPlan, ReactRequest, plan_reaction, press_in_open_chat
from pro_katalk.services.reaction_counting import read_reaction_state
from pro_katalk.services.reaction_target import load_target
from pro_katalk.services.room_identity import RoomIdentity
from pro_katalk.services.setting_values import read_setting
from pro_katalk.services.speaking_styles import load_speaking_styles, resolve_chat_style


@dataclass(frozen=True)
class ReplyReaction:
    log_id: int
    plan: ReactionPlan | None
    message: str = ""
    skipped: str = ""  # why no reaction goes with this reply

    def to_shown_dict(self) -> dict:
        if self.plan is None:
            return {"log_id": self.log_id, "skipped": self.skipped}
        return {"log_id": self.log_id, "reaction": self.plan.key, "to_message": self.message}


def plan_reply_reaction(log_id: int, identity: RoomIdentity | None) -> ReplyReaction:
    """Only as the assistant, on another person's text or the user's call, with none of the user's reactions yet"""

    def skip(reason: str) -> ReplyReaction:
        return ReplyReaction(log_id, None, skipped=reason)

    if identity is None:
        return skip("room_not_identified")
    if identity.kind == ROOM_KIND_SELF:
        return skip("own_chat_has_no_reactions")
    if identity.chat_id in load_chat_preferences().excluded_chat_ids:
        return skip("chat_excluded")
    try:
        database = open_database()
        style = resolve_chat_style(database, identity.chat_id, load_speaking_styles())
        if style.is_me:
            return skip("writing_as_the_user")
        # The room's or person's own value wins over the general setting
        own_value = style.values["reply_reaction"]
        if own_value == "off" or (not own_value and not read_setting("assistant.should_react_before_reply")):
            return skip("turned_off")
        target = load_target(database, identity.chat_id, identity.name, log_id)
        line = target.history[target.index]
        # The user's own message counts only when it calls the assistant
        if line.is_own and judge_call(
                line.text, read_voice(database, identity.chat_id).words, read_setting("assistant.call_forms")) != CALL_SURE:
            return skip("own_message")
        if read_reaction_state(database, identity.chat_id, log_id).own != set():
            return skip("reaction_there_or_unknown")
        plan = plan_reaction(database, identity.chat_id, identity.name, ReactRequest(str(identity.chat_id), log_id))
    except ProKaTalkError as error:
        return skip(error.code)
    return ReplyReaction(log_id, plan, message=line.text)


def press_reply_reaction(chat, reaction: ReplyReaction) -> dict:
    """What happened, for the answer; a failure is reported and never retried"""
    if reaction.plan is None:
        return reaction.to_shown_dict()
    try:
        result = press_in_open_chat(open_database(), chat, reaction.plan)
    except ProKaTalkError as error:
        return {"log_id": reaction.log_id, "skipped": error.code}
    return {"log_id": reaction.log_id, "reaction": reaction.plan.key, "result": result.code}
