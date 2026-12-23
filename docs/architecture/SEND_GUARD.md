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

On Windows the check runs before the text is entered and again before Enter. If it fails in between, the text is removed.

Limits: two rooms with the same name look alike if only one of them is open. A key press after the last check still goes to whatever takes focus in that instant.

## 2. The user's yes (on by default)

`send` answers `confirmation_required` with the room, the content and a token, and sends nothing. The same command with `--confirm <token>` sends. The token is single use, lasts 10 minutes and is bound to the room, the text and each file's path, size and time. Only a hash is stored.

Off switch: `pro-katalk config confirmation off`, run when the user asks for it. It answers `change_confirmation_required` with what would change and a token, and only the same command with `--confirm <token>` writes it. `config confirmation on` applies at once. Only a literal `false` in the file turns it off.

The CLI cannot tell who typed `--confirm`. Asking the user is the agent's job, written in `skills/pro-katalk/SKILL.md`; the CLI makes sure a preview happened and that what is sent is what was previewed.

## Rooms the user has named

`send.room_aliases` maps what the user calls a room to its exact title. It is separate from `chat_aliases`, which names chat ids for reading.

```json
"room_aliases": {
  "team": { "title": "🌸 ᴛᴇᴀᴍ", "should_always_confirm": false },
  "memo": { "is_self_chat": true, "should_always_confirm": false }
}
```

The second check is skipped only when all of these hold: the send names a registered alias (case and outer spaces aside), exactly one verified room has exactly its title, and `should_always_confirm` is false. Sending by the title itself still asks. A renamed room gives `chat_not_found`; duplicate titles, or another room called like the alias, give `chat_name_ambiguous`. An entry with an unknown key stops every send with `config_invalid`, so a typo cannot switch confirmation off.

`pro-katalk alias add|list|remove` edits the entries and leaves the rest of `config.json` alone. Dropping a `should_always_confirm` flag (replacing or removing the alias, or a second name for the same room without it) takes the same token step, and so does a new name without the flag, because it makes the room send without asking. Flagged rooms ask even when confirmation is off.

Limit: a title is all there is to recognize a room by. In a one-to-one chat it is the other person's display name, so if the named room is closed or gone and someone else's open chat carries the same title, the alias reaches them. Use `--always-confirm` for rooms where that matters.

## When only part goes out

Files go first, then the text. If the text then fails, the answer is `partly_sent` with `data.sent_files` and `data.text_state` (`not_sent`, or `unknown` when Enter was already pressed), so a retry never attaches the files again.

Only one command drives KakaoTalk at a time; a second one answers `another_command_running` and does nothing.

## Settings

The user does not edit the file: `pro-katalk config` and `pro-katalk alias` write it. A change that loosens safety (confirmation off, `include`, `reset`, dropping an always-confirm flag) takes the token step; the rest applies at once. `config.sample.json` in the repository root shows every setting with its default.
