<!-- SPDX-License-Identifier: MPL-2.0 -->
# 원자료와 관리 형식

`facts.json`이나 `project-state` 블록을 읽고 쓸 때, 관리 형식 4로 검증 기준을 고정할 때, 지문을 계산하거나 대조할 때 읽는다. 연결과 동기화 명령은 [자동 기록](progress.md)에, 실행 증빙은 [실행 통제](execution-control.md)에 있다.

## 완성 예시

[관리 형식 4 기록](../examples/locker.form4.ko.md)과 짝이 되는 [대조 자료](../examples/locker.form4.facts.json)가 한 벌이다. 산출물 둘, 통과한 모의 시험 셋, 아직 돌리지 않은 실물 시험, 미결 조건 하나, 범위 결정을 담고 있다. 아래 명령으로 읽으면 입력 오류 없이 통과 3, 미실행 2, 차단 1이 나온다. `SKILL`은 이 스킬 폴더의 절대 경로다. Windows에서는 환경에 따라 `python3` 대신 `py -3`을 쓴다.

```sh
SKILL=/절대/경로/vmodel-skill
python3 -I "$SKILL/scripts/check_design.py" "$SKILL/examples/locker.form4.ko.md" --facts "$SKILL/examples/locker.form4.facts.json"
```

`--completion`을 붙이면 미완료 예시이므로 종료 보류 사유가 나열되고 종료 코드 1이 나온다. 정상 동작이다.

예시의 값은 지어낸 것이다. 실제 원자료와 섞지 않는다. 기록의 `<!-- vmodel:example -->` 표지나 대조 자료의 `example: true` 중 하나만 있어도 실제 착수 허가는 나오지 않는다. 새 기록을 만들 때 예시 값을 그대로 옮기지 않고, 지문은 이 문서 끝의 ‘원자료의 구성 대조’에 있는 방법으로 실제 문서에서 구한다.

## 대조 자료 facts.json

`facts.json`은 신뢰하는 시험·빌드·결정 원본에서 대조한 내보내기다. 원본이 없으면 생략하고 미확인으로 둔다. 정본에서 임의로 복사하거나 AI가 권한자를 꾸며 내면 안 된다. 서명·신원·외부 권한을 인증하는 도구가 아니므로 제공자의 신뢰성과 적용 범위를 확인한다. 아래 표에 없는 최상위 키는 입력 오류다.

| 입력 | 계약 |
|---|---|
| project, target | 프로젝트와 대조한 현재 전체 구성의 식별값. 구성 변경 시 새 target을 사용한다. |
| outputs | 작업/출력 키별 현재 산출물 식별값. 예를 들어 `{"M-door/ui":"ui-3"}`. |
| components | 같은 구성에 포함됨을 확인한 부분 target 배열. |
| rules | V별 확정 기준. project, verification, basis, level, allowedMethods, expected와 필요한 case, measure, unit, conditions, boundary를 보존한다. boundary의 op는 <, <=, ==, >=, > 중 하나이고 value는 수치다. |
| records | E별 원자료. entry는 원본에서 대조한 E의 필드, authorized는 해당 행위와 대상을 확인한 경우만 true다. collect가 true인 새 관측과 산출물은 sync 때 반영 대상이다. |
| records.E.samples | V별 status와 보존된 definition, 수치 시험의 value, unit, rule, 자동 실행의 run, case를 둔다. JUnit은 records.E.report에 실제 XML 지문을 넣는다. |
| reviewed, busy, priority | 변경·반영 대조 완료 여부, 미결 실행 작업과 우선순위 M 배열이다. 승인과 검증을 별도 확인한다. |
| residual | 원자료 쪽에서 아직 정산되지 않은 잔여 효과 목록이다. 각 행은 `{"task": "M-door", "effects": "보관함 3번 문 개폐"}`처럼 작업 ID와 효과 문자열 하나다. 같은 작업이나 같은 효과의 새 착수를 막는다. |
| example | 가상 자료 여부다. true이면 실제 착수 허가를 내지 않는다. |

## project-state 블록

정본에는 [검사 블록](checks.md)과 같은 위치에 `project-state` JSON 블록 하나를 둔다. `schema`는 정수 3 또는 4이고 이 값이 관리 형식 번호다. `project`와 `designRev`는 검사 블록의 `project`와 `rev`와 같아야 한다. 필요한 묶음만 쓴다. 아래에 없는 필드는 입력 오류로 거부된다. 문서와 시험 기준을 바꿀 때는 실제 원자료와 비교한다.

