<!-- SPDX-License-Identifier: MPL-2.0 -->
<!-- vmodel:example -->
# 무인 보관함 수령 · 관리 형식 4 예시

[보관함 설계 예시](locker.ko.md)를 시험 도중까지 진행한 가상 기록이다. 두 작업의 산출물은 만들어졌고, 모의 환경에서 하는 시험 세 건(V-code, V-auth, V-open)은 통과했다. 실물이 필요한 V-door와 V-use는 아직 돌리지 않았다. 열림 응답 대기 한도 Q-time이 미정이라 V-missing의 판정은 막혀 있다. 아직 돌리지 않은 시험도 기준은 `criteria`에 미리 고정해 두었다.

여기 적힌 산출물·관측·결정은 형식을 보여 주려고 지어낸 값이므로 실제 근거로 쓰지 않는다. 짝이 되는 대조 자료는 [locker.form4.facts.json](locker.form4.facts.json)이다. 다음 일인 M-door의 실물 검증 V-door를 예약·착수·정산할 때 쓰는 실행 증빙의 모양은 [locker.form4.receipts.json](locker.form4.receipts.json)에 있다. 맨 위의 `vmodel:example` 표지와 대조 자료의 `example: true` 때문에 이 자료로는 실제 착수 허가가 나오지 않는다.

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
  "project": "무인 보관함 수령",
  "rev": "r1",
  "target": "L-41",
  "env": "모의",
  "items": {
    "G-pick": {"text":"수령인이 본인 물품을 찾고 문이 열렸는지 확인한다."},
    "R-code": {"text":"일치하는 코드로만 개방을 요청한다.","refs":["G-pick"]},
    "R-open": {"text":"유효한 열림 감지 전에는 성공을 표시하지 않는다.","refs":["G-pick"]},
    "D-ui": {"text":"수령 화면 · 승인 결과와 실제 문 상태를 구분한다.","refs":["R-code","R-open"]},
    "D-api": {"text":"수령 서비스 · 코드와 요청 대상을 비교한다.","refs":["R-code","R-open"]},
    "D-lock": {"text":"문 감지 장치 · 잠금 해제 후 센서로 열림을 확인한다.","refs":["R-open"]},
    "I-auth": {"text":"코드 대조와 현재 상태 안내","refs":["D-ui","D-api"]},
    "I-door": {"text":"개방 요청과 열림 신호","refs":["D-api","D-lock"]},
    "M-code": {"text":"승인과 거부 경로 구현","refs":["D-api","D-ui","I-auth"]},
    "M-door": {"text":"센서 신호와 표시 연동","refs":["D-lock","I-door","M-code"]},
    "V-code": {"text":"코드가 다르면 개방 요청이 한 건도 발생하지 않는다.","level":"system","refs":["R-code","M-code"]},
    "V-auth": {"text":"대조한 요청의 승인 결과만 해당 화면에 전달된다.","level":"integration","refs":["I-auth","M-code"]},
    "V-open": {"text":"응답이 누락되면 개방 성공을 표시하지 않는다.","level":"system","refs":["R-open","M-door"]},
    "V-door": {"text":"개방 요청과 대응하는 열림 센서 신호를 구분한다.","level":"integration","refs":["I-door","M-door"],"env":"실물"},
    "V-missing": {"text":"응답 기한이 지나면 화면이 개방 미확인으로 바뀐다.","level":"system","refs":["R-open","M-door"]},
    "V-use": {"text":"본인 물품을 수령하고 현장 문 상태와 표시가 일치한다.","level":"use","refs":["G-pick","M-door"],"env":"실물"}
  },
  "results": {
    "V-code": {"source":"E-V-code","status":"pass","target":"L-41","env":"모의","basis":"r1"},
    "V-auth": {"source":"E-V-auth","status":"pass","target":"L-41","env":"모의","basis":"r1"},
    "V-open": {"source":"E-V-open","status":"pass","target":"L-41","env":"모의","basis":"r1"}
  }
}
```

```project-state
{
  "schema": 4,
  "minReader": 4,
  "project": "무인 보관함 수령",
  "designRev": "r1",
  "revision": {
    "parentRev": "r0",
    "by": "예시 담당자",
    "at": "2025-01-01T00:00:00+09:00",
    "openChanges": []
  },
  "tasks": {
    "M-code": {"outputs":{"api":{}}},
    "M-door": {"outputs":{"ui":{}}}
  },
  "conditions": {
    "Q-time": {"owner":"운영 책임자","text":"열림 응답 대기 한도 미정","release":"현장 측정 후 허용 기한을 합의한다.","blocks":[{"id":"V-missing","phase":"verify"}]}
  },
  "criteria": {
    "V-code": {"basis":"r1","by":"예시 담당자","at":"2025-01-01T00:00:00+09:00","depends":["M-code","R-code"],"dependsDigest":"91f568031eabf787a7dfd6336cb91c71d97cf11c352f7778a42653cf385836a8"},
    "V-auth": {"basis":"r1","by":"예시 담당자","at":"2025-01-01T00:00:00+09:00","depends":["I-auth","M-code"],"dependsDigest":"91f568031eabf787a7dfd6336cb91c71d97cf11c352f7778a42653cf385836a8"},
    "V-open": {"basis":"r1","by":"예시 담당자","at":"2025-01-01T00:00:00+09:00","depends":["M-door","R-open"],"dependsDigest":"a0289cdb8e6d090d3a32215bccfb06765906875f4fdf1cece1150d11023dfa4f"},
    "V-door": {"basis":"r1","by":"예시 담당자","at":"2025-01-01T00:00:00+09:00","depends":["I-door","M-door"],"dependsDigest":"a0289cdb8e6d090d3a32215bccfb06765906875f4fdf1cece1150d11023dfa4f"},
    "V-missing": {"basis":"r1","by":"예시 담당자","at":"2025-01-01T00:00:00+09:00","depends":["M-door","R-open"],"dependsDigest":"a0289cdb8e6d090d3a32215bccfb06765906875f4fdf1cece1150d11023dfa4f"},
    "V-use": {"basis":"r1","by":"예시 담당자","at":"2025-01-01T00:00:00+09:00","depends":["G-pick","M-door"],"dependsDigest":"a0289cdb8e6d090d3a32215bccfb06765906875f4fdf1cece1150d11023dfa4f"}
  },
  "evidence": {
    "E-M-codeapi": {"kind":"artifact","by":"예시 담당자","at":"2025-01-01T00:00:00+09:00","source":"예시/E-M-codeapi","task":"M-code","output":"api","identity":"1","target":"L-41"},
    "E-M-doorui": {"kind":"artifact","by":"예시 담당자","at":"2025-01-01T00:00:00+09:00","source":"예시/E-M-doorui","task":"M-door","output":"ui","identity":"1","target":"L-41"},
    "E-V-code": {"kind":"observation","by":"예시 담당자","at":"2025-01-01T00:00:00+09:00","source":"예시/E-V-code","method":"simulation","summary":"코드가 다르면 개방 요청이 한 건도 발생하지 않는다.","refs":["V-code"],"target":"L-41","env":"모의","basis":"r1"},
    "E-V-auth": {"kind":"observation","by":"예시 담당자","at":"2025-01-01T00:00:00+09:00","source":"예시/E-V-auth","method":"simulation","summary":"대조한 요청의 승인 결과만 해당 화면에 전달된다.","refs":["V-auth"],"target":"L-41","env":"모의","basis":"r1"},
    "E-V-open": {"kind":"observation","by":"예시 담당자","at":"2025-01-01T00:00:00+09:00","source":"예시/E-V-open","method":"simulation","summary":"응답이 누락되면 개방 성공을 표시하지 않는다.","refs":["V-open"],"target":"L-41","env":"모의","basis":"r1"},
    "E-scope": {"kind":"scope","by":"예시 담당자","at":"2025-01-01T00:00:00+09:00","source":"예시/E-scope","rev":"r1","acceptance":"required","acceptor":"예시 담당자"}
  },
  "architecture": {
    "groups": {
      "N-app": {"name":"수령 처리","children":["D-ui","D-api"]}
    },
    "flows": {
      "I-auth": [{"from":"D-ui","payload":"코드 대조 요청"},{"from":"D-api","payload":"결과와 문 상태"}],
      "I-door": [{"from":"D-api","payload":"개방 요청"},{"from":"D-lock","payload":"열림 감지"}]
    }
  }
}
```
