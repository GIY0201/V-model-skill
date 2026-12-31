<!-- SPDX-License-Identifier: MPL-2.0 -->
# V-Model Skill

목표와 요구사항을 설계, 구현 순서, 검증 근거에 연결하는 AI 스킬과 Python 도구입니다. 한국어 현황판에서 구성도, 동작 흐름, 검증 상태를 확인할 수 있습니다.

[한국어](https://github.com/GIY0201/V-model-skill/blob/v1.6.0/README.md) · [English](https://github.com/GIY0201/V-model-skill/blob/v1.6.0/README.en.md) · [日本語](https://github.com/GIY0201/V-model-skill/blob/v1.6.0/README.ja.md) · [简体中文](https://github.com/GIY0201/V-model-skill/blob/v1.6.0/README.zh-CN.md)

For progress reports before the next step in Claude Code, run `python3 -I "SKILL_PATH/scripts/stage_reports.py"` from your working directory after locating the skill. Start a new conversation and specify your design and approved tests. Ordinary chats can report later.

This full Python distribution supports explicitly requested test commands. The separate managed ZIP preserves legacy verdicts and omits the test-command adapter. For this Python distribution, final and completion checks require a behavior plan and paired evidence. [Verification guide](https://github.com/GIY0201/V-model-skill/blob/v1.6.0/vmodel-skill/references/assurance.md)

[Run the console lesson](https://github.com/GIY0201/V-model-skill/blob/v1.6.0/vmodel-skill/examples/lesson.ko.md) to compare saved observations with a new trial. Set `exact` to `true` on a case to reject extra or repeated events.

The [review command](https://github.com/GIY0201/V-model-skill/blob/v1.6.0/vmodel-skill/references/review.md) checks saved evidence at a selected stage and can export linked design documents. It does not run tests or certify compliance.

## Quick start

Install the CLI in a Python 3.9+ virtual environment and find the included skill folder.

```sh
python -m pip install vmodel-skill==1.6.0
vmodel-skill path
```

Replace `SKILL_PATH` with the printed path to generate a read-only, offline dashboard. Open the new file `locker.html` in a browser. The dashboard interface is in Korean.

```sh
vmodel-skill dashboard "SKILL_PATH/examples/locker.ko.md" -o locker.html
vmodel-skill check "SKILL_PATH/examples/locker.ko.md" --json
vmodel-skill review "SKILL_PATH/examples/lesson.ko.md" --facts "SKILL_PATH/examples/lesson.facts.json" --stage design --json
```

To use the skill with your AI tool, copy the entire printed folder to the tool's skill directory. Installing the CLI leaves your AI settings intact. [Project recording](https://github.com/GIY0201/V-model-skill/blob/v1.6.0/vmodel-skill/references/progress.md) requires per-project setup and a supported test report source. It is opt-in.

[Source and installation ZIP](https://github.com/GIY0201/V-model-skill/releases/tag/v1.6.0) · [MPL-2.0](https://github.com/GIY0201/V-model-skill/blob/v1.6.0/LICENSE) · [Third-party notices](https://github.com/GIY0201/V-model-skill/blob/v1.6.0/vmodel-skill/assets/THIRD_PARTY_NOTICES.txt)