| 묶음 | 키 | 필드 |
|---|---|---|
| tasks | M ID | `outputs`(필수, 출력 이름별 객체. 이름에 `/`를 쓰지 않는다), 선택 `owner`, `due`. 출력 객체에는 감시할 상대 경로 배열 `watch`만 둘 수 있다. |
| conditions | `Q-`(미결 질문) 또는 `B-`(차단) ID | `text`, `release`(해제 조건), `blocks`(필수, 한 개 이상), 선택 `owner`, `due`, `resolvedBy`(해제 근거 E). `blocks`의 각 행은 `id`와 `phase`다. `start`는 M의 착수, `verify`는 V의 판정, `close`는 해당 항목의 종료를 막는다. |
| evidence | E ID | 공통 `kind`, `source`, `at`(시간대 포함), `by`와 선택 `supersedes`. 종류별 필드는 아래 ‘근거 E의 필드’를 따른다. |
| architecture.groups | `N-` ID | `name`과 `children`. 자식은 D 또는 다른 N이고 한 부모에만 속한다. |
| architecture.flows | I ID | 신호 행의 배열. 각 행은 `from`(그 I의 양끝 D 중 하나)과 `payload`가 필수이고 `unit`, `onFailure`는 선택이다. 값은 모두 문자열이다. |

형식 4에서만 `minReader`, `revision`, `criteria`, `risks`를 쓴다. Q·B·E·N ID는 접두 글자와 하이픈 뒤에 영문·숫자로 시작한다.

## 관리 형식 4 · 기준을 한 번 고정하기

형식 3의 필드 의미와 지문 계산은 그대로 둔다. 형식 4는 관측 당시의 의존 계약과 시험 범위를 새 지문에 포함한다. 형식 3에서 만들어진 산출물 지문은 형식 4의 시험 지문으로 재사용하지 않는다. 형식 3 문서를 자동으로 형식 4로 저장하지 않는다. 구 도구는 형식 4를 읽지 못하고 쓰기를 멈추므로, 전환 전에 사용하는 도구의 최소 읽기 버전을 `minReader`로 확인한다. 구버전과 동시에 쓰지 않는다.

| 블록 | 기록 책임 | 내용 |
|---|---|---|
| revision | AI 작성자 | `parentRev` 필수. 부모의 내용 식별값 `parent`, 변경한 계약 `changedContracts`, 미해결 변경 `openChanges`, 병합 시 `mergeParents`(둘 이상). 실제 편집·병합에만 갱신하고 단순 조회에는 쓰지 않는다. |
| criteria | 설계 담당 | V별 `basis`와 고정 주체·시각, 의존 계약 `depends`와 그 내용 지문 `dependsDigest`. 필요하면 산출물 범위 `artifacts`. 시험을 승인하거나 첫 결과를 받기 전에 명시한다. |
| risks | 권한자 | `open:false`인 H별 `acceptedBy`(확인된 review E), 수락한 `scope`, 통제 지문 `controlDigest`, 재개 조건 `reopenIf`. |
| minReader | AI 작성자 | 이 기록을 읽을 수 있는 최소 형식 번호. |

