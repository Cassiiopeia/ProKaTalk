"""What an agent needs to ask the user for an OS permission only the user can switch on."""

OPEN_SETTINGS_COMMAND = "pro-katalk doctor --open-settings"
VERIFY_COMMAND = "pro-katalk doctor"


def build_permission_request(permission_name: str, application_name: str, is_restart_needed: bool) -> dict:
    restart = f", then quit and reopen {application_name}" if is_restart_needed else ""
    return {
        "permission": permission_name,
        "app": application_name,
        # Relayed to the user as is (translated into their language)
        "ask_user": (
            f"Please turn on {permission_name} for {application_name} "
            f"in System Settings > Privacy & Security{restart}."
        ),
        "open_settings": OPEN_SETTINGS_COMMAND,
        "verify": VERIFY_COMMAND,
        # Restarting the app also ends an agent session running inside it
        "ends_agent_session": is_restart_needed,
    }
