<!-- SPDX-License-Identifier: MPL-2.0 -->

# 설계 기록 검사

[본문](../SKILL.md)의 다섯 묶음 중 작업·검증에 아래 블록 하나를 둔다. 자동화가 필요할 때 AI가 작성한다. 기존 문서에 기준과 근거가 있으면 짧은 설명과 원문 ID만 연결한다. 기계가 읽는 연결은 여기서 한 번 관리한다. 자동으로 계산한 추적표를 다시 편집하지 않는다.

## 작은 예시

가상 프로젝트에서 교대자가 수정된 예약을 놓치지 않아야 한다. 두 관측은 아직 없다. 블록을 포함한 이 파일 자체로 명령을 연습할 수 있다.

```vmodel
{
  "project": "handover", "rev": "r1", "target": "app-12", "env": "demo",
  "items": {
    "G-01": {"text":"교대자가 최신 주문대로 준비한다"},
    "R-01": {"text":"수정 후 인계하면 최신 버전만 표시한다","refs":["G-01"]},
    "D-01": {"text":"인계 직전 서버 버전을 재조회한다","refs":["R-01"]},
    "M-01": {"text":"수정 후 인계 흐름 구현","refs":["D-01"]},
    "V-01": {"text":"교대자가 변경된 주문을 준비하고 구버전은 사용하지 않는다","level":"use","refs":["G-01"]},
    "V-02": {"text":"v1을 v2로 바꾼 뒤 인계하면 v2만 보인다","level":"system","refs":["R-01","M-01"],"case":"Booking#latest"}
  }
}
```

## 언제 무엇을 실행하는가

예시는 스킬 폴더 기준이다. 실제 작업에서는 그 폴더의 검사기 경로와 프로젝트의 실제 문서 경로를 전달한다. 스크립트는 외부 패키지·네트워크·저장소 설정을 쓰지 않는다.

```sh
python3 scripts/check_design.py references/checks.md
python3 scripts/check_design.py design.md --previous previous.md
python3 scripts/check_design.py design.md --changed I-01 --json
python3 scripts/check_design.py design.md --junit results.xml --final
python3 scripts/check_design.py design.md --junit results.xml --save-as reviewed.md
```

- 기본 출력은 추적표와 문제 ID다. `--json`은 도구 연동용이다. `0`은 선택한 검사 범위 통과, `1`은 보완 필요, `2`는 입력·실행 오류다. 기본 검사는 연결 점검이므로 실패·미실행도 표에 나오며 시험 성공을 요구하지 않는다. `--final`은 필수 V 전부의 유효한 통과와 H의 잔여 위험 검토까지 요구한다. 실제 승인·사용자 인수·동작과 요구의 적절성은 별도로 확인한다.
- `--previous`로 같은 프로젝트의 실제 직전 기록과 비교한다. 옛 연결과 새 연결을 함께 따라가 양끝, 간접 의존, 상위 요구·목표의 시험을 재검토 후보로 낸다. 상위 맥락만 공유하는 별도 구현은 자동으로 다시 열지 않는다. 결과만 추가해도 설계 변경으로 세지 않는다. 코드·설정·공유 자원 등 블록 밖의 변경은 `--changed ID`를 반복해 알린다. 이전 기록이 없으면 사라진 연결은 원문 이력에서 직접 확인한다.
- 대상이 달라진 과거 통과, 변경 전과 동일한 영향권 통과는 `stale`이다. 기준본 없이 변경 ID를 주면 기존 영향권 통과를 보수적으로 재검토한다. 관측을 재사용할 때 실제 원자료·차이·새 판정 이유를 기록하고 근거 ID를 갱신한다. 단순 이름 바꾸기로 재사용하지 않는다. 새 근거가 없으면 `stale`을 현행 판정으로 남긴다.
- 기본 모드에서는 파일을 쓰지 않는다. `--save-as`는 쓰기가 허용된 경우에만 JUnit 반영본을 **새 파일**에 만든다. 실패·건너뜀도 반영한다. 종료 1의 경우에도 생성될 수 있다. 채택 전에 정본 개정과 본문·근거·수정 내역을 대조한다. 정본은 하나만 유지한다.

