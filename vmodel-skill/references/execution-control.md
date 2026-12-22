<!-- SPDX-License-Identifier: MPL-2.0 -->
# 실행 예약·중단·재개 통제

연결한 프로젝트에서 실제 실행을 예약·착수·중단·재개하거나 외부 실행기를 붙일 때 읽는다. 착수와 정지를 판단하는 기준은 [본문](../SKILL.md)의 ‘실험·구현·시험의 착수와 정지’ 절이다. 여기에는 그 판단을 기록하는 명령과 증빙 형식이 있다. 연결 방법은 [자동 기록](progress.md), 대조 자료는 [원자료와 관리 형식](evidence.md)을 따른다.

이 도구는 실행기를 조작하지 않는다. 명령을 보내거나 멈추지 않고 기록과 대조만 한다. 실제 실행기의 정지와 승인 출처 확인은 담당자의 책임이다.

## 시도를 기록하는 순서

외부 작업은 담당자가 `attempt`로 시도 하나의 단계를 차례로 기록한다. `SKILL`은 이 스킬 폴더의 절대 경로다. Windows에서는 환경에 따라 `python3` 대신 `py -3`을 쓴다.

```sh
SKILL=/절대/경로/vmodel-skill
python3 -I "$SKILL/scripts/progress.py" attempt design.md --event 시도ID --ref M-door --phase reserved
python3 -I "$SKILL/scripts/progress.py" attempt design.md --event 시도ID --phase stopping
python3 -I "$SKILL/scripts/progress.py" attempt design.md --event 시도ID --phase stopped --proof 증빙ID
```

| 단계 | 뜻 | 다음에 올 수 있는 단계 | `--proof` |
|---|---|---|---|
| reserved | 예약을 기록했다. | running, stopping, unknown, cancelled | 외부 실행기 연결에서만 필요 |
| running | 실제 실행 직전이다. | stopping, unknown, settled | 외부 실행기 연결에서만 필요 |
| stopping | 중단을 요청했다. | unknown, stopped | 불필요 |
| unknown | 응답이나 상태를 확인할 수 없다. | stopped, settled | 불필요 |
| stopped | 정지를 확인했다. | settled | 필요 |
| settled | 실제 효과까지 대조했다. | 없음 | 필요 |
| cancelled | 예약 취소를 확인했다. | 없음 | 필요 |

예약 없이 바로 running으로 시작할 수 있다. 순서를 건너뛰거나 같은 단계를 반복하면 ‘중복 또는 잘못된 순서’로 거부된다. 이미 있는 시도의 정지·종료 단계는 `--ref`를 생략할 수 있다.

## 실행 중단과 재개

특정 실행만 줄이면 해당 시도와 후속 예약에 각각 정지·취소를 요청하고 `attempt`에 실제 응답을 기록한다. 충돌하는 작업과 그 종속 작업의 ID는 `status`의 busyIds에서 확인한다. 전체 중단은 `pause design.md`로 기록한 뒤 실행기별로 정지를 확인한다. 모든 시도를 대조한 후에만 `resume design.md --proof 재개승인ID`로 새 예약을 허용한다.

- **정본을 읽지 못해도 중지는 기록된다.** 표가 깨지거나 작업이 삭제돼도 `pause`와 `attempt --phase stopping`, `attempt --phase unknown`은 동작한다. `pause`는 끝나지 않은 모든 시도에, `stopping`은 그 시도에 `stopRequested`를 남긴다. `unknown`은 단계만 바꾸고 `stopRequested`를 남기지 않는다. 응답에는 읽지 못한 이유가 `documentUnreadable`로 들어가고 `stopConfirmed`는 거짓이다. 실행기의 실제 정지와 대기열 해제를 직접 확인하기 전에는 중지 완료로 표시하지 않는다.
- **부분 반영은 잔여 조건으로 남는다.** 이 추적은 외부 실행기 연결에서만 동작한다. 효과 값이 증빙에서만 들어오기 때문이다. 정산 증빙의 `effect`가 `partial`이면 그 시도가 `residual`에 남아 같은 작업의 새 예약·착수를 막는다. 새 요청 ID나 다른 작업으로 같은 효과에 접근해도 마찬가지다. 확인한 잔여분은 새 증빙의 `reconciles`에 그 시도 ID를 적어 정산한다. 전체 재개가 잔여를 없애지 않는다. 잔여가 있는 시도는 작업·대상·환경·행위·효과가 일치해야 하며, 예약과 실제 착수 증빙에 모두 해당 시도를 명시한다. 예약 취소 시 잔여는 유지된다. 구형 기록에 정산 범위가 빠져 있으면 실제로 사용한 `running` 증빙과 저장된 지문을 대조해 복원한다. 이때 원본을 확인할 수 없으면 정산을 보류한다.
- **미생성 출력과 삭제를 구별한다.** 최초 구현 시 해당 출력의 산출물 근거가 없고 허용한 경로의 파일이 연결 때부터 없었다면 파일을 새로 만들 수 있다. 이미 관측한 경로가 사라졌거나 입력으로 쓰는 선행 작업의 파일이 없으면 착수를 보류한다.
- **같은 자원은 설계상 참조 연결과 무관하게 함께 막힌다.** 설계상 연결이 없어도 공유 감시 경로는 `busyIds`에 포함한다. 새 요청의 `effects`는 실행·예약·잔여와 직접 대조한다. 실제로 같은 외부 효과에는 일관된 식별 문자열을 사용한다. 반대로 종료(`close`) 조건은 착수를 막지 않고 해당 작업의 종료만 막는다. 검사 결과의 `work[M]`에서 `startBlocks`와 `closeHolds`를 구분해 확인한다.
- **조회로 얻은 후보는 착수 자격이 아니다.** 가상·예시 자료, 원자료 대상 불일치, 읽기 제한 상태에서는 `permit`이 참이 되지 않는다.

