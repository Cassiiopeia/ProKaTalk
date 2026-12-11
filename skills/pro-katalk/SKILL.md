---
name: pro-katalk
description: "Read, search and export KakaoTalk chats and drive the KakaoTalk desktop app (macOS and Windows) through the pro-katalk CLI. Use when you need chat context, feedback or promises from KakaoTalk, or to send a message or file."
---

# pro-katalk

Drives the KakaoTalk desktop app on this computer through the `pro-katalk` CLI. Every command prints one JSON object: `ok`, `code`, `summary`, `data`, `next`, `hints`.

## Before you start

```bash
pro-katalk --version || pipx install git+https://github.com/Cassiiopeia/ProKaTalk
pro-katalk init        # first run: creates ~/.pro-katalk and checks this computer
pro-katalk features    # what the installed version can really do, per OS
```

Branch on `code`, run what `next` says, and trust `hints` for facts you would otherwise guess (for example: reading chats works while KakaoTalk is closed; sending needs it running and logged in).

## Commands available now

| Command | What it does |
|---|---|
| `pro-katalk init` | First-time setup: creates `~/.pro-katalk` and a default `config.json` (never overwrites), then runs the checks. `--dry-run` writes nothing |
| `pro-katalk doctor` | Read-only check of this computer: app, database file, SQLCipher, Accessibility permission, app running |
| `pro-katalk features` | Every feature with its status per OS (`works`, `unverified`, `planned`, `researching`) |
| `pro-katalk chats` / `messages` / `search` | List chats, read and search messages (needs Full Disk Access) |
| `pro-katalk send "<room>" "<text>"` | Send text in the background. `--file PATH` (repeatable) for photos, videos and files: KakaoTalk comes to the front for a few seconds. `--me` for the self chat, `--dry-run` to only find the room. On `chat_not_found` or `chat_name_ambiguous`, show `data.candidates` to the user and ask |

| `pro-katalk rooms [text] [--refresh]` | Room names from a cache (no database needed). `--refresh` takes about a minute |
| `pro-katalk export --chat X --output file.csv` | One chat to `.csv` or `.xlsx` |
| `pro-katalk login` / `auth set` | Log in again on the login screen. `auth set` is run by the user in a terminal |

## When something is missing

Run `pro-katalk doctor`. Tell the user exactly which switch to turn on and for which app (it is named in `next`), run `pro-katalk doctor --open-settings` to open the screen for them, and run `doctor` again after they restart the app. For `chat_list_not_found`, run `pro-katalk login`.

Downloading photos and files from chats is planned; run `pro-katalk features` to see what exists in the installed version before promising anything.

## Rules

- Never print, log or paste the account id, database key, password or chat content into issues, commits, PRs or notes.
- Never ask the user to paste a password into chat. Saved logins are entered at a terminal prompt and stored in the OS keychain.
- Ask before sending to a chat unless the user named it exactly. Verify the target first and prefer `--dry-run`.
- Windows behavior is unverified until a Windows PC has run it; say so instead of claiming it works.
