<!-- SPDX-License-Identifier: MPL-2.0 -->
# 분야별 설계 검토와 CI

작은 프로젝트에서는 기존 [검사기](checks.md)와 단일 `design.md`로 진행한다. 분야별 검토, 역할별 문서, 외부 시험 연결, 별도 단계 판정이 필요할 때만 이 도구를 사용한다. 분야를 자동으로 지정하지 않는다. 납품·인수·실행 권한과 사용자의 보류는 그대로 유지한다.

## 두 명령으로 확인하기

스킬 폴더에서 [수업 예제](../examples/lesson.ko.md)를 열어 본다. 첫 명령은 설계 검사에 통과하고 새 폴더를 만든다. 두 번째 명령은 [검토 정책](../examples/lesson.review.json)을 추가한다. 아직 검토한 사람이 없으므로 `systems.design`에서 보류한다.

```sh
python3 -IB scripts/review.py examples/lesson.ko.md --facts examples/lesson.facts.json --stage design --export lesson-review
python3 -IB scripts/review.py examples/lesson.ko.md --facts examples/lesson.facts.json --stage design --policy examples/lesson.review.json
```

`audit.md`에서 판정·근거·변경 영향을 확인한다. `requirements.md`는 목표 G와 요구 R, `architecture.md`는 설계 D와 인터페이스 I, `modules.md`는 구현 작업 M과 산출물, `tests.md`는 검증 V와 행동 관측, `risks.md`는 위험 H를 보여 준다. 각 ID에서 연결 대상과 이 항목을 참조하는 항목, 시험으로 이동할 수 있다. `trace.json`은 같은 결과의 기계 판독본이다. 원본의 구조화된 항목만 투영한다. 설명 본문과 상세한 원시 로그도 함께 보관한다. 사본을 직접 편집하거나 역으로 병합하지 않는다. 기존 경로에는 쓰지 않는다. 검토 자료에 프로젝트 정보가 포함될 수 있어 공유 범위를 확인한다.

## 어떤 단계로 검사할까

| 단계 | 통과에 필요한 근거 |
|---|---|
| `design` | 설계와 추적 연결, 각 목표·요구의 [행동 계획](assurance.md)이 유효하다. 실행 전에는 시험 결과가 비어 있어도 된다. |
| `implement --task M-ID` | 지정한 작업이 현재 근거에 따라 착수 가능하며 실제 구현 후보에 있다. 사용자 보류, 기술적 선행 관계와 도구 차단은 기존 판정을 따른다. 이미 끝난 작업은 재착수시키지 않는다. |
| `integration` | 필수 통합 검증이 있고 필수 단위·통합 결과가 유효하다. 실제 산출물과 현재 상태를 대조했고 차단, 미해결 위험이나 변경이 없다. |
| `complete` | 기존 엄격한 완료 검사에서 인수, 위험, 잔여 작업, 행동 검증까지 통과해야 한다. 단일 구성처럼 별도 통합 검사가 없는 경우에도 설계에 지정한 모든 필수 검증을 적용한다. |

설계 이후에는 예제 표시가 없는 프로젝트와 현재 원자료가 필요하다. `--previous`에는 변경 전 정본을, `--facts`에는 신뢰하는 출처의 현재 원자료를 준다. 필요하면 `--junit`을 반복한다. 이전 판정과 현재 판정, 새 시험을 구분한다. 이 명령은 저장한 근거만 대조하고 외부 도구를 실행하지 않는다. `executed`와 `executionAuthorized`는 항상 거짓이다. 사용자 지시가 바뀌면 그 지시를 먼저 적용한다.

## 분야 선택과 검토 기준

간단히 `--profile aerospace`처럼 선택한다. 여러 번 사용할 수 있다. 정식 검토에는 프로젝트별 `--policy`를 고정한다. 두 옵션을 함께 주면 분야 집합이 같아야 한다. 아래는 검토 질문을 정할 때 살펴볼 공개 자료다. 기본 질문은 이 프로젝트에서 만든 점검표이다. 적용 표준과 판본, 보증 수준, 독립성, 제외 승인, 실제 적합성은 담당자가 별도로 확인한다. 표준 조항을 완전히 구현하거나 인증을 판정하지 않는다.

