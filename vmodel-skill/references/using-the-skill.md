<!-- SPDX-License-Identifier: MPL-2.0 -->

# AI 환경별 사용 안내

이 스킬은 [Agent Skills 공개 형식](https://agentskills.io/specification)의 한 패키지다. 같은 `vmodel-skill/`를 재사용한다. 폴더를 등록할 때 이름과 내부 상대 경로를 유지한다.

## Agent Skills를 지원하는 도구

새 세션에서 Codex는 `$vmodel-skill`, Claude Code는 `/vmodel-skill` 뒤에 목표를 적는다. 예를 들어 `$vmodel-skill 자동 급수기를 설계해 줘. 지금은 설계만 해 줘.`처럼 요청한다. 다른 도구에서는 `vmodel-skill` 이름으로 찾는다.

아래는 문서에서 확인한 프로젝트 등록 위치의 예다. 사용 중인 앱·버전과 프로젝트 신뢰 설정에 따라 자동 발견과 호출 방법이 달라질 수 있다.

| 환경 | 프로젝트에서 지원하는 위치의 예 | 문서 |
|---|---|---|
| Codex | `.agents/skills/vmodel-skill/` | [Codex 스킬](https://learn.chatgpt.com/docs/build-skills) |
| Claude Code | `.claude/skills/vmodel-skill/` | [Claude Code 스킬](https://code.claude.com/docs/en/skills) |
| Gemini CLI | `.agents/skills/vmodel-skill/` 또는 `.gemini/skills/vmodel-skill/` | [Gemini CLI Agent Skills](https://geminicli.com/docs/cli/skills/) |
| Google Antigravity CLI | `.agents/skills/vmodel-skill/` | [Antigravity CLI 스킬 경로](https://antigravity.google/docs/cli/gcli-migration/#updated-skills-paths) |
| GitHub Copilot의 VS Code 하네스 | `.github/skills/vmodel-skill/` | [VS Code Agent Skills](https://code.visualstudio.com/docs/agents/reference/agent-skills-reference) |
| Kiro | `.kiro/skills/vmodel-skill/` | [Kiro Agent Skills](https://kiro.dev/docs/skills/) |

등록은 같은 폴더를 그 환경이 지원하는 위치에 두는 방식이다. 한 환경에 동일 이름의 사본을 여러 위치에 두면 어느 버전이 실행되는지 판단하기 어려울 수 있으므로, 그 환경에서 사용하는 위치 하나를 기준으로 관리한다.

## 일반 채팅과 API

폴더를 등록할 수 없으면 [SKILL.md](../SKILL.md)를 첨부하거나 제목부터 끝까지 본문을 작업 지침으로 전달한다. API에서는 애플리케이션이 같은 본문을 제공한다. 새 프로젝트라면 목표만 말해도 된다.

> 이 지침으로 교대 근무자가 변경된 예약을 놓치지 않도록 설계해 줘. 중요한 결정은 나와 의논하고 순서와 확인 방법을 제안해 줘.

기존 프로젝트를 이어갈 때에는 본문과 최신 전체 기록을 함께 전달한다. 근거가 있는 기존 ID·이력은 보존한다. v1.0 기록에 실제 시험 대상이 빠졌으면 영향을 받는 결과만 미확인으로 둔다. 짧은 인계 문구나 변경분 하나로 실행하지 않는다.

> 첨부한 설계 기록과 현재 산출물을 대조해 다음에 할 일을 알려 줘. 필요한 검증과 근거가 빠진 부분도 알려 줘.

## 환경에 맞는 사용 방법

| 지금 가능한 기능 | 적용 방법 |
|---|---|
| 대화만 가능 | 사용자 답과 제공된 증거로 설계한다. 파일 대신 복사할 수 있는 최신 기록을 요청한다. |
| 읽기만 가능 | 기준 문서와 실제 산출물을 대조하고 변경안·남은 근거를 받는다. |
| 쓰기 가능 | [양식](../assets/design-record.md)을 활용한다. 보조 파일이 없으면 본문에 있는 다섯 묶음을 쓴다. |
| 실행 가능 | 허용된 검증만 수행하고 관측 출처를 남긴다. 쓰기 권한이 없으면 결과를 응답으로 받는다. |
| 장기 작업 가능 | [실행 예시](execution-modes.md)로 범위와 검토 지점을 정한다. 실제 정지와 반영을 확인할 수 있을 때만 위임한다. |

실행 기능이 없을 때는 실제 구현·시험 여부와 다음 환경에 전달할 계획을 구별한다. 제품별 장기 작업 명령은 선택 사항이다. 자동 발견, 본문을 직접 전달한 경우의 판단, 도구 실행, 실제 장치 제어는 각각 따로 확인한다.

## v1.1.0에서 확인한 범위

- Codex CLI의 임시 프로젝트에서 `.agents/skills`에 둔 진입점을 읽고 버전을 확인했다. 본문만 제공한 대화, 읽기 전용, 양식이 없는 쓰기 환경, 전체 폴더로도 설계 기록을 대조했다.
- Codex CLI와 Antigravity CLI의 Gemini에 같은 본문을 직접 전달해 설계·판정과 AI 간 인계를 시험했다. 자동 호출 여부는 본문 전달 시험과 구분한다.
- 다른 등록 경로에서의 자동 발견, 실제 서비스 발송·장기 작업 제어와 실물 장비 동작은 해당 환경에서 별도로 확인한다. 텍스트 지침만으로 동시 실행 잠금이나 정지를 보장할 수 없다.

## v1.2의 선택적 검사 기능

스킬은 여전히 하나다. 폴더를 통째로 쓰고 Python 3.9 이상을 실행할 수 있으면 [설계 기록 검사](checks.md)를 활용한다. 별도 패키지를 설치할 필요는 없다. 사용자는 “이전 설계와 비교해서 이번 변경으로 다시 확인할 시험과 빠진 연결을 알려 줘”라고 요청하면 된다. AI가 기존 문서를 확인하고 적합한 검사 방식을 고른다.

v1.1 자유 형식 기록과 본문만 제공한 채팅에서도 설계를 이어 간다. 읽을 수 없는 자료, 실행하지 못한 검사와 실제 제품 시험을 각각 구분한다. 파일 자동 등록이나 다른 AI의 결과 일치를 가정하지 않는다.

프로젝트별 연결이 필요하면 [자동 기록 절차](progress.md)를 적용한다. 지침 인식과 이벤트 전달은 도구별로 따로 확인한다.
