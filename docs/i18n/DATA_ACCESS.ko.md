# 카카오톡 데이터를 읽는 방식 (macOS)

읽기는 **이 Mac의 로컬 DB만** 사용합니다. 네트워크 호출·서버 API·패킷 분석이 없고, 카카오톡이 꺼져 있거나 로그아웃 상태여도 됩니다. 전송은 별도 경로로, 손쉬운 사용 API로 앱 화면을 조작합니다.

## 사용자가 허용할 것

| 권한 | 필요한 기능 | 받는 대상 |
|---|---|---|
| 전체 디스크 접근 | 읽기, 검색, 내보내기 | 명령을 실행하는 앱(터미널·에이전트 앱) |
| 손쉬운 사용 | 전송, 로그인, 화면의 방 목록 | 같은 앱 |

권한이 없으면 결과에 `permission_request`(켤 앱, 사용자에게 할 말, 설정 화면 여는 명령, 확인 명령)가 담깁니다.

## 권한 허용 후 메시지까지

1. `ioreg`에서 이 Mac의 **하드웨어 UUID**를 읽습니다.
2. **카카오 사용자 id**: `recover-account`가 앱 설정 파일에 남은 id의 SHA-512와 같은 숫자를 찾습니다. 한 번만 하고 `~/.pro-katalk/secrets/`에 본인 전용으로 저장합니다.
3. UUID와 id로 **DB 파일명과 키**를 계산합니다(PBKDF2-HMAC-SHA256). 저장·출력하지 않습니다.
4. SQLCipher 파일을 **읽기 전용**으로 엽니다.
5. SQL로 조회합니다.

## 지금 읽는 것

| 테이블 | 용도 |
|---|---|
| `NTChatRoom` | 방 목록, 안 읽음 수, 인원, 최근 시각 |
| `NTChatMessage` | 내용, 종류, 작성자, 시각 |
| `NTUser` | 보낸 사람·1:1 방 이름 |
| `NTOpenLink` | 오픈채팅 이름 |

명령: `chats`, `messages --chat X`(`--since`/`--until`), `search`, `export`(CSV·Excel, 대용량도 한 줄씩 처리).

## DB에 있지만 아직 쓰지 않는 것 (형식 미검증)

- 첨부(사진·파일·영상): `NTChatMessage.attachment`, `localFilePath`, `supplement`
- 답글 묶음: `threadId`, `NTChatThread`
- 채팅 폴더 `NTChatFolder`, 책갈피 `NTBookmark`, 일정 `NTCalendar`·`NTEvent`, 공지 `NTChatMeta`

## 한계

- 이 Mac에 동기화된 내용만 있습니다.
- 카카오톡 업데이트로 구조나 키 규칙이 바뀔 수 있습니다.
- Windows는 검증하지 않았습니다.
