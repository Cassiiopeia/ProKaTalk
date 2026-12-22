"""Talk board posts and polls: the parts stored in a message attachment (`os` is the list of parts)."""

import json

# os[].t > what the part is
PART_TEXT = 1
PART_LINK_TO_POST = 2
PART_WRITER = 3
PART_IMAGES = 5
PART_TITLE = 7
PART_POLL = 9
PART_LINK_PREVIEW = 10


# moimMetaData meta types that hold board notices: 1 the notice shown on top, 2 the notice list
CURRENT_NOTICE_META_TYPE = 1
NOTICE_META_TYPES = (1, 2)


def _decode(value):
    """The app stores JSON inside JSON strings"""
    return json.loads(value) if isinstance(value, str) else value


def parse_board_notices(room_extra_text: str | None) -> list[dict]:
    """Notices of one room, the current one marked; each notice once"""
    try:
        metas = _decode(_decode(room_extra_text or "")["moimMetaData"])["metas"]
    except (ValueError, KeyError, TypeError):
        return []
    notices: dict[str, dict] = {}
    for meta in metas:
        if not isinstance(meta, dict) or meta.get("type") not in NOTICE_META_TYPES:
            continue
        try:
            content = _decode(meta.get("content"))
        except ValueError:
            continue
        for item in content if isinstance(content, list) else [content]:
            if not isinstance(item, dict) or not item.get("id"):
                continue
            notice = notices.setdefault(item["id"], {**item, "is_current": False})
            notice["is_current"] = notice["is_current"] or meta["type"] == CURRENT_NOTICE_META_TYPE
    return list(notices.values())


def parse_post_attachment(attachment_text: str | None) -> dict | None:
    """title, text, poll, image_count, links, post_url, writer_user_id; None when there is no post inside"""
    try:
        attachment = json.loads(attachment_text or "")
        parts = [part for part in attachment["os"] if isinstance(part, dict)]
    except (ValueError, KeyError, TypeError):
        return None
    post = {
        "title": attachment.get("title"),
        "text": "",
        "poll": None,
        "image_count": 0,
        "links": [],
        "post_url": None,
        "writer_user_id": None,
    }
    for part in parts:
        _add_part(post, part)
    return post


def _add_part(post: dict, part: dict) -> None:
    kind = part.get("t")
    if kind == PART_TEXT:
        post["text"] = part.get("ct") or ""
    elif kind == PART_TITLE:
        post["title"] = part.get("tt") or post["title"]
    elif kind == PART_POLL:
        items = [item.get("tt") for item in part.get("its") or [] if isinstance(item, dict)]
        post["poll"] = {"title": part.get("tt"), "items": items}
    elif kind == PART_IMAGES:
        post["image_count"] = len(part.get("th") or [])
    elif kind == PART_LINK_TO_POST:
        post["post_url"] = part.get("url")
    elif kind == PART_LINK_PREVIEW and isinstance(part.get("ct"), dict):
        post["links"].append({"title": part["ct"].get("title"), "url": part["ct"].get("url")})
    elif kind == PART_WRITER and isinstance(part.get("u"), dict):
        post["writer_user_id"] = part["u"].get("id")
