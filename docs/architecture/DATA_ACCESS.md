# How ProKaTalk reads KakaoTalk data (macOS)

Reading uses the local database only. No network call, no KakaoTalk server API, no packet capture, and KakaoTalk may be closed or logged out. Sending is a different path: it drives the app's screen through the Accessibility API.

## What the user has to allow

| Permission | Needed for | Granted to |
|---|---|---|
| Full Disk Access | reading, search, export | the app that runs the command (terminal or agent app) |
| Accessibility | sending, login, room list from the screen | the same app |

When one is missing, the result carries `permission_request` (app, sentence to ask the user, command that opens the settings screen, command that verifies).

## From permission to messages

1. **Hardware UUID** of this Mac, from `ioreg` (`IOPlatformUUID`).
2. **Kakao user id.** The first read takes the SHA-512 of the id that the app keeps in its preferences file and searches the number range for the match (`recover-account` does it again, for example after an account change). Files of other tools are never read. Saved once, owner-only, under `~/.pro-katalk/secrets/`.
3. **File name and key.** Both are derived from the UUID and the user id (PBKDF2-HMAC-SHA256). See `core/kakao_database_key_derivation.py`. Neither is stored or printed.
4. **Open** the SQLCipher file read-only (`mode=ro`), trying compatibility 3, then 4.
5. **Query** with `services/chat_reading.py`.

## What is read today

| Table | Used for |
|---|---|
| `NTChatRoom` | room list, unread count, member count, last activity |
| `NTChatMessage` | message text, type, author, time |
| `NTUser` | sender and direct chat names |
| `NTOpenLink` | open chat names |
| `NTChatRoom.extra` (`moimMetaData`) | board notices, current one marked |
| `NTChatMessage.attachment` | files, board posts and polls (`os` parts), mentions |
| `NTChatMeta` | old-style notices (rooms the board has none for) |
| `NTChatLogMeta` | reaction counts (`content`), the user's own reactions (`extra.myRx`) |
| `NTCallHistory`, `NTEvent` | calls, schedules made in KakaoTalk |

Deleted and hidden messages keep their old text in the row (type has the 16384 bit). It is never returned and search never matches it.

| Command | Result |
|---|---|
| `chats` | newest rooms first (default 30) |
| `read X` (`messages` is the older name) | newest messages of one room (default 50, `0` for all), `--since` / `--until` |
| `search "text"` | matching messages across rooms (`LIKE`, newest first) |
| `export --chat X --output f.csv` | every message of one room, streamed row by row |

Room names are chosen in this order: own title, open chat link name, the other person's name. Chats in `excluded_chat_ids` never appear in any query.

**Own reactions.** `content.rx` lists everyone's reactions; `extra.myRx` lists the user's own and is used only while `extraRevision` equals `revision`. It is often missing for messages only others reacted to, and `react` then presses nothing. A message without reactions has none of the user's.

## Waiting for new messages

`watch` polls the size and change time of the database file and its `-wal` file once a second and runs a query only when they changed. It keeps the newest reported message number of each room in `work/watch/reported.json`; no content is stored. A run started within 15 minutes of the last one continues from that position; later it starts from now and answers `missed_while_away` with counts only. One answer holds at most 100 messages (50 per room, texts cut at 200 characters). `waiting` reads the last message of each recently active room.

**No read receipts.** `NTChatRoom.watermarkKeys` / `watermarkValues` look like each member's read position, but on the Mac checked (KakaoTalk 26.10.0) they exist for 127 of 878 rooms and, in direct chats, cover a message the other person had already answered only about two times in three. ProKaTalk therefore says "answered" or "not answered yet" and never "read".

Muted rooms are recognised by `pushAlert = 0` (room or open link); this has not been checked against a room muted on purpose. Channels are chats whose other side has `userType = 1`.

## Briefing

`briefing` reads the rooms active since `--since` (24 hours), their newest 30 messages, schedules, notices and polls in one call. Fixed rules pick the candidates; the agent judges them. `--demo` runs the same code on made-up chats in memory.

## Windows: waiting for messages

The chat list is one custom-drawn control with no element per row, so it can only be read as a picture. Windows notification access (`UserNotificationListener`) would need a permission from the user and works only when KakaoTalk raises a system notification, which has not been checked on a Windows PC; muted rooms raise none, so notifications are not used. `waiting` answers `not_implemented_on_windows`.

