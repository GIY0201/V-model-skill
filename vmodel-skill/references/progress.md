<!-- SPDX-License-Identifier: MPL-2.0 -->
# 자동 기록과 원자료 대조

기본값은 미연결이다. 기록과 실행은 별도로 연결한다. 이 프로젝트의 지침과 파일 쓰기를 허용했을 때만 연결한다. 파일 접근이 없는 대화에서는 변경안·미확인 범위와 미저장분을 전달한다. [설치 위치](using-the-skill.md)와 별도로 각 도구에서 새 세션의 지침 적용과 저장을 시험한다.

## 먼저 사본에서 연습하기

명령은 스킬 폴더와 설계 문서가 있는 디렉터리에서 실행한다. 실제 적용 시 설치 위치와 설계 경로를 바꾼다. 정본의 부모가 프로젝트 루트다. 아래는 한 명이 작성하는 예시다. 공통 잠금에 참여하지 않는 다른 작성자가 있으면 `--exclusive`를 빼고 로컬 미반영본을 검토한다.

```sh
python3 -I vmodel-skill/scripts/progress.py connect design.md --tool codex --tool claude --allow src/ui.py --exclusive
python3 -I vmodel-skill/scripts/progress.py status design.md
python3 -I vmodel-skill/scripts/progress.py sync design.md
python3 -I vmodel-skill/scripts/progress.py disconnect design.md
```

- [보관함 예시](../examples/locker.ko.md)에서 M-door의 ui에 `{"watch":["src/ui.py"]}`를 둔다. 대상은 파일별 허용 목록으로 한정한다. 감시할 파일이 없다면 수동으로 대조한다. git의 브랜치·커밋·인덱스와 허용한 파일의 실제 내용·누락을 비교한다. 이름 변경은 이전 경로의 누락으로 잡고 새 경로를 확인한다. 장비, 미등록 파일이나 외부 앱에서 발생한 사건은 직접 확인한다.
- `--tool`은 codex, antigravity, kiro에 AGENTS.md, claude에 CLAUDE.md, gemini에 GEMINI.md, copilot에 .github/copilot-instructions.md를 사용한다. 여러 도구에 같은 지침이 적용되면 한 번만 추가한다. 지침은 AI에 작업 시 대조와 동기화를 요청한다. **훅을 자동 설치하지 않는다.** 설치 경로가 바뀌면 해제 후 다시 연결한다.
- 이벤트를 제공하는 도구나 CI에서 선택적으로 `progress.py signal design.md --producer editor --event unique-1 --ref src/ui.py`를 호출한다. 변경 완료 시 `sync`로 보완한다. 같은 사건을 재전달해도 중복되지 않는다. 전체 로그나 대화 전문을 보내지 않는다. 조회는 `status` 또는 검사기·현황판만 사용한다.
- 동시 쓰기 위험이 있으면 사용자 수정과 미반영본을 대조한다. 미반영본은 기본적으로 사용자 홈의 `.local/state/vmodel-skill` 아래 작업 위치별 디렉터리에 둔다. 다른 위치는 `VMODEL_HOME`으로 지정한다. 수동 편집본을 검토했다면 `acknowledge design.md --digest 확인한지문`에 검사 결과의 context.digest를 사용하고 다시 동기화한다. 승인 없이 사용자 편집을 대체하지 않는다.
- 외부 작업에는 `attempt design.md --event 시도ID --ref M-door --phase reserved`로 담당자가 예약을 기록한다. 실제 실행은 별도로 통제한다. 실행 중 running, 중단 요청 stopping, 확인 불가 unknown, 정지 확인 stopped, 효과 대조 완료 settled, 예약 취소 확인 cancelled를 쓴다. 확인 시 `--proof 증빙ID`가 필요하다. 이 명령은 실행기를 직접 조작하지 않는다. 범위 축소와 재개는 본문의 정지 절차를 따른다.
- 연결 종료는 새 수집을 멈추며 기존 미반영분을 보고한다. 연결 전과 다른 지침 구간은 자동 제거하지 않는다. 로컬 파일에는 작업 경로와 미반영본이 포함될 수 있으므로 외부에 공유하지 않는다.

## 근거를 검증하는 방법

```sh
python3 -I vmodel-skill/scripts/check_design.py design.md --facts facts.json --completion --json
python3 -I vmodel-skill/scripts/dashboard.py design.md --facts facts.json -o status.html
```

