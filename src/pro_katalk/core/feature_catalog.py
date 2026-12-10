"""Feature catalog: the single list of what ProKaTalk does and how far each OS has got (README mirrors it)."""

from dataclasses import dataclass

# works: ran on a real machine of that OS. unverified: code exists, never run on that OS.
# planned: not written yet. researching: not sure it is possible.
STATUS_WORKS = "works"
STATUS_UNVERIFIED = "unverified"
STATUS_PLANNED = "planned"
STATUS_RESEARCHING = "researching"


@dataclass(frozen=True)
class Feature:
    key: str
    summary: str
    command: str  # the command that exposes it, empty until it exists
    macos_status: str
    windows_status: str


FEATURES: tuple[Feature, ...] = (
    Feature("init", "Create ~/.pro-katalk and a default config.json, then check this computer", "init", STATUS_WORKS, STATUS_UNVERIFIED),
    Feature("doctor", "Read-only check of what is missing on this computer", "doctor", STATUS_WORKS, STATUS_UNVERIFIED),
    Feature("features", "List every feature and how far each OS has got", "features", STATUS_WORKS, STATUS_UNVERIFIED),
    Feature("read_chats", "List chats, read messages, search, open chats", "", STATUS_PLANNED, STATUS_PLANNED),
    Feature("attachments", "Photos and files in chats", "", STATUS_PLANNED, STATUS_PLANNED),
    Feature("export", "Export to CSV and Excel", "", STATUS_PLANNED, STATUS_PLANNED),
    Feature("aliases_and_exclusions", "Chat name aliases, name cache, exclude list in config.json", "", STATUS_PLANNED, STATUS_PLANNED),
    Feature("send", "Send text and files to a verified chat", "", STATUS_PLANNED, STATUS_PLANNED),
    Feature("auto_login", "Log in again when logged out, login saved in the OS keychain", "", STATUS_PLANNED, STATUS_PLANNED),
    Feature("app_controls", "Profile picture and other app controls", "", STATUS_RESEARCHING, STATUS_RESEARCHING),
)
