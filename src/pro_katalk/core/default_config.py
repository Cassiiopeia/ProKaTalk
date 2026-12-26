"""Default config.json, built from the setting registry: settings only, never secrets (the saved login goes to the
OS keychain)."""

import copy

from pro_katalk.core.setting_registry import NOT_WRITTEN, SAME_AS_DEFAULT, SETTINGS

CONFIG_SCHEMA_VERSION = 1


def _build_default_config() -> dict:
    config: dict = {"schema_version": CONFIG_SCHEMA_VERSION}
    for setting in SETTINGS:
        if setting.new_install_value is NOT_WRITTEN:
            continue
        value = setting.default if setting.new_install_value is SAME_AS_DEFAULT else setting.new_install_value
        *parents, name = setting.key.split(".")
        block = config
        for parent in parents:
            block = block.setdefault(parent, {})
        block[name] = copy.deepcopy(value)
    return config


DEFAULT_CONFIG: dict = _build_default_config()
