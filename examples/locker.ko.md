<!-- SPDX-License-Identifier: MPL-2.0 -->
<!-- vmodel:example -->
# 무인 보관함 수령

설계 예시다. 직원의 수령 요청을 확인하고 보관함에 개방 요청을 보낸다. 사용자에게 개방 성공을 표시하려면 센서에서 실제 개방 응답을 받아야 한다. 모든 시험은 아직 계획 단계다. 응답 지연 한도는 미정이다.

## 수령 승인

| 상황 | 주체 | 동작 | 상대 | 연결 | 분기 | 전이 | 검증 |
|---|---|---|---|---|---|---|---|
| 승인 | @수령인 | 코드 입력 | D-ui | - | - | - | V-use |
| 승인 | D-ui | 코드 대조 요청 | D-api | I-auth | - | - | V-auth |
| 승인 | D-api | 수령 승인 | D-ui | reply I-auth | 코드 일치?=예 | - | V-auth |
| 승인 | D-ui | 승인 결과 안내 | @수령인 | - | - | - | V-use |
| 거부 | @수령인 | 코드 입력 | D-ui | - | - | - | V-use |
| 거부 | D-ui | 코드 대조 요청 | D-api | I-auth | - | - | V-auth |
| 거부 | D-api | 수령 거부 | D-ui | reply I-auth | 코드 일치?=아니요 | - | V-code |
| 거부 | D-ui | 재입력 안내 | @수령인 | - | - | - | V-code |

## 문 열림 확인

| 상황 | 주체 | 동작 | 상대 | 연결 | 분기 | 전이 | 검증 |
|---|---|---|---|---|---|---|---|
| 개방 확인 | D-api | 개방 요청 | D-lock | I-door | - | 잠김 → 응답 대기 | V-door |
| 개방 확인 | D-lock | 열림 감지 | D-api | reply I-door | - | 응답 대기 → 개방 확인 | V-door |
| 개방 확인 | D-api | 개방 확인 전달 | D-ui | I-auth | - | - | V-use |
| 응답 유실 | D-api | 개방 요청 | D-lock | I-door | - | 잠김 → 응답 대기 | V-door |
| 응답 유실 | D-lock | 응답 기한 만료 | D-api | missing I-door | - | 응답 대기 → 개방 미확인 | V-missing |
| 응답 유실 | D-api | 미확인 알림 | D-ui | I-auth | - | - | V-open, V-missing |

미확인은 잠김 또는 열림을 뜻하지 않는다. 실제 장치 복구 절차는 결정 전이다.

## 구성도

| 구성도 대상 | 쉬운 이름 | 하는 일 |
|---|---|---|
| 전체 | 보관함에서 물건 찾기 | 수령 번호를 확인하고 문이 열렸는지 알려 줍니다. |
| N-app | 수령 번호 확인과 안내 | 물건을 찾아가도 되는지 확인하고 결과를 보여 줍니다. |
| D-ui | 보관함 안내 화면 | 번호 확인 결과와 문 상태를 따로 보여 줍니다. |
| D-api | 수령 번호 확인 | 번호가 맞을 때만 문을 열어 달라고 요청합니다. |
| D-lock | 문 열림 확인 | 잠금을 푼 뒤 문이 열렸는지 살핍니다. |
| @수령인 | 물건을 찾는 사람 | 수령 번호를 입력하고 문이 열렸는지 확인합니다. |

| 연결 원문 | 쉬운 표현 |
|---|---|
| 코드 대조 요청 | 수령 번호 확인 요청 |
| 결과와 문 상태 | 번호 확인 결과와 문 상태 |
| 개방 요청 | 문 열기 요청 |
| 열림 감지 | 문이 열렸다는 신호 |
| 코드 입력 | 수령 번호 입력 |
| 승인 결과 안내 | 물건을 찾아갈 수 있는지 안내 |
| 재입력 안내 | 번호를 다시 입력하라는 안내 |

```vmodel
{
  "project":"무인 보관함 수령", "rev":"r1", "target":"미정", "env":"모의",
  "items":{
    "G-pick":{"text":"수령인이 본인 물품을 찾고 문이 열렸는지 확인한다."},
    "R-code":{"text":"일치하는 코드로만 개방을 요청한다.","refs":["G-pick"]},
    "R-open":{"text":"유효한 열림 감지 전에는 성공을 표시하지 않는다.","refs":["G-pick"]},
    "D-ui":{"text":"수령 화면 · 승인 결과와 실제 문 상태를 구분한다.","refs":["R-code","R-open"]},
    "D-api":{"text":"수령 서비스 · 코드와 요청 대상을 비교한다.","refs":["R-code","R-open"]},
    "D-lock":{"text":"문 감지 장치 · 잠금 해제 후 센서로 열림을 확인한다.","refs":["R-open"]},
    "I-auth":{"text":"코드 대조와 현재 상태 안내","refs":["D-ui","D-api"]},
    "I-door":{"text":"개방 요청과 열림 신호","refs":["D-api","D-lock"]},
    "M-code":{"text":"승인과 거부 경로 구현","refs":["D-api","D-ui","I-auth"]},
    "M-door":{"text":"센서 신호와 표시 연동","refs":["D-lock","I-door","M-code"]},
    "V-code":{"text":"코드가 다르면 개방 요청이 한 건도 발생하지 않는다.","level":"system","refs":["R-code","M-code"]},
    "V-auth":{"text":"대조한 요청의 승인 결과만 해당 화면에 전달된다.","level":"integration","refs":["I-auth","M-code"]},
    "V-open":{"text":"응답이 누락되면 개방 성공을 표시하지 않는다.","level":"system","refs":["R-open","M-door"]},
    "V-door":{"text":"개방 요청과 대응하는 열림 센서 신호를 구분한다.","level":"integration","refs":["I-door","M-door"],"env":"실물"},
    "V-missing":{"text":"응답 기한이 지나면 화면이 개방 미확인으로 바뀐다.","level":"system","refs":["R-open","M-door"]},
    "V-use":{"text":"본인 물품을 수령하고 현장 문 상태와 표시가 일치한다.","level":"use","refs":["G-pick","M-door"],"env":"실물"}
  }
}
```

```project-state
{
  "schema":3,"project":"무인 보관함 수령","designRev":"r1",
  "tasks":{"M-code":{"outputs":{"api":{}}},"M-door":{"outputs":{"ui":{}}}},
  "architecture":{
    "groups":{"N-app":{"name":"수령 처리","children":["D-ui","D-api"]}},
    "flows":{
      "I-auth":[{"from":"D-ui","payload":"코드 대조 요청"},{"from":"D-api","payload":"결과와 문 상태"}],
      "I-door":[{"from":"D-api","payload":"개방 요청"},{"from":"D-lock","payload":"열림 감지"}]
    }
  },
  "conditions":{
    "Q-time":{"owner":"운영 책임자","text":"열림 응답 대기 한도 미정","release":"현장 측정 후 허용 기한을 합의한다.","blocks":[{"id":"V-missing","phase":"verify"}]}
  }
}
```
