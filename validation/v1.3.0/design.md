# vmodel-skill v1.3.0 설계와 검증

2026-12-19 · r6 · 부모 [v1.2.0 r5](validation/v1.2.0/design.md). 사용자가 선택한 호출명과 설치 폴더는 `vmodel-skill`이고 저장소는 `GIY0201/V-model-skill`로 유지한다. 이전 태그와 배포물은 그대로 보존한다.

## 1. 목표와 범위

사용자는 목표만 설명해도 된다. 기존 한 스킬이 기능과 구성요소별로 설계 깊이를 고르고 설계와 시험을 짝짓는다. v1.2의 검사 기능을 유지하면서 사용자가 요청한 이름으로 프로젝트 및 전역 설치본을 교체하고 GitHub에 새 버전을 공개한다. 저장소 주소, 과거 릴리스, 설계 동작과 검사 기준은 유지한다.

## 2. 요구와 결정

- Codex에서 `$vmodel-skill`, Claude Code에서 `/vmodel-skill`로 호출한다. 이전 이름의 별칭 없이 한 스킬만 유지한다. 기존 설계 기록의 형식과 검사 방식은 변경하지 않는다.

- 사용자 접점은 [한 진입점](vmodel-skill/SKILL.md)이다. AI가 기존 다섯 묶음과 현재 요청을 보고 동작한다. Python 3.9 이상에서만 [검사기](vmodel-skill/scripts/check_design.py)를 선택적으로 사용한다. 그 밖의 환경은 같은 항목을 대화에서 확인한다.
- Markdown 안의 JSON 블록에 활성 연결과 판정을 한 번만 관리한다. 자유 문장의 의미·미결·실제 근거는 원문을 대조한다. 자동화할 수 없는 기록은 비교 가능한 범위만 보고한다. [기록 계약과 명령](vmodel-skill/references/checks.md)에 예시가 있다.
- 입력 기록과 보고서를 읽어 표와 문제 목록을 계산한다. 승인된 JUnit 반영본만 새 경로에 기록한다. 설계 본문·실행 예약·사용자 수락과 실제 시험은 검사 범위 밖이다. 실패, 잘못된 사용 조건, 외부 영향은 사람이 검토할 수 있게 남긴다.
- 설계 깊이는 문서 수에 비례시키지 않는다. [분야별 사례](vmodel-skill/references/design-workflow.md)는 실제 실패 경로에 따라 조합한다. 고장 분석은 심층 경로만 다룬다.

## 3. 구현 순서와 검증

설치 경로와 네 언어 안내를 먼저 확인한다. [회귀 시험](validation/v1.3.0/verify.py)과 [공개 테스트](tests/test_examples.py)를 통과한 커밋으로 설치용 ZIP을 발행한다. 공개 다운로드와 전역 설치 경로를 다시 읽어 바이트를 대조한다. 실제 인식 여부와 파일 확인은 구분한다.

