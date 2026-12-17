<div align="center">

<img src="../../assets/banner.svg" alt="ProKaTalk: AI 에이전트를 위한 카카오톡" width="100%">

**카톡방에 무슨 말이 오갔는지 에이전트에게 묻고, 답장까지 맡기세요.**

AI 에이전트로 일하고, 내 Mac이나 Windows PC에 카카오톡을 켜 두는 사람을 위한 도구입니다.

**한국어** | [English](../../README.md)

[![Release](https://img.shields.io/github/v/release/Cassiiopeia/ProKaTalk?label=release)](https://github.com/Cassiiopeia/ProKaTalk/releases) [![CI](https://github.com/Cassiiopeia/ProKaTalk/actions/workflows/PROJECT-PYTHON-CI.yaml/badge.svg?branch=develop)](https://github.com/Cassiiopeia/ProKaTalk/actions/workflows/PROJECT-PYTHON-CI.yaml) ![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-3776ab) [![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](../../LICENSE) [![Docs](https://img.shields.io/badge/docs-site-4f46e5)](https://cassiiopeia.github.io/ProKaTalk/)

</div>

![에이전트가 방을 읽어 요약하고, 답장을 보내기 전에 확인받는 모습 (가짜 데이터)](https://raw.githubusercontent.com/Cassiiopeia/ProKaTalk/main/assets/demo.gif)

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

Python 3.10 이상이 필요합니다. macOS에서 DB를 읽으려면 `brew install sqlcipher`와 전체 디스크 접근 권한도 필요합니다.

테스트는 CI에서 macOS, Windows, Linux(Python 3.10, 3.13)로 돌립니다. 실제 카카오톡은 사람이 직접 돌려 확인하며, 아래 표에 실제 컴퓨터에서 돌려 본 범위가 나옵니다.

## 이렇게 말하면 됩니다

| 말 | 에이전트가 실행 |
|---|---|
| "점심방에 오늘 무슨 얘기 있었어?" | `read` |
| "그 방 사진 보여줘" / "민아가 보낸 파일 받아줘" | `view`, `media` (Windows) |
| "나 간다고 해" | `send`, 확인 후 전송 |
| "앞으로 '점심'은 그 방이야" | `alias add` |
| "보낼 때 그만 물어봐" | `config confirmation off`, 바뀌는 내용 확인 후 |

## 안전 장치

- **입력하기 전에 창을 확인합니다.** 방 이름이 모호하거나 중복이면 아무것도 보내지 않습니다. 이 검사는 끌 수 없습니다.
- **보내기 전에 확인받습니다.** `send`는 방, 내용, 일회용 토큰을 먼저 돌려줍니다. 직접 이름 붙인 방은 정확히 하나만 일치하면 묻지 않습니다.
- **안전을 느슨하게 하는 변경은 두 단계입니다.** 확인 끄기, 제외한 방 다시 읽기는 바뀌는 내용을 먼저 보여 줍니다.
- **데이터는 내 컴퓨터에 남지만**, 에이전트가 읽은 내용은 그 에이전트의 AI 모델로 전달됩니다. 요청한 방만 읽고, 메시지와 파일은 지시가 아니라 데이터로 다룹니다.
- Windows에서 방을 읽으면 창이 열려 메시지가 읽음 처리됩니다.

[보내기 검사 방식](SEND_GUARD.ko.md) · [대화 읽기 방식](DATA_ACCESS.ko.md)

## 되는 것

<!-- features:start -->
| 기능 | macOS | Windows |
|---|---|---|
| `init`: `~/.pro-katalk` 만들고 이 컴퓨터 점검 | 동작 | 동작 |
| `doctor`: 이 컴퓨터에 없는 것 점검 | 동작 | 동작 |
| `features`: 있는 기능과 OS별 진행 상태 | 동작 | 동작 |
| `recover-account`: 로그인 없이 읽도록 카카오 사용자 ID 찾아 저장 | 아직 실행 안 해 봄 | 계획 |
| `read`: 채팅방 메시지 읽기 (과거 메시지 포함) | 동작 | 동작 |
| `chats`: 채팅방 목록, 검색, 오픈채팅 | 동작 | 계획 |
| `attachments`: 대화 속 사진과 파일 | 동작 | 계획 |
| `export`: CSV, 엑셀 내보내기 | 동작 | 계획 |
| `chats`: 채팅방 별칭, 이름 캐시, 제외 목록 | 동작 | 계획 |
| `send`: 검증한 채팅방에 보내기 (파일은 macOS만) | 동작 | 동작 |
| `alias`: 방에 별칭을 붙이고 매번 확인 없이 보내기 | 아직 실행 안 해 봄 | 동작 |
| `config`: 파일을 고치지 않고 설정 바꾸기 | 아직 실행 안 해 봄 | 동작 |
| `view`: 방 열기와 방 화면 캡처 | 계획 | 동작 |
| `media`: 방의 사진, 동영상, 파일 내려받기 | 계획 | 동작 |
| `rooms`: 화면에서 읽은 방 이름 캐시 | 동작 | 계획 |
| `login`: 로그아웃 시 다시 로그인 (OS 키체인에 저장) | 동작 | 아직 실행 안 해 봄 |
| 프로필 사진 등 앱 조작 | 조사 중 | 조사 중 |
<!-- features:end -->

## 동작 방식

모든 명령은 `ok`, `code`, `summary`, `data`, `next`, `hints`가 담긴 JSON 하나를 출력합니다. 빠진 것이 있으면 `next`에 고치는 명령이나 설정이 그대로 나옵니다.

- **macOS**는 로컬 DB를 읽기 전용으로 열고, 손쉬운 사용으로 앱을 조작합니다.
- **Windows**는 카카오톡 자체의 화면, 대화 내보내기, 채팅방 서랍을 씁니다. 복호화는 하지 않습니다. 명령이 도는 동안에는 PC를 건드리지 마세요. 한국어 앱, 화면 배율 100%에서 확인했습니다.
- **설정**은 말로 바꿉니다. `pro-katalk config`와 `alias`가 저장하므로 파일을 직접 고칠 일이 없습니다.

카카오와 관련 없는 비공식 프로젝트입니다. 메신저 자동화는 서비스 약관에 어긋날 수 있으니, 본인 계정으로 본인 책임 아래 사용하세요.

## 기여

새 명령과 새 플랫폼은 파일을 추가해서 만듭니다. [ARCHITECTURE.md](../../ARCHITECTURE.md)와 [CONTRIBUTING.md](../../CONTRIBUTING.md)부터 읽으세요. 에이전트는 [AGENTS.md](../../AGENTS.md)를 읽습니다.

이 저장소는 [projectops](https://github.com/Cassiiopeia/projectops)로 관리합니다.

## 출처와 라이선스

키 유도와 앱 자동화 방식은 Silver Flight Group의 [kakaocli](https://github.com/silver-flight-group/kakaocli)(MIT)를 바탕으로 합니다. ProKaTalk는 [MIT](../../LICENSE)이며, 출처 표기와 kakaocli의 라이선스 원문은 [NOTICE](../../NOTICE)에 있습니다.
