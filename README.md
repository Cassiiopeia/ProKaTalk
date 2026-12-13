<div align="center">

<img src="assets/banner.svg" alt="ProKaTalk: read, search, export and drive KakaoTalk from the command line, built for AI agents" width="100%">

<!-- AUTO-VERSION-SECTION: DO NOT EDIT MANUALLY -->
## Latest version : v0.6.0 (2026-12-13)

**Read, search, export and drive the KakaoTalk desktop app from the command line, built for AI agents and for you.**

Every command prints one JSON object with `ok`, `code`, `summary`, `next` and `hints`, so an agent always knows what happened and what to run next.

[한국어](docs/i18n/README.ko.md) | **English**

[![CI](https://github.com/Cassiiopeia/ProKaTalk/actions/workflows/PROJECT-PYTHON-CI.yaml/badge.svg?branch=develop)](https://github.com/Cassiiopeia/ProKaTalk/actions/workflows/PROJECT-PYTHON-CI.yaml) ![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE) [![Managed with projectops](https://img.shields.io/badge/managed%20with-projectops-4f46e5)](https://github.com/Cassiiopeia/projectops)

</div>

> **Status: early development.** What works on macOS and on Windows differs; the feature table under "What works" is the current state and `pro-katalk features` prints the same on your computer. `send` asks for the user's yes before every message. Sending text on macOS runs in the background; sending files (macOS only) brings KakaoTalk to the front for a few seconds. Nothing here is affiliated with Kakao Corp.

## Why

KakaoTalk keeps your chats in an encrypted local database and has no official API. People who work through an agent (feedback in a group chat, a promise made in a DM, an export for a spreadsheet) end up copying text by hand. ProKaTalk lets the agent do it on your own computer, with your own account, and nothing leaves the machine.

## Get started

```bash
# 1. Agent skill (Claude Code, Codex, Cursor and others)
npx skills add Cassiiopeia/ProKaTalk

# 2. The CLI (PyPI release comes later)
pipx install git+https://github.com/Cassiiopeia/ProKaTalk

# 3. First-time setup, then see what this computer and this version can do
pro-katalk init
pro-katalk features
```

macOS also needs `brew install sqlcipher` for reading chats. Python 3.10 or newer.

## What works

macOS and Windows are both first-class goals. Windows work needs a Windows PC to verify, so it lands as contributors confirm each step.

<!-- features:start -->
| Feature | macOS | Windows |
|---|---|---|
| `init`: Create ~/.pro-katalk, then check this computer | works | not yet run |
| `doctor`: Check what is missing on this computer | works | works |
| `features`: List every feature and how far each OS has got | works | not yet run |
| `recover-account`: Find and save the Kakao user id so chats can be read without login | not yet run | planned |
| `chats`: List chats, read messages, search, open chats | works | planned |
| Photos and files in chats | planned | planned |
| `export`: Export to CSV and Excel | not yet run | planned |
| `chats`: Chat aliases, name cache and exclude list | not yet run | planned |
| `send`: Send text to a verified chat | works | works |
| `send`: Send photos, videos and files to a verified chat | works | planned |
| `alias`: Name rooms, then send to them without confirming each time | not yet run | works |
| `config`: Change settings by asking, without editing files | not yet run | works |
| `history`: Read a room without the database: open it, text with older messages, window captures | planned | works |
| `media`: Download a room's photos, videos and files | planned | works |
| `rooms`: Cached room names from the app screen | works | planned |
| `login`: Log in again when logged out, login saved in the OS keychain | works | planned |
| Profile picture and other app controls | researching | researching |
<!-- features:end -->

## What it looks like

```console
$ pro-katalk doctor
{
  "ok": true,
  "code": "ready",
  "summary": "Everything this computer needs is in place",
  "data": { "platform": "macos", "checks": [ { "name": "app_installed", "ok": true }, ... ] },
  "next": [],
  "hints": ["Reading chats needs the database file and sqlcipher3 only; KakaoTalk may be closed or logged out", ...]
}
```

When something is missing, `next` holds the exact command or setting to fix it, so an agent can recover without asking you.

## How it differs from kakaocli

[kakaocli](https://github.com/silver-flight-group/kakaocli) is the project this builds on. ProKaTalk is a rewrite aimed at different goals:

| | kakaocli | ProKaTalk |
|---|---|---|
| Language | Swift | Python |
| Platforms | macOS | macOS and Windows (what works on each: see the feature table) |
| Output for agents | text and JSON | one JSON envelope with `code`, `next` and `hints` on every command |
| Adding a feature | edit the command list | add one file |
| Wrong room name | send fails | close room names are returned, nothing is sent |
| Missing permission | error text | `permission_request`: the app to allow and the sentence to ask the user; `doctor --open-settings` opens the screen |
| Export | no | CSV and Excel |
| Settings and saved login | per tool | `~/.pro-katalk/`, login in the OS keychain |

## How it behaves

- **JSON only.** Parse `ok` and `code`, read `summary`, follow `next`, trust `hints` for facts you would otherwise guess.
- **Read-only database.** Chats are opened read-only. Keys and account ids are never printed or logged.
- **No file editing.** Ask your agent to change a setting; `pro-katalk config` and `alias` write it safely, and a change that loosens safety is shown to you first.
- **Everything local.** Settings live in `~/.pro-katalk/` (`config/`, `secrets/`, `work/`, `log/`). Saved logins go to the macOS Keychain or Windows Credential Manager, never into `config.json`.
- **Sending is checked twice.** The target window is verified before anything is typed, and `send` waits for your yes (`--confirm`). A room you named with `pro-katalk alias add` is sent to without asking when exactly one room matches. The second check is turned off only when you ask your agent (`pro-katalk config confirmation off`, confirmed with a one-time token); the first cannot be turned off. [How it works](docs/architecture/SEND_GUARD.md).

## Project management

This repository is initialized and managed with [projectops](https://github.com/Cassiiopeia/projectops): issues, branches, version bumps, release notes and changelog all run through it.

## Contributing

New commands and new platforms are added as new files, not by editing a central list. Start with [ARCHITECTURE.md](ARCHITECTURE.md) and [CONTRIBUTING.md](CONTRIBUTING.md). Agents: read [AGENTS.md](AGENTS.md).

## Credits

Key derivation and the app-automation approach build on [kakaocli](https://github.com/silver-flight-group/kakaocli) (MIT) by Silver Flight Group. ProKaTalk is an independent project and is not affiliated with Kakao Corp.

## License

[MIT](LICENSE)