## 기록 계약

UTF-8 Markdown에 들여쓰기 없는 `vmodel` JSON 블록 한 개를 둔다. JSON 키를 중복하지 않는다. `project`는 프로젝트 식별자, `rev`는 기록 개정, `target`은 실제 빌드·시제품, `env`는 장치·설정·데이터 조건을 식별할 문자열이다. 설계 중 미정인 대상은 `TBD`로 표시하고 확정 전 통과 근거로 쓰지 않는다.

`items`는 살아 있는 ID만 담는다. 모든 항목에 `text`로 관찰할 내용 또는 결정 요지를 적는다. `refs`는 참조 ID 배열이다. 기존 ID가 형식에 맞지 않으면 원문에 대응 관계를 남긴다. 과거 ID, 미결 Q, 진짜 관측 E, 수락·권한, 가정과 출처는 본문의 이력을 보존한다.

| ID | 연결 규칙 |
|---|---|
| G-… 목표 | 해당 R과 필수 use V가 필요하다. |
| R-… 핵심 요구 | G를 참조한다. 해당 D와 필수 system V가 필요하다. |
| D-… 결정 | R과 필요한 선행 D·I를 참조한다. 해당 M이 필요하다. 구성요소 결정은 `component: true`로 두고 unit V를 연결한다. 중대한 위험 경로의 결정은 `deep: true`로 두고 H를 연결한다. |
| I-… 중요 인터페이스 | 양끝 D 두 개를 참조한다. 단위·방향·실패 동작은 원문에 남긴다. 필수 integration V가 필요하다. |
| M-… 작업 | D 및 선행 M·관련 I를 참조한다. 종료 시험 V가 이 M을 참조한다. |
| H-… 고장 | 대상 D와 관련 R·I를 참조한다. `text` 고장 형태, `cause` 원인, `effect` 영향, `control` 탐지·예방·복구, `residual` 남는 위험을 기록한다. 필수 실패 시험 V가 H를 참조한다. 검토 근거가 있을 때만 `open: false`를 쓴다. |
| V-… 검증 | `text`는 합격 기준, `level`은 use/system/integration/unit 중 하나다. 같은 수준의 대상과 관련 M·H를 참조한다. `need`는 required(기본)·proposed(필수 제안)·optional(참고)이다. `case`는 선택적 JUnit 매핑이다. |

- 검증별 `target`·`env`·`basis`가 있으면 공통 target·env·rev 대신 쓴다. 관련 없는 개정으로 시험을 반복하지 않으려면 V별 실제 기준 개정을 `basis`로 고정한다. 다른 수준의 시험은 ID를 나눈다.
- `results`는 V ID별 현행 판정 객체다. 예를 들어 `"V-02":{"status":"pass","target":"app-12","env":"demo","basis":"r1","source":"E-03"}`처럼 적는다. `source`는 실측 근거를 찾을 수 있는 식별자다. `status`는 pending(생략 시), pass, fail, blocked, skipped, stale, conflict 중 하나다. 통과·실패 근거가 불충분하면 재검토한다. `history` 배열에는 교체 전 판정을 보관한다. `retired` 배열에는 철회 ID를 보관하고 현행 판정에서 제거한다.
- v1.0·v1.1이나 다른 자유 형식 문서는 숫자와 문맥을 추측해 파싱하지 않는다. 변경 권한 안에서만 원문과 대조해 블록을 추가하고 ID 목록·기준·필수 여부를 다시 확인한다. 형식을 유지해야 하거나 블록이 없으면 [본문](../SKILL.md)의 수동 절차로 진행한다.

## 심층 결정과 고장 연결

