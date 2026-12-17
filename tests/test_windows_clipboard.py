"""The user's clipboard comes back after a file send. Real clipboard, so Windows only."""

import sys

import pytest

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="uses the Windows clipboard")


def test_text_on_the_clipboard_survives_a_file_paste(tmp_path):
    import win32con

    from pro_katalk.platform.windows import win32_clipboard

    win32_clipboard.restore_contents([(win32con.CF_UNICODETEXT, "내가 복사한 글")])
    saved = win32_clipboard.save_contents()
    win32_clipboard.put_files([str(tmp_path / "note.txt")])
    win32_clipboard.restore_contents(saved)
    assert (win32con.CF_UNICODETEXT, "내가 복사한 글") in win32_clipboard.save_contents()
