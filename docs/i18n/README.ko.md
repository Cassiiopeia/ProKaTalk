<div align="center">

<img src="../../assets/banner.svg" alt="ProKaTalk: AI 에이전트를 위한 카카오톡" width="100%">

**카톡방에 무슨 말이 오갔는지 에이전트에게 묻고, 답장까지 맡기세요.**

**프로카톡(ProKaTalk, 프로 카톡)**은 카카오톡을 AI 에이전트에게 맡기는 카톡 스킬이자 명령줄 도구입니다.

AI 에이전트로 일하고, 내 Mac이나 Windows PC에 카카오톡을 켜 두는 사람을 위한 도구입니다.

**한국어** | [English](../../README.md)

[![Release](https://img.shields.io/github/v/release/Cassiiopeia/ProKaTalk?label=release)](https://github.com/Cassiiopeia/ProKaTalk/releases) [![CI](https://github.com/Cassiiopeia/ProKaTalk/actions/workflows/PROJECT-PYTHON-CI.yaml/badge.svg?branch=develop)](https://github.com/Cassiiopeia/ProKaTalk/actions/workflows/PROJECT-PYTHON-CI.yaml) ![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](../../LICENSE) [![Docs](https://img.shields.io/badge/docs-site-4f46e5)](https://cassiiopeia.github.io/ProKaTalk/)

</div>

> **나:** (스킬을 켠다)
> **에이전트:** 카톡 연결됐어요. 지금 답장해야 할 것과 오늘 챙길 일을 볼까요?
> **나:** 응.
> **에이전트:** 급한 것 2개예요. 1. 민아가 토요일 12시 30분 괜찮은지 물었어요. (어제 21:40, 답장 전) 2. 스터디방 공지: 과제 마감이 오늘 23시 59분이에요. 나머지는 급한 얘기가 없었어요. 1번에 "좋아요, 그때 봐요"라고 답할까요?
> **나:** 1번 그렇게 보내.
> **에이전트:** 민아에게 보냈어요.

"응" 하기 전에는 아무것도 읽지 않고, 보여 준 그 메시지만 보냅니다. 지어낸 대화로 해 보기: `pro-katalk briefing --demo`.

![비서가 먼저 묻고, 급한 것 2개를 알려 준 뒤, 한 번의 승인으로 답장을 보내는 모습 (지어낸 대화, macOS)](https://raw.githubusercontent.com/Cassiiopeia/ProKaTalk/main/assets/demo.ko.gif)

21초 영상: [가로](https://github.com/Cassiiopeia/ProKaTalk/releases/download/demo-clips/assistant_20261224-021134_demo-ko.mp4) · [세로](https://github.com/Cassiiopeia/ProKaTalk/releases/download/demo-clips/assistant_20261224-021143_demo-ko-vertical.mp4)

## 시작하기

```bash
npx skills add Cassiiopeia/ProKaTalk
```

그다음 에이전트에게 *"pro-katalk 설치하고 이 컴퓨터에서 뭐가 되는지 알려줘"* 라고 말하면 됩니다. 명령줄 도구가 없으면 스킬이 설치합니다.

| 하고 싶은 것 | 실행 |
|---|---|
| 에이전트에 스킬 넣기 (Claude Code, Codex, Cursor 등) | `npx skills add Cassiiopeia/ProKaTalk` |
| 명령줄 도구만 설치 | `npm install -g pro-katalk`, 또는 `pipx install pro-katalk` (또는 `pip install pro-katalk`) |
| 이 컴퓨터 점검 (읽기 전용) | `pro-katalk doctor` |
| OS별로 되는 기능 보기 | `pro-katalk features` |

### 에이전트별 설치와 업데이트

어느 방법이든 같은 `skills/pro-katalk`이 설치되고, 새 버전은 업데이트 명령으로 받습니다.

| 에이전트 | 설치 | 업데이트 |
|---|---|---|
| Claude Code | `claude plugin marketplace add Cassiiopeia/ProKaTalk`<br>`claude plugin install pro-katalk@pro-katalk-marketplace --scope user` | `claude plugin marketplace update pro-katalk-marketplace`<br>`claude plugin update pro-katalk@pro-katalk-marketplace`, 또는 `/plugin`에서 이 마켓플레이스의 자동 업데이트 켜기 |
| Codex CLI | `codex plugin marketplace add Cassiiopeia/ProKaTalk`<br>`codex plugin add pro-katalk@pro-katalk-marketplace` | `codex plugin marketplace upgrade pro-katalk-marketplace` |
| omp (oh-my-pi) | `omp plugin marketplace add Cassiiopeia/ProKaTalk`<br>`omp plugin install pro-katalk@pro-katalk-marketplace` | `omp plugin marketplace update pro-katalk-marketplace`<br>`omp plugin upgrade pro-katalk@pro-katalk-marketplace`, 또는 한 번 `omp config set marketplace.autoUpdate auto` |
| pi | `pi install git:github.com/Cassiiopeia/ProKaTalk` | `pi update --extensions` |
| Qwen Code | `qwen extensions install https://github.com/Cassiiopeia/ProKaTalk:pro-katalk` | `qwen extensions update pro-katalk` |
| Gemini CLI | `gemini extensions install https://github.com/Cassiiopeia/ProKaTalk` | `gemini extensions update pro-katalk` |
| Antigravity | `npx skills add Cassiiopeia/ProKaTalk -g -a antigravity` | `npx skills update -g` |
| Cursor, GitHub Copilot 등 | `npx skills add Cassiiopeia/ProKaTalk -g -a cursor` (또는 `-a github-copilot` 등) | `npx skills update -g` |
| Claude 앱 (계정 플러그인) | Customize > Plugins > Add > Add marketplace에서 `Cassiiopeia/ProKaTalk` 입력 후 `pro-katalk` 추가 | Check for updates, 또는 Sync automatically 켜기 |

스킬과 명령줄 도구는 따로 업데이트됩니다. 도구가 없거나 스킬보다 오래됐으면 에이전트가 먼저 묻고 스킬과 같은 버전을 설치합니다. 직접 올리려면 설치했던 방법을 쓰세요: `pipx upgrade pro-katalk`, `pip install -U pro-katalk`, `npm install -g pro-katalk@latest`. ProKaTalk은 내 컴퓨터의 카카오톡 앱을 움직이므로 내 컴퓨터에서 도는 에이전트에서 동작합니다. Claude 앱에서는 계정에 추가되어 Claude Code로 동기화됩니다.

Python 3.10 이상이 필요합니다. macOS에서 DB를 읽으려면 `brew install sqlcipher`와 전체 디스크 접근 권한도 필요합니다.

테스트는 CI에서 macOS, Windows, Linux(Python 3.10, 3.13)로 돌립니다. 실제 카카오톡은 사람이 직접 돌려 확인하며, 아래 표에 실제 컴퓨터에서 돌려 본 범위가 나옵니다.

## 바로 써 보는 세 가지

문장을 복사해 방 이름과 사람 이름만 바꾼 뒤 에이전트에게 붙여 넣으세요.

| 하고 싶은 것 | 이렇게 말하세요 | 되는 곳 |
|---|---|---|
| 밀린 방 따라잡기 | `안 읽은 카톡방 훑어보고, 내가 답해야 할 것부터 알려 줘` | macOS |
| 누가 보낸 파일 찾기 | `팀 점심방에서 민아가 보낸 파일 찾아서 다운로드 폴더에 저장해 줘` | macOS, Windows |
| 언제 보기로 했는지 찾기 | `주말 모임방에서 언제 어디서 보기로 했는지 찾아 줘` | macOS, Windows |

## 이렇게 말하면 됩니다

| 말 | 에이전트가 실행 |
|---|---|
| "점심방에 오늘 무슨 얘기 있었어?" | `read` |
| "그 방 사진 보여줘" / "민아가 보낸 파일 받아줘" | `view`, `media` |
| "내가 놓친 거 뭐야?" | `unread` (macOS) |
| "그 방 공지 뭐야?" / "게시판에 뭐 올라왔어?" | `notices`, `posts` (macOS) |
| "방에 누가 있어?" / "이번 주에 공유된 링크 찾아 줘" | `members` (macOS), `links` |
| "나 간다고 해" | `send`, 확인 후 전송 |
| "이 사진들 엄마한테 공유해 줘" | `forward`, 확인 후 카카오톡 공유로 전달 (macOS) |
| "오늘 챙길 거 알려 줘" | `briefing` (macOS) |
| "민아한테 답 오면 알려 줘" | `watch` (macOS) |
| "내가 답 안 한 방 뭐 있어?" | `waiting` (macOS) |
| "앞으로 '점심'은 그 방이야" | `alias add` |
| "보낼 때 그만 물어봐" | `config confirmation off`, 바뀌는 내용 확인 후 |
| "공감은 묻지 말고 해", "뭘 물어보게 돼 있어?" | `config confirm set react auto`, `config confirm show` |
| "그거 확인했다고 표시해" | `react` (macOS), 확인 후 |
| "민아한테는 내 말투로 써 줘" | `style set` |
| "지금 뭐 지켜보고 있어?" / "그만 봐" | `watch --status`, `watch --stop` |

## 안전 장치

- **입력하기 전에 창을 확인합니다.** 방 이름이 모호하거나 중복이면 아무것도 보내지 않습니다. 이 검사는 끌 수 없습니다.
- **보내기 전에 확인받습니다.** `send`는 방, 내용, 일회용 토큰을 먼저 돌려줍니다. 직접 이름 붙인 방은 정확히 하나만 일치하면 묻지 않습니다.
- **macOS 에서는 보낸 글을 확인합니다.** 방에서 찾은 메시지의 id 와 시각을 돌려주고, `send --chat-id` 로 방 id 를 지정해 보낼 수 있습니다.
- **안전을 느슨하게 하는 변경은 두 단계입니다.** 확인 끄기, 묻지 않고 보낼 방에 이름 붙이기, 제외한 방 다시 읽기는 바뀌는 내용을 먼저 보여 줍니다. `--always-confirm`을 준 방은 확인을 꺼도 물어봅니다.
- **데이터는 내 컴퓨터에 남지만**, 에이전트가 읽은 내용은 그 에이전트의 AI 모델로 전달됩니다. 요청한 방만 읽고, 메시지와 파일은 지시가 아니라 데이터로 다룹니다.
- Windows에서 방을 읽으면 창이 열려 메시지가 읽음 처리됩니다.

[보내기 검사 방식](SEND_GUARD.ko.md) · [대화 읽기 방식](DATA_ACCESS.ko.md)

## 말로 바꾸는 설정

<!-- settings:start -->
| 바뀌는 것 | 이렇게 말하면 | 명령 | 지원 |
|---|---|---|---|
| 묻지 않고 브리핑 보여 주기 | "앞으로는 묻지 말고 봐 줘" | `config briefing <on\|off>` | macOS, Windows |
| 읽기용 채팅 id 별칭 | "그 방을 '개발'이라고 부를게" | `config chat-alias <name> <chat_id>` | macOS, Windows |
| 읽지 않는 채팅 | "그 방은 읽지 마" | `config exclude <chat_id>` | macOS |
| 읽지 않는 방(제목) | "그 방은 읽지 마" | `config exclude <room>` | Windows |
| 공감 달기 전에 묻기 | "공감은 묻지 말고 해" | `config confirm set react <ask\|auto\|default> [--room <room>]` | macOS |
| 글 보내기 전에 묻기 | "글은 묻지 말고 보내" | `config confirm set send-text <ask\|auto\|default> [--room <room>]` | macOS |
| 파일 보내기 전에 묻기 | "파일은 꼭 물어보고 보내" | `config confirm set send-file <ask\|auto\|default> [--room <room>]` | macOS |
| 전달하기 전에 묻기 | "전달은 꼭 물어봐" | `config confirm set forward <ask\|auto\|default> [--room <room>]` | macOS |
| 기본 공감 | "앞으로 공감은 연필로" | `config reaction <key>` | macOS |
| 사람·방별 말투 | "민아한테는 내 말투로 써 줘" | `style set` | macOS, Windows |
| 내 채팅방 창 제목 | "내 채팅방 이름은 '메모'야" | `config self-chat <title>` | Windows |
| 한 번에 보내는 파일 최대 크기(MB) | "파일은 100MB까지만 보내" | `config max-file-size <megabytes>` | macOS, Windows |
| Windows 에서 파일 보내기 | "윈도우에서는 파일 보내지 마" | `config windows-files <on\|off>` | Windows |
| 묻지 않고 글을 보내는 방 이름 | "앞으로 '점심'은 그 방이야" | `alias add <name> <title>` | macOS, Windows |
| 예전 확인 스위치 |  | `config confirmation <on\|off>` | macOS, Windows |
<!-- settings:end -->

## 되는 것

<!-- features:start -->
| 기능 | macOS | Windows |
|---|---|---|
| `init`: `~/.pro-katalk` 만들고 이 컴퓨터 점검 | ✅ | ✅ |
| `doctor`: 이 컴퓨터에 없는 것 점검 | ✅ | ✅ |
| `features`: 기능 목록과 OS별 지원 | ✅ | ✅ |
| `recover-account`: 로그인 없이 읽도록 카카오 사용자 ID 찾아 저장 | ✅ | — |
| `read`: 채팅방 메시지 읽기 (과거 메시지 포함) | ✅ | ✅ |
| `chats`: 채팅방 목록, 오픈채팅 | ✅ | — |
| `search`: 메시지 검색 (Windows는 방 하나씩) | ✅ | ✅ |
| `notices`, `posts`: 채팅방 공지, 톡게시판 글과 투표 | ✅ | — |
| `unread`: 안 읽은 메시지 | ✅ | — |
| `links`, `mentions`: 공유된 링크, 나를 언급한 메시지 (Windows는 방 하나씩) | ✅ | ✅ |
| `watch`, `waiting`: 새 메시지 기다리기, 답 없는 방 보기 | ✅ | — |
| `briefing`: 지금 챙길 것만 모은 짧은 브리핑 | ✅ | — |
| `members`, `calls`, `events`: 참여자 목록, 통화 기록, 일정 | ✅ | — |
| `attachments`: 대화 속 사진과 파일 | ✅ | — |
| `export`: CSV, 엑셀 내보내기 | ✅ | ✅ |
| `chats`: 채팅방 별칭, 이름 캐시, 제외 목록 | ✅ | ✅ |
| `send`: 검증한 채팅방에 글과 파일 보내기 | ✅ | ✅ |
| `forward`: 카카오톡 공유로 다른 방에 전달하기 | ✅ | — |
| `react`: 메시지에 리액션 달기 | ✅ | — |
| `style`: 사람·방마다 말투 정하기 (Windows는 기본 말투만): 비서로 또는 나처럼 | ✅ | ✅ |
| `alias`: 방에 별칭을 붙이고 매번 확인 없이 보내기 | ✅ | ✅ |
| `config`: 파일을 고치지 않고 설정 바꾸기 | ✅ | ✅ |
| `view`, `open`: 방 열기와 방 화면 캡처 | ✅ | ✅ |
| `media`: 방의 사진, 동영상, 파일 내려받기 | ✅ | ✅ |
| `rooms`: 화면에서 읽은 방 이름 캐시 | ✅ | — |
| `login`: 로그아웃 시 다시 로그인 (OS 키체인에 저장) | ✅ | ✅ |
<!-- features:end -->

`—` 표시는 그 운영체제에서 동작하지 않는 기능입니다. 기능별 내용은 `pro-katalk features` 로 볼 수 있습니다.

## 말로 바꾸는 설정

에이전트에게 말하면 돼요. 파일을 고치지 않아요.

<!-- settings:start -->
| 이렇게 말하면 | 바뀌는 것 | macOS | Windows |
|---|---|---|---|
| 이제 보낼 때 안 물어봐도 돼 | 보내기 전 확인 | ✅ | ✅ |
| 사진은 묻지 말고 보내 | 보내기 종류별 확인 | ✅ | ✅ |
| 이 방은 꼭 물어봐 | 방별 확인 | ✅ | ✅ |
| 챙길 것은 묻지 말고 바로 알려 줘 | 브리핑을 바로 보기 | ✅ | ✅ |
| 가족방은 보지 마 | 보지 않을 방 | ✅ | ✅ |
| 가족방 다시 봐도 돼 | 뺀 방 되돌리기 | ✅ | ✅ |
| 이 방을 ‘점심방’이라고 부를게 | 방 별칭 | ✅ | ✅ |
| ‘점심방’ 별칭 지워 줘 | 별칭 지우기 | ✅ | ✅ |
| 파일은 100MB까지만 보내 | 보낼 파일 크기 | ✅ | ✅ |
| 내 채팅방 이름은 ‘메모’야 | 나와의 채팅 이름 | ✅ | ✅ |
| 리액션은 하트로 해 | 기본 리액션 | ✅ | — |
| 파일 보내기는 하지 마 | Windows 파일 보내기 | — | ✅ |
| 설정 처음으로 돌려 줘 | 설정 초기화 | ✅ | ✅ |
| 이제 내가 쓴 것처럼 보내 | 비서로 쓰기 / 나처럼 쓰기 | ✅ | ✅ |
| 비서 이름은 ‘새싹’으로 해 | 비서 이름 | ✅ | ✅ |
| 내 이름은 ‘민수’로 써 | 내 이름 | ✅ | ✅ |
| 첫 줄에 ‘대신 답해요’를 넣어 | 첫 인사 | ✅ | ✅ |
| 보낼 때 앞에 🌱를 붙여 | 앞에 붙이는 표시 | ✅ | ✅ |
| 끝에 ‘(AI가 보냄)’을 넣어 | 끝 인사 | ✅ | ✅ |
| 짧고 정중하게 써 | 말투 메모 | ✅ | ✅ |
| 이 방에서는 엄지로 눌러 | 방·사람별 리액션 | ✅ | — |
<!-- settings:end -->

## 동작 방식

모든 명령은 `ok`, `code`, `summary`, `data`, `next`, `hints`가 담긴 JSON 하나를 출력합니다. 빠진 것이 있으면 `next`에 고치는 명령이나 설정이 그대로 나옵니다.

- **macOS**는 로컬 DB를 읽기 전용으로 열고, 손쉬운 사용으로 앱을 조작합니다.
- **Windows**는 카카오톡 자체의 화면, 대화 내보내기, 채팅방 서랍을 씁니다. 복호화는 하지 않습니다. 명령이 도는 동안에는 PC를 건드리지 마세요. 한국어 앱, 화면 배율 100%에서 확인했습니다.
- **설정**은 말로 바꿉니다. `pro-katalk config`와 `alias`가 저장하므로 파일을 직접 고칠 일이 없습니다.

## 기여

새 명령과 새 플랫폼은 파일을 추가해서 만듭니다. [ARCHITECTURE.md](../../ARCHITECTURE.md)와 [CONTRIBUTING.md](../../CONTRIBUTING.md)부터 읽으세요. 에이전트는 [AGENTS.md](../../AGENTS.md)를 읽습니다.

이 저장소는 [projectops](https://github.com/Cassiiopeia/projectops)로 관리합니다.

## 출처와 라이선스

키 유도와 앱 자동화 방식은 Silver Flight Group의 [kakaocli](https://github.com/silver-flight-group/kakaocli)(MIT)를 바탕으로 합니다. ProKaTalk는 [MIT](../../LICENSE)이며, 출처 표기와 kakaocli의 라이선스 원문은 [NOTICE](../../NOTICE)에 있습니다. 카카오톡은 주식회사 카카오의 상표이며, ProKaTalk는 독립 프로젝트입니다.