예를 들어 자동 급수기의 아래 항목은 같은 `items` 안에 둔다. 기존 G·R·다른 D·작업과 그 시험은 생략한 일부 예시다. 사용자가 정지 동작에 동의했다면 그 동작을 확인할 시험은 필수 제안이다. 아직 합의하지 않은 정지 시간은 Q로 두고 실물 판정을 보류한다.

```json
{
  "D-02": {"text":"로컬 제어기에서 신호 유효성 확인","refs":["R-02"],"component":true,"deep":true},
  "I-01": {"text":"센서와 로컬 제어기의 연결","refs":["D-01","D-02"]},
  "H-01": {"text":"단절 뒤 급수 지속","refs":["D-02","I-01"],"cause":"옛 측정값 재사용","effect":"넘침","control":"유효 시각 검사와 정지, 복구 시 새 명령 요구","residual":"구동부 고착에 대한 별도 차단 검토","open":true},
  "M-02": {"text":"제어기와 센서 연결","refs":["D-02","I-01","M-01"]},
  "V-04": {"text":"모의 단절 후 구동 요청 해제","refs":["D-02","H-01"],"level":"unit","need":"proposed"},
  "V-05": {"text":"실물 단절 시 Q-01의 합의 기한 안에 실제 유량 정지","refs":["I-01","H-01","M-02"],"level":"integration","need":"proposed"}
}
```

## JUnit 결과 연결

원본을 보존한다. 신뢰할 수 있는 실행 기록에서 나온 UTF-8 JUnit XML만 읽는다. 파일당 8 MiB 이하, DTD·엔티티 선언 없이 아래처럼 각 testsuite 바로 아래에 프로젝트·대상·환경·기준 속성이 있어야 한다. 시험에서 얻지 못한 정보를 설계의 기대값으로 채우지 않는다.

```xml
<testsuite name="checkout">
  <properties>
    <property name="project" value="handover"/>
    <property name="target" value="app-12"/>
    <property name="env" value="demo"/>
    <property name="basis" value="r1"/>
  </properties>
  <testcase classname="Booking" name="latest"/>
</testsuite>
```

`--junit`은 여러 번 쓸 수 있다. `classname#name` 완전 일치만 반영한다. 파일 해시와 사례를 근거로 남긴다. 실패·오류는 fail, 건너뜀·미인식 상태는 skipped다. 중복이나 대상 불일치, 매핑 전무는 입력 오류다. 기존 통과와 새 실패 등 상충 근거는 conflict로 보류한다. 직접 사례를 담은 말단 묶음에서 보고한 시험·실패·오류·건너뜀 수와 실제 항목 수가 다르면 거부한다. 기존 실패 뒤 건너뛴 기록은 이력에만 넣고 실패를 유지한다. 매핑 밖 실패가 있으면 `--json`의 `unmapped_failures`를 대조해 필수 위반 여부를 검토한다. 그 보고서는 반영본 생성을 보류한다. 형식이 다른 보고서는 관측 출처를 대조해 직접 판정한다. XML은 시험 실행 권한이나 현장 인수를 증명하지 않는다.

## 현행 대상과 인수

[원자료와 관리 형식 3](progress.md)의 대조 자료를 검사기와 현황판에 똑같이 제공한다. 위 XML만으로는 실행처·시도·방식과 당시 기준을 모두 증명하지 못하므로 판정은 재검토다. 자동 시험에는 testsuite 속성 `run`(실행처/회차/시도), `method`도 명시한다. E에 연결한 신뢰 자료에는 `report`로 원본의 `sha256:파일지문`을 넣는다. 사례·회차·방식·상태가 원관측과 일치할 때 유효하다.

`--completion`은 필수 검증과 잔여 위험, 작업별 출력과 선행 조건, 미결 및 미반영분, 현재 범위와 수락을 평가한다. 유효 범위와 우선순위별 요약은 `--json`의 counts, next, work, completion을 본다. 오류가 있는 후보를 새 정본으로 채택하지 않는다.
