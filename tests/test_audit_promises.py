"""Promises that span files: what a failure says, one screen command at a time, and codes the skill explains."""

import ast
import re
from pathlib import Path

import pytest

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.services import message_sending
from pro_katalk.services.chat_preferences import load_chat_preferences
from pro_katalk.services.screen_lock import hold_screen_lock
from pro_katalk.testing.fake_chat_screen import FakeChatScreen

ROOT = Path(__file__).resolve().parent.parent
CODE_PATTERN = re.compile(r"[a-z]+(_[a-z]+)+")
# Every way the code builds a failure with its code as a plain argument
FAILURE_BUILDERS = {"ProKaTalkError", "_nothing_sent", "_not_opened", "_wait_for"}


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("PRO_KATALK_HOME", str(tmp_path))
    (tmp_path / "config").mkdir()
    return tmp_path


@pytest.mark.parametrize("text", ['"20"', "[true]", "[1.5]", '{"20": 1}'])
def test_a_malformed_exclude_list_stops_the_command(home, text):
    (home / "config" / "config.json").write_text('{"excluded_chat_ids": %s}' % text, encoding="utf-8")
    with pytest.raises(ProKaTalkError, match="cannot be read"):
        load_chat_preferences()


def test_a_text_failure_after_files_says_the_files_went(home, monkeypatch):
    screen = FakeChatScreen(["team"])

    def fail(text):
        raise ProKaTalkError("draft_in_input", "The chat already has unsent text; nothing was sent")

    screen.send_text = fail
    monkeypatch.setattr(message_sending, "select_chat_screen_provider", lambda: screen)
    photo = home / "photo.jpg"
    photo.write_bytes(b"jpg")
    token = message_sending.send_message("team", "hello", [str(photo)], False).data["confirm_token"]
    with pytest.raises(ProKaTalkError) as failure:
        message_sending.send_message("team", "hello", [str(photo)], False, token)
    assert failure.value.code == "partly_sent"
    assert failure.value.data["sent_files"] == [str(photo.resolve())]
    assert "nothing" not in failure.value.summary


def test_a_second_screen_command_is_refused_while_one_runs():
    with hold_screen_lock():
        with pytest.raises(ProKaTalkError, match="Another pro-katalk command"):
            with hold_screen_lock():
                pass
    with hold_screen_lock():
        pass


def _raised_codes() -> set[str]:
    codes = set()
    for path in (ROOT / "src" / "pro_katalk").rglob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", getattr(node.func, "attr", ""))
            keywords = {keyword.arg: getattr(keyword.value, "value", None) for keyword in node.keywords}
            if name in FAILURE_BUILDERS:
                values = [argument.value for argument in node.args if isinstance(argument, ast.Constant)]
            elif name == "CommandResult" and keywords.get("is_ok") is False:
                values = [keywords.get("code")]
            else:
                continue
            codes.update(value for value in values if isinstance(value, str) and CODE_PATTERN.fullmatch(value))
    return codes


def test_the_skill_explains_every_failure_code():
    skill = (ROOT / "skills" / "pro-katalk" / "SKILL.md").read_text(encoding="utf-8")
    missing = sorted(code for code in _raised_codes() if f"`{code}`" not in skill)
    assert missing == [], f"Add these codes to the failure table in skills/pro-katalk/SKILL.md: {missing}"


@pytest.mark.parametrize("name", ["README.md", "docs/i18n/README.ko.md"])
def test_no_release_text_ends_up_inside_a_code_block(name):
    blocks = (ROOT / name).read_text(encoding="utf-8").split("```")[1::2]
    assert [line for block in blocks for line in block.splitlines() if line.startswith(("## ", "<!--"))] == []
