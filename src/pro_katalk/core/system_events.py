"""System events (someone joined, left, was removed): stored as JSON, told as one sentence."""

import json

# feedType > sentence; {names} is who it is about. Types not listed here are only reported as a system event
EVENT_SENTENCES = {
    1: "{inviter} invited {names}",
    2: "{names} left",
    4: "{names} joined",
    6: "{names} was removed",
    11: "{names} became a manager",
    12: "{names} is no longer a manager",
    14: "a message was deleted",
}
# feedType 2 with this key means the person was removed, not that they left
KICKED_KEY = "kicked"
REMOVED_EVENT_TYPE = 6


def describe_system_event(message_text: str | None) -> str:
    try:
        event = json.loads(message_text or "")
        event_type = event["feedType"]
    except (ValueError, KeyError, TypeError):
        return "(system event)"
    if event_type == 2 and event.get(KICKED_KEY):
        event_type = REMOVED_EVENT_TYPE
    sentence = EVENT_SENTENCES.get(event_type)
    if sentence is None:
        return "(system event)"
    people = event.get("members") or [event.get("member")]
    names = ", ".join(person["nickName"] for person in people if isinstance(person, dict) and person.get("nickName"))
    inviter = (event.get("inviter") or {}).get("nickName", "someone")
    return sentence.format(names=names or "someone", inviter=inviter)
