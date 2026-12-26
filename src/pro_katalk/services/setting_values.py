"""The value of one registered setting, checked by its kind. An unregistered key is a programming error."""

import copy

from pro_katalk.core.setting_registry import (
    KIND_BOOL,
    KIND_CHOICE,
    KIND_INTEGER,
    KIND_LIST,
    KIND_MAP,
    KIND_TEXT,
    SETTINGS_BY_KEY,
    Setting,
)
from pro_katalk.services.config_file import invalid_config, read_config


def _is_valid(setting: Setting, value) -> bool:
    if setting.kind == KIND_BOOL:
        return isinstance(value, bool)
    if setting.kind == KIND_INTEGER:
        return isinstance(value, int) and not isinstance(value, bool)
    if setting.kind == KIND_TEXT:
        return isinstance(value, str) and (setting.is_blank_allowed or bool(value.strip()))
    if setting.kind == KIND_CHOICE:
        return value in setting.choices
    return isinstance(value, {KIND_LIST: list, KIND_MAP: dict}[setting.kind])


def read_setting(key: str):
    """The stored value, the default when absent; a wrong value stops the command unless the setting is lenient"""
    setting = SETTINGS_BY_KEY[key]
    block = read_config()
    *parents, name = setting.key.split(".")
    for parent in parents:
        block = block.get(parent, {})
        if not isinstance(block, dict):
            if setting.is_strict:
                raise invalid_config()
            return copy.deepcopy(setting.default)
    if name not in block:
        return copy.deepcopy(setting.default)
    value = block[name]
    if _is_valid(setting, value):
        return value
    if setting.is_strict:
        raise invalid_config()
    return copy.deepcopy(setting.default)
