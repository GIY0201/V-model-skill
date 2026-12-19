<!-- SPDX-License-Identifier: MPL-2.0 -->
# V-Model Skill 릴리스 관리

[GitHub Releases](https://github.com/GIY0201/V-model-skill/releases) · [변경 이력](https://github.com/GIY0201/V-model-skill/commits/main/) · [기여자](https://github.com/GIY0201/V-model-skill/graphs/contributors)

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

## 배포물 만들기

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
