"""The logins kept in the OS keychain, each under a short name. Passwords leave this module only to be typed."""

import getpass
import json
import re
import sys

from pro_katalk.core.command_result import CommandResult
from pro_katalk.core.errors import ProKaTalkError

KEYCHAIN_SERVICE_NAME = "pro-katalk"
EMAIL_ENTRY = "kakaotalk-email"
PASSWORD_ENTRY = "kakaotalk-password"
# The login saved by an earlier version stays where it is, under this name: moving it could lose it
FIRST_ACCOUNT_NAME = "default"
# JSON list of the other names: a keychain cannot be listed
NAMES_ENTRY = "kakaotalk-accounts"
NAME_PATTERN = re.compile(r"[\w.-]{1,30}")


def keychain():
    # Imported on use: only the login commands need it, so every other command works without it
    try:
        import keyring
    except ImportError as error:
        raise ProKaTalkError(
            "keyring_missing", "The keyring module is not installed", ["Reinstall pro-katalk, or: pip install keyring"]
        ) from error
    return keyring


def _entries(name: str) -> tuple[str, str]:
    """(address entry, password entry) of that account"""
    if name == FIRST_ACCOUNT_NAME:
        return EMAIL_ENTRY, PASSWORD_ENTRY
    return f"{EMAIL_ENTRY}:{name}", f"{PASSWORD_ENTRY}:{name}"


def _read(entry: str) -> str | None:
    return keychain().get_password(KEYCHAIN_SERVICE_NAME, entry)


def _read_other_names() -> list[str]:
    try:
        names = json.loads(_read(NAMES_ENTRY) or "[]")
    except ValueError:
        return []
    if not isinstance(names, list):
        return []
    return [name for name in names if isinstance(name, str) and NAME_PATTERN.fullmatch(name)]


def _write_other_names(names: list[str]) -> None:
    keychain().set_password(KEYCHAIN_SERVICE_NAME, NAMES_ENTRY, json.dumps(names, ensure_ascii=False))


def list_names() -> list[str]:
    """Accounts that have both an address and a password"""
    names = [FIRST_ACCOUNT_NAME, *_read_other_names()]
    return [name for name in names if all(_read(entry) for entry in _entries(name))]


def mask_address(address: str) -> str:
    local, at, domain = address.partition("@")
    return f"{local[:2]}***{at}{domain}" if at else f"{address[:3]}***"


def read_login(name: str) -> tuple[str, str]:
    email, password = (_read(entry) for entry in _entries(name))
    if not email or not password:
        raise ProKaTalkError(
            "login_not_saved", "No login is saved", ["Ask the user to run in a terminal: pro-katalk auth set"])
    return email, password


def _find_name_for(address: str) -> str | None:
    return next((name for name in list_names() if _read(_entries(name)[0]) == address), None)


def _choose_name(wanted: str | None, address: str) -> str:
    """The entry to write: the one that holds this address already, else a free name. Another address is never
    written over"""
    saved_as = _find_name_for(address)
    if wanted is None:
        if saved_as:
            return saved_as
        if not list_names():
            return FIRST_ACCOUNT_NAME
        raise ProKaTalkError(
            "login_name_needed", "Another account is saved already; nothing was changed",
            ["Give this one its own name: pro-katalk auth set <name>"], data={"names": list_names()})
    if not NAME_PATTERN.fullmatch(wanted):
        raise ProKaTalkError(
            "login_name_invalid", "A name is up to 30 letters, digits, dots, dashes or underscores; nothing was changed",
            ["pro-katalk auth set <name>"])
    if saved_as and saved_as != wanted:
        raise ProKaTalkError(
            "login_saved_under_other_name", f'This account is saved as "{saved_as}" already; nothing was changed',
            [f"pro-katalk auth set {saved_as}"])
    if wanted in list_names() and saved_as != wanted:
        raise ProKaTalkError(
            "login_name_taken", f'"{wanted}" holds another account; nothing was changed',
            [f"Use another name, or first: pro-katalk auth remove {wanted}"])
    return wanted


def save_login(wanted_name: str | None = None) -> str:
    """Asks in the terminal; returns the name saved under"""
    # A prompt only: a password in arguments or chat would be stored in histories and logs
    if not sys.stdin.isatty():
        raise ProKaTalkError(
            "terminal_required", "The password is typed by the user in a terminal",
            ["Ask the user to run: pro-katalk auth set"])
    email = input("Kakao account email: ").strip()
    password = getpass.getpass("Kakao account password (hidden): ")
    if not email or not password:
        raise ProKaTalkError("login_incomplete", "Both email and password are needed", ["pro-katalk auth set"])
    name = _choose_name(wanted_name, email)
    email_entry, password_entry = _entries(name)
    keychain().set_password(KEYCHAIN_SERVICE_NAME, email_entry, email)
    keychain().set_password(KEYCHAIN_SERVICE_NAME, password_entry, password)
    if name != FIRST_ACCOUNT_NAME and name not in _read_other_names():
        _write_other_names([*_read_other_names(), name])
    return name


def _delete(entry: str) -> None:
    if _read(entry) is not None:
        keychain().delete_password(KEYCHAIN_SERVICE_NAME, entry)


def remove_login(name: str) -> None:
    if name not in list_names():
        raise _unknown_name_error(name)
    for entry in _entries(name):
        _delete(entry)
    if name != FIRST_ACCOUNT_NAME:
        _write_other_names([other for other in _read_other_names() if other != name])


def remove_all_logins() -> None:
    for name in (FIRST_ACCOUNT_NAME, *_read_other_names()):
        for entry in _entries(name):
            _delete(entry)
    _delete(NAMES_ENTRY)


def _unknown_name_error(name: str) -> ProKaTalkError:
    return ProKaTalkError(
        "login_unknown_name", f'No login is saved as "{name}"; nothing was done', ["pro-katalk auth list"],
        data={"names": list_names()})


def pick_name(wanted: str | None, last_used: str | None, is_automatic: bool) -> str:
    """The account to log in with. Automatic: the last one that worked, never another in its place"""
    names = list_names()
    if not names:
        raise ProKaTalkError(
            "login_not_saved", "No login is saved", ["Ask the user to run in a terminal: pro-katalk auth set"])
    if wanted is not None:
        if wanted not in names:
            raise _unknown_name_error(wanted)
        return wanted
    if is_automatic and last_used is not None:
        if last_used not in names:
            raise ProKaTalkError(
                "login_account_needed", "The account used last is not saved any more; nothing was typed",
                ["Ask the user which account, then: pro-katalk login <name>"], data={"names": names})
        return last_used
    if len(names) == 1:
        return names[0]
    raise ProKaTalkError(
        "login_account_needed", "Several logins are saved; nothing was typed",
        ["Ask the user which account, then: pro-katalk login <name>"],
        data={"accounts": describe_accounts(last_used)})


def describe_accounts(last_used: str | None) -> list[dict]:
    return [
        {"name": name, "address": mask_address(_read(_entries(name)[0]) or ""), "is_last_used": name == last_used}
        for name in list_names()
    ]


def saved_result(name: str) -> CommandResult:
    return CommandResult(
        is_ok=True, code="login_saved", summary=f'The login "{name}" is saved in the OS keychain', data={"name": name})
