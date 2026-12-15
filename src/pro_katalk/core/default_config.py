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
        # Largest file one send may carry, in MB (KakaoTalk help for PC: 300 MB per file); change with: config max-file-size
        "maximum_file_megabytes": 300,
        # Windows only: try file sending although it has not run on a real PC yet (config windows-files on|off)
        "should_try_windows_file_sending": False,
        # What the user calls a room -> {"title": exact room title, "should_always_confirm": false}
        "room_aliases": {},
    },
}
