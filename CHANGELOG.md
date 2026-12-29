# Changelog

**Current version:** 0.41.1  
**Last updated:** 2026-12-29T02:01:22Z  

---

## [0.41.1] - 2026-12-29

**PR:** #418  

**Bug fixes**
- macOS: photos, videos and other files given in one `send` are now pasted one kind at a time, after a mixed paste was once seen with KakaoTalk closing. After every paste the app must still be running and the files must show up in the chat
- When a send stops partway, the answer says which files went, which may have and which did not. A file that is still uploading or not yet seen is never reported as sent, and only files that certainly did not go are offered again

---

## [0.41.0] - 2026-12-28

**PR:** #417  

**New features**
- Windows (not yet verified on the real chat list): `watch --room` now warns when the watched title can be mistaken for a similar one, such as titles that differ only in a space or in `I` and `l`, `O` and `0`, or `머` and `미`

**Bug fixes**
- Windows: a room title in the chat list that was read as nothing, mostly a name of one to three letters, is read once more. On drawn titles 324 of 576 pictures are now read exactly, 289 before

---

## [0.40.1] - 2026-12-27

**PR:** #414  

**New features**
- Windows (not yet verified): `watch --room "<exact title>"` says that something new came into one room, without opening it or marking it read. Receiving a real new message with this command has not been seen yet. Two limits: a room whose title cannot be read from the screen cannot be watched, and once a room's unread mark stops at 300+, further messages within the same minute are not told

**Bug fixes**
- Windows: a file KakaoTalk refuses (such as `.exe`) is no longer reported as sent. Nothing is sent and the zipped command is offered. When no refusal mark is seen for a type that could be refused, the answer asks to check the chat
- After you cancel the "logged in on another device" question, the typed password is now removed after a few seconds instead of about a minute (the cancel case was not yet seen on the real app)

---

## [0.40.0] - 2026-12-27

**PR:** #408  

**New features**
- A file KakaoTalk refuses, such as `.apk`, is now sent as a zip of the same name. The preview and the answer say so, and the receiver unzips it. `config zip-refused-files off` turns this off
- `send --zip` sends any file as a zip. Another refused type now answers with the file names and that ready command, and the refusal window is closed so the next send works
- `login --take-over` (macOS): when you say to log the other device out, KakaoTalk's question is confirmed and the login finishes in one step

**Bug fixes**
- After the "logged in on another device" question, the typed password is no longer removed while the question is still open. Your own confirm now finishes the login, on macOS and Windows

---

## [0.39.1] - 2026-12-27

**PR:** #403  

**Improvements**
- README: the banner at the top now uses the page's look and hero line, and the Korean README shows a Korean banner

---

## [0.39.0] - 2026-12-27

**PR:** #400  

**Improvements**
- Project page: a shared link now shows a picture in the page's look, with the hero line and a KakaoTalk room, and a Korean one for the Korean page
- Windows: a room can have its own speaking style, kept under the room's exact title
- README and documentation: rows that a release was seen doing on macOS are marked as working there

---

## [0.38.3] - 2026-12-27

**PR:** #393  

**Bug fixes**
- When you pressed OK on the "other device" question and came back to the sign-in screen, you can now sign in to the same account once more without waiting an hour. The total of three sign-ins per hour stays as it was

---

## [0.38.2] - 2026-12-27

**PR:** #389  

**Improvements**
- Windows: reading a room now waits longer (up to 40 seconds) for the "Save as" window. If it still fails, only the windows the tool opened are closed
- Windows: the "log out of your other device" question is now reported as its own case. The tool does not press anything in it

**Bug fixes**
- Windows: after an export, a room you opened in the meantime is no longer closed
- When the assistant's kept window cannot be used, the answer now says that it is still open and new messages are still marked as read (macOS)

---

## [0.38.1] - 2026-12-26

**PR:** #384  

**Bug fixes**
- Since 0.37.0, `delete` (on this computer only) stopped without deleting in rooms that show a "deleted for everyone" notice (macOS)
- In those rooms, `forward` could not forward older messages and in rare cases could pick the message next to the one asked for (reproduced on a fake screen) (macOS)
- The kept room window is used only when it is KakaoTalk's own window and it can be found (macOS)

---

## [0.38.0] - 2026-12-26

**PR:** #381  