`facts.json`은 신뢰하는 시험·빌드·결정 원본에서 대조한 내보내기다. 원본이 없으면 생략하고 미확인으로 둔다. 정본에서 임의로 복사하거나 AI가 권한자를 꾸며 내면 안 된다. 서명·신원·외부 권한을 인증하는 도구가 아니므로 제공자의 신뢰성과 적용 범위를 확인한다. `connect`에서 상대 경로로 `--facts facts.json`을 명시하면 같은 파일을 읽는다. 자동 수집은 그 파일에 지정한 관측과 산출물에만 적용한다.

| 입력 | 계약 |
|---|---|
| project, target | 프로젝트와 대조한 현재 전체 구성의 식별값. 구성 변경 시 새 target을 사용한다. |
| outputs | 작업/출력 키별 현재 산출물 식별값. 예를 들어 `{"M-door/ui":"ui-3"}`. |
| components | 같은 구성에 포함됨을 확인한 부분 target 배열. |
| rules | V별 확정 기준. project, verification, basis, level, allowedMethods, expected와 필요한 case, measure, unit, conditions, boundary를 보존한다. boundary의 op는 <, <=, ==, >=, > 중 하나이고 value는 수치다. |
| records | E별 원자료. entry는 원본에서 대조한 E의 필드, authorized는 해당 행위와 대상을 확인한 경우만 true다. collect가 true인 새 관측과 산출물은 sync 때 반영 대상이다. |
| records.E.samples | V별 status와 보존된 definition, 수치 시험의 value, unit, rule, 자동 실행의 run, case를 둔다. JUnit은 records.E.report에 실제 XML 지문을 넣는다. |
| reviewed, busy, priority, example | 변경·반영 대조 완료 여부, 미결 실행 작업과 우선순위 M 배열, 가상 자료 여부다. 승인과 검증을 별도 확인한다. |

정본에는 [기록 형식](checks.md)과 같은 위치에 project-state JSON 블록 하나를 둔다. schema는 정수 3, project와 designRev는 설계의 project와 rev다. tasks의 M별 outputs, conditions의 Q와 B, evidence의 E, architecture의 groups와 flows는 필요한 것만 사용한다. 문서와 시험 기준 변경 시 실제 원자료와 비교한다.

- 모든 E는 kind, at(시간대 포함), by, source를 갖는다. 관측 observation은 refs, target, env, basis, method, summary와 자동 시험이면 run, case가 필요하다. method는 software, simulation, physical, inspection, use 중 하나다. artifact는 task, output, target, identity를 사용한다.
- decision은 rev와 summary, scope는 rev, acceptance와 필요한 acceptor를 기록한다. acceptance가 required라면 해당 scope의 권한자가 target에 내린 acceptance의 outcome이 accepted여야 한다. unknown은 보류이고 not_required는 권한 확인된 면제다.
- review의 refs와 summary에는 판단 대상과 이유를 기록한다. outcome이 withdraw일 때 supersedes로 이전 E들을 지정한다. 재사용 reuse 또는 재판정 rejudge는 원관측 E와 V를 참조하고 target, env, basis를 지정한다. 신뢰 자료에는 equivalent와 criteria의 V별 새 정의 지문을 보존한다. 재판정은 기존 원값·단위·측정 조건을 대조한다.
- 조건의 text, release, blocks와 선택적인 owner를 확정했을 때의 지문을 해제 권한자가 제공하는 자료의 releases에 조건 ID별로 남긴다. 위임한 경우 delegateFor에 원 책임자를 기록한다. resolvedBy가 가리키는 결정 또는 검토와 대조한다. 사라진 근거는 해제로 보지 않는다.
- 지문은 evaluation.py의 digest와 fingerprint를 쓴다. UTF-8 JSON 객체의 키를 정렬하고 구분 공백을 없앤 SHA-256이다. 시험 정의는 당시 V와 rule의 순서쌍이다. refs와 allowedMethods만 정렬하고 필수 여부 need는 뺀다. 당시 기준을 저장한 원본을 사용한다. 직접 문자열 출처만 남은 예전 판정은 E와 원자료를 확인할 때까지 재검토다.

완전한 가상 입력은 배포 소스의 tests/test_management.py에서 Example로 재현할 수 있다. 실제 원자료와 혼합하지 않는다.


## 원자료의 구성 대조

