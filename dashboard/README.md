<!-- SPDX-License-Identifier: MPL-2.0 -->
# 현황판 화면 빌드

화면을 수정할 때만 Node.js와 npm이 필요하다. 이 폴더에서 아래 명령을 실행한다.

```sh
npm ci
npm run build
npx astryx doctor --built dist
```

빌드는 TypeScript를 검사한 뒤 Vite가 출력한 CSS, JavaScript와 의존성 고지를 [현황판 템플릿](../vmodel-skill/assets/dashboard.html)에 넣는다. 데이터 자리는 생성기가 채운다. 이 템플릿을 직접 실행하면 프로젝트 기록이 없다.

저장소 루트에서 다음 명령으로 [생성기](../vmodel-skill/references/dashboard.md)를 확인한다.

```sh
python3 -B tests/test_dashboard.py
python3 -I vmodel-skill/scripts/dashboard.py examples/locker.ko.md --serve
```

브라우저 회귀 검사는 이 폴더에서 실행한다. Chromium이 없으면 먼저 `npx playwright-core install chromium`으로 테스트용 브라우저를 준비한다. 세 예시와 기존 설계 하나를 임시 HTML로 만들고 새 네트워크 요청을 차단한 상태에서 단계 전환, 예외 경로, 검증 필터와 좁은 화면을 확인한다.

```sh
npm run test:browser
```

루트에서 전체 회귀는 `python3 -B -m unittest discover -s tests`로 실행한다. 설치본의 정적 HTML과 실제 조회 서버에 대한 검사는 [로컬 빌드 검증](../PUBLISH.ko.md)을 따른다.