`watch --room` takes the chat list window's own picture every 2 seconds (`PrintWindow`, also when covered) and keeps it in memory. It recognises only the title of each shown row to find the room, then compares that row's unread mark and time with what they were; previews and other marks are not read. Nothing is opened or pressed, so nothing is marked read. `--seen` takes the unread mark and time already told of and waits for them to change; once the mark stops counting (`300+` seen) further messages within the same minute are not told again. A row that cannot be seen is never answered as silence: the watch goes on to its end, a locked screen included, counts the unseen time, and tells once a reason the user can fix. An unread mark found afterwards is reported as having come at an unknown time. Whether the picture is redrawn while the screen is locked has not been seen. An app that is not responding, a computer without a network and a KakaoTalk process without an open connection (`netstat`) count as unseen. Limits: a connection that is dead but still listed, and a picture that stopped updating while the app still answers, are not noticed; a room of the same title that is not on screen cannot be noticed; a title is matched only when read exactly (font style and case aside), so titles with emoji or a member count are refused and answered as not seen. A title read as nothing is read up to two more times, cut to its ink and written twice, the third time in grey and larger. Titles that differ only in spacing or in letters the recognition mixes up (`I` and `l`, `O` and `0`, `머` and `미`) can be taken for one another when the wanted room is not on screen and the other one is; with both on screen neither is watched (on the one PC tried, 2 of 4 shown titles could be read, 1 at some list widths); only 100% scale with the light theme was run.

## In the database but not used yet

| Where | What it could give | State |
|---|---|---|
| `NTChatMessage.localFilePath`, `.supplement` | local copies of files, reply metadata | format not verified |
| `NTChatMessage.threadId`, `NTChatThread` | replies grouped by thread | not verified |
| `NTChatFolder` | the user's chat folders | not verified |
| `NTBookmark`, `NTCalendar` | bookmarks, subscribed calendars | not verified |

Only column names were looked at for these. Check the real format before building on one.

## Limits

- Only what this Mac has synced is in the file; older history that never reached this device is not there.
- A KakaoTalk update can change the schema or the key rule.
- Windows has no database reader: the files are encrypted and no key can be derived from on-disk values on a current build (see below, and #210 for how that was checked).
- Chat content, keys and account ids never go into the repository, issues, logs or command hints.

## Windows: reading through the app

Windows has no database access here. A room is read with what KakaoTalk itself offers, on the one window whose title is exactly the requested one:

| Need | How |
|---|---|
| Open a closed room | Main window search; only when it shows exactly one chat, and the window is closed again unless its title matches |
| Text and history (`read`) | The app's chat export (Ctrl+S) into a temporary file, parsed and deleted at once. Korean app only |
| `search`, `links`, `mentions`, `export` | The same export of one room. `mentions` matches the written `@name` against the title of the user's own chat |
| Pictures of the chat | `PrintWindow` of the chat window, scrolled with posted wheel messages |
| Photos, videos, files | The chat room drawer (Ctrl+J), captured without its room list; download of the item the agent points at |

Limits: positions in the drawer and the main window are pixels at 100% scale times the window's DPI, so an app update can move them. Keys are real key presses, so hands off while a command runs. A room whose name matches several chats in the search cannot be opened. Opening or reading a room marks its messages as read.

### What stays different from macOS

| Command | Why it is not on Windows |
|---|---|
| `search`, `links`, `mentions` across all rooms | There is no database: every room would have to be opened, which marks it as read. One room works |
| `chats`, `rooms` | The chat list is one drawn control with no element per row; names could only be guessed from pictures |
| `unread`, `waiting`, `briefing` | They need the chat list or system notifications (see above); neither gives dependable text |
| `recover-account` | It only serves the database reader, and no key can be derived from on-disk values on a current build |
| `style` for a person, `style samples` | Both need account ids or message rows from the database. The default style works, and a room's style is kept under its exact title |
| `notices`, `posts`, `members`, `calls`, `events`, `attachments` | Not built yet (#210). Pictures of the window (`view`, `media`) are what can be read today. Whether the app's export or its screens could give the same output: not checked |
| `assistant` | Not built. Waiting for a call needs new messages to be noticed, and on Windows `watch` only says that something came, without its text (see above) |
| `react`, `send --quote`, `edit`, `delete` (also `--for-everyone`, on macOS since 0.36.0) | Not built. They act on one message chosen by its `log_id` from the database, which Windows does not have. Whether the app's own screen could be used to choose a message instead: not checked |
| `forward` | Not built. It takes a message by `log_id` as above. Forwarding from the app's screen: not checked |
| Controlling KakaoTalk's own window and settings | Being researched on both systems, not built on either. On Windows: not checked |

## Freshness (macOS)

The database only grows while KakaoTalk is signed in. Every read answer carries `data.freshness` with the newest message time and the sign-in state read from the app window (nothing is opened or pressed); a signed-out app, or an unknown state with no message for 24 hours, adds a warning.
