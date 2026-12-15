# Contributing to ProKaTalk

[한국어](docs/i18n/CONTRIBUTING.ko.md) | **English**

Thanks for helping out. This guide covers what you need to get a change from idea to merged PR. A Korean version is in [docs/i18n/CONTRIBUTING.ko.md](docs/i18n/CONTRIBUTING.ko.md).

This project follows the [Code of Conduct](CODE_OF_CONDUCT.md). By taking part you agree to it.

## What this project is

A CLI (`pro-katalk`) and agent skill that read and drive the KakaoTalk desktop app on macOS and Windows. For the code map and the step-by-step guides (add a command, add an OS), read [ARCHITECTURE.md](ARCHITECTURE.md).

## Ways to contribute

- **Report a bug or request a feature:** open an issue with the form. For a bug, paste the output of `pro-katalk doctor` (it never contains ids, keys or chat content).
- **Ask a question:** use [Discussions](https://github.com/Cassiiopeia/ProKaTalk/discussions).
- **Windows:** the biggest help is running on a real Windows PC and telling us where KakaoTalk keeps its data and what its UI Automation tree looks like. Open an issue with what you found; never post chat content.
- **Anything bigger** (a new command, a new OS adapter): open an issue first and wait for a maintainer to confirm the direction.

## Set up

You need Git and Python 3.10 or newer. Fork the repository on GitHub, then run the block for your system (replace `<you>` with your account).

**macOS**

```bash
brew install sqlcipher
git clone https://github.com/<you>/ProKaTalk.git && cd ProKaTalk
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -e ".[test,lint]"
```

**Linux** (no KakaoTalk here: enough for shared code, tests and docs). On Debian or Ubuntu first run `sudo apt install git python3-venv`.

```bash
git clone https://github.com/<you>/ProKaTalk.git && cd ProKaTalk
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -e ".[test,lint]"
```

**Windows** (PowerShell)

```powershell
git clone https://github.com/<you>/ProKaTalk.git; cd ProKaTalk
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[test,lint]"
```

If PowerShell refuses to run `Activate.ps1`, run `Set-ExecutionPolicy -Scope Process RemoteSigned` first; it lasts for that window only.

## Run the checks

```bash
python -m pytest     # tests and architecture rules
ruff check .         # lint; `ruff check . --fix` repairs what it can
pro-katalk doctor    # read-only check of this computer (macOS and Windows)
```

CI runs the lint once and the tests on Linux, macOS and Windows, with Python 3.10 and 3.13. When a check fails, the run's summary page says how to repeat it on your computer.

## A first contribution

Pick an issue labelled [good first issue](https://github.com/Cassiiopeia/ProKaTalk/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22), comment `/assign` on its own line to claim it, and ask there when something is unclear. A bot assigns the issue to you (`/unassign` gives it back), so two people do not fix the same thing. If no pull request is linked within 7 days, the issue is free again.

## Language

The project language is English (`version.yml` `language: en`): issues, PRs, commits and code comments are written in English. This is a default, not a gate: an issue or PR in Korean is welcome, nobody has to translate it, and maintainers answer in the language you used. Korean documents live in `docs/i18n/` and follow the English original.

## Tests are kept few on purpose

Add a test only for a promise that spans several files (for example the README tables matching `core/feature_catalog.py`) or a way to lose data. Check everything else by running the command. The architecture rules in `docs/architecture/rules/` run inside `pytest` too.

## Rules that are enforced by tests

The architecture rules in `docs/architecture/rules/` run inside `pytest`:

- Shared code (`core/`, `services/`, `cli/`) never imports `platform/macos` or `platform/windows`; go through a port and `platform_selection.py`.
- `core/` imports no other layer, and `services/` never imports `cli/`.
- Paths under `~/.pro-katalk` are built only by `core/pro_katalk_paths.py`.

Naming and size rules are in [docs/architecture/CONVENTIONS.md](docs/architecture/CONVENTIONS.md): no abbreviations, booleans start with `is`, `has`, `can` or `should`, files stay under 300 lines.

## Never commit

Chat content, account ids, database keys, passwords, screenshots of real chats, or a real `~/.pro-katalk` folder. Tests use temporary folders and the fakes in `src/pro_katalk/testing/`. They never touch a real account.

## Branches and commits

- `develop` collects finished work; `main` is the release branch and is only updated by release PRs. Open your PR against `develop` and write `Fixes #<number>` in its description.
- Contributing from a fork: any branch name works. Write commits as [Conventional Commits](https://www.conventionalcommits.org/) (`fix: handle a missing database file`). The maintainer rewrites the title into the project format when merging.
- Maintainers: work on `YYYYMMDD_#<issue number>_<short title>` branches and commit with `<issue title> : <type> : <what changed> <issue URL>`. `feat` makes the next release a minor version, `feat!` a major one, everything else a patch.

## Pull requests

Open the pull request against `develop`. The template asks for the same things:

- [ ] There is an issue, and the PR links to it.
- [ ] `python -m pytest` and `ruff check .` pass locally.
- [ ] New features update `core/feature_catalog.py` (the README table follows it) with an honest status per OS.
- [ ] You did not claim Windows works unless it ran on a real Windows PC.

## How releases work

Contributors do not need to touch versions or changelogs.

1. Merged work collects on `develop`.
2. A maintainer opens a pull request from `develop` to `main` with release notes. It merges by itself once the release workflow has run.
3. That workflow raises the version from the commit types (`feat` minor, `feat!` major, anything else patch), updates `CHANGELOG.md` and creates the tag.
4. The maintainer publishes the GitHub release for the tag, which also starts the PyPI upload ([publish-pypi.yml](.github/workflows/publish-pypi.yml)).

The same release publishes the npm launcher in `npm/` ([publish-npm.yml](.github/workflows/publish-npm.yml)). It takes its version from `pyproject.toml` and installs that version from PyPI on first run.

## AI-assisted contributions

AI tools are welcome. You are responsible for what you submit: read every line, run the tests yourself, say in the PR if an agent wrote a significant part, and keep PRs focused. Never point an agent at a real account in a way that sends messages to other people.

## Security

Please do not open public issues for vulnerabilities. See [SECURITY.md](SECURITY.md).

## License

By contributing you agree that your contributions are licensed under the [MIT License](LICENSE).