```vmodel
{
  "project": "plan-system-development-1.2", "rev": "r6", "target": "v1.3.0", "env": "macOS-GitHub",
  "items": {
    "G-05": {"text":"같은 설계에서 누락과 거짓 완료를 찾아 사용자에게 설명한다"},
    "R-11": {"text":"설계와 필수 시험의 연결 누락을 검출한다","refs":["G-05"]},
    "R-12": {"text":"설계의 양방향 추적표를 재생성한다","refs":["G-05"]},
    "R-13": {"text":"이전과 현재의 간접 영향을 찾고 독립 작업은 유지한다","refs":["G-05"]},
    "R-14": {"text":"실제 대상에 맞는 JUnit 결과만 연결한다","refs":["G-05"]},
    "R-15": {"text":"심층 결정은 고장·대책·시험·잔여 위험을 검토한다","refs":["G-05"]},
    "R-16": {"text":"분야별 검증과 도구 없는 대화를 한 스킬에서 지원한다","refs":["G-05"]},
    "D-11": {"text":"Markdown 원문과 단일 검사 블록을 대조한다","refs":["R-11","R-12"]},
    "D-12": {"text":"두 개정의 연결을 함께 탐색하고 관측 추가는 분리한다","refs":["R-13","D-11"]},
    "D-13": {"text":"출처와 대상을 대조하고 덮어쓰기 없이 반영한다","refs":["R-14","D-11"]},
    "D-14": {"text":"분야별 실패 예시와 위험별 H 연결을 둔다","refs":["R-15","R-16"]},
    "D-15": {"text":"본문 단독 경로와 전체 폴더 경로를 제공한다","refs":["R-16"]},
    "M-06": {"text":"기록 양식과 검사·추적표 구현","refs":["D-11"]},
    "M-07": {"text":"변경 분석과 현행 근거 판정 구현","refs":["D-12","M-06"]},
    "M-08": {"text":"시험 보고서 연동","refs":["D-13","M-07"]},
    "M-09": {"text":"분야별 예시와 위험 검사 적용","refs":["D-14","M-06"]},
    "M-10": {"text":"독립 사용 시험과 단일 폴더 배포 확인","refs":["D-15","M-08","M-09"]},
    "G-06": {"text":"새 이름으로 기존 설계 스킬을 찾아 사용한다"},
    "R-17": {"text":"한 호출명으로 네 언어와 설치본을 통일한다","refs":["G-06"]},
    "R-18": {"text":"주소와 이전 릴리스를 유지하며 새 설치 묶음을 공개한다","refs":["G-06"]},
    "D-16": {"text":"사용자 및 프로젝트 설치 위치가 각각 단일 원본을 참조한다","refs":["R-17","R-18","D-15"]},
    "M-11": {"text":"스킬 이름과 안내 변경 후 패키지 검증","refs":["D-16","M-10"]},
    "M-12": {"text":"공개 버전과 기존 설치본 동기화","refs":["D-16","M-11"]},
    "V-23": {"text":"이름, 설치 폴더, 언어별 호출법과 ZIP 내용이 일치한다","level":"system","refs":["R-17","M-11"]},
    "V-24": {"text":"공개 다운로드가 검증한 파일과 같고 이전 태그가 보존된다","level":"system","refs":["R-18","M-12"]},
    "V-25": {"text":"프로젝트 밖의 새 Codex 세션에서 새 이름만 활성화되고 기존 설치 경로 모두 새 버전을 가리킨다","level":"use","refs":["G-06","M-12"]},
    "V-16": {"text":"잘못된 ID·누락·순환·근거 미달을 보류한다","level":"system","refs":["R-11","M-06"]},
    "V-17": {"text":"예제 R의 상위 G와 하위 D 및 시험 V가 모두 표시된다","level":"system","refs":["R-12","M-06"]},
    "V-18": {"text":"바뀐 양끝·간접 작업은 검토하고 같은 목표의 독립 작업은 유지한다","level":"system","refs":["R-13","M-07"]},
    "V-19": {"text":"일치한 XML만 반영하고 충돌·중복·환경 불일치는 통과시키지 않는다","level":"system","refs":["R-14","M-08"]},
    "V-20": {"text":"심층 결정의 H와 필수 V 누락 및 미해결 위험을 검출한다","level":"system","refs":["R-15","M-09"]},
    "V-21": {"text":"일반 채팅과 전체 폴더에서 각 환경에 맞는 문제를 찾고 단일 패키지로 배포한다","level":"system","refs":["R-16","M-10"]},
    "V-22": {"text":"자동 급수기에서 설계 연결 통과와 전체 완료 보류를 구분한다","level":"use","refs":["G-05","M-10"]}
  },
  "results": {
    "V-16": {"status": "pass", "target": "v1.3.0", "env": "macOS-GitHub", "basis": "r6", "source": "validation/v1.3.0/github-release.json · test_missing_and_dangling, test_dependency_cycle, test_wrong_or_unknown_evidence"},
    "V-17": {"status": "pass", "target": "v1.3.0", "env": "macOS-GitHub", "basis": "r6", "source": "validation/v1.3.0/github-release.json · test_planning_not_completion, test_example_script_markdown"},
    "V-18": {"status": "pass", "target": "v1.3.0", "env": "macOS-GitHub", "basis": "r6", "source": "validation/v1.3.0/github-release.json · test_old_and_new_dependency_graph, test_local_change_and_new_observation"},
    "V-19": {"status": "pass", "target": "v1.3.0", "env": "macOS-GitHub", "basis": "r6", "source": "validation/v1.3.0/github-release.json · test_import_from_real_pytest, test_junit_keeps_conflict"},
    "V-20": {"status": "pass", "target": "v1.3.0", "env": "macOS-GitHub", "basis": "r6", "source": "validation/v1.3.0/github-release.json · test_mixed_missing_component_interface_hazard, test_residual_risk"},
    "V-21": {"status": "pass", "target": "v1.3.0", "env": "macOS-GitHub", "basis": "r6", "source": "validation/v1.3.0/github-release.json · test_exact_release_and_links, test_zip_standalone, reuse / r5 plain-chat scope only"},
    "V-22": {"status": "pass", "target": "v1.3.0", "env": "macOS-GitHub", "basis": "r6", "source": "validation/v1.3.0/github-release.json · test_irrigation_design, irrigation"},
    "V-23": {"status": "pass", "target": "v1.3.0", "env": "macOS-GitHub", "basis": "r6", "source": "validation/v1.3.0/github-release.json · test_skill_identity_and_invocation, test_release_links_and_contributors, archives"},
    "V-24": {"status": "pass", "target": "v1.3.0", "env": "macOS-GitHub", "basis": "r6", "source": "validation/v1.3.0/github-release.json · archives, previous, target_commitish"},
    "V-25": {"status": "pass", "target": "v1.3.0", "env": "macOS-GitHub", "basis": "r6", "source": "validation/v1.3.0/github-release.json · discovery, scope"}
  }
}
```

## 4. 변경과 근거

이전 시험과 배포 이력은 [r5 원문](validation/v1.2.0/design.md)과 [이전 릴리스 검증](validation/v1.2.0/github-release.json)에 보관했다. 프로젝트 식별자는 이전 개정과 비교할 수 있게 유지한다.

[v1.3.0 발행 및 검증 기록](validation/v1.3.0/github-release.json)에 배포 커밋, 해시와 시험별 근거를 담았다. 스킬 본문은 이름과 버전만 변경했고 검사기와 양식은 그대로다. 일반 채팅에 본문을 전달하는 과거 시험은 동일한 지침에 한해 참조했다. 이번에는 설치와 도구별 목록을 검사했고 모델 응답을 다시 시험하지 않았다. Kiro는 파일 대조와 검사기 실행까지 확인했으며 앱 인식은 미확인이다.

## 5. 인계

기본 검사와 최종 검사는 구별한다. 프로젝트 안에서는 `python3 validation/v1.3.0/verify.py`로 배포본과 예제·실패 사례를 다시 검사한다. 인계된 기록에서는 최신 상태와 실제 배포본 해시, 담당과 승인 범위를 확인한다. 새 외부 동작이나 설치 권한은 부여하지 않았다.
