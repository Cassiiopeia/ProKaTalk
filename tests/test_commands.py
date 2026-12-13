"""Promises that span several files; everything else is covered by running the commands."""

import json
import re
from pathlib import Path

import pytest

from pro_katalk.cli.command_discovery import discover_commands
from pro_katalk.cli.main import main
from pro_katalk.core.feature_catalog import FEATURES, STATUS_WORKS
from pro_katalk.core.pro_katalk_paths import HOME_ENVIRONMENT_VARIABLE
from pro_katalk.services.feature_listing import ENGLISH, KOREAN, render_features_markdown

REPOSITORY_ROOT = Path(__file__).resolve().parent.parent
ENVELOPE_KEYS = {"ok", "code", "summary", "data", "next", "hints"}
README_FILES_BY_LANGUAGE = {ENGLISH: "README.md", KOREAN: "docs/i18n/README.ko.md"}


@pytest.fixture
def isolated_home(tmp_path, monkeypatch):
    # Never touch the real ~/.pro-katalk
    monkeypatch.setenv(HOME_ENVIRONMENT_VARIABLE, str(tmp_path / "home"))
    return tmp_path / "home"


def run_command(capsys, *arguments) -> dict:
    main(list(arguments))
    return json.loads(capsys.readouterr().out)


# Commands that need no arguments and never touch the user's chats or run a long search
ARGUMENT_FREE_SAFE_COMMANDS = ("doctor", "features", "init")


def test_every_command_prints_the_full_envelope(capsys, isolated_home):
    for command_name in ARGUMENT_FREE_SAFE_COMMANDS:
        assert set(run_command(capsys, command_name)) == ENVELOPE_KEYS


def test_init_never_overwrites_an_existing_config(capsys, isolated_home):
    run_command(capsys, "init")
    config_path = isolated_home / "config" / "config.json"
    config_path.write_text('{"edited": true}', encoding="utf-8")
    run_command(capsys, "init")
    assert json.loads(config_path.read_text(encoding="utf-8")) == {"edited": True}


def test_catalog_claims_works_only_for_commands_that_exist():
    available_command_names = set(discover_commands())
    for feature in FEATURES:
        if STATUS_WORKS in feature.status_by_platform.values():
            assert feature.command in available_command_names, feature.key


@pytest.mark.parametrize("language", [ENGLISH, KOREAN])
def test_readme_feature_table_matches_the_catalog(language):
    readme_text = (REPOSITORY_ROOT / README_FILES_BY_LANGUAGE[language]).read_text(encoding="utf-8")
    table_in_readme = re.search(r"<!-- features:start -->\n(.*?)\n<!-- features:end -->", readme_text, re.DOTALL).group(1)
    expected_table = render_features_markdown(language)
    assert table_in_readme.strip() == expected_table, f"README table is out of date. Replace it with:\n{expected_table}"


class FakeProbe:
    platform_name = "fake"
    hints = ["only this system"]

    def __init__(self, checks):
        self.checks = checks

    def run_checks(self):
        return self.checks


def test_closed_kakaotalk_is_ready_but_a_missing_prerequisite_is_not(monkeypatch):
    from pro_katalk.platform.environment_probe import EnvironmentCheck
    from pro_katalk.services import environment_diagnosis

    closed_app = EnvironmentCheck("app_running", False, "not running", "Open KakaoTalk", is_required=False)
    missing_module = EnvironmentCheck("sqlcipher_module", False, "missing", "pip install sqlcipher3")
    for checks, expected_code in (([closed_app], "ready"), ([closed_app, missing_module], "not_ready")):
        monkeypatch.setattr(environment_diagnosis, "select_environment_probe", lambda checks=checks: FakeProbe(checks))
        result = environment_diagnosis.diagnose_environment()
        assert result.code == expected_code
        assert "Open KakaoTalk" in result.next_steps
        assert "only this system" in result.hints
