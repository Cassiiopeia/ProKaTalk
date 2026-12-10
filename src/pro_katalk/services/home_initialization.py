"""Home initialization: create ~/.pro-katalk, write a default config.json once, never overwrite what exists."""

import json
import os
import sys

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.default_config import DEFAULT_CONFIG
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.pro_katalk_paths import (
    resolve_config_folder,
    resolve_home_folder,
    resolve_log_folder,
    resolve_secrets_folder,
    resolve_work_folder,
)
from pro_katalk.services.environment_diagnosis import diagnose_environment

# Folder permissions: owner only, so saved secrets are not readable by other users (no effect on Windows)
OWNER_ONLY_FOLDER_MODE = 0o700
CONFIG_FILE_NAME = "config.json"


def initialize_home(is_dry_run: bool) -> CommandResult:
    config_path = resolve_config_folder() / CONFIG_FILE_NAME
    folders = [resolve_config_folder(), resolve_secrets_folder(), resolve_work_folder("cache"), resolve_log_folder("run")]
    folders_to_create = [folder for folder in folders if not folder.exists()]
    is_config_missing = not config_path.exists()

    if not is_dry_run:
        # Folders first (secrets owner-only), then the default config only when absent
        for folder in folders:
            folder.mkdir(parents=True, exist_ok=True)
        if sys.platform != "win32":
            os.chmod(resolve_secrets_folder(), OWNER_ONLY_FOLDER_MODE)
        if is_config_missing:
            config_path.write_text(json.dumps(DEFAULT_CONFIG, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    # Setup is done even when this OS has no KakaoTalk desktop app, so the reason goes in the data
    try:
        diagnosis = diagnose_environment()
        environment_data, environment_next_steps, environment_hints = diagnosis.data, diagnosis.next_steps, diagnosis.hints
    except ProKaTalkError as error:
        environment_data = {"error_code": error.code, "summary": error.summary}
        environment_next_steps, environment_hints = error.next_steps, []
    return CommandResult(
        is_ok=True,
        code="dry_run" if is_dry_run else "initialized",
        summary=(
            f"Would create {len(folders_to_create)} folder(s) under {resolve_home_folder()}"
            if is_dry_run
            else f"Ready: {resolve_home_folder()} ({len(folders_to_create)} folder(s) created)"
        ),
        data={
            "home_folder": str(resolve_home_folder()),
            "created_folders": [str(folder) for folder in folders_to_create],
            "is_config_created": is_config_missing and not is_dry_run,
            "environment": environment_data,
        },
        next_steps=environment_next_steps or ["pro-katalk features"],
        hints=[
            "init never overwrites an existing config.json and is safe to run again",
            "Saved logins go to the OS keychain, not to config.json or the secrets folder",
            *environment_hints,
        ],
    )
