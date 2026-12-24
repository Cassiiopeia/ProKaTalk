# ProKaTalk

Agent-friendly CLI for the KakaoTalk desktop app on macOS and Windows. The rules for agents are in [AGENTS.md](AGENTS.md); the code map and how to add a command or an OS are in [ARCHITECTURE.md](ARCHITECTURE.md).

- This is an open-source repository: code, comments, commits and issues are in English. Korean stays in `docs/i18n/`.
- Work on `develop`. Push only when the user asks. Commit with `/pro-commit`.
- macOS and Windows are equal goals. Do not claim Windows works until it ran on a real Windows PC.
- Issues, PRs, commits and comments are English by default; Korean from contributors is welcome and needs no translation. Keep tests few: only promises that span files (see CONTRIBUTING).
- Chat content, keys, account ids and passwords never go into the repo, issues, commits or logs.

Coding rules (naming, comments, layers, size) are in [docs/architecture/CONVENTIONS.md](docs/architecture/CONVENTIONS.md). Layer direction is checked in review; `pytest` only guards the send promises.
