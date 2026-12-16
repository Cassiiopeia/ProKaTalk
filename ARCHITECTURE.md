# Architecture

How ProKaTalk is put together and where to make a change. Setup and usage are in the [README](README.md); rules for contributors are in [CONTRIBUTING](CONTRIBUTING.md).

## Principles

1. **One source for each fact.** KakaoTalk screen identifiers and labels, database column names and file layout each live in one place. When a KakaoTalk update breaks something, one file changes.
2. **Adding a feature means adding a file.** A command is a file in `cli/commands/`; an OS is a folder in `platform/`. No central list to edit.
3. **macOS and Windows are equal.** Shared logic never imports an OS module directly. It asks a port, and `platform/platform_selection.py` picks the implementation.
4. **Names say what things are.** No abbreviations; booleans start with `is`, `has`, `can` or `should`.
5. **Agents are users.** Every command returns the same JSON envelope with `next` and `hints`.

## Layers and dependency direction

```
cli  ->  services  ->  core  <-  platform
(commands)  (use cases)  (models, errors, paths)  (macos / windows adapters)
```

| Layer | Folder | Rule |
|---|---|---|
| Presentation | `src/pro_katalk/cli/` | Parses arguments, prints the envelope. No business rules. |
| Application | `src/pro_katalk/services/` | One use case per file. Talks to ports, never to an OS module. |
| Domain | `src/pro_katalk/core/` | Result envelope, errors, paths. Imports nothing from the other layers. |
| Infrastructure | `src/pro_katalk/platform/` | One folder per OS plus the ports (`environment_probe.py`). Only `platform_selection.py` imports the OS folders. |

`tests/architecture/test_architecture_rules.py` enforces this and a 300-line file limit (rules in `docs/architecture/rules/`).

## Folder layout

```
src/pro_katalk/
  core/        envelope, errors, paths, feature catalog, room name rule, models
  cli/         main.py, command discovery, commands/ (one file per command)
  services/    one use case per file: reading, sending, room cache, export, login, diagnosis
  platform/    ports (chat_screen, chat_database_provider, login_screen, environment_probe,
               account_id_recovery_provider, room_archive) and platform_selection.py
    macos/     screen_elements.py (every screen identifier), accessibility.py, kakaotalk_application.py, adapters
    windows/   screen_elements.py, win32_desktop.py (every win32 call), chat_window.py, adapters
  testing/     fake chat screen and database, so tests need no real KakaoTalk
skills/pro-katalk/SKILL.md      agent skill, installed with `npx skills add`
```

When a KakaoTalk update breaks the screen, look at `platform/macos/screen_elements.py` first.

How chat data is read, and what is still unused: [docs/architecture/DATA_ACCESS.md](docs/architecture/DATA_ACCESS.md).

## The result envelope

```json
{ "ok": true, "code": "ready", "summary": "one sentence", "data": {}, "next": ["command or action"], "hints": ["fact an agent would guess wrong"] }
```

Decide on `code`, never on the wording of `summary`. Exit codes: 0 success, 1 failure the caller can act on, 2 wrong usage.

## Home folder

Everything outside the repo lives under `~/.pro-katalk/` (override with `PRO_KATALK_HOME`), built only through `core/pro_katalk_paths.py`:

Captures and downloads from chats go to the system temp folder (`pro-katalk/`), not under this root; `discard` deletes them.

| Folder | Holds |
|---|---|
| `config/` | `config.json`: send settings, aliases, exclude list; written by `config` and `alias`. No secrets. |
| `secrets/` | Owner-only files (folder 0700, files 0600). The saved login goes to the OS keychain first. |
| `work/<feature>/` | Name and room caches and anything a feature needs to keep working. |
| `log/<feature>/` | Run records, never chat content. |

## How to add a command

1. Create `src/pro_katalk/cli/commands/<name>.py` exposing `COMMAND = CommandSpec(name=..., summary=..., run=...)`.
2. Put the logic in `services/`, return a `CommandResult`.
3. Declare the feature: set `feature_key` or add an entry in `core/feature_catalog.py`. A command that never touches KakaoTalk sets `is_system_independent=True` instead.
4. Add every new failure code to the failure table in `skills/pro-katalk/SKILL.md`.
5. Done. `command_discovery.py` finds it.

## How to add or extend an OS

1. Implement the ports you need in `platform/<os>/`.
2. Add the class name for that OS in `platform/platform_selection.py`; an OS left out answers `not_implemented_on_this_platform`.
3. Add a fake under `testing/` and a test under `tests/` so CI can check it without a real KakaoTalk.

## What is verified and what is not

Verified by hand on macOS: opening the encrypted database read-only from Python (`sqlcipher3`, key derived with the standard library) and reading the app's window tree through the Accessibility API (`pyobjc`). `send` was run against the self chat on KakaoTalk 26.10.0: keys posted to the KakaoTalk process work in the background, but paste is disabled there, so files need the app in front. Screen identifiers live in `platform/macos/screen_elements.py`. Sending is guarded as described in [docs/architecture/SEND_GUARD.md](docs/architecture/SEND_GUARD.md).

Found on Windows 11 with KakaoTalk 26.10.0: the chat list window and each open chat window are top-level `EVA_Window_Dblclk` windows titled with their name; the message box is one `RICHEDIT50W` child that reads `메시지 입력` when empty; the chat list and message list are single custom-drawn controls with no element per row. Chat files are under `%LOCALAPPDATA%\Kakao\KakaoTalk\users\<account>\chat_data\` and are encrypted; reading them is not built. Identifiers live in `platform/windows/screen_elements.py`. `send` was run against the self chat: the CLI takes the foreground itself, and text must be entered with `EM_REPLACESEL` because KakaoTalk ignores Enter after `WM_SETTEXT`. Not verified on Windows: group chats and a locked screen.
