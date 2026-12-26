# Check before sending

A send must reach the intended room or nobody. Two independent checks do that.

## 1. The target window (always on)

No setting or flag turns this off.

| | macOS | Windows |
|---|---|---|
| Rooms that can be chosen | every row of the chat list | chat windows that are already open |
| Name matching | exact, else the one name with the same letters | exact window title only |
| Before typing | the focused element is this chat's message box | this window is in front, still has that title, is the only one with it, and its message box has keyboard focus |
| Ambiguous | nothing is sent | nothing is sent |

On macOS the database is asked first: when two rooms have the title (exact, else the same letters), the send is refused with `chat_name_ambiguous` and each candidate's kind, member count and last message, however many rows the screen shows. The screen list is read only after the search has narrowed it and its row count stopped moving; a list that does not narrow gives `chat_search_not_filtered`. The preview shows the same room facts, and the token is bound to the database room, so a different room under the same title needs a new yes. The chat with yourself is found by its badge (`send --me`, or an alias added with `--me`), so a shared title does not block it.

Windows draws the chat list and the message list as single custom controls with no element per row, so a closed room cannot be listed or verified. Only exact titles count there: with `work!` open and `work` closed, a looser match would send `work` to the wrong room.

On both systems the check runs before the text is entered and again before Enter. If it fails in between, the text is removed.

Limits: two rooms with the same name look alike if only one of them is open. A key press after the last check still goes to whatever takes focus in that instant.

## 2. The user's yes (on by default)

`send` answers `confirmation_required` with the room, the content and a token, and sends nothing. The same command with `--confirm <token>` sends. The token is single use, lasts 10 minutes and is bound to the room, the text and each file's path, size and time. Only a hash is stored. A token that is given is always checked, also for a send that would not have asked.

What asks is decided by action (`send-text`, `send-file`, `forward`, `react`) in one place (`services/confirmation_policy.py`): always-confirm room > the room's own setting > a room title shared with another room, or a forward into a group or open chat of 3 or more people or of unknown size (both ask unless that chat id was set to `auto`) > a text sent by a room's alias > the action's setting > ask. `pro-katalk config confirm show` lists both sides and `config confirm set <action> <ask|auto|default> [--room <room>]` changes one; `config confirmation on|off` sets them all. Asking less answers `change_confirmation_required` and only the same command with `--confirm <token>` writes it; for a room the token is tied to the room that was found, and a room's `auto` is kept by chat id. Files sent by an alias ask unless set otherwise.

The CLI cannot tell who typed `--confirm`. Asking the user is the agent's job, written in `skills/pro-katalk/SKILL.md`; the CLI makes sure a preview happened and that what is sent is what was previewed.

## Reactions

`react` (macOS) follows the `react` setting above and, when it asks, takes the same one-time yes as a send. It runs only when the user asks for a reaction; nothing reacts on its own. The words are resolved to one exact key before the preview; the yes is bound to that key, its set's content, the chat, the message and `--title`. The message is found by its `log_id`: every text row from it down to the newest must match the database in text, side and time (AM/PM included), and the screen must not also fit a history missing its newest 1 to 3 messages, or nothing happens. Only the menu item titled exactly `리액션` is pressed, only from the picker's browse list (locked reactions appear only in its search), and only when it cannot take one of the user's reactions away. A menu or popover already open stops the command, and every refusal closes what it opened.

A team chat or unnamed group has no title in the database: `--title` names the window by its exact title, and at least 8 text rows with at least 3 different texts must match in order. This proves the window shows the same recent text messages as the chat. It does not prove the room id: another room whose recent texts, sides and minutes are all the same would pass, and photos and other non-text messages are not compared.

Known limit: a reaction just placed on a phone and not synced to this computer yet cannot be seen.

## Rooms the user has named

`send.room_aliases` maps what the user calls a room to its exact title. It is separate from `chat_aliases`, which names chat ids for reading.

```json
"room_aliases": {
  "team": { "title": "🌸 ᴛᴇᴀᴍ", "should_always_confirm": false },
  "memo": { "is_self_chat": true, "should_always_confirm": false }
}
```

The second check is skipped only when all of these hold: the send names a registered alias (case and outer spaces aside), exactly one verified room has exactly its title, and `should_always_confirm` is false. Sending by the title itself still asks. A renamed room gives `chat_not_found`; duplicate titles, or another room called like the alias, give `chat_name_ambiguous`. The chat with yourself keeps its always-confirm flag however it is named. An entry with an unknown key stops every send with `config_invalid`, so a typo cannot switch confirmation off.

`pro-katalk alias add|list|remove` edits the entries and leaves the rest of `config.json` alone. Dropping a `should_always_confirm` flag (replacing or removing the alias, or a second name for the same room without it) takes the same token step, and so does a new name without the flag, because it makes the room send without asking; only the exact same title counts as already approved. Flagged rooms ask even when confirmation is off.

Limit: a title is all there is to recognize a room by. In a one-to-one chat it is the other person's display name, so if the named room is closed or gone and someone else's open chat carries the same title, the alias reaches them. Use `--always-confirm` for rooms where that matters.

