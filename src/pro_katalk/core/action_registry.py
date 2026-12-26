"""Every action that reaches other people, one entry each. The confirmation rule reads these instead of branching
by name; how far an action has got on each system stays in the feature catalog."""

from dataclasses import dataclass

from pro_katalk.core.setting_registry import SETTINGS_BY_KEY

MESSAGE_KIND_TEXT = "text"
MESSAGE_KIND_PHOTO = "photo"
MESSAGE_KIND_VIDEO = "video"
MESSAGE_KIND_FILE = "file"
ALL_MESSAGE_KINDS = (MESSAGE_KIND_TEXT, MESSAGE_KIND_PHOTO, MESSAGE_KIND_VIDEO, MESSAGE_KIND_FILE)


@dataclass(frozen=True)
class Action:
    key: str
    feature_key: str  # feature_catalog entry with the status per system
    is_reversible: bool  # can the user take it back in KakaoTalk without the others having seen it
    message_kinds: tuple[str, ...]
    # No defaults on purpose: a new action has to say all three, or it would quietly ask less
    is_asked_for_wide_rooms: bool  # a group of 3 or more needs a setting of that very room to go unasked
    is_covered_by_old_switch: bool  # "config confirmation off" turned it off before actions were split
    is_auto_only_by_room: bool  # unasked only in a room set directly, never by a setting for every room

    @property
    def confirm_setting_key(self) -> str:
        return f"confirm.{self.key}"

    @property
    def default_confirm(self) -> str:
        return SETTINGS_BY_KEY[self.confirm_setting_key].default


ACTIONS: tuple[Action, ...] = (
    Action("send-text", "send", False, (MESSAGE_KIND_TEXT,),
           is_asked_for_wide_rooms=False, is_covered_by_old_switch=True, is_auto_only_by_room=False),
    Action("send-file", "send", False, (MESSAGE_KIND_PHOTO, MESSAGE_KIND_VIDEO, MESSAGE_KIND_FILE),
           is_asked_for_wide_rooms=False, is_covered_by_old_switch=True, is_auto_only_by_room=False),
    Action("forward", "forward", False, ALL_MESSAGE_KINDS,
           is_asked_for_wide_rooms=True, is_covered_by_old_switch=False, is_auto_only_by_room=False),
    Action("react", "reactions", True, (MESSAGE_KIND_TEXT,),
           is_asked_for_wide_rooms=False, is_covered_by_old_switch=True, is_auto_only_by_room=False),
    Action("edit", "edit_message", False, (MESSAGE_KIND_TEXT,),
           is_asked_for_wide_rooms=False, is_covered_by_old_switch=False, is_auto_only_by_room=False),
    Action("delete", "delete_message", False, (MESSAGE_KIND_TEXT,),
           is_asked_for_wide_rooms=False, is_covered_by_old_switch=False, is_auto_only_by_room=True),
    Action("reply", "quote_reply", False, (MESSAGE_KIND_TEXT,),
           is_asked_for_wide_rooms=False, is_covered_by_old_switch=False, is_auto_only_by_room=False),
)
ACTIONS_BY_KEY = {action.key: action for action in ACTIONS}
