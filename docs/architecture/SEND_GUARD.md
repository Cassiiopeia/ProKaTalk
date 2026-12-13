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

Windows draws the chat list and the message list as single custom controls with no element per row, so a closed room cannot be listed or verified. Only exact titles count there: with `work!` open and `work` closed, a looser match would send `work` to the wrong room.

On Windows the check runs before the text is entered and again before Enter. If it fails in between, the text is removed.

Limits: two rooms with the same name look alike if only one of them is open. A key press after the last check still goes to whatever takes focus in that instant.

## 2. The user's yes (on by default)

`send` answers `confirmation_required` with the room, the content and a token, and sends nothing. The same command with `--confirm <token>` sends. The token is single use, lasts 10 minutes and is bound to the room, the text and each file's path, size and time. Only a hash is stored.

Off switch: `send.requires_confirmation: false` in `~/.pro-katalk/config/config.json`, edited by the user. Any value other than a literal `false` keeps it on. There is no command or flag for it.

The CLI cannot tell who typed `--confirm`. Asking the user is the agent's job, written in `skills/pro-katalk/SKILL.md`; the CLI makes sure a preview happened and that what is sent is what was previewed.

## Settings

`config.sample.json` in the repository root shows every setting with its default.
