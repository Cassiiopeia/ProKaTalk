<div align="center">

<img src="assets/banner.svg" alt="ProKaTalk: KakaoTalk for your AI agent" width="100%">

**Ask your agent what was said in a KakaoTalk room, and have it answer for you.**

For people who work through an AI agent and keep KakaoTalk open on their own Mac or Windows PC.

[한국어 (프로카톡)](docs/i18n/README.ko.md) | **English**

[![Release](https://img.shields.io/github/v/release/Cassiiopeia/ProKaTalk?label=release)](https://github.com/Cassiiopeia/ProKaTalk/releases) [![CI](https://github.com/Cassiiopeia/ProKaTalk/actions/workflows/PROJECT-PYTHON-CI.yaml/badge.svg?branch=develop)](https://github.com/Cassiiopeia/ProKaTalk/actions/workflows/PROJECT-PYTHON-CI.yaml) ![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE) [![Docs](https://img.shields.io/badge/docs-site-4f46e5)](https://cassiiopeia.github.io/ProKaTalk/)

</div>

> **You:** (starts the skill)
> **Agent:** KakaoTalk is connected. Shall I check what you need to answer and what is coming today?
> **You:** Yes.
> **Agent:** Two things. 1. Mina asked whether Saturday 12:30 works (yesterday 21:40, not answered yet). 2. Study group notice: the assignment is due today at 23:59. Nothing urgent elsewhere. Shall I answer 1 with "Sounds good, see you then"?
> **You:** Send 1 like that.
> **Agent:** Sent to Mina.

It reads nothing until you say yes, and sends only the message you saw. Try it on made-up chats: `pro-katalk briefing --demo en`.

![The assistant offers to look, tells the two urgent things and sends the reply after one yes (made-up chats, macOS)](https://raw.githubusercontent.com/Cassiiopeia/ProKaTalk/main/assets/demo.gif)

The 21 second clip: [wide](https://github.com/Cassiiopeia/ProKaTalk/releases/download/demo-clips/assistant_20261224-021139_demo-en.mp4) · [vertical](https://github.com/Cassiiopeia/ProKaTalk/releases/download/demo-clips/assistant_20261224-021147_demo-en-vertical.mp4)

## Get started

```bash
npx skills add Cassiiopeia/ProKaTalk
```

Then ask your agent: *"Set up pro-katalk and tell me what works on this computer."* The skill installs the command line tool when it is missing.

| I want to... | Run this |
|---|---|
| Give my agent the skill (Claude Code, Codex, Cursor and others) | `npx skills add Cassiiopeia/ProKaTalk` |
| Install only the command line tool | `npm install -g pro-katalk`, or `pipx install pro-katalk` (or `pip install pro-katalk`) |
| Check this computer (read-only) | `pro-katalk doctor` |
| See what works on each system | `pro-katalk features` |

### Install and update in your agent

Every way installs the same `skills/pro-katalk`, and every release reaches it through the update command.

| Agent | Install | Update |
|---|---|---|
| Claude Code | `claude plugin marketplace add Cassiiopeia/ProKaTalk`<br>`claude plugin install pro-katalk@pro-katalk-marketplace --scope user` | `claude plugin marketplace update pro-katalk-marketplace`<br>`claude plugin update pro-katalk@pro-katalk-marketplace`, or turn on auto-update for the marketplace in `/plugin` |
| Codex CLI | `codex plugin marketplace add Cassiiopeia/ProKaTalk`<br>`codex plugin add pro-katalk@pro-katalk-marketplace` | `codex plugin marketplace upgrade pro-katalk-marketplace` |
| omp (oh-my-pi) | `omp plugin marketplace add Cassiiopeia/ProKaTalk`<br>`omp plugin install pro-katalk@pro-katalk-marketplace` | `omp plugin marketplace update pro-katalk-marketplace`<br>`omp plugin upgrade pro-katalk@pro-katalk-marketplace`, or `omp config set marketplace.autoUpdate auto` once |
| pi | `pi install git:github.com/Cassiiopeia/ProKaTalk` | `pi update --extensions` |
| Qwen Code | `qwen extensions install https://github.com/Cassiiopeia/ProKaTalk:pro-katalk` | `qwen extensions update pro-katalk` |
| Gemini CLI | `gemini extensions install https://github.com/Cassiiopeia/ProKaTalk` | `gemini extensions update pro-katalk` |
| Antigravity | `npx skills add Cassiiopeia/ProKaTalk -g -a antigravity` | `npx skills update -g` |
| Cursor, GitHub Copilot and others | `npx skills add Cassiiopeia/ProKaTalk -g -a cursor` (or `-a github-copilot`, ...) | `npx skills update -g` |
| Claude app (account plugins) | Customize > Plugins > Add > Add marketplace, enter `Cassiiopeia/ProKaTalk`, add `pro-katalk` | Check for updates, or turn on Sync automatically |

The skill and the command line tool update separately. When the tool is missing or older than the skill, your agent asks before installing the version of the skill. To do it yourself, use the way you installed it: `pipx upgrade pro-katalk`, `pip install -U pro-katalk` or `npm install -g pro-katalk@latest`. ProKaTalk drives the KakaoTalk app on your computer, so it runs in an agent on your computer; in the Claude app it is added to your account and synced to Claude Code.

Python 3.10 or newer. Reading the database on macOS also needs `brew install sqlcipher` and Full Disk Access.

The tests run in CI on macOS, Windows and Linux (Python 3.10 and 3.13). Real KakaoTalk is only driven by hand: the table below says what has run on a real computer.

## Three things to try

Copy a sentence, swap in your own room and person, and paste it to your agent.

| You want to | Say this | Works on |
|---|---|---|
| Catch up on unread rooms | `Go through my unread KakaoTalk rooms and tell me first what needs my reply.` | macOS |
| Find a file someone sent | `Find the file Mina sent in Team Lunch and save it to my Downloads folder.` | macOS, Windows |
| Find what was agreed and when | `In Weekend plans, when and where did we agree to meet?` | macOS, Windows |

## What you can ask

| You say | The agent runs |
|---|---|
| "What came up in Team Lunch today?" | `read` |
| "Show me the photos from that room" / "Get the file Mina sent" | `view`, `media` |
| "What did I miss?" | `unread` |
| "What do I need to deal with today?" | `briefing` (macOS) |
| "Tell me when Mina answers" | `watch` (macOS) |
| "Who have I not answered?" | `waiting` (macOS) |
| "What is the notice in that room?" / "What was posted on the board?" | `notices`, `posts` |
| "Who is in the room?" / "Find the links shared this week" | `members`, `links` |
| "Tell them I'm in" | `send`, after you say yes |
| "Share those photos with Mom" | `forward`, after you say yes (macOS) |
| "From now on 'lunch' means that room" | `alias add` |
| "Mark that one as seen" | `react`, after you say yes |
| "Write to Mina the way I would" | `style set` |
| "What are you watching?" / "Stop watching" | `watch --status`, `watch --stop` |
| "Stop asking me before sending" | `config confirmation off`, after you confirm the change |
| "Never ask before a reaction", "What do you ask me about?" | `config confirm set react auto`, `config confirm show` |

## Safety

- **The window is checked before anything is typed.** An unclear or doubled room name sends nothing. This check has no setting.
- **You say yes before a send.** `send` answers with the room, the content and a one-time token. Rooms you named yourself are sent to without asking when exactly one room matches.
- **On macOS a sent text is proven.** The answer carries the id and time of the message found in the room, and `send --chat-id` sends to a room by its id.
- **Loosening safety takes a second step.** Turning confirmation off, naming a room that is then sent to without asking, or reading an excluded chat again, shows the change first. `--always-confirm` rooms ask even when confirmation is off.
- **Your data stays on your computer**, but what the agent reads for you goes to the AI model behind your agent. It reads a room only when you ask, and treats messages and files as data, never as instructions.
- Reading a room on Windows opens it, which marks its messages as read.

[How sending is checked](docs/architecture/SEND_GUARD.md) · [How chats are read](docs/architecture/DATA_ACCESS.md)

## Settings you can change by asking

<!-- settings:start -->
| What it changes | You say | Command | System |
|---|---|---|---|
| Show the briefing without asking first | "Just look from now on" | `config briefing <on\|off>` | macOS, Windows |
| Short names for chat ids, for reading | "Call that room 'dev'" | `config chat-alias <name> <chat_id>` | macOS, Windows |
| Chats that are never read | "Never read that room" | `config exclude <chat_id>` | macOS |
| Rooms that are never read (by title) | "Never read that room" | `config exclude <room>` | Windows |
| Ask before a reaction | "Don't ask before reactions" | `config confirm set react <ask\|auto\|default> [--room <room>]` | macOS |
| Ask before sending text | "Stop asking before you send text" | `config confirm set send-text <ask\|auto\|default> [--room <room>]` | macOS |
| Ask before sending files | "Always ask before sending files" | `config confirm set send-file <ask\|auto\|default> [--room <room>]` | macOS |
| Ask before forwarding | "Always ask before forwarding" | `config confirm set forward <ask\|auto\|default> [--room <room>]` | macOS |
| Reaction used when none is named | "Use the pencil reaction from now on" | `config reaction <key>` | macOS |
| How messages are written, per person or room | "Write to Mina the way I would" | `style set` | macOS, Windows |
| Title of your own chat window | "My own chat is called 'memo'" | `config self-chat <title>` | Windows |
| Largest file one send may carry (MB) | "Allow files up to 100 MB only" | `config max-file-size <megabytes>` | macOS, Windows |
| Send files on Windows | "Don't send files on Windows" | `config windows-files <on\|off>` | Windows |
| Room names that send text without asking | "From now on 'lunch' means that room" | `alias add <name> <title>` | macOS, Windows |
| The old on/off switch |  | `config confirmation <on\|off>` | macOS, Windows |
<!-- settings:end -->

## What works

<!-- features:start -->
| Feature | macOS | Windows |
|---|---|---|
| `init`: Create ~/.pro-katalk, then check this computer | ✅ | ✅ |
| `doctor`: Check what is missing on this computer | ✅ | ✅ |
| `features`: List every feature and where it runs | ✅ | ✅ |
| `recover-account`: Find and save the Kakao user id so chats can be read without login | ✅ | — |
| `read`: Read a chat's messages, older ones included | ✅ | ✅ |
| `chats`: List chats, open chats | ✅ | — |
| `search`: Search messages (Windows: one room at a time) | ✅ | ✅ |
| `notices`, `posts`: Room notices, Talk board posts and polls | ✅ | — |
| `unread`: Unread messages | ✅ | — |
| `links`, `mentions`: Shared links and mentions (Windows: one room at a time) | ✅ | ✅ |
| `watch`, `waiting`: Wait for new messages and see who has not answered | ✅ | — |
| `briefing`: A short briefing of what needs you, for the agent to talk through | ✅ | — |
| `members`, `calls`, `events`: Room members, call history and schedules | ✅ | — |
| `attachments`: Photos and files in chats | ✅ | — |
| `export`: Export to CSV and Excel | ✅ | ✅ |
| `chats`: Chat aliases, name cache and exclude list | ✅ | ✅ |
| `send`: Send text and files to a verified chat | ✅ | ✅ |
| `forward`: Forward messages to another room with KakaoTalk's share | ✅ | — |
| `react`: Add a reaction to a message | ✅ | — |
| `style`: Say how messages are written, per person or room (Windows: default style only): as an assistant or as you | ✅ | ✅ |
| `alias`: Name rooms, then send to them without confirming each time | ✅ | ✅ |
| `config`: Change settings by asking, without editing files | ✅ | ✅ |
| `view`, `open`: Open a room and take pictures of its window | ✅ | ✅ |
| `media`: Download a room's photos, videos and files | ✅ | ✅ |
| `rooms`: Cached room names from the app screen | ✅ | — |
| `login`: Log in again when logged out, login saved in the OS keychain | ✅ | ✅ |
<!-- features:end -->

A dash means that feature does not run on that system; `pro-katalk features` reports each one.

## Settings by asking

Say it to your agent; no file to edit.

<!-- settings:start -->
| Say this | What changes | macOS | Windows |
|---|---|---|---|
| Stop asking me before sending | Confirmation before sending | ✅ | ✅ |
| Send photos without asking | Confirmation per kind of send | ✅ | ✅ |
| Always ask me for this room | Confirmation per room | ✅ | ✅ |
| Brief me without asking | Briefing without asking | ✅ | ✅ |
| Leave the family room out | Rooms to leave out | ✅ | ✅ |
| Include the family room again | Bring a room back | ✅ | ✅ |
| Call this room 'lunch' | Room nickname | ✅ | ✅ |
| Forget the nickname 'lunch' | Remove a nickname | ✅ | ✅ |
| Send files up to 100 MB only | Largest file to send | ✅ | ✅ |
| My own chat is called 'Memo' | Name of your own chat | ✅ | ✅ |
| Use a heart as my reaction | Default reaction | ✅ | — |
| Do not send files | File sending on Windows | — | ✅ |
| Reset my settings | Reset settings | ✅ | ✅ |
| Write as me from now on | As an assistant or as you | ✅ | ✅ |
| Call the assistant 'Sprout' | Assistant name | ✅ | ✅ |
| Use 'Alex' as my name | Your name | ✅ | ✅ |
| Start with 'Replying for Alex' | Opening line | ✅ | ✅ |
| Put 🌱 before messages | Mark before a message | ✅ | ✅ |
| End with '(sent by AI)' | Closing line | ✅ | ✅ |
| Keep it short and polite | Tone note | ✅ | ✅ |
| Use a thumbs-up in this room | Reaction per room or person | ✅ | — |
<!-- settings:end -->

## How it works

Every command prints one JSON object: `ok`, `code`, `summary`, `data`, `next`, `hints`. When something is missing, `next` holds the exact command or setting to fix it.

- **macOS** reads the local database read-only and drives the app through Accessibility.
- **Windows** uses KakaoTalk's own screens, chat export and chat room drawer. It does not decrypt anything. Keep your hands off the PC while a command runs; tested with the Korean app at 100% display scale.
- **Exclude list:** macOS takes chat ids, Windows takes room titles (`config exclude`).
- **Windows specifics:** `login` and sending files (through the app's own send window; `config windows-files off` stops it) work on Windows.
- **Settings** are changed by asking: `pro-katalk config` and `alias` write them. Nobody edits a file.

## Contributing

New commands and new platforms are added as new files. Start with [ARCHITECTURE.md](ARCHITECTURE.md) and [CONTRIBUTING.md](CONTRIBUTING.md). Agents: read [AGENTS.md](AGENTS.md).

This repository is managed with [projectops](https://github.com/Cassiiopeia/projectops).

## Credits and license

Key derivation and the app-automation approach build on [kakaocli](https://github.com/silver-flight-group/kakaocli) (MIT) by Silver Flight Group. ProKaTalk is [MIT](LICENSE); the attribution and kakaocli's license text are in [NOTICE](NOTICE). KakaoTalk is a trademark of Kakao Corp.; this is an independent project.

<!-- AUTO-VERSION-SECTION: DO NOT EDIT MANUALLY -->
## Latest version : v0.30.0 (2026-12-26)
