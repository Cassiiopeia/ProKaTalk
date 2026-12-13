"""Default config.json: settings only, never secrets (the saved login goes to the OS keychain)."""

CONFIG_SCHEMA_VERSION = 1

DEFAULT_CONFIG: dict = {
    "schema_version": CONFIG_SCHEMA_VERSION,
    # Log in again by itself when KakaoTalk shows the login screen (needs a saved login)
    "auto_login": {"is_enabled": False, "maximum_attempts_per_hour": 1},
    # Short name -> chat id, so "dev team" can be used instead of the real room name
    "chat_aliases": {},
    # Chat ids that reading, searching and exporting skip
    "excluded_chat_ids": [],
    "export": {"default_format": "csv"},
    "send": {
        # Ask the user before every send. Off only when the user asks (config confirmation off); the window check always runs
        "requires_confirmation": True,
        # Windows only: the title of your own chat window, for send --me
        "self_chat_name": "",
        # What the user calls a room -> {"title": exact room title, "should_always_confirm": false}
        "room_aliases": {},
    },
}
