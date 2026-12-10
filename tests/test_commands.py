"""Behavior of the commands that exist: envelope shape, discovery, init safety, catalog honesty."""

import json

import pytest

from pro_katalk.cli.command_discovery import discover_commands
from pro_katalk.cli.main import main
from pro_katalk.core.feature_catalog import FEATURES, STATUS_PLANNED, STATUS_RESEARCHING, STATUS_WORKS
from pro_katalk.core.pro_katalk_paths import HOME_ENVIRONMENT_VARIABLE

ENVELOPE_KEYS = {"ok", "code", "summary", "data", "next", "hints"}


@pytest.fixture
def isolated_home(tmp_path, monkeypatch):
    # Never touch the real ~/.pro-katalk
    monkeypatch.setenv(HOME_ENVIRONMENT_VARIABLE, str(tmp_path / "home"))
    return tmp_path / "home"


def run_command(capsys, *arguments) -> dict:
    main(list(arguments))
    return json.loads(capsys.readouterr().out)


def test_every_command_prints_the_full_envelope(capsys, isolated_home):
    for command_name in ("doctor", "features", "init"):
        assert set(run_command(capsys, command_name)) == ENVELOPE_KEYS


def test_init_dry_run_writes_nothing(capsys, isolated_home):
    result = run_command(capsys, "init", "--dry-run")
    assert result["code"] == "dry_run"
    assert not isolated_home.exists()


def test_init_creates_config_once_and_never_overwrites(capsys, isolated_home):
    run_command(capsys, "init")
    config_path = isolated_home / "config" / "config.json"
    config_path.write_text('{"edited": true}', encoding="utf-8")
    second_result = run_command(capsys, "init")
    assert second_result["data"]["is_config_created"] is False
    assert json.loads(config_path.read_text(encoding="utf-8")) == {"edited": True}


def test_catalog_only_claims_works_for_commands_that_exist():
    available_command_names = set(discover_commands())
    for feature in FEATURES:
        if STATUS_WORKS in (feature.macos_status, feature.windows_status):
            assert feature.command in available_command_names, feature.key


def test_catalog_planned_features_have_no_command_yet():
    for feature in FEATURES:
        if feature.macos_status in (STATUS_PLANNED, STATUS_RESEARCHING):
            assert feature.command == "", feature.key


def test_unknown_command_exits_with_usage_code(capsys):
    assert main(["no-such-command"]) == 2
