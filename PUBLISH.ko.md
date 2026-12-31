<!-- SPDX-License-Identifier: MPL-2.0 -->
# V-Model Skill 릴리스 관리

[GitHub Releases](https://github.com/GIY0201/V-model-skill/releases) · [변경 이력](https://github.com/GIY0201/V-model-skill/commits/main/) · [기여자](https://github.com/GIY0201/V-model-skill/graphs/contributors)

## v1.6.0 단계별 검토와 배포

관리형과 전체판의 기본 검사 동작과 권한을 유지한다. [추가 검토](vmodel-skill/references/review.md)는 두 배포 형태 모두 저장 근거를 읽는다. 정식 버전에서 다음 절의 1.5.5 명령 경로와 브랜치를 1.6.0으로 바꿔 실행한다. 1.4.0과 1.5.1의 이전 설치본은 그대로 사용한다.

1. 공개 소스에서 현황판과 고지를 다시 빌드해 대조하고 브라우저 시험을 실행한다. 설치 ZIP 지문은 `validation/v1.6.0/launcher_probe.py`의 EXPECTED와 일치해야 한다.
2. `python3 -B validation/v1.6.0/build_local.py`로 두 ZIP과 Python 패키지를 검증한 뒤 업데이트 도구를 빌드한다. 이전 등록 도구와 1.5.5 도구로 전환 시험을 한다.
3. GitHub의 release/v1.6.0에서 전체 패키징과 세 운영체제 실행기를 확인한다. 설치 ZIP의 설계 검토가 예제의 제품 완료를 거부하는지도 확인한다.
4. 공개 자산과 Git 태그가 검증본과 일치하면 해당 태그에서 Python 패키지 지문 두 개로 PyPI 게시를 실행한다. 내려받은 두 패키지로 각각 새 환경에서 검사기와 현황판, 검토 명령을 확인한다.

## v1.5.5 검증과 업데이트

관리형은 기존 관리 형식 4와 권한을 유지한다. 수업 예제의 저장 자료를 포함하고 실행기와 예제 어댑터는 전체판에만 넣는다. 관리형 진입점과 전체판 진입점은 같은 버전을 사용한다. [확인 절차](README.updates.md)를 참고한다.

1. 1.5.4 때와 같이 1.4.0·1.5.1의 설치 ZIP과 1.4.0의 SHA256SUMS를 dist에 준비한다. 이전 버전은 바꾸지 않는다.
2. 배포 원본에서 `python3 -B validation/v1.5.5/build_local.py`를 실행한다. 설치 ZIP 2개와 wheel, sdist의 파일을 원본과 대조한다. 설치 ZIP의 지문은 `validation/v1.5.5/launcher_probe.py`의 EXPECTED와 같아야 한다.
3. `python3 -B updater/build.py`와 1.5.3 절의 업데이트 도구 시험을 실행한다. 관리형 ZIP과 전체판 ZIP, 소스 ZIP, wheel, sdist를 dist/release-v1.5.5에 추가해 1.5.4 절의 전환 시험을 실행한다.
4. release/v1.5.5와 동일 커밋에서 플랫폼 검사와 자산 검증을 진행한다. SHA256SUMS에 파일 8개를 기록한다. GitHub 초안에서 재다운로드한 파일과 비교한 뒤 공개한다. 공개된 태그에서 publish.yml에 wheel과 sdist의 지문을 전달한다. 공개 파일과 새 환경 설치를 다시 확인한다.

## v1.5.4 자동 업데이트

1.5.1·1.5.2에 등록된 관리 형식 4와 기존 권한을 유지한다. 자동 업데이트판 ZIP에는 `scripts/managed-v4.txt`가 있고 `scripts/live_checks.py`가 없다. 전체판 ZIP과 wheel, sdist에는 실행 모듈이 있고 관리형 표시가 없다. [설치별 동작](README.updates.md)을 확인한다.

아래 1.5.3의 빌드 절차에서 빌드 도구와 설치 ZIP의 버전을 1.5.4로 바꾸고 이전 두 ZIP은 그대로 사용한다. 설치 ZIP도 dist/release-v1.5.4에 복사한다. 전체판 ZIP을 추가해 파일 8개의 SHA256SUMS를 만든다. [기존 업데이트 도구](https://github.com/GIY0201/V-model-skill/releases/tag/v1.5.1)의 지문을 확인한 뒤 아래 시험으로 자동 설치와 복원을 점검한다. 이전 릴리스의 도구 자체를 실행하므로 신뢰하는 원본만 사용한다.

```sh
python3 -IB validation/skill-updater/transition.py /path/to/previous/skill-updater.pyz dist/release-v1.5.4
```

기존 등록 도구로 핀, 로컬 수정, `check`, `daily`, 같은 날 중복 확인, 백업 및 복원을 점검한다. 실제 예약이나 사용자 폴더는 바꾸지 않는다. 공개 전에 자동 업데이트 ZIP과 이전 도구의 호환성을 확인한다. GitHub의 세 운영체제별 실행 검사는 별도로 기록하고 대기 중인 검사를 통과로 집계하지 않는다. 태그에서 두 Python 패키지 지문을 대조한 뒤 게시한다.

## v1.5.3 설치와 호환성

[설치 ZIP](https://github.com/GIY0201/V-model-skill/releases/download/v1.5.3/vmodel-skill-v1.5.3.zip)과 [PyPI 패키지](https://pypi.org/project/vmodel-skill/1.5.3/)는 같은 스킬을 담는다. 1.5.2는 로컬에서만 시험했다. 1.5.3에서 완료 판정에 [행동 검증 계획과 근거](vmodel-skill/references/assurance.md)가 추가됐다. 기존 기록은 그대로 열 수 있다. 이전 자동 업데이트 사용자는 [전환 절차](README.updates.md)를 확인한다.

### 1.5.3 배포 절차

[현황판](dashboard/README.md)을 빌드하고 브라우저 검사를 한다. Python 3.9와 3.14, 빌드 의존성을 캐시한 uv, GitHub CLI가 있는 깨끗한 소스에서 아래 명령을 실행한다. 이전 두 설치 ZIP으로 기존 설치본 식별과 복원을 검사한다.

```sh
python3 -B validation/v1.5.3/build_local.py
python3 -IB validation/v1.5.3/launcher_probe.py dist/vmodel-skill-v1.5.3.zip
gh release download v1.4.0 -R GIY0201/V-model-skill -D dist -p vmodel-skill-v1.4.0.zip -p SHA256SUMS
gh release download v1.5.1 -R GIY0201/V-model-skill -D dist -p vmodel-skill-v1.5.1.zip
python3 -B updater/build.py
python3 -B -m unittest discover -s updater/tests
python3.14 -B -m unittest discover -s updater/tests
python3 -IB validation/skill-updater/smoke.py
```

GitHub Actions에서 release/v1.5.3의 동일한 설치 ZIP을 Linux, macOS, Windows에서 검사한다. 검증한 커밋과 main, v1.5.3 태그를 일치시킨다. dist/release-v1.5.3에 업데이트 도구, 도구 체크섬, 업데이트 명세와 함께 설치 ZIP, 커밋의 소스 ZIP, wheel, sdist를 모은다. 이 일곱 파일의 SHA256SUMS를 추가해 릴리스 초안에 첨부한다.

초안에서 여덟 파일을 다시 받아 대조한 뒤 공개한다. 변경 불가 상태와 태그를 확인한다. v1.5.3 태그에서 검증한 wheel과 sdist의 SHA-256을 입력해 publish.yml을 실행한다. 두 배포처에서 파일을 다시 받아 비교하고 새 가상 환경에서 검사기와 현황판을 실행한다.

## v1.5.1 설치와 호환성

[설치 ZIP](https://github.com/GIY0201/V-model-skill/releases/download/v1.5.1/vmodel-skill-v1.5.1.zip)에는 스킬 폴더가 들어 있다. [PyPI](https://pypi.org/project/vmodel-skill/1.5.1/)에서는 같은 스킬에 명령줄 도구를 더한 패키지를 설치할 수 있다. [자동 업데이트](README.updates.md)는 별도로 선택한다. 일반 설치는 예약 작업을 등록하지 않는다.

- 1.4.0에서 1.5.1로 넘어가면서 관리 형식 4를 지원한다. 기존 형식 3의 기록은 계속 읽으며 자동 변환하지 않는다. 1.4.0에서는 형식 4의 기록을 편집하지 않는다.
- 1.4.0 사용자 설치본을 자동 업데이트 도구로 전환하려면 원본을 보존하고 새 도구로 `enable --upgrade`를 한 번 실행한다. 수정한 설치본은 덮어쓰지 않는다.
- 1.5.0은 공개하지 않은 시험판이다. 초기 형식 4 기록은 사본에서 `--forecast`와 당시 자료를 대조한다. 검증이 의존하는 인터페이스 범위가 달라졌다면 근거를 다시 확인한다. [판정 기준과 근거](vmodel-skill/references/evidence.md)를 참고한다.

### 배포본 만들기와 확인

깨끗한 소스에서 [화면 빌드 절차](dashboard/README.md)를 따라 빌드와 브라우저 검사를 진행한다. 아래 명령에는 Python 3.9와 3.14, uv, GitHub CLI가 필요하다. `python3`은 3.9를 사용하고 `python3.14`를 경로에 둔다. 오프라인 빌드 전에 `uv build --out-dir <임시 폴더>`로 pyproject.toml의 빌드 의존성을 캐시에 준비한다.

```sh
python3 -B validation/v1.5.1/build_local.py
python3 -IB validation/v1.5.1/launcher_probe.py dist/vmodel-skill-v1.5.1.zip
gh release download v1.4.0 -R GIY0201/V-model-skill -D dist -p vmodel-skill-v1.4.0.zip -p SHA256SUMS
python3 -B updater/build.py
python3 -B -m unittest discover -s updater/tests
python3.14 -B -m unittest discover -s updater/tests
python3 -I validation/skill-updater/smoke.py
```

빌드 스크립트는 ZIP, wheel, sdist를 검사하고 추출한 사본에서 회귀 시험을 실행한다. 자동 업데이트 도구는 기존 설치본을 식별하기 위해 1.4.0 설치 ZIP과 해당 버전의 SHA256SUMS를 읽는다. 새 릴리스의 파일 7개는 별도 폴더에 모은다. 설치 ZIP, 검증한 커밋의 소스 ZIP, wheel, sdist, 업데이트 명세, 업데이트 도구와 도구의 체크섬이다. 이 폴더에서 새 SHA256SUMS를 만들어 함께 첨부한다.

GitHub Actions에서 같은 설치 ZIP으로 Linux, macOS, Windows 실행 파일을 확인한다. 검증한 커밋에 태그를 붙이고 변경 불가 릴리스 초안의 첨부 파일을 대조한 뒤 공개한다. 태그에서 `publish.yml`을 수동으로 실행해 검증한 wheel과 sdist만 PyPI에 올린다. 게시 후에는 두 배포처에서 파일을 다시 내려받아 대조하고 새 가상 환경에서 예제와 현황판을 확인한다.

## v1.4.0 설치와 호환성

기본 설치는 [스킬 ZIP](https://github.com/GIY0201/V-model-skill/releases/download/v1.4.0/vmodel-skill-v1.4.0.zip)을 풀어 한 폴더를 복사하는 방식이다. wheel은 같은 파일을 CLI와 함께 설치한다. 현황판은 한국어다. 지침 등록과 시험 보고서 연결은 프로젝트별로 한다. 자동 저장은 변경 작업을 맡은 AI가 지침에 따라 실행한다. 백그라운드 파일 감시나 모든 도구의 실행 제어를 보장하지 않는다.

다음 표는 macOS의 1.4.0rc2 시험 범위다. 정식판에서 버전과 배포 채널을 바꾸고, 한글 출력과 로컬 서버 시작을 보완했다. 지침 파일을 생성하는 시험과 각 도구가 지침을 읽는 시험은 구분한다.

| 도구 | 스킬 목록 또는 경로 | 프로젝트 지침 | 실제 저장과 다른 AI의 재개 |
|---|---|---|---|
| Codex CLI | 확인 | AGENTS.md | 확인 |
| Antigravity CLI의 Claude | 확인 | AGENTS.md | 확인 |
| Claude Code | 확인 | CLAUDE.md 생성 검사 | 미확인 |
| Gemini CLI | 확인 | GEMINI.md 생성 검사 | 미확인 |
| VS Code Copilot | 미확인 | .github/copilot-instructions.md 생성 검사 | 미확인 |
| Kiro | 미확인 | AGENTS.md 생성 검사 | 미확인 |

같은 Mac에서 순차적으로 인계했다. 별도 기기 간 동기화, 동시 쓰기, 선택적 외부 훅, 실제 장비 제어와 사용자 인수는 이 시험에 포함되지 않았다. 과거의 시험 기록을 현재 산출물에 그대로 적용하지 않는다. 사용자는 원자료와 승인 범위를 별도로 확인해야 한다.

## 1.4.0 배포물 만들기

메타데이터와 네 언어 README, 태그, 설치 예, Python 패키지 버전을 일치시킨다. 발행한 버전의 파일을 바꾸지 않는다. 빌드는 Python 3.9와 3.14, uv, Node.js, npm, Playwright Chromium을 사용한다. 먼저 [화면 빌드 안내](dashboard/README.md)에 따라 도구와 로컬 캐시를 준비한다. Python 빌드에는 pyproject.toml에 지정된 hatchling과 의존성의 uv 캐시가 필요하다.

```sh
python3 -B validation/v1.4.0/verify.py --build
python3 -B validation/v1.4.0/verify.py
python3 -B validation/v1.4.0/launcher_probe.py dist/vmodel-skill-v1.4.0.zip
```

첫 명령은 명시된 공개 파일로 임시 소스를 만들고 오프라인으로 빌드한다. Python 시험, 3개 설치 경로와 브라우저 검사를 수행하고 dist에 ZIP 두 개와 wheel, sdist를 만든다. 결과와 지문은 validation/v1.4.0/results.json에 쓴다. 둘째 명령은 생성한 배포물과 소스, 실행 명세를 대조한다. 세 번째는 임시 프로젝트를 이동한 뒤 현재 OS의 실행 파일을 두 번 시험한다. 이 명령들은 게시하지 않는다.

개발 환경 전용 `--review`와 `--release`는 별도의 프로젝트 전체 검토 기록이 필요하다. 공개 소스에는 개인 작업 기록과 인수 자료를 포함하지 않는다. 전체 제품 검증 상태와 특정 버전의 공개 결정은 별도로 기록한다. 미검증 경로는 릴리스 설명에 명시한다.

## 게시와 대조

- 검토한 커밋과 각 파일의 SHA-256을 다시 확인한다. 지문 불일치, 설치 실패, 고지 누락이나 승인되지 않은 변경이 있으면 발행을 멈춘다.
- 검증한 커밋에 GitHub Releases 태그를 붙이고 설치 ZIP, 소스 ZIP, wheel, sdist, SHA256SUMS를 제공한다. 설치 ZIP은 스킬 폴더만 포함한다. 태그의 파일을 공개 다운로드와 대조한다.
- Python 배포는 PyPI에서 해당 저장소와 publish.yml을 연결한 뒤 수동으로 수행한다. 이미 검증한 GitHub 첨부 파일 두 개만 사용한다. 태그와 커밋, 파일별 지문을 대조하며 브랜치 푸시로 게시하지 않는다.
- 공개 후 새 가상 환경에서 설치와 예제 생성을 확인한다. 결함이 발견되면 영향 범위를 알리고 수정 버전을 발행한다. 이전 [v1.3.0](https://github.com/GIY0201/V-model-skill/releases/tag/v1.3.0)과 [v1.2.0](https://github.com/GIY0201/V-model-skill/releases/tag/v1.2.0) 태그는 유지한다.
