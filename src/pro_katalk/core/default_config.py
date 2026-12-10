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
}
