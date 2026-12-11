---
name: pro-katalk
description: "Send KakaoTalk messages, photos, videos and files, list rooms, read, search and export chats, and log in again, through the pro-katalk CLI on this computer. Use for any KakaoTalk request, including ones given remotely (카톡, 카카오톡, 'OO방에 보내줘', 'OO방 뭐 왔어')."
---

# pro-katalk

Drives the KakaoTalk desktop app on this computer. Every command prints one JSON object: `ok`, `code`, `summary`, `data`, `next`, `hints`. Decide on `code`, run what `next` says.

## Before you start

```bash
pro-katalk --version || pipx install git+https://github.com/Cassiiopeia/ProKaTalk
pro-katalk init        # first run only
pro-katalk doctor      # what works here right now
```

## Commands

| Want | Command |
|---|---|
| Send text (runs in the background) | `pro-katalk send "<room>" "<text>"` |
| Send photos, videos, files (KakaoTalk comes to the front for a few seconds) | `pro-katalk send "<room>" --file PATH [--file PATH ...]` |
| Send to the user's own chat | `pro-katalk send --me "<text>"` |
| Check the room without sending | add `--dry-run` |
| Find a room, with its kind | `pro-katalk rooms "<part>"`; first time or after changes: `rooms --refresh` (about a minute) |
| Read and search (needs Full Disk Access) | `pro-katalk chats`, `messages --chat X`, `search "<text>"` |
| Export one chat | `pro-katalk export --chat X --output file.csv` (or `.xlsx`) |
| Log in again | `pro-katalk login` |

Spaces, punctuation, emoji and special font styles (small capitals, bold) in a room name may be left out: one clear match is sent to, anything else is refused. Styled names are found through the room cache, so run `rooms --refresh` once.

## When something fails

| `code` | What you do |
|---|---|
| `chat_not_found`, `chat_name_ambiguous` | Show `data.candidates`, ask which one, send with that exact name. Never pick for the user |
| `chat_list_not_found` | Run `pro-katalk login`. If it says `login_not_needed`, ask the user to unlock KakaoTalk |
| `login_not_saved` | Ask the user to run `pro-katalk auth set` in a terminal. Never ask for the password in chat |
| `login_failed`, `login_form_not_found`, `login_button_disabled` | Ask the user to finish device verification or log in by hand. Do not retry in a loop |
| `login_attempted_recently` | Stop. One attempt per hour protects the account |
| `kakaotalk_folder_blocked` | Full Disk Access is off: follow **Ask the user for a permission**. Sending still works meanwhile |
| `account_id_unknown` | Run `pro-katalk recover-account` (about a minute, no login) |
| `screen_locked` | Ask the user to unlock the computer |
| `app_not_running` | `open -b com.kakao.KakaoTalkMac`, then retry |
| `upload_failed`, `send_not_confirmed` | The message may be in the chat as failed. Tell the user; check the chat before sending again, so nothing is sent twice |
| `draft_in_input` | The user has unsent text in that chat. Ask them to send or clear it |
| `chat_input_not_focused`, `chat_not_opened`, `input_not_found`, `file_dialog_missing` | Nothing was sent. Wait a moment and retry once; then report |
| `unexpected_error` | Run `doctor`, check the chat before retrying, report |

## Ask the user for a permission

When `data.permission_request` (or `data.permission_requests` from `doctor`) is present, only the user can fix it. Do not retry, and do not just report the error.

1. Run `open_settings`, so the right screen is already open.
2. Send the user `ask_user`, translated into their language. If they are away (remote control), send it as a notification too, when you have that tool.
3. If `ends_agent_session` is true, say that reopening the app ends this session and what to ask again afterwards. Finish everything that does not need the permission first.
4. If the user asks you to flip the switch and you can control the desktop, do it; the user approves the password or Touch ID prompt themselves.
5. Run `verify`. Continue only when the check is ok.

## Rules

- Send only when the user asked, to the room they named. A file or text goes out immediately.
- Never print, log or commit the account id, database key, password or chat content.
- Never ask the user to paste a password into chat.
- Not available yet: downloading attachments from chats, Windows.
