<!-- SPDX-License-Identifier: MPL-2.0 -->
# 스킬 자동 업데이트

한 번 등록하면 공용 도구가 매일 새 정식 버전을 확인합니다. **등록한 사용자 폴더** `~/.agents/skills/<스킬 이름>`만 관리합니다. 프로젝트별 설치본, 기존 링크, 설계 기록, pip 패키지는 건드리지 않습니다.

**등록한 1.5.1·1.5.2·1.5.4·1.5.5**는 1.6.0 공개 후 다음 정기 확인에서 1.6.0를 받을 수 있습니다. 다시 등록할 필요가 없습니다. 버전 고정, 로컬 수정, 진행 중인 작업, 네트워크 오류가 있으면 아래 상태 확인 명령으로 원인을 확인하세요. 미등록 설치에는 예약이 없습니다.

- 자동 업데이트판은 기존 권한과 관리 형식 4를 유지합니다. 행동 검증 계획이 있는 기록은 정상·결함 대조 근거를 검사합니다. 계획이 없는 기존 기록은 예전 판정과 종료 코드를 유지하며 행동 검증 미확인을 표시합니다. 완료를 보고하기 전에 `--require-assurance`로 확인하세요.
- 자동 업데이트판에서는 [수업 예제](vmodel-skill/examples/lesson.ko.md)의 보관 자료를 대조할 수 있습니다. `--run` 실행 모듈과 예제 어댑터는 제외합니다. 새 행동 시험을 직접 실행하려면 [전체판](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/vmodel-skill-full-v1.6.0.zip) 또는 Python 패키지를 별도 경로에 두세요. 전체판은 행동 검증 계획이 없으면 최종 판정을 보류합니다. 등록 폴더에 두 판을 섞지 마세요.
- 이미 1.5.3으로 등록했다면 호환성 분류가 다릅니다. 관리형 1.6.0로 전환하려면 전체판이 필요한지 먼저 확인하고 새 도구로 `python3 -I skill-updater.pyz enable --upgrade`를 한 번 실행하세요. 1.4.0에서 전환할 때도 이 절차가 필요합니다. 일반 복사본과 pip 설치에는 자동 적용되지 않습니다.

## 한 번만 설정하기

Python 3.9 이상을 사용할 수 있는 일반 사용자 계정에서 실행하세요. 예약이 같은 Python을 사용하므로 곧 삭제할 가상 환경은 피하세요. 실행 전 신뢰하는 배포자의 도구인지 확인하세요. [업데이트 도구](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/skill-updater.pyz)와 [검사용 파일](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/skill-updater.sha256)을 내려받으세요. 도구에는 1.6.0 설치 ZIP이 들어 있습니다. 내려받은 폴더에서 도구의 SHA-256을 확인한 뒤 설치와 매일 실행에 동의할 때만 아래 명령을 실행하세요.

```sh
python3 -I skill-updater.pyz enable
```

Windows PowerShell에서는 다음 명령을 씁니다.

```powershell
py -3 -I .\skill-updater.pyz enable
```

