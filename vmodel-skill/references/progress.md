<!-- SPDX-License-Identifier: MPL-2.0 -->
# 자동 기록 연결과 동기화

프로젝트에 자동 기록을 연결·대조·해제할 때 읽는다. 기본값은 미연결이다. 기록과 실행은 별도로 연결한다. 이 프로젝트의 지침과 파일 쓰기를 허용했을 때만, 기존 지침과 쓰기 범위를 대조한 뒤 한 번 연결한다. 파일 접근이 없는 대화에서는 변경안·미확인 범위와 미저장분을 전달한다. [설치 위치](using-the-skill.md)와 별도로 각 도구에서 새 세션의 지침 적용과 저장을 시험한다.

`facts.json`과 `project-state` 블록의 계약은 [원자료와 관리 형식](evidence.md)에, 실행 예약·중단·재개와 외부 실행기 연결은 [실행 통제](execution-control.md)에 있다.

## 연결하기 전에 확인할 것

- **정본에 `project-state` 블록이 있어야 한다.** 관리 형식 3 또는 4의 블록이 없으면 `connect`가 ‘지원하는 관리 기록 필요’로 실패한다.
- **정본이 있는 폴더가 프로젝트 루트가 된다.** 지침 파일은 그 폴더에 만들어지고 `--allow`와 `watch` 경로도 그 폴더 기준 상대 경로다. 정본을 `docs/` 아래에 두면 지침 파일도 `docs/`에 생겨 도구가 읽지 못할 수 있다. 사용자가 다른 위치를 지정하지 않았다면 새 정본은 저장소 루트에 만든다. 정본이 이미 하위 폴더에 있으면 임의로 옮기지 말고, 자동 기록을 위해 루트로 옮길지 사용자에게 한 번 묻는다. 옮기지 않기로 하면 지침 파일이 그 폴더에 생긴다는 것을 알리고 연결한다.
- **지침 파일에 이 컴퓨터의 경로가 기록된다.** 연결하면 Python 실행 파일과 스킬 폴더의 절대 경로가 지침 구간에 들어간다. 저장소에 커밋하는 지침 파일이라면 연결 전에 사용자에게 알린다. 여러 사람이 쓰는 저장소에서는 한 사람만 연결하거나 해당 구간을 커밋하지 않는다. 다른 컴퓨터에서 같은 파일에 다시 연결하면 구간 내용이 달라 ‘직접 편집된 지침 구간 · 대조 필요’로 거부된다.

## 먼저 사본에서 연습하기

아래는 한 명이 작성하는 예시다. `SKILL`은 이 스킬 폴더의 절대 경로이고 명령은 정본이 있는 폴더에서 실행한다. Windows에서는 환경에 따라 `python3` 대신 `py -3`을 쓴다. 공통 잠금에 참여하지 않는 다른 작성자가 있으면 `--exclusive`를 빼고 로컬 미반영본을 검토한다.

```sh
SKILL=/절대/경로/vmodel-skill
python3 -I "$SKILL/scripts/progress.py" connect design.md --tool codex --tool claude --allow src/ui.py --exclusive
python3 -I "$SKILL/scripts/progress.py" status design.md
python3 -I "$SKILL/scripts/progress.py" sync design.md
python3 -I "$SKILL/scripts/progress.py" disconnect design.md
```

| 동작 | 하는 일 | 바꾸는 것 |
|---|---|---|
| `connect` | 지침 구간을 추가하고 허용한 파일과 git의 기준선을 저장한다. | 지침 파일, 로컬 상태 |
| `status` | 정본·허용한 파일·git을 기준선과 비교해 차이와 대기분을 보여 준다. | 없음 |
| `sync` | 달라진 사실과 신뢰하는 관측을 정본에 반영하고 대기 신호를 비운다. | 정본, 로컬 상태 |
| `signal` | 외부 도구가 알린 변경 사건을 대기열에 넣는다. | 로컬 상태 |
| `acknowledge` | 사람이 직접 고친 정본을 대조했다고 기록한다. | 로컬 상태 |
| `attempt` · `pause` · `resume` | 실행 예약·정지·재개를 기록한다. [실행 통제](execution-control.md)를 따른다. | 로컬 상태 |
| `disconnect` | 새 수집을 멈추고 연결 때 넣은 지침 구간을 뺀다. | 지침 파일, 로컬 상태 |