## Sending by chat id, and proof of the send (macOS)

`send --chat-id <id>` looks the id up in the database, then runs the same checks as a send by that room's title, and refuses unless the room it picked is that id. The user's yes is asked exactly as for a title.

When other rooms have the same title, the id is sent to only through a window that proves it: the bottom 8 text rows must run in order into that room's newest messages, every row on screen must be in that room's history, and at least 3 different rows must be in that room's database history and in no other room of that title's whole history (side, text and time, and the date when a date divider is on screen). Every room of the title needs 8 text messages with 3 different texts, or nothing is sent. The window is the one already open, or the one opened from the single list row whose member count no other room of that title has. Otherwise: `chat_id_window_needed` (the user opens the wanted chat, only that one) or `chat_id_not_proven`, and nothing is sent. A title shared with an excluded chat is refused, because that chat is not read. Limit: this compares text messages, not ids. It cannot tell the chats apart when the other chat's last 8 rows are the same and its newer messages are not in the database yet.

After a text is sent, the database is searched for a new message of this account with that text in that room (only messages newer than the newest one before the send). Spaces and line breaks are ignored, and a long text is compared by the 3999 characters the database keeps. Found: `is_delivered`, `log_id`, `sent_at`. A new message of this account with another text: the same plus `is_text_changed`, and it must not be sent again. No new message within 8 seconds: `send_not_confirmed`. Without a readable database (Windows) and for files there is no such proof.

## When only part goes out

Files go first, then the text. If the text then fails, the answer is `partly_sent` with `data.sent_files` and `data.text_state` (`not_sent`, or `unknown` when Enter was already pressed), so a retry never attaches the files again.

Only one command drives KakaoTalk at a time; a second one answers `another_command_running` and does nothing.

## Settings

The user does not edit the file: `pro-katalk config` and `pro-katalk alias` write it. A change that loosens safety (confirmation off, `include`, `reset`, dropping an always-confirm flag, on Windows a new own chat title while sends to it can go out unasked) takes the token step; the rest applies at once. `config.sample.json` in the repository root shows every setting with its default.

## The assistant's time-limited yes (macOS)

`assistant on` is one yes for one room until a time; inside it `answer` sends without asking. The tool, not the skill text, holds these, whichever model calls it:

| Held by the tool | Value |
|---|---|
| Length of a grant | 7 days; 24 hours when others can make the assistant speak |
| What can go out | a reaction, a text, a quoted reply. No file, forward, delete or edit |
| What a call is | the assistant's name in the room or a calling word, at the start of a sentence with an ending such as 야, alone, or at either end of a request: a call. The word anywhere else: `maybe`, no reaction, unasked only for the user's own. A name somebody in the room has is refused |
| Which message | a call by an allowed caller, the user's follow-up, or (mode `all`) another person's message; written after the grant began and at most `answer-within-minutes` old (10, at most 60) |
| Answers | 3 per message (at most 10), 30 an hour and 100 a day per room, per person in 10 minutes, one "checking" note per message, five quick exchanges in a row then it asks |
| Content | longer than 2,000 characters (700 to others), common forms of phone, id and account numbers, e-mail, address, secrets, other room names, or a sentence copied from another chat ask first |
| Rooms | excluded rooms are neither read nor answered; always-confirm and `ask` rooms still ask |
| Callers | chosen by account id, never by a shown name |
| Stop | `assistant off`, or the user writing "그만 봐" with a calling word in the room |
| Record | `assistant log`: times, ids and results, no text; one notice to the chat with yourself when it is turned on |

An answer to somebody else's message also asks for any run of 7 or more digits, however it is written between them (only whole dates, times of day and digits the user wrote in that room pass). Sums of money and versions can ask for this reason; that is accepted. Digits in a map link count like any other number. A number that lies wholly in an answer already sent does not ask again; only one the new answer is part of. A lone "이" before a word is read as "this", not as 2.

In the chat with yourself no reaction is put on a call. Turning the assistant on again keeps the record of what it sent. When the new grant lets more people call, what others wrote before it is not heard.

### What the tool cannot stop

- The number and content checks are the last net: a number told in words, described, translated or split far apart passes

- An agent can run the preview and then pass `--confirm` itself. The CLI cannot tell who typed it. The notice and the log let the user see it afterwards
- A program with a shell on the same account can rewrite every file here, approvals and log included, or drive KakaoTalk without this tool
- The content check knows common written forms only (spaced, full-width, invisible-character and spelled-out numbers included): a number split over two messages, short passwords, paraphrase and translation pass
- Writing both the grant file and the approval file makes a grant of up to 24 hours. The tool then announces it to the chat with yourself before first using it; a program that also writes the log avoids that
- A clock set back before any command saw a grant end revives it until the old end time: nothing on disk says it ended. Setting the clock takes administrator rights
- What an agent does elsewhere (reading files, running other commands) after reading a message is outside this tool
- The call check reads words only: a mistyped jamo is missed, and a sentence that merely starts with the name and a comma wakes it (one reaction, the answer is the agent's choice)
