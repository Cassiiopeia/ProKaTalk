"""A download must stay on KakaoTalk's hosts, never overwrite, and leave no partial file behind (made-up data only)."""

from __future__ import annotations

import io
import json
import time
import urllib.error
import urllib.request

import pytest

from pro_katalk.core.errors import ProKaTalkError
from pro_katalk.services import attachment_download
from pro_katalk.testing.fake_chat_database import FakeChatDatabaseProvider

FUTURE_MILLISECONDS = int((time.time() + 86400) * 1000)
PAST_MILLISECONDS = int((time.time() - 86400) * 1000)
FILE_BYTES = b"made-up file content"


def _database_with_file_message(link: str, expire: int = FUTURE_MILLISECONDS, size: int = len(FILE_BYTES)):
    database = FakeChatDatabaseProvider().open_chat_database()
    attachment = json.dumps({"name": "../report.txt", "url": link, "s": size, "expire": expire})
    database.connection.execute("INSERT INTO NTChatMessage VALUES (10, 50, 1, 18, '', 100, ?)", (attachment,))
    return database


class _FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *arguments):
        self.close()


def _serve(monkeypatch, content: bytes, requested: list[str]):
    def fake_open(link: str):
        requested.append(link)
        return _FakeResponse(content)

    monkeypatch.setattr(attachment_download, "_open_link", fake_open)


@pytest.mark.parametrize(
    "link", ["https://evil.example/a.txt", "https://talk.kakaocdn.net.evil.example/a.txt", "file:///etc/passwd"]
)
def test_a_link_outside_kakaotalk_hosts_is_refused_before_any_request(link, tmp_path, monkeypatch):
    requested: list[str] = []
    _serve(monkeypatch, FILE_BYTES, requested)
    with pytest.raises(ProKaTalkError) as refused:
        attachment_download.download_attachment("10", 50, 1, str(tmp_path), _database_with_file_message(link))
    assert refused.value.code == "attachment_host_refused"
    assert requested == []
    assert list(tmp_path.iterdir()) == []


def test_a_redirect_to_a_foreign_host_is_refused():
    handler = attachment_download._HostCheckingRedirects()
    request = urllib.request.Request("https://talk.kakaocdn.net/a")
    with pytest.raises(ProKaTalkError) as refused:
        handler.redirect_request(request, None, 302, "Found", {}, "https://evil.example/b")
    assert refused.value.code == "attachment_host_refused"


def test_an_expired_link_gives_its_own_code_without_a_request(tmp_path, monkeypatch):
    requested: list[str] = []
    _serve(monkeypatch, FILE_BYTES, requested)
    database = _database_with_file_message("https://talk.kakaocdn.net/a", expire=PAST_MILLISECONDS)
    with pytest.raises(ProKaTalkError) as expired:
        attachment_download.download_attachment("10", 50, 1, str(tmp_path), database)
    assert expired.value.code == "attachment_expired"
    assert requested == []


def test_a_file_the_server_dropped_reports_expired_and_leaves_nothing(tmp_path, monkeypatch):
    def gone(link: str):
        raise urllib.error.HTTPError(link, 410, "Gone", {}, None)

    monkeypatch.setattr(attachment_download, "_open_link", gone)
    database = _database_with_file_message("https://talk.kakaocdn.net/a")
    with pytest.raises(ProKaTalkError) as dropped:
        attachment_download.download_attachment("10", 50, 1, str(tmp_path), database)
    assert dropped.value.code == "attachment_expired"
    assert list(tmp_path.iterdir()) == []


def test_an_existing_file_is_never_overwritten_and_a_broken_download_leaves_nothing(tmp_path, monkeypatch):
    requested: list[str] = []
    _serve(monkeypatch, FILE_BYTES, requested)
    database = _database_with_file_message("http://dn.talk.kakao.com/a")
    (tmp_path / "report.txt").write_bytes(b"mine")
    result = attachment_download.download_attachment("10", 50, 1, str(tmp_path), database)
    assert (tmp_path / "report.txt").read_bytes() == b"mine"
    assert (tmp_path / "report (2).txt").read_bytes() == FILE_BYTES
    assert requested == ["https://dn.talk.kakao.com/a"]
    assert result.code == "attachment_saved"
    # Short download (size differs from the database) > code and no leftover file
    _serve(monkeypatch, b"cut", requested)
    with pytest.raises(ProKaTalkError) as incomplete:
        attachment_download.download_attachment("10", 50, 1, str(tmp_path), database)
    assert incomplete.value.code == "attachment_incomplete"
    assert sorted(path.name for path in tmp_path.iterdir()) == ["report (2).txt", "report.txt"]