**New features**
- Save several logins under names and choose one: `auth set <name>`, `auth list`, `login <name>`. Removing one asks for confirmation
- The login you saved before stays as it is, under the name `default`
- Automatic login uses only the account that logged in last

**Known limit**
- If you sign in to another account by hand in KakaoTalk, the tool does not know about it

---

## [0.37.0] - 2026-12-26

**PR:** #378  

**New features**
- Faster reaction when you call the assistant, as a setting per room that is off by default: `assistant on <chat> --until <time> --keep-window` (macOS). It keeps the room window open. In 5 calls the median was 3.3 seconds (slowest 3.6), against about 9 seconds without it
- While this is on, new messages in that room are marked as read right away
- When the assistant has ended, the next assistant command closes the window the tool opened

---

## [0.36.1] - 2026-12-26

**PR:** #376  

**Bug fixes**
- A message you deleted only on this computer no longer shows its text in `read`, `search` and other commands. It reads as `(deleted message)`
- The installed skill and plugin now state the same version as the release

---

## [0.36.0] - 2026-12-26

**PR:** #371  

**New features**
- Delete your own text message for everyone with `delete <chat> <log_id> --for-everyone` (macOS). It asks you every time, because KakaoTalk removes it at once

**Improvements**
- When you call the assistant, its reaction appears in about 9 seconds instead of about 24 (18 seconds the first time), and it is no longer left out on a fresh setup (macOS)

**Bug fixes**
- Forwarding to yourself works in dark mode (macOS)
- Editing, deleting or quoting a message that has scrolled out of view works, and a menu that opens late no longer swallows your next message (macOS)
- After a successful login you are no longer blocked from logging in again for an hour (up to three logins an hour)

---

## [0.35.2] - 2026-12-26

**PR:** #360  

**Bug fixes**
- The assistant asks less often: a number already contained in answers it has sent no longer needs your approval again, and the Korean word "this" next to a number is no longer read as a digit
- The assistant keeps track of the messages it sent after it is turned off and on again
- No reaction is added when you call the assistant in the chat with yourself
- New releases are now published to GitHub, npm and PyPI automatically

---

## [0.35.1] - 2026-12-26

**PR:** #357  

**Bug fixes**
- A KakaoTalk that is open but not receiving is now told apart from a quiet day: it says when the app does not answer or has no network connection, and waiting for messages or for a call ends with the reason (macOS)
- When every room is much quieter than usual for the time of day, waiting says so once and goes on
- KakaoTalk is never quit or reopened without asking you

---

## [0.35.0] - 2026-12-26

**PR:** #352  

**New features**
- Hand one chat room to the assistant until a time you choose, then call it by its name: it reacts to your call and answers without asking each time (macOS)
- It turns off when the time is up, or when you tell it to stop in that room
- Only you can call it unless you name other people or allow anyone
- Anything that looks like a phone, account or ID number, a password or an address is shown to you before it goes out
- Give the assistant its own name, per room if you like
- React and reply in one command in team chats and unnamed groups

**Bug fixes**
- A reaction is tried again when a busy chat moves the message
- A closing chat window is waited for before the next one opens

---

## [0.33.1] - 2026-12-26

**PR:** #345  

**Bug fixes**
- The settings table now teaches the real commands for speaking style, so "write as me" no longer fails.
- One room nickname works for reading and for sending. Sending by a nickname asks first as usual.
- Rooms can be hidden and brought back by name.
- "Ask me for this room" now holds when the room is named by its nickname, and a room that is not found is refused instead of saved.
- Unread messages of a single room can be read, and the answer says how many of how many were read.
- For a message sent by mistake, the first answer is to delete it for everyone on the phone.

---

## [0.33.0] - 2026-12-26

**PR:** #337  

**New features**
- Logging in again by itself, off until you turn it on with `config auto-login on`. When KakaoTalk shows the login screen, a command logs in once with your saved login and tells you. If KakaoTalk is in use on another computer, that one may be logged out. Not yet tried on a real login screen.
- It never does so while the screen is locked, while you are using the computer, or after another device logged in. An old `auto_login` value does not turn it on.

**Bug fixes**
- Saving a video now gets the higher-quality copy when the message has one. KakaoTalk compresses videos when they are sent, so the original file is not available.
- `login` no longer types into a locked screen.
- The 0.32.0 changelog entry has its headings and first line again.

---

## [0.32.0] - 2026-12-26

**PR:** #332  