## 외부 실행기와 함께 사용할 때

일반 연결은 이력만 기록한다. 이 모드에서 `attempt`의 `permit`은 항상 false다. 외부 실행기를 붙일 때만 신뢰할 수 있는 담당자가 관리하는 프로젝트 내 별도 파일을 `connect design.md --control receipts.json`으로 연결한다. 증빙 파일은 연결 전에 만들어 두어야 하고, 처음에는 빈 객체 `{}`여도 된다. 이미 연결한 프로젝트라면 아래 ‘연결에 실행 통제를 더할 때’를 따른다. `--facts facts.json`은 반드시 함께 명시하고 신뢰하는 원자료의 프로젝트·대상·`reviewed: true`를 확인한다. 원자료가 빠지거나 대상이 일치하지 않으면 새 실행을 허가하지 않는다. AI가 증빙을 임의 작성하거나 보고서 내용을 실행하지 않는다. 단독 통제·수신 확인을 보장할 수 없으면 실행을 위임하지 않는다.

### 연결에 실행 통제를 더할 때

이미 연결한 프로젝트에 옵션만 더하면 ‘기존 연결과 다름’으로 거부된다. 해제한 뒤 옵션을 바꿔 다시 연결하면 그 순간의 정본과 허용한 파일이 새 기준선이 된다. 그래서 동기화하지 않은 변경을 먼저 정리하지 않으면 그 변경이 새 기준선에 흡수된다. `status`에 더는 차이로 나오지 않고, 바뀐 파일에 걸린 시험 판정도 재검토로 표시되지 않는다. 아래 순서를 지킨다.

1. `status`를 실행한다. 결과가 ‘연결 해제’이면 `dirty`가 나오지 않아 차이를 볼 수 없으므로, 원래 옵션 그대로 먼저 다시 연결하고 `status`를 다시 실행한다. `dirty`가 거짓, `pending`이 0, `busy`와 `paused`가 거짓, `residual`이 비어 있으면 3번으로 간다.
2. 하나라도 아니면 아래 차례로 정리하고 1번으로 돌아간다.
   - 진행 중인 시도를 settled나 cancelled까지 끝낸다. 열린 시도가 있으면 `sync`가 ‘실행 미결 · 대기분 유지’로 거부된다.
   - 정본을 사람이 고쳤으면 그 수정을 검토한 뒤 검사기 `--json`의 `context.digest`로 `acknowledge`한다. 이 확인 없이 `sync`하면 ‘정본 변경 · 대조 후 acknowledge 필요’로 거부된다. 허용한 파일이나 대기 신호가 함께 바뀌어 있으면 메시지가 ‘문서 수정 충돌 · 미반영본 비교 필요’로 나온다. 어느 쪽이든 `acknowledge`한 뒤 다시 `sync`한다.
   - `sync`한다. 허용한 파일의 변경, 대기 신호, 커밋만 달라진 git 차이가 이때 정리된다. `--exclusive` 없이 연결했다면 `sync`가 ‘단독 작성 보장 필요 · 미반영본 보존’으로 멈추고, 오류 출력의 `local` 폴더에 `unapplied.md`를 남긴다. 그 미반영본을 검토해 정본에 그대로 반영한 뒤 다시 `sync`한다.
   - 전체 중단 상태이면 재개 승인을 받아 `resume`한다. `resume`은 정본과 대기 신호를 정리한 뒤에만 통과한다.
   - 잔여 효과는 위 ‘실행 중단과 재개’에 따라 정산한다.
   - 브랜치가 바뀌었거나 정본의 `watch` 범위를 바꿨으면 `sync`가 ‘작업 브랜치 변경 · 기준 대조 필요’나 ‘출력 감시 범위 변경 · 다시 연결 필요’로 거부되어 정리되지 않는다. 메시지가 재연결을 권해도 바로 해제하지 않는다. 원래 브랜치로 돌아가거나 `watch` 수정을 되돌려 나머지를 먼저 정리한다. 그럴 수 없으면 `status`의 차이를 사용자에게 보여 주고, 재연결하면 그 차이가 기준선에 흡수된다는 것을 알린 뒤 결정을 받는다.