자동 업데이트를 원하지 않으면 [수동 설치](README.md#설치)를 사용하세요. 일반 ZIP을 복사하거나 스킬을 호출하는 동작으로는 예약이 생기지 않습니다.

| 현재 설치 상태 | 첫 등록 시 동작 |
|---|---|
| 사용자 폴더에 스킬이 없음 | 내장 1.6.0를 설치하고 등록합니다. |
| 원본 그대로인 1.6.0 | 기존 파일을 다시 쓰지 않고 등록합니다. |
| 원본 그대로인 1.5.1 | 등록 시 원본을 유지합니다. 내장 1.6.0로 바로 바꾸려면 `enable --upgrade`를 사용합니다. |
| 원본 그대로인 1.4.0 | 1.4.0을 유지합니다. 관리 형식이 달라 **1.6.0로 전환할 때만** `enable --upgrade`를 한 번 실행합니다. 백업을 남기고 문서는 변환하지 않습니다. |
| 파일 추가·삭제·수정, 출처 불명 또는 설치 경로 자체가 링크 | 덮어쓰지 않습니다. 기존 폴더를 별도 보관하고 새로 설치하거나 수동 관리를 계속하세요. |
| 프로젝트별 복사본 또는 wheel만 있음 | 사용자용 설치본을 따로 만듭니다. 기존 복사본을 계속 참조하는 도구에서는 그 버전이 보일 수 있습니다. |

새 AI 세션을 열어 사용자 폴더의 스킬을 선택하세요. 다른 AI 도구가 이 폴더를 이미 링크로 참조하면 같은 업데이트가 반영됩니다. 도구별 링크는 자동 생성하지 않습니다.

## 평소 동작

macOS LaunchAgent, Linux systemd 사용자 타이머, Windows 작업 스케줄러 중 현재 OS에 맞는 사용자 예약 하나를 씁니다. 현지 시각 낮 12시 30분이 기준입니다. 로그인 상태와 전원, 절전, OS 정책에 따라 실행이 늦어지거나 건너뛸 수 있습니다. Linux에서는 실행 중인 systemd 사용자 세션이 필요합니다. 관리자 권한이나 상시 실행 서버는 필요 없습니다.

1. 예약된 실행은 스킬마다 하루 한 번만 확인합니다. V모델의 배포처는 `GIY0201/V-model-skill`입니다. GitHub에 저장소 및 릴리스 파일을 조회하며 프로젝트 원문이나 설치 파일을 업로드하지 않습니다.
2. 현재 버전보다 높은 정식 버전만 검토합니다. 저장소와 릴리스의 변경 불가 표시, GitHub의 파일 지문, 배포 명세의 ZIP 지문, 스킬 이름·버전·채널, 허용된 경로, Python 문법과 필수 파일을 검사합니다. 주 버전·호환성 변경, 추가 권한, Python 버전 부족은 보류합니다.
3. 설치본이 등록 시점과 일치해야 합니다. V모델은 등록 시의 `VMODEL_HOME`과 기본 상태 폴더에서 쓰기 잠금, 중지·잔여 효과·진행 중인 시도와 미반영 이벤트도 확인합니다. 해당 작업이 남아 있으면 다음 예약 때 다시 확인합니다. 별도 상태 폴더로 실행한 세션이나 다른 스킬의 작업까지 감지할 수는 없습니다. 긴 작업은 `pin`으로 버전을 고정하세요.
4. 이전 폴더를 백업하고 새 폴더를 옮긴 뒤 설치 파일 전체를 다시 대조합니다. 이 검증이 실패하면 이전 폴더를 복원합니다. 교체 도중 프로세스가 끊겼다면 다음 `run` 또는 예약 실행에서 복구합니다. 두 번의 폴더 이동 사이에 경로가 잠깐 비어 있을 수 있습니다. 실행 중이던 AI의 지침을 강제로 다시 읽히지 않습니다.
5. 오프라인이나 다운로드 오류 시 기존 버전을 유지하고 다음 예약 때 다시 시도합니다. 보류·실패 사유는 `status`로 확인할 수 있습니다.

업데이트 여부는 공개 GitHub 저장소 관리자의 릴리스와 권한 선언을 신뢰해 결정합니다. 파일 지문은 해당 배포 파일과의 일치 여부를 확인합니다. 배포자 신원에 대한 별도 전자서명이나 코드 동작의 안전성까지 증명하지는 않습니다. 설치 중 내려받은 스킬의 코드를 실행하지 않습니다.

## 상태 확인과 해제

등록 후에는 다운로드한 파일을 지워도 됩니다. 다음 명령은 공용 도구의 설치 경로에서 실행됩니다. Windows에서는 `python3`를 `py -3`으로 바꾸고 경로에 `"$HOME\.agents\skill-updater\skill-updater.pyz"`를 쓰세요.

```sh
python3 -I ~/.agents/skill-updater/skill-updater.pyz status
python3 -I ~/.agents/skill-updater/skill-updater.pyz check
python3 -I ~/.agents/skill-updater/skill-updater.pyz run
python3 -I ~/.agents/skill-updater/skill-updater.pyz pin
python3 -I ~/.agents/skill-updater/skill-updater.pyz unpin
python3 -I ~/.agents/skill-updater/skill-updater.pyz rollback
python3 -I ~/.agents/skill-updater/skill-updater.pyz disable
```

| 명령 | 범위와 효과 |
|---|---|
| `status` | 네트워크 없이 등록 버전과 최근 결과를 표시합니다. 빈 배열은 등록된 스킬이 없다는 뜻입니다. |
| `check` | 새 릴리스와 파일을 검사합니다. 설치본·등록 기록을 바꾸지 않습니다. |
| `run` | 일일 제한과 관계없이 지금 확인하고 호환되는 업데이트를 적용합니다. |
| `pin` / `unpin` | 버전을 고정하거나 업데이트를 다시 허용합니다. |
| `rollback` | 직전 백업을 복원하고 자동 업데이트를 고정합니다. 사용자 수정이 있으면 복원도 보류합니다. |
| `disable` | 해당 스킬의 등록을 해제합니다. 마지막 스킬이면 예약도 제거합니다. 설치본·백업·재등록용 지문은 유지합니다. |

OS에서 예약을 먼저 지워도 `disable`을 실행할 수 있습니다. 예약 파일을 직접 수정했거나 OS 명령에 문제가 생기면 등록부터 해제하고 `status`에 정리 대기를 표시합니다. 수정한 파일을 별도로 보관하거나 OS 문제를 해결한 뒤 같은 `disable` 명령을 다시 실행하세요.

앞 세 명령은 이름을 생략하면 전체, 나머지는 기본값이 `vmodel-skill`입니다. 특정 스킬은 명령 뒤에 이름을 씁니다. 예를 들어 `disable other-skill`을 사용합니다. 관리 파일은 `~/.agents/skill-updater/`에 보관합니다. 백업은 기본적으로 스킬별 직전 한 개이며 변경되거나 복구 중 격리한 사본은 보존합니다. 공용 도구 자체는 원격으로 덮어쓰지 않습니다. 도구를 교체할 때는 마지막 예약까지 해제한 뒤 새 실행 파일로 다시 등록합니다.

## 다른 스킬 등록

같은 배포 규칙을 제공하는 스킬도 하나의 예약을 공유합니다. **신뢰하는 배포처**에서 받은 `other-skill-v1.0.0.update.json` 및 `other-skill-v1.0.0.zip`을 같은 폴더에 놓고 등록하세요. 최초 명세가 해당 스킬의 배포처와 허용 권한을 정합니다. V모델은 내장 명세만 사용합니다.

```sh
python3 -I ~/.agents/skill-updater/skill-updater.pyz enable --manifest other-skill-v1.0.0.update.json
```

## 배포자용 절차

1. 설치 ZIP은 최상위에 스킬 이름 폴더 한 개를 두고 일반 파일만 담습니다. 영문자·숫자·밑줄·하이픈·마침표를 사용하며 숨김 파일과 링크, 디렉터리 자체 항목은 제외합니다. 최대 512개, ZIP 16 MiB, 해제 후 48 MiB입니다. `SKILL.md` 머리말에는 `name`, 세 자리 정식 `version`, `channel: stable`이 각각 한 번 필요합니다. 명세의 `compatibility`는 기존 설계·판정·저장 방식을 그대로 쓸 수 있을 때만 유지하고, 새 권한을 `permissions`에 선언하세요.
2. [빌드 환경](https://github.com/GIY0201/V-model-skill/blob/v1.6.0/PUBLISH.ko.md)을 준비한 뒤 프로젝트 루트에서 `python3 -B updater/build.py`로 생성합니다. 검증 기록, 이전 ZIP, 전체판과 자동 업데이트판의 파일 차이를 대조합니다. 후속 버전 배포용 명세는 아래처럼 검증된 ZIP에서 생성하세요. 명령 예시에서는 가상 버전 1.6.0를 사용합니다.
3. [GitHub의 변경 불가 릴리스](https://docs.github.com/en/code-security/concepts/supply-chain-security/immutable-releases)를 설정하고 해당 버전의 초안에 ZIP과 명세를 함께 첨부한 뒤 정식 릴리스로 공개합니다. 기본 배포용 도구와 체크섬도 함께 제공합니다. [최신 릴리스 API](https://docs.github.com/en/rest/releases/releases#get-the-latest-release)가 `immutable: true`와 각 파일의 SHA-256을 반환해야 합니다. 현재 설치본보다 높은 버전이 이 규칙을 충족할 때만 자동으로 교체합니다.

```sh
python3 -B updater/build.py manifest --skill vmodel-skill --repo GIY0201/V-model-skill --version 1.6.0 --compatibility vmodel-managed-4 --permission local-progress --permission project-files dist/vmodel-skill-v1.6.0.zip
```

시험은 `python3 -B -m unittest discover -s updater/tests`로 실행합니다. 실행 파일 검증은 `python3 -I validation/skill-updater/smoke.py`로 재현할 수 있습니다. 네트워크와 예약 명령은 모의 실행합니다.