- 새 검증은 첫 관측 전에 `criteria[V].basis` 또는 항목의 `basis`를 명시한다. 형식 4에서 둘 다 없으면 판정을 보류한다. 미실행 검증은 계획 단계에서 미정으로 둘 수 있다. 형식 3의 생략된 기준은 당시 개정을 사용하므로 원문과 당시 자료를 함께 보존한다.
- `revision.parent`에는 부모 정본의 UTF-8 본문(BOM 제외) SHA-256 값을 넣는다. 검사 결과의 `context.digest`와 같다. `--previous`는 개정명과 제공된 지문을 함께 확인한다. 두 부모를 합쳤다면 `mergeParents`에 각 부모의 `rev`와 `parent` 지문을 기록한다. `changedContracts`는 영향 검색용이다. `openChanges`는 근거를 대조해 해소할 때까지 해당 판정과 완료를 막는다. 문서의 수동 수정 확인만으로 해제하지 않는다.
- `dependsDigest`는 해당 V의 `criteriaDigest[V]`를 당시 설계와 대조하여 기록한다. `depends`는 추가 의존 ID 배열이다. 직접 참조와 그 상위 요구, 연결된 인터페이스 양끝의 계약을 포함한다. 반대편의 계약 변경도 검토하되 그 연결만으로 다른 구성요소의 시나리오를 시험했다고 인정하지 않는다. 시스템·사용 시험에는 해당 요구·목표의 하위 계약도 포함한다. 명시한 일부 ID만으로 필수 의존을 지울 수 없다. `need`와 `open`, 참조 순서, 그림 배치는 시험 기준에 넣지 않는다. 신호 방향·단위·실패 동작은 `architecture.flows`에 한 번 기록한다.
- 실제 시험 범위가 입증된 경우에만 `criteria[V].artifacts`에 `["M-01/ui"]`처럼 출력 키를 명시한다. 추적 범위 밖의 키는 경고를 내고 넓은 범위를 유지한다. 산출물이 없는 문서 검사는 `"none"`과 `note`에 승인된 비해당 이유를 남긴다. 연결된 출력이 없는 미상 행에는 통과를 주지 않는다. 개별·통합 시험에서만 명시한 부분 대상과 산출물 범위를 쓸 수 있으며 전체 구성의 `components`에도 포함돼야 한다. 시스템·사용 시험의 구성 지문에는 전체 대상이 남는다. 그래서 관련 출력 가운데 하나라도 식별값을 모르면 그 시험의 통과는 보류된다.
- 형식 4에서 `bindings`는 시험 당시 프로젝트·실제 대상·출력 키와 식별값, 형식·V·범위 종류·의존 계약·비해당 사유를 함께 고정한다. 정본의 `dependsDigest`만 바꿔 이전 시험을 현재 시험으로 만들 수 없다. `scopeDigest`와 인수 구성도 형식별로 계산한다.
- 자동 수집 시 `intake`에 최초 원문 지문을 보존한다. 승인 여부와 수집 요청은 매번 읽는다. 같은 실행·사례·V의 원문이 다른 경우에는 새 정정 ID와 `supersedes`를 명시한다. 검증별로 실제 대상·환경·기준·사례가 달라지면 별개 관측이다. 과거 산출물은 `historical: true`로 보존하고 작업 종료·차단 해제에 사용하지 않는다. 형식 3과 4 모두 산출물로 B를 해제할 때 해당 작업·출력이 현재도 유효한지, 실제 식별값이 일치하는지 확인한다. 형식 3의 철회한 작업은 `retired`에 ID를 두어 당시의 E를 읽을 수 있게 한다.
- 형식 4의 재사용과 재판정에는 검토 E에 `difference`와 `reviewedContracts`(V의 직접 참조를 포함한 ID 배열)를 적는다. 검토자가 제공한 원자료 행의 `originalBindings[V]`는 이전 관측 지문이고 `bindings[V]`는 현재 대조 지문이다. 양쪽과 `equivalent`, `criteria[V]`를 확인한다. 생략된 기준을 뒤늦게 명시한 과거 시험은 `sample.item`과 `sample.rule`의 원형 보존을 확인한다. 수치 재판정은 같은 시험 대상과 측정 조건에서 원값·단위가 있어야 한다.
- 형식 4의 닫은 H는 `risks[H].acceptedBy`가 해당 H를 참조한 `confirm` 검토 E여야 한다. 신뢰 원자료 `records[E].risks[H]`에 당시의 `controlDigest`, `scope`, `reopenIf`, `complete: true` 네 값을 보존한다. 통제 지문은 `evaluation.control_digest(item, scope)`로 확인한다. 부분 수락이면 나머지 위험을 열어 둔다. 검토가 없거나 통제가 바뀌면 해당 작업과 후속 종료를 막는다. 형식 3의 기존 종료 표시는 그대로 읽되 현재 위험 수락의 근거는 별도 확인한다.

## 근거 E의 필드

- 모든 E는 kind, at(시간대 포함), by, source를 갖는다. 관측 observation은 refs, target, env, basis, method, summary와 자동 시험이면 run, case가 필요하다. method는 software, simulation, physical, inspection, use 중 하나다. artifact는 task, output, target, identity를 사용한다.
- decision은 rev와 summary, scope는 rev, acceptance와 필요한 acceptor를 기록한다. acceptance가 required라면 해당 scope의 권한자가 target에 내린 acceptance의 outcome이 accepted여야 한다. unknown은 보류이고 not_required는 권한 확인된 면제다.
- review의 refs와 summary에는 판단 대상과 이유를 기록한다. outcome은 confirm, retest, reuse, rejudge, withdraw 중 하나다. withdraw일 때 supersedes로 이전 E들을 지정한다. 재사용 reuse 또는 재판정 rejudge는 원관측 E와 V를 참조하고 target, env, basis를 지정한다. 신뢰 자료에는 equivalent와 criteria의 V별 새 정의 지문을 보존한다. 재판정은 기존 원값·단위·측정 조건을 대조한다.
- 조건의 text, release, blocks와 선택적인 owner를 확정했을 때의 지문을 해제 권한자가 제공하는 자료의 releases에 조건 ID별로 남긴다. 위임한 경우 delegateFor에 원 책임자를 기록한다. resolvedBy가 가리키는 결정 또는 검토와 대조한다. 사라진 근거는 해제로 보지 않는다.
- 지문은 evaluation.py의 digest와 fingerprint를 쓴다. UTF-8 JSON 객체의 키를 정렬하고 구분 공백을 없앤 SHA-256이다. 시험 정의는 당시 V와 rule의 순서쌍이다. refs와 allowedMethods만 정렬하고 필수 여부 need는 뺀다. 당시 기준을 저장한 원본을 사용한다. 직접 문자열 출처만 남은 예전 판정은 E와 원자료를 확인할 때까지 재검토다.

