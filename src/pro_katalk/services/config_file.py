"""config.json on disk: the one place that reads and writes it."""

import json
import os
import shutil
from pathlib import Path

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.pro_katalk_paths import resolve_config_folder

CONFIG_FILE_NAME = "config.json"


def invalid_config() -> ProKaTalkError:
    return ProKaTalkError(
        "config_invalid",
        "config.json cannot be read; nothing was done",
        ["Tell the user; if they ask to start over, run: pro-katalk config reset (keeps a copy of the file)"],
        data={"config_path": str(resolve_config_folder() / CONFIG_FILE_NAME)},
    )


# A broken file must stop the command: silently ignoring it would read excluded chats or skip a setting
def read_config() -> dict:
    config_path = resolve_config_folder() / CONFIG_FILE_NAME
    if not config_path.exists():
        return {}
    try:
        config = json.loads(config_path.read_text(encoding="utf-8-sig"))
    except ValueError as error:
        raise invalid_config() from error
    if not isinstance(config, dict):
        raise invalid_config()
    return config


def write_config(config: dict) -> None:
    """Written beside, then swapped in: a half-written config.json would lose the user's settings."""
    folder = resolve_config_folder()
    folder.mkdir(parents=True, exist_ok=True)
    temporary_path = folder / f"{CONFIG_FILE_NAME}.new"
    temporary_path.write_text(json.dumps(config, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    os.replace(temporary_path, folder / CONFIG_FILE_NAME)


def back_up_config() -> Path | None:
    """Keep the original bytes, even if the current settings cannot be parsed."""
    config_path = resolve_config_folder() / CONFIG_FILE_NAME
    try:
        source = config_path.open("rb")
    except FileNotFoundError:
        return None
    with source:
        number = 1
        while True:
            suffix = ".previous" if number == 1 else f".previous-{number}"
            backup_path = config_path.with_name(config_path.name + suffix)
            try:
                # Windows: 텍스트 모드면 줄바꿈이 바뀌므로 바이너리로 연다
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_BINARY", 0)
                descriptor = os.open(backup_path, flags, 0o600)
            except FileExistsError:
                number += 1
                continue
            try:
                with os.fdopen(descriptor, "wb") as backup:
                    shutil.copyfileobj(source, backup)
            except BaseException:
                backup_path.unlink()
                raise
            return backup_path
