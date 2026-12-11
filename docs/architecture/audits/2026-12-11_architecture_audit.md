# Architecture audit: ProKaTalk (2026-12-11)

## One-line conclusion
Layers and the JSON envelope hold; the weak points are facts repeated by hand (error codes, docs) and send paths that were only tried one at a time.

## Numbers (`src/` only; `.github/` is installed template tooling)
| Item | Value |
|---|---|
| reverse-direction layer imports | 0 |
| long files / long functions | 0 / 0 |
| unhandled catch candidates | 5 |
| duplicate constants | 6 |
| tests | 22 passing |

## Top 10
"Checked" means the source was read again by a second pass. Nothing here was reproduced against the real app.

| # | Severity | Problem | Evidence (`src/pro_katalk/`) | Checked |
|---|---|---|---|---|
| 1 | high | Files are sent, then a text failure answers "nothing was sent", so a retry sends the files twice | `services/message_sending.py` `send_message`, `platform/macos/chat_window.py` `_nothing_sent` | yes |
| 2 | high | No lock between commands: clipboard, search box and room cache can be shared by two runs | `platform/macos/chat_window.py` `send_files`, `services/room_cache.py` | partly |
| 3 | high | `--me` can type into an already open window of a friend with the same name | `platform/macos/chat_window.py` `open_chat_window` | partly |
| 4 | high | `"excluded_chat_ids": "20"` is read as `{2, 0}`: the excluded chat is readable | `services/chat_preferences.py` `load_chat_preferences` | yes |
| 5 | high | Missing Accessibility permission looks like "logged out", with no `permission_request` | `platform/macos/chat_screen.py` `connect` | partly |
| 6 | high | Reading uses `ambiguous_chat` with candidates in `next`; the skill documents `chat_name_ambiguous` with `data.candidates` | `services/chat_reading.py` `resolve_chat_id` | yes |
| 7 | med | A failed upload or an unreadable input box can still be reported as `sent` | `platform/macos/chat_window.py` | partly |
| 8 | med | Many error codes are missing from `SKILL.md`; nothing compares the two | `skills/pro-katalk/SKILL.md` | no |
| 9 | med | `auto_login`, `maximum_attempts_per_hour`, `export.default_format` are never read; aliases do not work in `send` | `core/default_config.py` | no |
| 10 | med | The README install block is broken: the version section is inserted inside the code fence, and shows v0.0.1 | `README.md` "Get started" | yes |

## Smaller items
- Control characters in a message may break `.xlsx` export; a missing output folder reports `unexpected_error` with send advice.
- Usage errors are not JSON; `--limit -1` returns everything.
- Chat kind constants, the self chat prefix and the sqlcipher install hint exist twice.
- A service calls the macOS `open` command; `core/permission_request.py` holds macOS wording.
- `AGENTS.md` still says `testing/` is empty; the README has no `send` or `rooms` example.

## What is done well
- One JSON envelope; unexpected errors print only the type name.
- The window title and focus are checked before typing; ambiguity sends nothing.
- The database is opened read-only; exports are atomic, owner-only and formula-safe.
- Layer rules and the README feature table are enforced by tests.

## Could not verify
- Real UI timing, English UI room prefixes, anything on Windows.

## Candidate rules to freeze
| id | What it forbids | Current violations |
|---|---|---|
| error-code-documented | an error code raised in `src/` that `SKILL.md` does not list | many (item 8) |