**New features**
- Delete your own message by asking (macOS). It is deleted on this computer only: it stays on your phone and for everyone else. To remove it for others too, use KakaoTalk on your phone or PC.
- Fix a text you already sent: `edit` changes your own message and checks the new text in the chat (macOS).
- Answer one particular message: `send --quote` sends your text as KakaoTalk's quoted reply (macOS).
- Each of these asks first. Deleting can be set to go unasked only for a single room you choose.

**Bug fixes**
- The 0.31.0 changelog line that had lost part of a command is complete again.
- A reaction or forward now stops when identical messages in a row make it unclear which one is meant.
- Unsent text in the message box is never erased unless this tool typed exactly that text itself.

---

## [0.31.0] - 2026-12-26

**PR:** #326  

**New features**
- Choose what asks before it goes out: separately for text, files, forwarding and reactions, and for one room (`config confirm show`, `config confirm set <action> <ask|auto|default> [--room <room>]`).
- A forward into a group of three or more people, or into a chat whose name another chat shares, asks first unless that very room was set to `auto`.
- When the assistant answers someone (macOS), a reaction can go on their message first, then the reply. Turn it off in general or per room or person; nothing is added when you start the talk. Not yet tried in a real chat.

**Improvements**
- The README and the site list every feature and every setting you can change by saying it, with where each one has been run.

**Bug fixes**
- The `auto_login` setting never did anything. It still does nothing: logging in again by itself comes in a later version. Asking for a login (`pro-katalk login`) works as before.

---

## [0.30.0] - 2026-12-26

**PR:** #320  

**New features**
- `forward` shares texts, photos, videos and files from one room into another with KakaoTalk's own share, so nothing is downloaded or uploaded again (macOS, Korean KakaoTalk). One confirmation shows both rooms and the messages, and each message is checked in the target room.
- `attachments --save <log_id> --item all` saves every photo of one message.