- 관측 시점에 시험 제공자가 당시 정본과 실제 빌드로 `evaluation.bindings(doc, state, facts, check_design.impact)`를 계산한다. 해당 V의 지문만 `records[E].bindings[V]`에 보존한다. 계산 대상은 해당 V에 영향을 주는 작업의 출력 키와 실제 식별값이다. 한 출력이라도 모르면 통과를 보류한다. 다시 판정할 때는 보존된 원자료를 읽는다. 재사용 검토는 새 대상의 동일성을 확인한 검토자가 새 bindings도 남겨야 한다. 기준이 바뀌었으면 재판정할 원값, 당시 rule과 필요한 당시 V 정의를 sample.item으로 함께 보존한다.
- 범위 결정의 `records[E].scopeDigest`에는 당시 `evaluation.scope_digest(doc, state)`를 저장한다. 인수 시점의 `records[E].configuration`은 `evaluation.configuration(doc, state, facts)`로 보존한다. 두 지문은 범위 정의와 인수한 실제 구성을 각각 대조한다. 동일한 표시 버전이라도 변경된 구성은 새 수락을 받아야 한다.
- 기존 기록에 지문이 없으면 당시 자료를 확인하거나 다시 시험한다. 현재 값으로 과거 지문을 소급 생성하지 않는다. 입력 자료 자체의 허위 기재나 같은 식별값의 재사용을 막으려면 외부 원본과 차례로 대조하고 가능하면 내용 해시를 사용한다.

## 실행 중단과 재개

특정 실행만 줄이면 해당 시도와 후속 예약에 각각 정지·취소를 요청하고 `attempt`에 실제 응답을 기록한다. 충돌하는 작업과 그 종속 작업의 ID는 `status`의 busyIds에서 확인한다. 전체 중단은 `pause design.md`로 기록한 뒤 실행기별로 정지를 확인한다. 모든 시도를 대조한 후에만 `resume design.md --proof 재개승인ID`로 새 예약을 허용한다. 실제 실행기의 정지와 승인 출처 확인은 담당자의 책임이다. 미반영 사건을 남기고 해제했다면 같은 경로와 설정으로 재연결해 먼저 대조한다.

### 외부 실행기와 함께 사용할 때

일반 연결은 이력만 기록한다. 이 모드에서 `attempt`의 `permit`은 항상 false다. 외부 실행기를 붙일 때만 신뢰할 수 있는 담당자가 관리하는 프로젝트 내 별도 파일을 `connect design.md --control receipts.json`으로 연결한다. 파일은 확인 ID를 키로 삼는 JSON 객체다. AI가 증빙을 임의 작성하거나 보고서 내용을 실행하지 않는다. 단독 통제·수신 확인을 보장할 수 없으면 실행을 위임하지 않는다.

- `attempt design.md --event 시도ID --ref M-01 --phase running --proof 확인ID`는 실제 실행 직전 한 번만 사용한다. **성공한 해당 응답의 permit이 true일 때만** 그 작업을 한 번 착수한다. 과거 응답 재사용 금지. reserved는 예약 기록만 만든다. 실제 호출과 취소, 대기열 중지 및 실제 반영 확인은 외부 실행기가 맡는다. 이 도구는 명령을 보내지 않는다.
- 확인마다 새 ID를 사용하고 `project, rev, target, phase, by, authorized`와 해당 시도의 `event, task, runner, request, environment, effects, action`을 대조한다. action은 구현 또는 검증이다. 검증이면 승인된 tests 목록도 필요하다. 예약·착수에는 승인 당시의 documentHash, 실제 단독 담당을 확인한 exclusive, mode와 scope가 필요하다. step은 한 요청에 한 M만 허용한다. continuous는 승인 범위 내에서 후보와 선행을 다시 확인한다. 증빙의 출처와 실제 권한 확인은 별도로 필요하다.
- 정지 요청 stopping과 응답 불명 unknown은 증빙 없이 즉시 기록한다. stopped는 stopped와 queueEmpty가 모두 true여야 한다. settled는 여기에 effect가 none, applied, partial 중 하나여야 한다. cancelled는 none만 허용한다. 일부 반영은 잔여분을 대조해 새 요청으로 분리한다. 같은 작업 요청을 그대로 반복하지 않는다.
- 전체 pause 후에는 기존 예약을 정리한다. 재개 증빙은 phase=resume, 현재 documentHash와 pauseId, 정지·대기열·반영 결과를 포함한다. 이후 예약 및 착수도 이 pauseId에 묶는다. 지침을 수동 변경한 뒤 disconnect하면 해당 파일은 보존하고 자동 연결부터 끈다. 예시는 소스의 tests/test_preflight.py에서 확인할 수 있다.
