<!-- SPDX-License-Identifier: MPL-2.0 -->

**한국어**　·　[English](README.en.md)　·　[日本語](README.ja.md)　·　[简体中文](README.zh-CN.md)

![V-Model Skill · 목표에서 검증 가능한 설계까지](docs/images/banner.ko.svg)

[1.6.0 추가 검토](vmodel-skill/references/review.md)에서 분야별 질문, 역할별 문서 생성, 단계별 CI 판정과 Cobertura 대조를 선택할 수 있습니다.

**목표를 말하면 AI가 중요한 결정을 묻고, 무엇부터 만들지와 각 단계에서 어떻게 확인할지를 하나의 `design.md`에 정리합니다.**

[바로 시작](#시작하기) · [설치](#설치) · [설계 예제](examples/handover.ko.md) · [검사기](#검증)　|　[v1.6.0](https://github.com/GIY0201/V-model-skill/releases/tag/v1.6.0) · [MPL-2.0](LICENSE)

앱 하나부터 센서·펌웨어·앱이 연결된 시스템까지 같은 스킬을 씁니다. GitHub Spec Kit 설치 없이 일반 채팅에서 시작할 수 있습니다.

**설치 후 바로 호출**　Codex에서는 `$vmodel-skill`, Claude Code에서는 `/vmodel-skill` 뒤에 목표를 적으세요.

[수업 예제](vmodel-skill/examples/lesson.ko.md)에서 새 시험과 저장 자료 대조의 차이를 확인하세요. 순서와 횟수가 모두 중요한 사례는 `"exact": true`로 추가·반복 동작을 검출할 수 있습니다.

**v1.6.0**　기존에 자동 업데이트를 켠 1.5.1·1.5.2·1.5.4·1.5.5는 다음 정기 확인 때 호환판을 받습니다. 이 판은 행동 검증 계획이 없는 기록의 기존 판정과 종료 코드를 유지하며 행동 검증 미확인을 표시합니다. 완료 보고 전에 `--require-assurance`로 확인하세요. `--run`과 기본 엄격 판정은 별도 전체판 ZIP 및 Python 패키지에서 제공됩니다. [검증 방법](vmodel-skill/references/assurance.md) · [자동 업데이트](README.updates.md)

**승인한 범위에서 계속 진행**　전체 구현을 맡기면 단계마다 검증하고 승인된 범위에서 수정과 재시험을 이어갑니다. 단계별 보고를 요청해도 매번 같은 허가를 묻지 않습니다. 내 결정을 기다리도록 정한 지점에서는 멈춥니다. 특정 인수만 보류했다면 허용된 독립 작업은 계속합니다. [진행과 대기 예시](vmodel-skill/references/execution-modes.md)

**v1.5.1**　구성도의 상자와 연결에 쉬운 이름과 한 문장 설명, 용어 풀이가 붙습니다. 스킬이 불리는 조건을 설계 기록과 관련된 일로 좁혔고, 참고 문서를 [자동 기록](vmodel-skill/references/progress.md), [원자료와 관리 형식](vmodel-skill/references/evidence.md), [실행 통제](vmodel-skill/references/execution-control.md)로 나눴습니다. 관리 형식 4의 [완성 예시](vmodel-skill/examples/locker.form4.ko.md)를 추가했습니다.

**1.4.0 이후 변경**　문서 개정 번호만 올려도 과거 시험 결과가 사라지지 않습니다. [관리 형식 4](vmodel-skill/references/evidence.md)에서 검증별 판정 기준을 한 번 고정하고, 그 기준이 의존하는 요구·인터페이스의 내용까지 함께 남깁니다. 단위나 실패 동작이 실제로 바뀌면 그 판정만 보류합니다. 원관측과 현행 판단을 두 줄로 나눠 보여 주고, 자료를 지금 읽지 못하는 것과 설계가 바뀐 것을 구별합니다.

**v1.4.0**　한국어 현황판에서 구성도와 동작 흐름, 검증 근거를 확인하세요. 프로젝트별로 [자동 기록을 연결](vmodel-skill/references/progress.md)하면 다른 AI가 이어서 작업할 수 있습니다.

[자동 업데이트용 ZIP](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/vmodel-skill-v1.6.0.zip) · [전체판 ZIP](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/vmodel-skill-full-v1.6.0.zip) · [PyPI](https://pypi.org/project/vmodel-skill/1.6.0/) · [Python wheel](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/vmodel_skill-1.6.0-py3-none-any.whl)

Python 패키지는 선택 사항입니다. 빈 가상 환경에서 아래 명령으로 설치한 뒤 `vmodel-skill path`로 스킬 위치를 확인하세요. AI 도구에 등록하거나 프로젝트 연결을 켜는 작업은 별도입니다.

```sh
python -m pip install vmodel-skill==1.6.0
vmodel-skill path
```

**오프라인에서 예제 확인**　소스 또는 설치 ZIP은 압축을 풀고 상위 폴더에서 첫 명령을 실행하세요. wheel은 두 번째 명령에서 SKILL_PATH를 위 경로로 바꾸세요. Windows에서는 python3 대신 py -3을 씁니다.

```sh
python3 -I vmodel-skill/scripts/dashboard.py vmodel-skill/examples/locker.ko.md -o locker.html
```

```sh
vmodel-skill dashboard "SKILL_PATH/examples/locker.ko.md" -o locker.html
```

locker.html을 열고 **동작 흐름 → 문 열림 확인 → 응답 유실**을 선택하세요. **검증 근거**에서 V-missing의 차단 이유를, **오픈소스 및 글꼴 고지**에서 라이선스를 확인하세요.

## 시작하기

[SKILL.md](vmodel-skill/SKILL.md)를 대화에 첨부하거나 본문을 붙여 넣은 뒤 아래처럼 요청하세요. 코딩 에이전트에 [설치](#설치)했다면 바로 요청해도 됩니다.

```text
교대할 때 직원이 변경 전 주문을 보고
음료를 만드는 실수를 줄이고 싶어.
지금은 설계만 해 줘.
중요한 선택은 나와 상의하고,
구현 순서와 단계별 합격 기준을 제안해 줘.
```

**AI가 먼저 확인할 질문**　“손님은 언제까지 주문을 바꿀 수 있나요?”

답이 “음료를 만들기 직전까지”라면 교대 화면을 열 때만 주문을 확인하면 이후 변경을 놓칠 수 있습니다. 그래서 **제조 시작 시점에 주문 버전을 다시 확인**하는 설계를 제안합니다.

![카페 인계 사례. 목표 G-01은 실제 아이스 음료를 만드는지, 요구 R-01은 이전 주문을 차단하는지, 인터페이스 I-01은 변경을 다시 확인하는지, 결정 D-01은 불일치 시 상태를 유지하는지 검증합니다.](docs/images/v-model.ko.svg)

V모델은 설계할 때 그 결정을 어떻게 확인할지도 정합니다. 그림의 왼쪽에서 오른쪽으로 한 줄씩 읽어 보세요.

| 설계 기록 | 이 예제에서 정한 내용 |
| --- | --- |
| **목표** · `G-01` | 교대 직원이 손님의 최종 주문대로 음료를 만든다. |
| **구현 순서** · `M-01 → M-02` | 서버에서 버전을 확인하고, 그다음 주문 화면에 재확인 절차를 연결한다. |
| **사용 확인** · `V-01` | 손님이 따뜻한 음료를 아이스로 바꾼 뒤 교대한다. 다음 직원이 실제로 아이스 음료를 만드는지 확인한다. |

[전체 설계 기록과 시험 5개 보기 →](examples/handover.ko.md)

<details>
<summary><strong>하드웨어가 연결되면 무엇이 달라지나요?</strong></summary>

자동 급수기를 예로 들면, 화면 색상은 눈으로 확인할 수 있습니다. 물이 넘칠 위험이 있는 펌프 제어는 고장 원인과 영향까지 살펴봅니다.

- **제어기** — 센서 신호가 끊겼을 때 구동 요청이 해제되는지 모의 입력으로 확인합니다.
- **실제 장치** — 정지 명령 뒤에 정말 물이 멎는지 측정합니다. 펌프가 없으면 실물 시험은 보류합니다.
- **변경** — 센서 단위가 바뀌면 변환식과 임곗값, 관련 시험을 다시 확인합니다. 독립적인 화면 서식은 유지합니다.

[기능별 설계 깊이와 고장 분석 사례](vmodel-skill/references/design-workflow.md)

</details>

## 설치

**사용자용 자동 업데이트**　Python 3.9 이상에서 [업데이트 도구](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/skill-updater.pyz)를 내려받은 폴더에서 `python3 -I skill-updater.pyz enable`을 한 번 실행하면 사용자 폴더에 설치하거나 기존 원본을 등록하고 매일 호환되는 정식 버전을 확인합니다. Windows에서는 `py -3`을 사용하세요. 프로젝트별 복사본은 유지됩니다. [기존 사용자 전환·복원·해제](README.updates.md)

**일반 채팅**에서는 위의 [시작하기](#시작하기)만 따라 하세요. Python은 선택 사항입니다. 다른 대화에서 재개할 때는 스킬 본문과 최신 설계 기록을 함께 전달합니다.

**코딩 에이전트**에서는 다음 순서로 설치합니다.

1. 설치용 [vmodel-skill-v1.6.0.zip](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/vmodel-skill-v1.6.0.zip)을 내려받아 압축을 풉니다. 예제와 테스트까지 필요하면 [이 버전의 소스 코드](https://github.com/GIY0201/V-model-skill/archive/refs/tags/v1.6.0.zip)를 받으세요.
2. `vmodel-skill/` 폴더 전체를 작업할 프로젝트에 복사합니다.

**이전 버전에서 업데이트**　수정한 내용을 백업하고 프로젝트와 전역 설치 경로에서 예전 스킬 폴더나 링크를 밖으로 옮기세요. 새 ZIP에 들어 있는 `vmodel-skill/`만 설치한 뒤 새 세션을 여세요. 기존 `design.md`는 그대로 사용합니다.

[최신 릴리스](https://github.com/GIY0201/V-model-skill/releases/latest) · [버전 이력](https://github.com/GIY0201/V-model-skill/releases)

| 도구 | 프로젝트 루트 기준 최종 경로 |
| --- | --- |
| [Codex](https://learn.chatgpt.com/docs/build-skills) | `.agents/skills/vmodel-skill/` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `.claude/skills/vmodel-skill/` |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `.gemini/skills/vmodel-skill/` |

새 세션을 열고 “`vmodel-skill`로 카페 주문 인계 과정을 설계해 줘”라고 요청하세요. 스킬이 보이지 않으면 위 경로 바로 아래에 `SKILL.md`가 있는지와 프로젝트 신뢰 설정을 확인합니다.

## 진행 방식

Claude Code에서 시험이 끝날 때마다 먼저 보고받으려면 프로젝트 루트에서 `python3 -I vmodel-skill/scripts/stage_reports.py`로 새 대화를 시작하고 전체 구현을 요청하세요. [실행 방법과 제한](vmodel-skill/references/execution-modes.md)을 확인하세요. 일반 대화에서는 도구에 따라 중간 보고가 늦어질 수 있습니다.

| 원하는 작업 | 이어서 보낼 요청 |
| --- | --- |
| 한 단계씩 검토 | “첫 단계만 구현하고 시험 결과를 보여 준 뒤 멈춰 줘.” |
| 목표까지 진행 | “합의한 설계와 시험 방법대로 전부 구현해 줘. 단계마다 검증 결과를 알려 줘. 배포는 보류해.” |
| 변경 영향 검토 | “주문 수정 마감이 바뀌었어. 다시 봐야 할 결정과 시험을 찾아 줘.” |

파일을 쓸 수 없으면 설계 기록을 Markdown으로 받습니다. 다른 AI에 넘길 때도 미결 질문, 승인 범위와 실행하지 못한 시험을 함께 남깁니다.

## 프로젝트 현황판

[무인 보관함](vmodel-skill/examples/locker.ko.md) 예시를 열고 **동작 흐름**에서 수령 승인과 문 열림 확인을 바꿔 보세요. 기능과 상황에 맞춰 시퀀스·활동·상태 그림이 달라집니다. [설계 기록과 실행 파일 만들기](vmodel-skill/references/dashboard.md)

```sh
python3 -I vmodel-skill/scripts/dashboard.py vmodel-skill/examples/locker.ko.md --serve
```

## 검증

**설계에 시험이 연결됐는지**와 **그 시험을 통과했는지**를 나눠 확인합니다. Python 3.9 이상이면 추가 패키지 없이 실행할 수 있습니다.

[카페 예제](examples/handover.ko.md)가 있는 **저장소 루트**에서 두 명령을 각각 실행하세요. 설치 ZIP에는 보관함 예제만 포함됩니다. Windows Python 런처를 쓴다면 `python3` 대신 `py -3`을 사용하세요.

```sh
python3 vmodel-skill/scripts/check_design.py examples/handover.ko.md
python3 vmodel-skill/scripts/check_design.py examples/handover.ko.md --final
```

| 검사 | 예제 결과 | 이유 |
| --- | --- | --- |
| 기본 | **통과** `0` | 요구와 시험이 연결돼 있습니다. |
| `--final` | **보류** `1` | 필수 시험 5개 모두 아직 실행 기록이 없습니다. |

설계 연결을 검사할 때는 간단한 기록으로 충분합니다. 완료를 판정할 때는 `project-state`와 `--facts`로 산출물, 기준 보존본, 관측 출처와 인수 범위를 대조하세요. JUnit 보고서만으로 이 근거를 채우지 않습니다. `행동 검증 계획 필요`가 나오면 [기존 기록 보완 절차](vmodel-skill/references/assurance.md)를 따르세요.

<details>
<summary><strong>변경 영향과 JUnit 시험 결과 확인하기</strong></summary>

`R-01`이 바뀌었다고 가정해 재검토할 항목을 찾습니다.

```sh
python3 vmodel-skill/scripts/check_design.py examples/handover.ko.md --changed R-01
```

`--previous`로 두 기록을 비교하고, `--junit`으로 프로젝트·빌드·환경·기준이 맞는 시험 결과를 연결합니다. `--json`은 도구 연동에 사용합니다. 입력 형식 오류는 종료 코드 `2`입니다.

검사기는 문서의 `vmodel` 블록을 읽습니다. 원래 요청이 빠지지 않았는지, 시험이 실제 목표를 입증하는지, 필요한 사용자 인수를 받았는지는 별도로 확인하세요.

[검사 형식과 명령](vmodel-skill/references/checks.md) · [설계 양식](vmodel-skill/assets/design-record.md) · [실행과 인계 사례](vmodel-skill/references/execution-modes.md)

</details>

## 기여자 (Contributors)

[@GIY0201](https://github.com/GIY0201) · [전체 기여 이력](https://github.com/GIY0201/V-model-skill/graphs/contributors)

## 라이선스

`GIY0201/V-model-skill`의 스킬, 검사기, 테스트, 문서, 예제와 그림에는 [Mozilla Public License 2.0](LICENSE)이 적용됩니다. 설치용 스킬 폴더에도 [라이선스 원문](vmodel-skill/LICENSE)을 포함했습니다.