3. `disconnect`한다.
4. 원래 옵션에 `--facts`와 `--control`을 더해 `connect`하고, `status`의 `dirty`가 거짓인지 확인한다.

해제한 뒤 옵션을 바꾼 연결이 ‘기존 연결과 다름’으로 거부되면 대기 신호나 진행 중 시도가 남아 있는 것이다. 원래 옵션 그대로 다시 연결해 1번부터 한다.

### 증빙 형식

증빙 파일은 확인 ID를 키로 삼는 JSON 객체다. [증빙 예시](../examples/locker.form4.receipts.json)는 [관리 형식 4 예시](../examples/locker.form4.ko.md)의 다음 일인 M-door 실물 검증을 예약·착수·정산하는 세 건이다. 예시 자료이므로 그대로 연결해 `attempt`를 기록하면 ‘예시·가상 자료로 실제 착수 불가’로 거부된다. 연결 자체는 된다.

| 증빙이 쓰이는 때 | 필요한 필드 |
|---|---|
| 모든 증빙 | `project`, `rev`, `target`, `phase`, `by`, `authorized: true`. 재개 외에는 해당 시도의 `event`와 `task`도 맞아야 한다. 정지·종료 증빙의 `rev`와 `target`은 시작할 때의 값이다. |
| reserved · running | 승인 당시 정본의 지문 `documentHash`(검사 결과의 `context.digest`), 현재 `pauseId`(중단한 적이 없으면 null), 실제 단독 담당을 확인한 `exclusive: true`, `mode`와 `scope`, 그리고 `request`, `runner`, `environment`, `effects`, `action`. `action`은 구현 또는 검증이다. 검증이면 승인된 `tests` 목록도 필요하다. 잔여분을 정산하면 `reconciles`에 시도 ID를 적는다. |
| stopped · settled · cancelled | `stopped: true`와 `queueEmpty: true`. settled는 `effect`가 none, applied, partial 중 하나이고 cancelled는 none만 허용한다. 시작 증빙의 `runner`, `request`, `action`, `environment`, `effects`, `tests`를 그대로 되풀이한다. |
| resume | `phase: "resume"`, 현재 `documentHash`와 `pauseId`, `stopped: true`, `queueEmpty: true`, `effect`. |

- `attempt design.md --event 시도ID --ref M-01 --phase running --proof 확인ID`는 실제 실행 직전 한 번만 사용한다. **성공한 해당 응답의 permit이 true일 때만** 그 작업을 한 번 착수한다. 과거 응답은 재사용하지 않는다. reserved는 예약 기록만 만든다. 실제 호출과 취소, 대기열 중지 및 실제 반영 확인은 외부 실행기가 맡는다.
- 확인마다 새 ID를 사용한다. 이미 쓴 확인 ID는 거부된다. `mode`가 step이면 한 요청에 한 M만 허용하고 `scope`도 그 M 하나다. continuous는 승인 범위 내에서 후보와 선행을 다시 확인한다. 증빙의 출처와 실제 권한 확인은 별도로 필요하다.
- 정지 요청 stopping과 응답 불명 unknown은 증빙 없이 즉시 기록한다. 정본의 삭제·철회·개정 이후에도 종료 증빙은 시작할 때의 프로젝트·개정·대상·실행 범위에 맞춘다. 일부 반영은 잔여분을 대조해 새 요청으로 분리한다. 같은 작업 요청을 그대로 반복하지 않는다.
- 전체 pause 후에는 기존 예약을 정리한다. 재개 뒤의 예약과 착수는 `pause` 응답이 돌려준 새 `pauseId`에 묶는다. 중단 전에 받은 승인은 ‘중단 전 승인 · 재확인 필요’로 거부된다.
