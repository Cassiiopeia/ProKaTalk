<div align="center">

<img src="../../assets/banner.svg" alt="ProKaTalk: read, search, export and drive KakaoTalk from the command line, built for AI agents" width="100%">

**카카오톡 데스크톱 앱의 대화를 명령줄로 읽고, 검색하고, 내보내고, 조작합니다. AI agent와 사람 모두를 위해 만들었습니다.**

모든 명령은 `ok`, `code`, `summary`, `next`, `hints`가 담긴 JSON 하나를 출력해서, agent가 무슨 일이 있었는지와 다음에 무엇을 실행할지 바로 압니다.

**한국어** | [English](../../README.md)

[![CI](https://github.com/Cassiiopeia/ProKaTalk/actions/workflows/PROJECT-PYTHON-CI.yaml/badge.svg?branch=develop)](https://github.com/Cassiiopeia/ProKaTalk/actions/workflows/PROJECT-PYTHON-CI.yaml) ![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](../../LICENSE) [![Managed with projectops](https://img.shields.io/badge/managed%20with-projectops-4f46e5)](https://github.com/Cassiiopeia/projectops)

</div>

> **상태: 초기 개발.** macOS와 Windows에서 되는 기능이 다릅니다. "지원 범위"의 기능 표가 현재 상태이고, `pro-katalk features`가 이 컴퓨터에서 같은 내용을 보여 줍니다. `send`는 메시지마다 사용자의 확인을 먼저 받습니다. macOS에서 글은 뒤에서 전송되고, 파일 보내기(macOS만)는 몇 초 동안 카카오톡이 앞으로 옵니다. 카카오와는 관련이 없는 비공식 프로젝트입니다.

## 왜 만들었나

카카오톡은 대화를 암호화된 로컬 데이터베이스에 보관하고 공식 API가 없습니다. 단체방의 피드백, 약속, 스프레드시트용 내보내기를 agent로 처리하려면 지금은 텍스트를 손으로 복사해야 합니다. ProKaTalk는 내 컴퓨터에서 내 계정으로 이 일을 agent가 하게 하고, 아무것도 밖으로 나가지 않습니다.

## 시작하기

```bash
# 1. agent 스킬 (Claude Code, Codex, Cursor 등)
npx skills add Cassiiopeia/ProKaTalk

# 2. CLI (PyPI 배포는 나중)
pipx install git+https://github.com/Cassiiopeia/ProKaTalk

# 3. 처음 설정, 그리고 이 컴퓨터와 이 버전이 할 수 있는 것 보기
pro-katalk init
pro-katalk features
```

macOS에서 대화를 읽으려면 `brew install sqlcipher`도 필요합니다. Python 3.10 이상.

## 지원 범위

macOS와 Windows 모두 같은 비중의 목표입니다. Windows는 실제 Windows PC에서 확인해야 해서, 단계별로 확인되는 대로 반영합니다.

<!-- features:start -->
| 기능 | macOS | Windows |
|---|---|---|
| `init`: `~/.pro-katalk` 만들고 이 컴퓨터 점검 | 동작 | 아직 실행 안 해 봄 |
| `doctor`: 이 컴퓨터에 없는 것 점검 | 동작 | 동작 |
| `features`: 있는 기능과 OS별 진행 상태 | 동작 | 아직 실행 안 해 봄 |
| `recover-account`: 로그인 없이 읽도록 카카오 사용자 ID 찾아 저장 | 아직 실행 안 해 봄 | 계획 |
| `chats`: 채팅방 목록, 메시지 읽기, 검색, 오픈채팅 | 동작 | 계획 |
| 대화 속 사진과 파일 | 계획 | 계획 |
| `export`: CSV, 엑셀 내보내기 | 아직 실행 안 해 봄 | 계획 |
| `chats`: 채팅방 별칭, 이름 캐시, 제외 목록 | 아직 실행 안 해 봄 | 계획 |
| `send`: 검증한 채팅방에 텍스트 보내기 | 동작 | 동작 |
| `send`: 검증한 채팅방에 사진, 동영상, 파일 보내기 | 동작 | 계획 |
| `alias`: 방에 별칭을 붙이고 매번 확인 없이 보내기 | 아직 실행 안 해 봄 | 동작 |
| `config`: 파일을 고치지 않고 설정 바꾸기 | 아직 실행 안 해 봄 | 동작 |
| `history`: DB 없이 방 읽기: 방 열기, 과거 메시지까지 텍스트, 화면 캡처 | 계획 | 동작 |
| `media`: 방의 사진, 동영상, 파일 내려받기 | 계획 | 동작 |
| `rooms`: 화면에서 읽은 방 이름 캐시 | 동작 | 계획 |
| `login`: 로그아웃 시 다시 로그인 (OS 키체인에 저장) | 동작 | 계획 |
| 프로필 사진 등 앱 조작 | 조사 중 | 조사 중 |
<!-- features:end -->

## kakaocli와 다른 점

[kakaocli](https://github.com/silver-flight-group/kakaocli)는 이 프로젝트의 바탕입니다. 지금은 kakaocli가 더 많은 일을 합니다(읽기와 보내기가 이미 됩니다). ProKaTalk는 다른 목표로 다시 만드는 중입니다.

| | kakaocli | ProKaTalk |
|---|---|---|
| 언어 | Swift | Python |
| 플랫폼 | macOS | macOS와 Windows (기능별 상태는 기능 표 참고) |
| agent용 출력 | 텍스트와 JSON | 모든 명령이 `code`, `next`, `hints`가 있는 JSON 하나 |
| 기능 추가 | 명령 목록 수정 | 파일 하나 추가 |
| 설정과 저장된 로그인 | 도구별 | `~/.pro-katalk/`, 로그인은 OS 키체인 |

## 동작 원칙

- **JSON만 출력.** `ok`와 `code`로 분기하고, `next`를 따르고, 추측하기 쉬운 사실은 `hints`를 믿으세요.
- **읽기 전용 DB.** 대화 DB는 읽기 전용으로 열고, 키와 계정 id는 출력하거나 기록하지 않습니다.
- **보내기 전 두 번 확인.** 입력하기 전에 대상 창을 확인하고, `send`는 사용자의 확인(`--confirm`)을 기다립니다. `pro-katalk alias add`로 이름 붙인 방은 정확히 하나만 일치하면 묻지 않고 보냅니다. 두 번째 확인은 사용자가 에이전트에게 요청할 때만 끄며(`pro-katalk config confirmation off`, 일회용 토큰으로 확정), 첫 번째는 끌 수 없습니다. [동작 방식](SEND_GUARD.ko.md). Windows는 이미 열려 있는 채팅 창에 글을 보내는 것만 됩니다.
- **파일을 직접 고치지 않음.** 설정은 에이전트에게 말하면 됩니다. `pro-katalk config`와 `alias`가 안전하게 저장하고, 안전을 느슨하게 하는 변경은 먼저 보여 줍니다.
- **모두 로컬.** 설정은 `~/.pro-katalk/`(`config/`, `secrets/`, `work/`, `log/`)에 둡니다. 저장된 로그인은 macOS 키체인이나 Windows 자격 증명 관리자에 들어가고 `config.json`에는 넣지 않습니다.
- **전송은 검증 후.** 입력 전에 대상 채팅방을 확인하고, `--dry-run`으로 미리 볼 수 있습니다.

## 프로젝트 관리

이 저장소는 [projectops](https://github.com/Cassiiopeia/projectops)로 초기화해 형상관리합니다. 이슈, 브랜치, 버전, 릴리스 노트, 변경 이력이 모두 이 흐름으로 돌아갑니다.

## 기여

새 명령과 새 플랫폼은 중앙 목록을 고치지 않고 새 파일을 추가하는 방식입니다. [ARCHITECTURE.md](../../ARCHITECTURE.md)와 [CONTRIBUTING.md](../../CONTRIBUTING.md)부터 읽어 주세요. agent는 [AGENTS.md](../../AGENTS.md)를 읽으세요.

## 출처

키 계산과 앱 자동화 방식은 Silver Flight Group의 [kakaocli](https://github.com/silver-flight-group/kakaocli)(MIT)를 바탕으로 합니다. ProKaTalk는 독립 프로젝트이며 카카오와 관련이 없습니다.

## 라이선스

[MIT](../../LICENSE)
