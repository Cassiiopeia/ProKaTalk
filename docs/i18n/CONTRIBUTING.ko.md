# ProKaTalk에 기여하기

**한국어** | [English](../../CONTRIBUTING.md)

도와주셔서 고맙습니다. 이 문서는 아이디어에서 PR 머지까지 필요한 내용을 다룹니다. 원문은 [CONTRIBUTING.md](../../CONTRIBUTING.md)이고, 이 문서는 원문을 따릅니다.

이 프로젝트는 [행동 강령](../../CODE_OF_CONDUCT.md)을 따릅니다. 참여하면 이에 동의하는 것으로 봅니다.

## 어떤 프로젝트인가

macOS와 Windows의 카카오톡 데스크톱 앱을 읽고 조작하는 명령줄 도구(`pro-katalk`)와 에이전트 스킬입니다. 코드 지도와 단계별 안내(명령 추가, OS 추가)는 [ARCHITECTURE.md](../../ARCHITECTURE.md)를 읽어 주세요.

## 기여하는 방법

- **버그 신고나 기능 요청:** 양식으로 이슈를 여세요. 버그라면 `pro-katalk doctor`의 출력을 붙여 주세요(id, 키, 대화 내용은 절대 들어가지 않습니다).
- **질문:** [Discussions](https://github.com/Cassiiopeia/ProKaTalk/discussions)를 이용하세요.
- **Windows:** 가장 큰 도움은 실제 Windows PC에서 돌려 보고, 카카오톡이 데이터를 어디에 두는지와 UI Automation 트리가 어떻게 생겼는지 알려 주는 것입니다. 찾은 내용으로 이슈를 열어 주세요. 대화 내용은 절대 올리지 마세요.
- **그보다 큰 작업**(새 명령, 새 OS 어댑터): 먼저 이슈를 열고 메인테이너가 방향을 확인할 때까지 기다려 주세요.

## 준비

Git과 Python 3.10 이상이 필요합니다. GitHub에서 저장소를 포크한 뒤, 내 시스템에 맞는 블록을 실행하세요(`<you>`는 내 계정으로 바꿉니다).

**macOS**

```bash
brew install sqlcipher
git clone https://github.com/<you>/ProKaTalk.git && cd ProKaTalk
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -e ".[test,lint]"
```

**Linux**(카카오톡은 없습니다. 공통 코드, 테스트, 문서 작업에는 충분합니다). Debian이나 Ubuntu에서는 먼저 `sudo apt install git python3-venv`를 실행하세요.

```bash
git clone https://github.com/<you>/ProKaTalk.git && cd ProKaTalk
python3 -m venv .venv && source .venv/bin/activate
python -m pip install -e ".[test,lint]"
```

**Windows**(PowerShell)

```powershell
git clone https://github.com/<you>/ProKaTalk.git; cd ProKaTalk
py -m venv .venv
.venv\Scripts\Activate.ps1
python -m pip install -e ".[test,lint]"
```

PowerShell이 `Activate.ps1` 실행을 거부하면 먼저 `Set-ExecutionPolicy -Scope Process RemoteSigned`를 실행하세요. 그 창에서만 적용됩니다.

## 검사 실행

```bash
python -m pytest     # 테스트와 아키텍처 규칙
ruff check .         # 린트. `ruff check . --fix`로 고칠 수 있는 것은 고칩니다
pro-katalk doctor    # 이 컴퓨터를 읽기 전용으로 점검 (macOS, Windows)
```

CI는 린트를 한 번, 테스트를 Linux, macOS, Windows에서 Python 3.10과 3.13으로 돌립니다. 검사가 실패하면 실행 요약 페이지에 내 컴퓨터에서 다시 돌려 보는 방법이 나옵니다.

## 첫 기여

[good first issue](https://github.com/Cassiiopeia/ProKaTalk/issues?q=is%3Aissue+is%3Aopen+label%3A%22good+first+issue%22) 라벨이 붙은 이슈를 고르고, 맡겠다고 댓글을 남긴 다음, 모르는 점은 그 이슈에서 물어보세요.

## 언어

프로젝트 언어는 영어입니다(`version.yml` `language: en`). 이슈, PR, 커밋, 코드 주석은 영어로 씁니다. 이것은 기본값이지 관문이 아닙니다. 한국어 이슈나 PR도 환영하며, 누구도 번역할 필요가 없고, 메인테이너는 쓰신 언어로 답합니다. 한국어 문서는 `docs/i18n/`에 두고 영어 원문을 따릅니다.

## 테스트는 일부러 적게 둡니다

테스트는 여러 파일에 걸친 약속(예: README 표가 `core/feature_catalog.py`와 일치하는지)이나 데이터를 잃을 수 있는 경우에만 추가하세요. 나머지는 명령을 직접 실행해서 확인합니다. `docs/architecture/rules/`의 아키텍처 규칙도 `pytest` 안에서 돌아갑니다.

## 테스트로 강제되는 규칙

`docs/architecture/rules/`의 아키텍처 규칙은 `pytest` 안에서 돌아갑니다.

- 공통 코드(`core/`, `services/`, `cli/`)는 `platform/macos`나 `platform/windows`를 절대 import하지 않습니다. 포트와 `platform_selection.py`를 거치세요.
- `core/`는 다른 계층을 import하지 않고, `services/`는 `cli/`를 import하지 않습니다.
- `~/.pro-katalk` 아래 경로는 `core/pro_katalk_paths.py`에서만 만듭니다.

이름과 크기 규칙은 [docs/architecture/CONVENTIONS.md](../architecture/CONVENTIONS.md)에 있습니다. 약어를 쓰지 않고, 불리언은 `is`, `has`, `can`, `should`로 시작하며, 파일은 300줄 미만으로 유지합니다.

## 절대 커밋하지 말 것

대화 내용, 계정 id, 데이터베이스 키, 비밀번호, 실제 대화 스크린샷, 실제 `~/.pro-katalk` 폴더. 테스트는 임시 폴더와 `src/pro_katalk/testing/`의 가짜 객체를 씁니다. 실제 계정은 절대 건드리지 않습니다.

## 브랜치와 커밋

- `develop`에는 끝난 작업이 모이고, `main`은 릴리스 브랜치로 릴리스 PR로만 바뀝니다. PR은 `develop`을 대상으로 열고, 설명에 `Fixes #<number>`를 적어 주세요.
- 포크에서 기여할 때: 브랜치 이름은 아무거나 괜찮습니다. 커밋은 [Conventional Commits](https://www.conventionalcommits.org/) 형식으로 씁니다(`fix: handle a missing database file`). 머지할 때 메인테이너가 제목을 프로젝트 형식으로 고쳐 씁니다.
- 메인테이너: `YYYYMMDD_#<issue number>_<short title>` 브랜치에서 작업하고, `<issue title> : <type> : <what changed> <issue URL>` 형식으로 커밋합니다. `feat`은 다음 릴리스를 마이너 버전으로, `feat!`은 메이저 버전으로 올리고, 나머지는 모두 패치입니다.

## 풀 리퀘스트

풀 리퀘스트는 `develop`을 대상으로 여세요. 템플릿도 같은 것을 묻습니다.

- [ ] 이슈가 있고, PR이 그 이슈에 연결되어 있다.
- [ ] 로컬에서 `python -m pytest`와 `ruff check .`가 통과한다.
- [ ] 새 기능은 `core/feature_catalog.py`(README 표가 이를 따릅니다)를 OS별 상태를 정직하게 적어 갱신한다.
- [ ] 실제 Windows PC에서 돌려 보지 않았다면 Windows에서 된다고 주장하지 않았다.

## 릴리스 방식

기여자는 버전이나 변경 기록을 건드릴 필요가 없습니다.

1. 머지된 작업은 `develop`에 모입니다.
2. 메인테이너가 릴리스 노트와 함께 `develop`에서 `main`으로 가는 풀 리퀘스트를 엽니다. 릴리스 워크플로가 돌고 나면 저절로 머지됩니다.
3. 그 워크플로가 커밋 타입으로 버전을 올리고(`feat` 마이너, `feat!` 메이저, 나머지 패치), `CHANGELOG.md`를 갱신하고, 태그를 만듭니다.
4. 메인테이너가 그 태그로 GitHub 릴리스를 게시하면 PyPI 업로드도 시작됩니다([publish-pypi.yml](../../.github/workflows/publish-pypi.yml)).

## AI의 도움을 받은 기여

AI 도구는 환영합니다. 제출한 내용의 책임은 본인에게 있습니다. 모든 줄을 읽고, 테스트를 직접 돌리고, 에이전트가 상당 부분을 썼다면 PR에 밝히고, PR은 한 가지에 집중해 주세요. 다른 사람에게 메시지를 보내는 방식으로 에이전트가 실제 계정을 다루게 하지 마세요.

## 보안

취약점은 공개 이슈로 올리지 마세요. [SECURITY.md](../../SECURITY.md)를 보세요.

## 라이선스

기여하면 그 기여가 [MIT 라이선스](../../LICENSE)로 배포되는 데 동의하는 것으로 봅니다.