## 연결한 뒤의 작업 순서

연결하면 지침 파일이 AI에게 앞의 두 항목을 요청한다. 스킬 이름을 부르지 않은 작업에도 적용된다. 뒤의 두 항목은 이 스킬을 쓸 때 함께 지킨다.

- 변경 작업 전에 `status`로 범위와 대기분을 대조한다.
- 변경 작업 후 응답 전에는 달라진 사실과 신뢰하는 관측만 `sync`로 반영하고, 정본을 다시 읽은 뒤 `status`로 미반영 여부를 확인한다. 복구 직후 새 변경이 남으면 한 번 더 동기화한다.
- 조회·검토 요청에서는 읽기 전용인 `status`, `--save-as`를 뺀 검사기, 현황판 `--json`만 쓴다. `sync`는 정본을 고치고 대기 신호를 비우며, `acknowledge`와 `signal`은 연결 상태를 바꾸므로 실행하지 않는다. 현황판 기본 모드도 HTML 파일을 만들므로 조회에는 쓰지 않는다.
- 같은 사건이 서로 다른 내용으로 두 번 들어오거나, 실행기 정지가 확인되지 않았거나, 사용자 편집과 미반영본이 부딪치면 어느 쪽도 지우지 않고 원본과 변경분을 함께 보존한다.

## 세부 동작

- [보관함 예시](../examples/locker.ko.md)에서 M-door의 ui에 `{"watch":["src/ui.py"]}`를 둔다. 대상은 파일별 허용 목록으로 한정한다. 감시할 파일이 없다면 수동으로 대조한다. git의 브랜치·커밋·인덱스와 허용한 파일의 실제 내용·누락을 비교한다. 이름 변경은 이전 경로의 누락으로 잡고 새 경로를 확인한다. 장비, 미등록 파일이나 외부 앱에서 발생한 사건은 직접 확인한다.
- `--tool`은 codex, antigravity, kiro에 AGENTS.md, claude에 CLAUDE.md, gemini에 GEMINI.md, copilot에 .github/copilot-instructions.md를 사용한다. 여러 도구에 같은 지침이 적용되면 한 번만 추가한다. 지침은 AI에 작업 시 대조와 동기화를 요청한다. **훅을 자동 설치하지 않는다.** 스킬 폴더나 Python의 경로가 바뀌면 해제 후 다시 연결한다.
- 이벤트를 제공하는 도구나 CI에서 선택적으로 `progress.py signal design.md --producer editor --event unique-1 --ref src/ui.py`를 호출한다. 변경 완료 시 `sync`로 보완한다. 같은 사건을 재전달해도 중복되지 않는다. 전체 로그나 대화 전문을 보내지 않는다.
- 동시 쓰기 위험이 있으면 사용자 수정과 미반영본을 대조한다. 미반영본은 기본적으로 사용자 홈의 `.local/state/vmodel-skill` 아래 작업 위치별 디렉터리에 둔다. 다른 위치는 `VMODEL_HOME`으로 지정한다. 수동 편집본을 검토했다면 `acknowledge design.md --digest 확인한지문`에 검사 결과의 context.digest를 사용하고 다시 동기화한다. 승인 없이 사용자 편집을 대체하지 않는다.
- 연결 종료는 새 수집을 멈추며 기존 미반영분을 보고한다. 연결 전과 다른 지침 구간은 자동 제거하지 않는다. 지침을 수동으로 바꾼 뒤 해제하면 그 파일은 보존하고 자동 연결만 끈다. 미반영 사건을 남기고 해제했다면 같은 경로와 설정으로 재연결해 먼저 대조한다. 로컬 파일에는 작업 경로와 미반영본이 포함될 수 있으므로 외부에 공유하지 않는다.

## 근거를 함께 검증하기

`connect`에서 상대 경로로 `--facts facts.json`을 명시하면 `status`·`sync`와 검사기·현황판이 같은 파일을 읽는다. 자동 수집은 그 파일에 지정한 관측과 산출물에만 적용한다. 파일의 계약과 완성 예시는 [원자료와 관리 형식](evidence.md)에 있다.

```sh
SKILL=/절대/경로/vmodel-skill
python3 -I "$SKILL/scripts/check_design.py" design.md --facts facts.json --completion --json
python3 -I "$SKILL/scripts/dashboard.py" design.md --facts facts.json -o status.html
```