**Good to know**
- `forward` uses the mouse for a moment: keep hands off the Mac while it runs.
- Known and filed: `attachments --save` takes the lower-quality version of a video (#314); sending photos and a video in one `send` can close KakaoTalk (#315).

---

## [0.29.6] - 2026-12-25

**PR:** #312  

**Security**
- The skill asks before installing or upgrading the command line tool, and installs the version that matches the skill instead of the newest one.

**Bug fixes**
- A send alias of a room you excluded no longer reads another room.

---

## [0.29.5] - 2026-12-25

**PR:** #307  

**Bug fixes**
- Naming a room you excluded answers `chat_excluded` instead of reading another room with a similar name. When another room has the same title, it asks which one is meant.

---

## [0.29.4] - 2026-12-25

**PR:** #304  

**Bug fixes**
- macOS: a message that did not go out, or was deleted, no longer counts as said. `waiting` and `briefing` list the question that is still open, `read` and `search` mark an unsent message, and `watch` no longer misses the answer after one.
- A list that was cut at `--limit` now says so (`has_more`), and the briefing finds a mention that lies under many later messages.
- `watch` warns when KakaoTalk is signed out, instead of answering that nothing came in.
- The briefing lists today's all-day schedules and the ones going on now. An unknown call time is left empty instead of 1970.
- `--brief` tells two rooms with the same title apart.

**Documentation**
- The Korean README matches the English one.

---

## [0.29.3] - 2026-12-25

**PR:** #291  

**Bug fixes**
- Confirmation before sending is stricter: a yes counts for exactly the message and room you were shown, one time only. This also covers reactions.
- A room with a similar name now needs its own yes when you register it, and rooms set to always ask keep asking however you name them.
- Windows: changing which chat is your own asks first when messages to it are sent without asking.
- macOS: a message is sent only while the right chat still has the keyboard, and a failed file upload is no longer reported as sent.

**Documentation**
- The send guard guide (English and Korean) describes the stricter confirmation.

---

## [0.29.2] - 2026-12-25

**PR:** #285  

**Bug fixes**
- macOS: `login` no longer mistakes the "you were logged out by another device" notice for the question that logs the other device out. It closes the one-button notice and logs in; the two-button question is still left to you.
- A wrong account or password now stops with `login_wrong_password`, and no further attempt is made until the login is saved again with `pro-katalk auth set`.
- Windows: database commands now say why they are not available.

**Documentation**
- The default speaking style is marked as working on Windows.

---

## [0.29.1] - 2026-12-24

**PR:** #280  

**Bug fixes**
- macOS: `send --chat-id` can now send when two chats have the same title. It sends only when the messages in the opened window prove it is that chat, and otherwise sends nothing.
- A refused shared title now lists each candidate's chat id.

---

## [0.29.0] - 2026-12-24

**PR:** #276  

**New features**
- Send to a room by its id: `send --chat-id <id>` (macOS), with the same confirmation as before.
- A sent text is now proved in the local database: the answer carries `is_delivered`, `log_id` and `sent_at` (macOS).

**Other**
- ruff 0.17.8 for development.

---

## [0.28.1] - 2026-12-24

**PR:** #274  

**Bug fixes**
- Windows: a name added for your own chat can now be used to read it.

---

## [0.28.0] - 2026-12-24

**PR:** #271  

**New features**
- Windows: search, links and mentions of one room, read from the app's own export.

**Bug fixes**
- The feature table now shows export and the alias and exclude list as working on Windows.

---

## [0.27.5] - 2026-12-24

**PR:** #266  

**Bug fixes**
- When a chat cannot be opened before sending, ProKaTalk reads the chat list once more and tries again (macOS)
- When it still cannot be opened, the error now shows the macOS error code and says to run the command again without the used confirm token (macOS)

---

## [0.27.4] - 2026-12-24

**PR:** #263  

**Bug fixes**
- Sending no longer fails with `draft_in_input` while the new-message preview is showing in the chat window (macOS)
- Saving several items from the last row of the chat drawer now gives the files that were chosen (Windows)
- When a later screen fails during a save, the files already downloaded are kept and listed, with the reason the save stopped

---

## [0.27.3] - 2026-12-24

**PR:** #260  

**Bug fixes**
- Saving photos from a period with many photos no longer misses some; photos it cannot find are reported by number (Windows)
- Saving a photo bundle now waits until every file has arrived (Windows)
- When a KakaoTalk notice window covers the login screen, ProKaTalk does not type and tells you (Windows)
- The photo bundle notice is now recognised at other display scales (not yet checked on real 125% or 150% screens)

---

## [0.27.2] - 2026-12-24

**PR:** #258  

**Bug fixes**
- Sending several photos for the first time no longer gets blocked by the photo bundle notice (Windows)
- When ProKaTalk cannot tell whether something was sent, it no longer says it was not sent; it asks you to check
- Saving photos for a date range now saves every photo in a bundle, and tells you when some are missing

---

## [0.27.1] - 2026-12-24

**PR:** #254  

**Improvements**
- A reaction is added only when you ask for it; the automatic reaction is gone
- How messages read (as the assistant or as you) no longer has anything to do with reactions
- The option to remove a reaction, which did nothing, is gone: tap it in KakaoTalk

---

## [0.27.0] - 2026-12-24

**PR:** #252  

**New features**
- Choose how messages read for each person or room: as a named assistant, or just like you
- Change the assistant's name, first line, mark, last line, tone and reaction
- In "me" mode nothing of the assistant shows, and no reaction is added on its own
- Let the assistant learn your way of talking from your own messages, kept as a short note you can edit or delete

**Improvements**
- Waiting for messages always has an end time, and going on does not move it
- See what is being watched and until when, and stop one or all

---

## [0.26.0] - 2026-12-24

**PR:** #250  

**New features**
- Add a reaction to a message on macOS, with a smiling memo note as the default that you can change
- Find a reaction by its name or set, in your own words
- Let a room get the default reaction without asking each time (off until you turn it on)
- A reaction you already placed stays: nothing is pressed when it is there or when that cannot be told

---

## [0.25.2] - 2026-12-24

**PR:** #240  

**Bug fixes**
- Reading chats on macOS no longer depends on a file of another tool
- The first read finds your Kakao user id by itself, so no separate command is needed

**Improvements**
- The skill upgrades the tool once and goes on with what is installed

**Documentation**
- The feature table shows only what works on each system

---

## [0.25.1] - 2026-12-23

**PR:** #229  

**New features**
- macOS: your KakaoTalk assistant. It offers to check what you need to answer and what is coming today, gives a short briefing and drafts the reply; one "send it like that" sends the words you saw. It never says a message was read. Try it on made-up chats: `pro-katalk briefing --demo`.
- macOS: wait for a reply without spending tokens. `watch` stays silent until a new message arrives or someone answers you, and `waiting` shows who has not answered. Neither marks anything as read.
- macOS: replies show what they answer, in `read` and `search`. A deleted message stays deleted.
- macOS: `open`, `view` and `media` work, as they do on Windows. `view` needs the Screen Recording permission, and opening a chat marks it as read.
- `send --ask` never sends without your yes; `config briefing on` lets the assistant look without asking first.
- `alias add <name> --me` names your chat with yourself, even when another chat has your name.

**Bug fixes**
- This is the first published release of everything below: 0.25.0 was tagged but reached neither npm nor PyPI.
- macOS: a message can no longer go to the wrong chat when two chats have the same name. The send is refused and each chat is listed with its kind, member count and last message.
- macOS: a window of your own chat that `open` left is used again, and `media` warns when the data may be old.
- Windows: a logged-out or locked KakaoTalk is now said plainly, and `rooms` no longer suggests a refresh that cannot run.

**Documentation**
- The site shows what ProKaTalk does, with three requests you can copy; the per-system progress table is in the README.
- macOS `recover-account` and `config` are confirmed on a real Mac.

**Other**
- After using `alias add --me`, version 0.24.3 and older reject that settings file (`config_invalid`).
- A chat that has the same title as an empty chat is now refused.
- The assistant's briefing, `watch` and `waiting` are not available on Windows yet (`briefing --demo` works).

---

## [0.25.0] - 2026-12-23

**PR:** #225  

**New features**
- macOS: your KakaoTalk assistant. It offers to check what you need to answer and what is coming today, gives a short briefing and drafts the reply; one "send it like that" sends the words you saw. It never says a message was read. Try it on made-up chats: `pro-katalk briefing --demo`.
- macOS: wait for a reply without spending tokens. `watch` stays silent until a new message arrives or someone answers you, and `waiting` shows who has not answered. Neither marks anything as read.
- macOS: replies show what they answer, in `read` and `search`. A deleted message stays deleted.
- macOS: `open`, `view` and `media` work, as they do on Windows. `view` needs the Screen Recording permission, and opening a chat marks it as read.
- `send --ask` never sends without your yes; `config briefing on` lets the assistant look without asking first.
- `alias add <name> --me` names your chat with yourself, even when another chat has your name.

**Bug fixes**
- macOS: a message can no longer go to the wrong chat when two chats have the same name. The send is refused and each chat is listed with its kind, member count and last message.
- macOS: a window of your own chat that `open` left is used again, and `media` warns when the data may be old.
- Windows: a logged-out or locked KakaoTalk is now said plainly, and `rooms` no longer suggests a refresh that cannot run.

**Documentation**
- The site shows what ProKaTalk does, with three requests you can copy; the per-system progress table is in the README.
- macOS `recover-account` and `config` are confirmed on a real Mac.

**Other**
- After using `alias add --me`, version 0.24.3 and older reject that settings file (`config_invalid`).
- A chat that has the same title as an empty chat is now refused.
- The assistant's briefing, `watch` and `waiting` are not available on Windows yet (`briefing --demo` works).

---

## [0.24.3] - 2026-12-23

**PR:** #198  

**Documentation**
- ProKaTalk is easier to find in Korean: the site, the READMEs, the skill and the package pages now say 프로카톡 and 카카오톡.
- The project site tells search engines about its English and Korean pages.

---

## [0.24.2] - 2026-12-23

**PR:** #195  

**Documentation**
- Website shows an install command per AI tool
- Qwen Code installs with a single command

---

## [0.24.1] - 2026-12-22

**PR:** #191  

- macOS: videos and voice messages listed by `attachments` can now be saved.

---

## [0.24.0] - 2026-12-22

**PR:** #188  

- `--brief` on every command: one line per message or room, a fraction of the size.
- `search` names the room of each match, and `--context N` shows the messages around it.
- `chats <name>` finds rooms by title or by a person who is in them, group rooms included.

---

## [0.23.2] - 2026-12-22

**PR:** #186  

- An expired photo or file says the link has expired and to save it in the KakaoTalk app.

---

## [0.23.1] - 2026-12-22

**PR:** #183  

- macOS: `attachments --me` lists and saves from the chat with yourself.

---

## [0.23.0] - 2026-12-22

**PR:** #179  

**Improvements**
- Running pro-katalk without a command now says where to start

---

## [0.22.0] - 2026-12-22

**PR:** #175  

- Windows: `config exclude "<room title>"` keeps a room out of open, read, view, media and export.

---

## [0.21.1] - 2026-12-22

**PR:** #170  

**Bug fixes**
- Reads now warn that they may be stale when KakaoTalk is not running.
- Sending retries the chat selection with KakaoTalk in front and reports the other-device login dialog when a chat cannot be opened.
- Saving from a media sheet keeps the right item when new ones arrive.
- Windows history no longer drops lines that follow notice-like lines inside a message.
- The login never types a password into a field whose focus cannot be read, and clears it on failure.

---

## [0.21.0] - 2026-12-22

**PR:** #166  

**New features**
- Read room notices, Talk board posts and polls, unread messages, room members, shared links, mentions, call history and schedules (macOS).
- Search by sender and date; reaction counts in `read`; favourite and pinned flags in `chats`.
- Video and voice messages and file names in attachment lists.

**Bug fixes**
- Deleted and hidden messages no longer return their old text.
- System events read as sentences instead of raw JSON, and message types have readable names.

---

## [0.20.0] - 2026-12-22

**PR:** #164  

**Improvements**
- Reading, searching and listing chats open the database once per command and load less of macOS, so they answer faster.
- `rooms` without a name lists the newest 50 rooms; `rooms --all` lists every name.
- Message rows no longer repeat `sent_at` and `sender_name`; use `date`, `time` and `sender`.
- The agent skill is shorter.

---

## [0.19.1] - 2026-12-22

**PR:** #157  

**Bug fixes**
- A room marked "always confirm" now asks even when confirmation is turned off, and replacing its alias needs your yes.
- A new room alias that sends without asking now needs your yes first.
- On Windows, a media download is reported as saved only when every selected file arrived.

---

## [0.19.0] - 2026-12-22

**PR:** #151  

**New features**
- macOS: reading answers now say how current the data is, and warn when KakaoTalk is signed out.
- `doctor` reports whether KakaoTalk is signed in.

**Bug fixes**
- An Excel export can no longer contain a live formula from a message.
- A room with an always-confirm alias asks first, whichever alias is used.
- macOS login types nothing when the field did not take the focus.
- Untitled group chats can be chosen by the member names shown in the list.
- A cut download leaves no empty file.
- Windows history keeps message lines that look like join or leave notices.
- Empty room names are refused; a failed upload now says the text was not sent.

**Documentation**
- The agent skill now matches what works on Windows and says how to upgrade.

---

## [0.18.1] - 2026-12-22

**PR:** #143  

**Bug fixes**
- project page: on phones the 300+ badge no longer covers the chat's search and menu icons

---

## [0.18.0] - 2026-12-21

**PR:** #141  

**Improvements**
- project page: the opening chat animation is shorter and quieter, and the decoration next to the chat is gone

---

## [0.17.0] - 2026-12-21

**PR:** #139  

**New features**
- new project page: a KakaoTalk-style group chat demo (sum it up, find the photo, reply for me), a bold headline, remote use, the ask-before-sending dialog, a three-step start and an FAQ, in English and Korean

**Other**
- removed the old printer, bubble and polaroid page parts and the pictures they used

---

## [0.16.0] - 2026-12-18

**PR:** #135  

**New features**
- plugin manifests for Claude Code, Codex, omp, Qwen Code and Gemini CLI, a workflow that keeps them at the version.yml version, and an install and update table per agent

**Other**
- Bump ruff from 0.15.0 to 0.17.7

---

## [0.15.1] - 2026-12-17

**PR:** #132  

**Bug fixes**
- Windows: `media --date` no longer stops by itself on a PC where other programs generate input; only cursor movement or typing stops it

**Other**
- Test suite reduced to the send promises

---

## [0.15.0] - 2026-12-17

**PR:** #129  

**New features**
- Windows: photos and videos of a day or time range on one numbered sheet: `media <room> --date <day>`
- Windows: save by number or all at once: `--save 3,5`, `--save-all`
- `read <room> --photos` lists photo messages without opening the drawer

**Improvements**
- Stops when the mouse or keyboard is used and brings the previous window back

---

## [0.14.0] - 2026-12-17

**PR:** #123  

**Documentation**
- The project page now shows 300 messages turning into three lines.

---

## [0.13.0] - 2026-12-17

**PR:** #121  

**Documentation**
- New project page with a hands-on demo: press a button and the printer answers.

---

## [0.12.0] - 2026-12-17

**PR:** #119  

**New Features**
- Windows: `pro-katalk login` signs in again with the login saved in the keychain.
- Windows: photos and files are sent without switching anything on.
- Windows: `doctor` shows whether KakaoTalk is signed in.

---

## [0.11.4] - 2026-12-17

**PR:** #117  

**Documentation**
- The README and the project page now open with what ProKaTalk does for you.
- Windows: how to switch on sending photos and files.

---

## [0.11.3] - 2026-12-17

**PR:** #114  

**Bug Fixes**
- Windows: sending photos and files works again. The clipboard is no longer used for it.

---

## [0.11.2] - 2026-12-17

**PR:** #110  

**Bug fixes**
- Windows: a failed file send no longer closes the chat window
- Windows: the clipboard is put back after a file send
- Windows: clearer next step when the own chat window is closed

**Improvements**
- Windows: doctor shows whether KakaoTalk is signed in
- Windows: a failed file send reports what changed

**Documentation**
- README says what is not available on Windows

---

## [0.11.1] - 2026-12-16

**PR:** #102  

**Bug fixes**
- Resetting settings again no longer overwrites earlier backups (thanks @ziyad455)
- Excel export no longer stops on control characters and reports cut cells
- Chat ids typed on the command line follow one strict rule
- The settings backup keeps the original bytes on Windows

**Documentation**
- Completed the steps for adding a command

---

## [0.11.0] - 2026-12-15

**PR:** #97  

**New features**
- Download one photo or file of a chat on macOS: `attachments <chat> --save <log_id> --to <folder>` (KakaoTalk hosts only, never overwrites, same size limit as sending)

**Bug fixes**
- The other-device login dialog is also recognised in English and Japanese

**Other**
- Windows attachment download stays planned; the send path was not touched in this release

---

## [0.10.0] - 2026-12-15

**PR:** #94  

**New features**
- Windows file sending can be tried with `pro-katalk config windows-files on` (off by default; not yet run on a real Windows PC, so Windows file sending stays "unverified")
- `send --file` refuses files above KakaoTalk's limit of 300 MB per file with `file_too_large`; change the limit with `pro-katalk config max-file-size <megabytes>`

**Bug fixes**
- A test that only runs on macOS no longer breaks the Linux and Windows test runs

**Other**
- Tests for the saved-login safety rules (nothing is typed unless the login screen is certain, one attempt per hour)

---

## [0.9.1] - 2026-12-15

**PR:** #89  

**Bug fixes**
- Sending a file works again: the file confirm sheet of the current KakaoTalk has an extra untitled button, which made every `send --file` end in `unexpected_file_dialog`. Checked live in a chat with yourself: a text file, an image and a file with a Korean name with spaces arrived, and so did a long Korean message with emoji and line breaks

**Other**
- Not part of this release: `send` has no file size check yet (#88)

---

## [0.9.0] - 2026-12-15

**PR:** #87  

**New features**
- `pro-katalk attachments <chat>` lists a chat's photos and files with size and expiry on macOS (downloading on macOS is not built yet)
- Untitled group chats are named after their members: 141 of 874 had no name, now 34

**Bug fixes**
- Export, read and search no longer repeat messages when a user has several rows in the local user table: one chat with 22,026 messages exported 80,396 rows. Please re-export anything made with 0.8.0
- Export to a missing folder answers `output_folder_missing` instead of `unexpected_error` (thanks @iannini25)
- When KakaoTalk asks to log the other device out, commands answer `other_device_login_dialog` and press nothing; `login_not_needed` is answered only when the chat list is really shown

**Documentation**
- `export` and the chat alias and exclude list are marked as working on macOS after a real run
- README first-contact fixes from the open-source check

**Other**
- Check of the send path: compared with v0.8.0, the only change near sending is inside `MacosChatScreenProvider.connect()`, in the branch that runs when the chat list is not on screen (a more specific error code). Typing, the target check and the file sheet are unchanged. The file-send fix (#34) follows in its own release after a real check in a chat with yourself.

---

## [0.8.0] - 2026-12-15

**PR:** #76  

**New features**
- Install the command line tool from npm with `npm install -g pro-katalk`
- Contributors can claim an issue by commenting `/assign`

**Bug fixes**
- A mistyped command now prints a JSON usage error and exits with code 2
- `--since` and `--until` accept the same date forms on every Python version and are checked early
- `config chat-alias` rejects an empty or all-digit alias name
- Windows history parsing no longer drops lines after a line that looks like an invite notice
- `chats` and `search` honor a zero or negative limit

**Documentation**
- Korean CONTRIBUTING guide and an npm line in the install tables

**Other**
- The source package carries only what it needs
- The issue helper comment follows the language of the issue

---

## [0.7.0] - 2026-12-13

**PR:** #51  

**New features**
- The project site shows how ProKaTalk is used, in English and Korean
- `--help` marks the commands that do not work on the system you run it on

**Bug fixes**
- `doctor` shows only the hints for the running system, and a closed KakaoTalk no longer makes the computer "not ready"
- `discard` and `auth` are no longer marked as unavailable

**Improvements**
- Install with `pipx install pro-katalk` now that the package is on PyPI

**Documentation**
- Contributor setup per system, issue forms and a fuller PR template
- README and AGENTS.md match Windows support

---

## [0.6.2] - 2026-12-13

**PR:** #42  

**New Features**
- `read` reads one chat on macOS and Windows with the same options (`--limit`, `--since`, `--until`) and the same keys. `messages` and `history` still work.

**Bug Fixes**
- On the KakaoTalk login or lock screen, opening or reading a room now refuses with `app_locked_or_logged_out` before typing anything. It used to type the room name into a login field.

**Documentation**
- The package description no longer claims search and export on Windows.
- The kakaocli attribution moved to `NOTICE`; `LICENSE` is plain MIT.

**Chores**
- The test fakes are no longer part of the package, and CI runs ruff.

---

## [0.6.1] - 2026-12-13

**PR:** #37  

**New features**
- New project site with a demo, in English and Korean
- Both READMEs rewritten around what you can ask your agent

**Bug fixes**
- A send that stops after the files says which files went, so a retry does not send them twice
- A malformed exclude list now stops the command instead of reading the excluded chat
- Only one command drives KakaoTalk at a time
- On macOS, a missing Accessibility permission is asked for, and sending to yourself no longer uses a same-named window

---

## [0.6.0] - 2026-12-13

**PR:** #30  

**New features**
- Windows: ask your agent to open a room and read it, older messages included
- Windows: look at the images in a room and download its photos, videos and files

---

## [0.5.0] - 2026-12-13

**PR:** #28  

**New features**
- Change every setting by asking your agent: no more editing config.json
- Changes that loosen safety are shown first and need a one-time confirmation

---

## [0.4.0] - 2026-12-13

**PR:** #26  

**New features**
- Name a room once and send to it without confirming each time
- Mark sensitive rooms to always ask before sending

---

## [0.3.1] - 2026-12-13

**PR:** #24  

**Bug fixes**
- Windows: messages are now actually sent after confirmation
- Windows: emoji in a result no longer crashes the command
- The install commands in the guide are clean again

**Documentation**
- Sending on Windows is marked as working

---

## [0.3.0] - 2026-12-13

**PR:** #23  

**New features**
- Sending now waits for your yes before every message
- Windows: send text into an open chat (not yet tested with a real send)

**Bug fixes**
- Rooms named only in symbols or emoji can be found
- Excluded chats and double sends are handled correctly
- Setup check no longer suggests every feature works

**Documentation**
- How sending is checked and how chat data is read

---

## [0.2.0] - 2026-12-11

**PR:** #18  

**New features**
- When a permission is off, you are told what to turn on

**Bug fixes**
- A failed export no longer leaves an empty file
- Excel export works right after install

---

## [0.1.2] - 2026-12-11

**PR:** #15  

**Bug fixes**
- Rooms named with special letters are found with plain typing
- Opening a room retries once when the list is still loading

---

## [0.1.1] - 2026-12-11

**PR:** #13  

**New features**
- Room list shows the kind of each room and duplicate names
- Agent skill lists what to do for every failure

**Bug fixes**
- Login with a saved account now works on the login screen
- Unexpected errors return a readable result

**Improvements**
- Code reorganized so new features and systems are easier to add

---

## [0.1.0] - 2026-12-11

**PR:** #12  

**New features**
- Send text, photos, videos and files to a chat on macOS
- Close room names are suggested instead of guessing
- List and search chats, with aliases and an exclude list
- Room names can be cached for quick lookup
- Export to CSV or Excel (not yet run on real data)
- Log in again with a saved login (not yet run on a real login)

**Bug fixes**
- Missing macOS permission now says which app to allow

**Documentation**
- Agent skill explains how to handle missing permissions

---

