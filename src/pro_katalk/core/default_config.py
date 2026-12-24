"""Default config.json: settings only, never secrets (the saved login goes to the OS keychain)."""

from pro_katalk.core.reaction_catalog import DEFAULT_REACTION

CONFIG_SCHEMA_VERSION = 1

DEFAULT_CONFIG: dict = {
    "schema_version": CONFIG_SCHEMA_VERSION,
    # Briefing without asking first; off until the user says so (config briefing on)
    "assistant": {"should_look_without_asking": False},
    # Log in again by itself when KakaoTalk shows the login screen (needs a saved login)
    "auto_login": {"is_enabled": False, "maximum_attempts_per_hour": 1},
    # Short name -> chat id, so "dev team" can be used instead of the real room name
    "chat_aliases": {},
    # Chat ids that reading, searching and exporting skip
    "excluded_chat_ids": [],
    # Windows only: room titles that reading and exporting skip (no chat ids there)
    "excluded_room_titles": [],
    "export": {"default_format": "csv"},
    "react": {
        # Change with: config reaction
        "default_reaction": DEFAULT_REACTION,
        # Chats where the agent may add the default reaction without asking (config auto-reaction on|off <chat>)
        "auto_chat_ids": [],
    },
    # Who is speaking and how: values by field name (style show lists them); empty means built-in
    "speaking_styles": {"default": {}, "people": {}, "rooms": {}},
    "send": {
        # Ask the user before every send. Off only when the user asks (config confirmation off); the window check always runs
        "requires_confirmation": True,
        # Windows only: the title of your own chat window, for send --me
        "self_chat_name": "",
        # Largest file one send may carry, in MB (KakaoTalk help for PC: 300 MB per file); change with: config max-file-size
        "maximum_file_megabytes": 300,
        # Windows only: files go through the app's send window; turn it off with config windows-files off
        "should_try_windows_file_sending": True,
        # What the user calls a room -> {"title": exact room title, "should_always_confirm": false}
        "room_aliases": {},
    },
}
