"""Home folder layout: every file this tool keeps outside the repo lives under one root."""

import os
import tempfile
from pathlib import Path

HOME_ENVIRONMENT_VARIABLE = "PRO_KATALK_HOME"
DEFAULT_HOME_FOLDER_NAME = ".pro-katalk"


def resolve_home_folder() -> Path:
    override = os.environ.get(HOME_ENVIRONMENT_VARIABLE)
    return Path(override) if override else Path.home() / DEFAULT_HOME_FOLDER_NAME


# config.json, aliases, exclude list: settings the user owns
def resolve_config_folder() -> Path:
    return resolve_home_folder() / "config"


# Secret files (owner only); the saved login itself goes to the OS keychain first
def resolve_secrets_folder() -> Path:
    return resolve_home_folder() / "secrets"


# Name caches and anything a feature needs to keep working
def resolve_work_folder(feature_name: str) -> Path:
    return resolve_home_folder() / "work" / feature_name


# Run records; never contains chat content
def resolve_log_folder(feature_name: str) -> Path:
    return resolve_home_folder() / "log" / feature_name


# Captures and downloads from chats: in the system temp folder, deleted by `discard` or after an hour
def resolve_temporary_folder() -> Path:
    return Path(tempfile.gettempdir()) / "pro-katalk"
