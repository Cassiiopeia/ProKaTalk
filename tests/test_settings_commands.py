"""Settings are changed by command: loosening safety takes a second step, tightening does not."""

import json
from pathlib import Path

import pytest

from pro_katalk.cli.main import main
from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.core.pro_katalk_paths import resolve_config_folder
from pro_katalk.services import settings
from pro_katalk.services.chat_preferences import load_send_preferences
from pro_katalk.services.room_aliases import add_room_alias, remove_room_alias
from pro_katalk.services.send_confirmation import request_confirmation


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PRO_KATALK_HOME", str(tmp_path))
    return tmp_path


def test_turning_confirmation_off_needs_its_own_token_once_and_on_needs_none():
    preview = settings.set_send_confirmation(False, None)
    assert preview.code == "change_confirmation_required"
    assert load_send_preferences().requires_confirmation
    send_token = request_confirmation("room", "text", []).data["confirm_token"]
    with pytest.raises(ProKaTalkError, match="another change"):
        settings.set_send_confirmation(False, send_token)
    token = preview.data["confirm_token"]
    assert settings.set_send_confirmation(False, token).is_ok
    assert not load_send_preferences().requires_confirmation
    assert settings.set_send_confirmation(True, None).is_ok
    with pytest.raises(ProKaTalkError):
        settings.set_send_confirmation(False, token)
    assert load_send_preferences().requires_confirmation


def test_an_always_confirm_flag_is_not_dropped_without_the_second_step():
    add_room_alias("team", "Team Room", True, False)
    assert add_room_alias("team", "Team Room", False, True).code == "change_confirmation_required"
    assert add_room_alias("other name", "Team Room", False, False).code == "change_confirmation_required"
    assert remove_room_alias("team").code == "change_confirmation_required"
    assert load_send_preferences().find_room_alias("team").should_always_confirm
    token = remove_room_alias("team").data["confirm_token"]
    assert remove_room_alias("team", token).is_ok


def test_excluding_is_immediate_and_reading_again_takes_the_second_step():
    assert settings.exclude_chat("20").is_ok
    preview = settings.include_chat("20", None)
    assert settings.show_settings().data["excluded_chat_ids"] == [20]
    assert settings.include_chat("20", preview.data["confirm_token"]).is_ok
    assert settings.show_settings().data["excluded_chat_ids"] == []


def test_a_broken_file_is_only_replaced_by_a_confirmed_reset(home):
    path = home / "config" / "config.json"
    path.parent.mkdir()
    path.write_text("{broken", encoding="utf-8")
    with pytest.raises(ProKaTalkError, match="cannot be read"):
        settings.set_self_chat_name("me")
    token = settings.reset_settings(None).data["confirm_token"]
    assert settings.reset_settings(token).is_ok
    assert (path.parent / "config.json.previous").read_text(encoding="utf-8") == "{broken"
    assert json.loads(path.read_text(encoding="utf-8"))["send"]["requires_confirmation"] is True


def test_repeated_resets_keep_previous_settings_and_report_only_real_backups():
    def reset():
        preview = settings.reset_settings(None)
        assert "copy_kept_at" not in preview.data["change"]
        outcome = settings.reset_settings(preview.data["confirm_token"])
        assert outcome.is_ok
        return outcome.data

    assert "copy_kept_at" not in reset()
    settings.exclude_chat("42")
    original_bytes = (resolve_config_folder() / "config.json").read_bytes()
    first_backup = Path(reset()["copy_kept_at"])
    assert first_backup.read_bytes() == original_bytes
    second_backup = Path(reset()["copy_kept_at"])

    assert first_backup != second_backup
    assert json.loads(first_backup.read_text(encoding="utf-8"))["excluded_chat_ids"] == [42]
    assert json.loads(second_backup.read_text(encoding="utf-8"))["excluded_chat_ids"] == []


def test_own_chat_title_and_chat_aliases_are_set_and_removed():
    assert settings.set_self_chat_name("내 방 🙂").is_ok
    assert load_send_preferences().self_chat_name == "내 방 🙂"
    settings.set_self_chat_name("")
    assert load_send_preferences().self_chat_name == ""
    settings.set_chat_alias("team", "20")
    assert settings.show_settings().data["chat_aliases"] == {"team": 20}
    settings.remove_chat_alias("team")
    assert settings.show_settings().data["chat_aliases"] == {}
    with pytest.raises(ProKaTalkError, match="No chat alias"):
        settings.remove_chat_alias("team")


@pytest.mark.parametrize(
    "arguments",
    [
        ["confirmation", "maybe"], ["confirmation"], ["self-chat"],
        ["exclude", "twenty"], ["chat-alias", "team"], ["show", "extra"],
    ],
)
def test_wrong_values_change_nothing(capsys, home, arguments):
    main(["config", *arguments])
    assert json.loads(capsys.readouterr().out)["code"] == "setting_invalid"
    assert not (home / "config" / "config.json").exists()


def test_turning_on_what_is_on_and_including_what_is_not_excluded():
    assert settings.set_send_confirmation(True, None).code == "setting_saved"
    with pytest.raises(ProKaTalkError, match="not excluded"):
        settings.include_chat("5", None)


def test_a_file_over_the_limit_is_refused_before_any_chat_is_opened(home, tmp_path):
    from pro_katalk.services import message_sending

    big_file = tmp_path / "big.bin"
    big_file.write_bytes(b"0" * (2 * 1024 * 1024))
    settings.set_maximum_file_megabytes("1")
    with pytest.raises(ProKaTalkError) as refused:
        message_sending.send_message(None, "", [str(big_file)], True)
    assert refused.value.code == "file_too_large"
    settings.set_maximum_file_megabytes("3")
    message_sending._refuse_files_over_limit([str(big_file)], load_send_preferences().maximum_file_megabytes)