## 원자료의 구성 대조

- 관측 시점에 시험 제공자가 당시 정본과 실제 빌드로 `evaluation.bindings(doc, state, facts, check_design.impact)`를 계산한다. 해당 V의 지문만 `records[E].bindings[V]`에 보존한다. 계산 대상은 해당 V에 영향을 주는 작업의 출력 키와 실제 식별값이다. 한 출력이라도 모르면 통과를 보류한다. 다시 판정할 때는 보존된 원자료를 읽는다. 재사용 검토는 새 대상의 동일성을 확인한 검토자가 새 bindings도 남겨야 한다. 기준이 바뀌었으면 재판정할 원값, 당시 rule과 필요한 당시 V 정의를 sample.item으로 함께 보존한다.
- 범위 결정의 `records[E].scopeDigest`에는 당시 `evaluation.scope_digest(doc, state)`를 저장한다. 인수 시점의 `records[E].configuration`은 `evaluation.configuration(doc, state, facts)`로 보존한다. 두 지문은 범위 정의와 인수한 실제 구성을 각각 대조한다. 동일한 표시 버전이라도 변경된 구성은 새 수락을 받아야 한다.
- 기존 기록에 지문이 없으면 당시 자료를 확인하거나 다시 시험한다. 현재 값으로 과거 지문을 소급 생성하지 않는다. 입력 자료 자체의 허위 기재나 같은 식별값의 재사용을 막으려면 외부 원본과 차례로 대조하고 가능하면 내용 해시를 사용한다.

정본의 지문 `context.digest`와 V별 기준 지문 `criteriaDigest`는 검사기의 `--json` 출력에 나온다. 나머지 지문은 아래 스크립트를 프로젝트 밖에 파일로 저장해 `python3 -I 파일.py "$SKILL" design.md facts.json`으로 구한다. 위 예시 한 벌에 실행하면 예시 대조 자료에 적힌 `bindings`, `scopeDigest`, `definition` 값과 같은 결과가 나온다.

```python
import importlib.util
import sys
from pathlib import Path

sys.dont_write_bytecode = True  # 스킬 폴더에 __pycache__를 남기지 않는다
skill, record, facts_path = map(Path, sys.argv[1:4])
spec = importlib.util.spec_from_file_location("core", skill / "scripts" / "check_design.py")
core = importlib.util.module_from_spec(spec)
spec.loader.exec_module(core)

doc, raw, _ = core.read_record(record)
state = core.reader.management(raw, doc)[0]
facts = core.load_facts(facts_path)
engine = core.engine

print("bindings", engine.bindings(doc, state, facts, core.impact))  # records[E].bindings[V]
print("scopeDigest", engine.scope_digest(doc, state))               # records[E].scopeDigest
print("configuration", engine.configuration(doc, state, facts))     # 인수 E의 records[E].configuration
for key, rule in facts.get("rules", {}).items():                    # records[E].samples[V].definition
    print("definition", key, engine.fingerprint(doc["items"][key], rule))
for key, condition in state.get("conditions", {}).items():          # 해제 근거 E의 records[E].releases[조건 ID]
    fixed = {n: condition[n] for n in ("text", "release", "blocks", "owner") if n in condition}
    print("release", key, engine.digest(fixed))                     # due와 resolvedBy는 넣지 않는다
for key, risk in state.get("risks", {}).items():                    # risks[H].controlDigest
    print("controlDigest", key, engine.control_digest(doc["items"][key], risk["scope"]))
```

위험의 `controlDigest`를 처음 구할 때는 `risks[H]`에 `acceptedBy`, `scope`, `reopenIf`와 임시 `controlDigest` 문자열을 먼저 적는다. `acceptedBy`에는 `evidence`에 이미 기록한 검토 E의 ID를 적는다. 필드가 빠져 있거나 그 E가 없으면 기록이 읽히지 않아 스크립트가 멈춘다. 실행한 뒤 임시 문자열을 출력값으로 바꾼다.
