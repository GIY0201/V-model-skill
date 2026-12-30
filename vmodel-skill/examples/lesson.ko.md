<!-- SPDX-License-Identifier: MPL-2.0 -->
<!-- vmodel:example -->

# 콘솔 수업 예제

실습 전용입니다. 승인과 인수는 가상의 예시이며 실제 프로젝트에 쓸 수 없습니다.

## 수업을 직접 확인하기

[수업 프로그램](lesson.py)은 설명과 질문을 콘솔에 한 줄씩 출력합니다. 이 예제에서 확인하는 범위는 콘솔의 출력 순서와 빈 입력 처리입니다. 사람의 학습 성과나 앱 화면은 별도 시험이 필요합니다.

| 시험 | 정상본 | 결함을 넣은 사본 | 검출할 사건 |
|---|---|---|---|
| V-order | 설명 다음에 질문이 한 번 보입니다. | 두 출력문을 바꿔 질문이 먼저 보입니다. | earlyQuiz |
| V-empty | 본문이 비어 있으면 안내만 보입니다. | 종료 조건을 없애 질문까지 나옵니다. | emptyQuiz |

### 1. 기준과 원자료 대조

스킬 폴더에서 실행합니다. 첫 명령은 정본의 `assurance.cases`와 [보관한 근거](lesson.facts.json)를 비교합니다. 첫 조회에서 `completion.complete=true`는 보관한 근거와 가상 인수 기준이 맞는다는 뜻입니다. `verification.executed=false`라면 새 시험은 실행하지 않았습니다. 이 예제는 `exact: true`로 추가·중복 사건도 거부합니다. V별 `contract`는 실행 전에 고정한 검증 기준입니다. [원출력 네 건](lesson.raw.jsonl)에서 두 입력의 정상 출력과 결함 출력을 각각 확인하세요.

~~~sh
python3 -IB scripts/check_design.py examples/lesson.ko.md --facts examples/lesson.facts.json --require-assurance --json
~~~

설계만 작성할 때는 출력과 관측 자료가 비어 있어도 됩니다. 이 자료는 실제 완료를 판정할 때 준비하세요.

### 2. 전체판에서 직접 실행하기

새 시험을 승인한 경우에만 실행합니다. `lesson-run`은 아직 없는 경로여야 합니다. `lesson_adapter.py`가 임시 폴더에 두 결함 사본을 만들고 사본과 정상본의 콘솔 출력을 비교합니다. 기존 파일은 덮어쓰지 않습니다. 자동 업데이트판에서는 이 단계를 생략하고 보관한 자료만 대조하세요.

~~~sh
python3 -IB scripts/check_design.py examples/lesson.ko.md --facts examples/lesson.facts.json --require-assurance --completion --json --run-dir lesson-run --watch examples/lesson.py --watch examples/lesson_adapter.py --run python3 -IB examples/lesson_adapter.py
~~~

`lesson-run/stdout.log`에는 네 번의 출력이, `lesson-run/result.json`에는 그 출력에서 관찰한 사건이 있습니다. `lesson-run/summary.json`에서는 최상위 `run`, `executed`와 `cases`가 이번 실행 ID, 실행 여부와 항목별 판정입니다. 결함이 검출되지 않거나 순서가 잘못되면 통과하지 못합니다. 실제 프로젝트에서는 이 예제의 승인·관측을 복사하지 말고 [직접 시험한 근거](../references/assurance.md)를 사용합니다.

명령의 `--json` 출력에서는 `verification.executed=true`와 `verification.cases`를 먼저 보고 이번 시험의 ID와 판정을 확인하세요. 저장된 `assurance.cases`는 새 실행으로 바뀌지 않습니다. 다음 명령은 한글이 이스케이프된 경우에도 원출력을 읽기 쉽게 보여 줍니다.

~~~sh
python3 -IB -c 'import json,sys; [print(r["trial"], r["lines"]) for r in map(json.loads,sys.stdin)]' < lesson-run/stdout.log
~~~

### 3. 저장한 자료로 완료 판정 확인하기

~~~sh
python3 -IB scripts/check_design.py examples/lesson.ko.md --facts examples/lesson.facts.json --require-assurance --completion --json
~~~

종료 코드 0, `completion.complete=true`, `verification.executed=false`가 함께 나옵니다. 이 명령은 2단계의 새 출력을 가져오지 않습니다. 예제에 보관된 증거와 가상 인수 기록의 일치만 확인합니다. 반례로 임시 사본의 `checks.V-order.events` 맨 앞에 `"question"`을 넣어 대조하면 종료 1, 순서 위반, 전체 보류가 나옵니다.

## 설계와 관리 기록