| 분야 | 검토 초점 | 관련 자료 |
|---|---|---|
| `aerospace` | 운용 조건과 요구 할당, 격리, 자원, 모의·실장 차이, 잔여 이상 | [SAE ARP4754B](https://saemobilus.sae.org/standards/arp4754b-guidelines-development-civil-aircraft-systems) · [DO-178C 관련 FAA AC 20-115D](https://www.faa.gov/documentLibrary/media/Advisory_Circular/AC_20-115D.pdf) |
| `automotive` | 안전 목표, 고장 탐지와 전환 시간, 통신 복구 | [ISO 26262-6](https://www.iso.org/standard/68388.html) |
| `medical` | 사용 조건과 오류, 위험 통제, 미해결 문제 | [IEC 62304](https://webstore.iec.ch/en/publication/6792) |
| `systems` | 요구와 인수, 책임과 경계, 통합 순서와 변경 | [ISO/IEC/IEEE 15288](https://www.iso.org/standard/81702.html) |

각 분야의 질문은 설계 R, 구현 D, 통합 V, 완료 G 순으로 누적된다. 현재 단계까지 각 질문에 해당 종류의 ID 한 개 이상과 검토 기록을 연결한다. 계약에서 특정 ID나 추가 시험을 요구하면 `objectives`에 각각 명시한다. 시험 종류나 설계 규모 때문에 승인 범위를 바꾸지 않는다.

```json
{
  "project": "example-controller",
  "profiles": ["aerospace"],
  "links": [
    {"kind":"SysML","external":"system-r2/port-4","id":"I-01"},
    {"kind":"HIL","external":"rig-3/trial-42","id":"V-04"}
  ],
  "objectives": {
    "timing": {
      "stage":"implement", "tasks":["M-02"], "refs":["D-02","I-01"],
      "reference":"프로젝트 검증 계획 3판 항목 7",
      "question":"입력 지연 한도와 초과 시의 동작을 양쪽 모듈이 합의했는가?"
    }
  },
  "coverage": {"src/controller.py":{"component":"D-02","lines":90,"branches":80}}
}
```

`profiles`는 분야가 없으면 빈 배열로 둔다. 나머지 세 항목은 선택 사항이다. `SysML`은 G/R/D/I, `MIL`·`SIL`·`HIL`·`static`은 V에 외부 식별자를 연결한다. 모델 해석, 장비·시뮬레이터 구동, 정적 분석 결과의 자동 판독은 제공하지 않는다. 연결만으로 시험을 통과시킬 수 없다.

추가 검토 항목의 이름은 영문자로 시작하고 영문자·숫자·밑줄·하이픈을 포함해 64자 이하다. `tasks`는 구현 단계에서만 쓸 수 있다. 지정한 경우 해당 작업에 착수할 때만 요구하고 통합·완료에서는 모두 확인한다. 생략하면 해당 단계 전체에 적용한다. 작업별 제약은 여기에, 프로젝트 공통 조건은 분야 질문에 둔다. 사용자가 직접 보류한 작업은 설계의 `assurance.holds`에도 유지한다.

## 검토 기록과 근거

우선 `--json`으로 질문 목록과 `basis`를 읽는다. 검토자가 실제 산출물을 확인한 뒤 별도 파일을 제공한다. 아래는 필드 예시이며 미결 상태다.

```json
{
  "basis":"검토한 결과의 basis",
  "reviews":{
    "aerospace.design":{"author":"writer-a","reviewer":"peer-b","refs":["R-01"],"source":"meeting-12","outcome":"open"},
    "project.timing":{"author":"writer-c","reviewer":"peer-b","refs":["D-02","I-01"],"source":"issue-31","outcome":"open"}
  },
  "coverage":{"run":"run-42","sha256":"실제 XML 원본의 SHA-256 소문자 64자리"}
}
```

`outcome`은 `open`, `rejected`, `accepted` 중 하나다. 필수 검토에 `accepted`만 인정한다. 사용자 정의 항목은 지정한 ID를 전부 포함해야 한다. 완료 단계 질문에서 작성자와 검토자 ID가 같으면 보류한다. 문자열 비교로 실명이나 실제 독립성을 보장할 수 없다. 검토 기록과 실행 ID, XML 파일은 CI나 검토 담당자가 별도로 관리하고 원자료와 대조한다. 설계, 대상, 환경, 산출물 식별값, 정책, 검증 기준이 바뀌면 지문을 다시 확인한다. 과거 승인에 새 지문만 덮어쓰지 않는다.

커버리지를 선택했으면 통합·완료 때 `--coverage`로 Cobertura XML과 `--evidence`로 검토 기록을 함께 준다. 측정 전에는 두 곳 모두 커버리지 근거를 생략한다. UTF-8, 최대 8 MiB, DTD와 엔티티 선언이 없는 XML을 읽는다. `class.filename`은 정책의 상대 경로와 정확히 같아야 하고 파일마다 한 번만 나와야 한다. 지정한 파일만 검사하므로 필요한 파일이 빠졌는지 기준 검토 때 확인한다. 행 번호별 hits와 분기별 condition-coverage의 실제 분자·분모를 합산한다. 파일별 행 기준은 필수이고 분기 기준은 선택이다. 각 기준은 정수 1~100%이며 분모가 없으면 보류한다. 이 수치로 MC/DC를 증명할 수 없다.

## CI 연결

아래는 CI가 신뢰하는 고정 도구와 입력을 준비한 뒤 실행할 명령이다. 빌드마다 비어 있는 출력 경로를 사용한다. 정책·검토 기록·비교 기준을 변경 제안자가 동시에 교체할 수 없도록 별도로 관리한다. 정책을 생략하면 분야와 커버리지 요구도 사라지므로 CI에서 명령과 정책 경로를 고정한다.

```sh
python3 -IB "$SKILL/scripts/review.py" design.md --previous baseline.md --facts facts.json \
  --stage complete --policy "$POLICY" --evidence "$REVIEWS" --coverage coverage.xml \
  --json --export review-files > review-result.json
```

Python 패키지는 `vmodel-skill review`로 같은 인자를 받는다. 종료 코드 0은 요청한 단계 통과, 1은 보류, 2는 입력 또는 출력 오류다. 1과 2 모두 CI에서 실패로 처리한다. 오류 출력이나 일부 생성된 파일만 보고 성공을 추정하지 않는다. `--json`의 `gate.stage`, `gate.task`, `gate.passed`, `gate.reasons`와 종료 코드를 함께 확인한다.