```vmodel
{
  "project": "example-lesson",
  "rev": "r1",
  "target": "205b8ca1f8316df1fe057afe50c988e034fe9cbafe6e4ab27d68637a4f8b9a3d",
  "env": "console",
  "items": {
    "G-study": {
      "text": "학습자는 설명을 읽은 뒤 연습 문제를 본다."
    },
    "R-lesson": {
      "text": "본문이 비어 있으면 문제를 내지 않고 안내한다.",
      "refs": [
        "G-study"
      ]
    },
    "D-reader": {
      "text": "콘솔에서 본문을 확인한 뒤 설명과 질문을 순서대로 출력한다.",
      "refs": [
        "R-lesson"
      ]
    },
    "M-show": {
      "text": "수업 출력 프로그램과 두 가지 입력을 확인한다.",
      "refs": [
        "D-reader"
      ]
    },
    "V-order": {
      "text": "본문이 있으면 설명과 질문이 차례로 한 번씩 보인다.",
      "level": "use",
      "refs": [
        "G-study",
        "M-show"
      ]
    },
    "V-empty": {
      "text": "빈 본문이면 안내만 한 번 보이고 질문은 없다.",
      "level": "system",
      "refs": [
        "R-lesson",
        "M-show"
      ]
    }
  },
  "assurance": {
    "cases": {
      "V-order": {
        "owner": "G-study",
        "case": "console#order",
        "boundary": "console",
        "exact": true,
        "steps": [
          "explanation",
          "question"
        ],
        "forbid": [
          "earlyQuiz"
        ],
        "fault": "earlyQuiz"
      },
      "V-empty": {
        "owner": "R-lesson",
        "case": "console#empty",
        "boundary": "console",
        "exact": true,
        "steps": [
          "noBody"
        ],
        "forbid": [
          "emptyQuiz",
          "question"
        ],
        "fault": "emptyQuiz"
      }
    }
  },
  "results": {
    "V-order": {
      "status": "pass",
      "source": "E-V-order",
      "target": "205b8ca1f8316df1fe057afe50c988e034fe9cbafe6e4ab27d68637a4f8b9a3d",
      "env": "console",
      "basis": "r1"
    },
    "V-empty": {
      "status": "pass",
      "source": "E-V-empty",
      "target": "205b8ca1f8316df1fe057afe50c988e034fe9cbafe6e4ab27d68637a4f8b9a3d",
      "env": "console",
      "basis": "r1"
    }
  }
}
```

```project-state
{
  "schema": 3,
  "project": "example-lesson",
  "designRev": "r1",
  "tasks": {
    "M-show": {
      "outputs": {
        "program": {}
      }
    }
  },
  "evidence": {
    "E-code": {
      "kind": "artifact",
      "at": "2026-12-30T19:28:34+00:00",
      "source": "lesson.py",
      "by": "example-owner",
      "task": "M-show",
      "output": "program",
      "identity": "205b8ca1f8316df1fe057afe50c988e034fe9cbafe6e4ab27d68637a4f8b9a3d",
      "target": "205b8ca1f8316df1fe057afe50c988e034fe9cbafe6e4ab27d68637a4f8b9a3d"
    },
    "E-scope": {
      "kind": "scope",
      "at": "2026-12-30T19:28:34+00:00",
      "source": "example-scope",
      "by": "example-owner",
      "rev": "r1",
      "acceptance": "required",
      "acceptor": "example-owner"
    },
    "E-V-order": {
      "kind": "observation",
      "at": "2026-12-30T19:28:34+00:00",
      "source": "lesson.raw.jsonl#V-order",
      "by": "example-owner",
      "method": "use",
      "summary": "설명: 1기압에서 순수한 물은 섭씨 0도에서 업니다. / 질문: 물이 어는 온도는?",
      "refs": [
        "V-order"
      ],
      "target": "205b8ca1f8316df1fe057afe50c988e034fe9cbafe6e4ab27d68637a4f8b9a3d",
      "env": "console",
      "basis": "r1"
    },
    "E-V-empty": {
      "kind": "observation",
      "at": "2026-12-30T19:28:34+00:00",
      "source": "lesson.raw.jsonl#V-empty",
      "by": "example-owner",
      "method": "software",
      "summary": "본문이 없습니다.",
      "refs": [
        "V-empty"
      ],
      "target": "205b8ca1f8316df1fe057afe50c988e034fe9cbafe6e4ab27d68637a4f8b9a3d",
      "env": "console",
      "basis": "r1"
    },
    "E-accept": {
      "kind": "acceptance",
      "at": "2026-12-30T19:28:34+00:00",
      "source": "example-only",
      "by": "example-owner",
      "scope": "E-scope",
      "outcome": "accepted",
      "target": "205b8ca1f8316df1fe057afe50c988e034fe9cbafe6e4ab27d68637a4f8b9a3d"
    }
  }
}
```
