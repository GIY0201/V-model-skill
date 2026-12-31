<!-- SPDX-License-Identifier: MPL-2.0 -->

[한국어](README.md)　·　**English**　·　[日本語](README.ja.md)　·　[简体中文](README.zh-CN.md)

![V-Model Skill · From a goal to a testable design](docs/images/banner.en.svg)

[Review in 1.6.0](vmodel-skill/references/review.md) adds optional domain questions, linked design documents, CI checks and Cobertura comparisons.

**Describe the outcome you need. Your AI asks about the decisions that matter, then records what to build first and how to verify each step in `design.md`.**

[Quick start](#start) · [Installation](#installation) · [Example design](examples/handover.en.md) · [Checker](#verification)　|　[v1.6.0](https://github.com/GIY0201/V-model-skill/releases/tag/v1.6.0) · [MPL-2.0](LICENSE)

One skill works for a standalone app or a system that combines sensors, firmware, and software. You can start in a chat without installing GitHub Spec Kit.

**After installation**　Type `$vmodel-skill` in Codex or `/vmodel-skill` in Claude Code, followed by your goal.

The [worked example in Korean](vmodel-skill/examples/lesson.ko.md) shows how to distinguish a new trial from saved evidence. Use `"exact": true` to reject extra and repeated events.

**v1.6.0**　Enrolled 1.5.1, 1.5.2, 1.5.4 and 1.5.5 installations receive the managed ZIP at their next regular check. It preserves legacy verdicts and exit codes for records without a behavior plan and flags the missing verification. Use `--require-assurance` before reporting completion. The full ZIP and Python package include `--run` and enforce behavior checks by default at final review. [Verification](vmodel-skill/references/assurance.md) · [Automatic updates](README.updates.md)

**Continuing within the approved scope**　When you request the full implementation, the AI verifies each step and continues with authorized fixes and retests. Progress reports require no fresh approval. A review checkpoint pauses the work. If only a specific acceptance decision is pending, independent work can continue. [Examples in Korean](vmodel-skill/references/execution-modes.md)

**v1.5.1**　Architecture boxes and links now carry plain names, a one-sentence purpose and short term explanations. The skill's trigger description is narrowed to work that involves a design record. The reference docs are split into [project recording](vmodel-skill/references/progress.md), [evidence and management formats](vmodel-skill/references/evidence.md) and [execution control](vmodel-skill/references/execution-control.md), and a complete [management format 4 example](vmodel-skill/examples/locker.form4.ko.md) is included.

**Since 1.4.0**　A record revision bump alone no longer drops past test results. [Management format 4](vmodel-skill/references/evidence.md) pins each verification's criteria once, together with the content of the requirements and interfaces it depends on. When a unit or a failure behaviour really changes, only that verdict is held. The original observation and the current judgement are shown as two separate lines, and a source you cannot read right now is distinguished from a design that changed.

**v1.4.0**　Explore architecture, behavior and test evidence in the Korean dashboard. [Connect project recording](vmodel-skill/references/progress.md) to hand off work between AI tools.

[Managed ZIP](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/vmodel-skill-v1.6.0.zip) · [Full ZIP](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/vmodel-skill-full-v1.6.0.zip) · [PyPI](https://pypi.org/project/vmodel-skill/1.6.0/) · [Python wheel](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/vmodel_skill-1.6.0-py3-none-any.whl)

The Python package is optional. Install it from PyPI in a fresh virtual environment and locate the skill with `vmodel-skill path`. Registering the skill with an AI tool and connecting a project are separate steps.

```sh
python -m pip install vmodel-skill==1.6.0
vmodel-skill path
```

**Open the example offline**　For source or skill ZIP, extract and run the first command in the parent folder. For a wheel, replace SKILL_PATH in the second command with the path printed above. On Windows use py -3 for python3.

```sh
python3 -I vmodel-skill/scripts/dashboard.py vmodel-skill/examples/locker.ko.md -o locker.html
```

```sh
vmodel-skill dashboard "SKILL_PATH/examples/locker.ko.md" -o locker.html
```

Open locker.html. Follow **동작 흐름 → 문 열림 확인 → 응답 유실** (flow → door check → lost response). In **검증 근거** (evidence), find why V-missing is blocked. Open **오픈소스 및 글꼴 고지** for licenses.

## Start

Attach [SKILL.md](vmodel-skill/SKILL.md) or paste its contents into your chat. If your coding agent already has the [skill installed](#installation), go straight to the prompt.

```text
Our baristas sometimes use old orders
after a shift change. Help us avoid that.
Start with the design only.
Ask me about key decisions, then suggest
what to build first and how to test it.
Please reply in English.
```

**A question that changes the design**　“How late can a customer change an order?”

Suppose customers can make changes right up until preparation begins. Checking the order when the screen opens leaves a gap. The proposed design **checks the version again when the barista starts the drink**.

![Café example. G-01 checks the drink served, R-01 blocks an outdated order, I-01 prompts for confirmation and D-01 leaves state unchanged after a mismatch.](docs/images/v-model.en.svg)

Read each row from left to right. The V-model pairs a design decision with a check while you still have time to change the design.

| Design record | What the team would do |
| --- | --- |
| **Goal** · `G-01` | The next barista prepares the customer’s final order. |
| **Build order** · `M-01 → M-02` | Implement the server’s version check, then connect the screen and handle changes. |
| **Use check** · `V-01` | Change a hot drink to iced before handover. Watch whether the next barista actually makes it iced. |

[Explore the full record and all five checks →](examples/handover.en.md)

<details>
<summary><strong>What changes when hardware is involved?</strong></summary>

In an irrigation system, a visual check may be enough for a display color. A pump that could overflow a tank needs a closer look at how it might fail.

- **Controller** — Simulate a lost sensor signal and check that the controller cancels the run request.
- **Physical device** — Measure whether water actually stops flowing after the command. Leave this test open if the pump is unavailable.
- **Change impact** — If the sensor changes units, revisit conversions, thresholds, and related tests. Keep unrelated screen styling intact.

[Design depth and failure analysis examples in Korean](vmodel-skill/references/design-workflow.md)

</details>

## Installation

**Optional automatic updates**　Download the [updater](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/skill-updater.pyz). In the download folder, run `python3 -I skill-updater.pyz enable` once to install or enroll your user copy for daily compatible stable updates. Use `py -3` on Windows. Requires Python 3.9+. Project copies stay pinned. [Migration and rollback (Korean)](README.updates.md)

**For chat**, follow [Start](#start). Python is optional. To resume elsewhere, bring the skill instructions and the latest design record.

**For coding agents**, install the folder in your project.

1. Download and extract [vmodel-skill-v1.6.0.zip](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/vmodel-skill-v1.6.0.zip). For the examples and tests, get the [source archive for this version](https://github.com/GIY0201/V-model-skill/archive/refs/tags/v1.6.0.zip).
2. Copy the entire `vmodel-skill/` folder into one of the locations below.

**Upgrading**　Back up local changes and move the old skill folder or link out of both project and user skill directories. Install only `vmodel-skill/` from the new ZIP and open a new session. Keep your existing `design.md`.

[Latest release](https://github.com/GIY0201/V-model-skill/releases/latest) · [Release history](https://github.com/GIY0201/V-model-skill/releases)

| Tool | Final path from the project root |
| --- | --- |
| [Codex](https://learn.chatgpt.com/docs/build-skills) | `.agents/skills/vmodel-skill/` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `.claude/skills/vmodel-skill/` |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `.gemini/skills/vmodel-skill/` |

Start a new session and ask, “Use `vmodel-skill` to design the café handover.” If the skill is missing, check that `SKILL.md` sits directly inside the destination folder and review the project’s trust settings.

The instructions and default checker messages are in Korean. Request your preferred response language in chat or use `--json` for structured results.

## Working with the plan

For reports between stages in Claude Code, run `python3 -I vmodel-skill/scripts/stage_reports.py` from the project root and request the implementation in that new session. [Usage and limits in Korean](vmodel-skill/references/execution-modes.md). In ordinary chats a progress report can arrive late.

| To do this | Ask your AI |
| --- | --- |
| Review each step | “Implement only the first step. Show the test results and stop.” |
| Work toward the goal | “Implement the full agreed design using the agreed tests. Report each step’s results. Hold deployment.” |
| Review a change | “The order cutoff changed. Which decisions and tests should we revisit?” |

If the AI cannot write files, ask for Markdown. Keep open questions, approved actions, and tests that could not run in the record when switching tools.

## Project dashboard

Open the [locker example](vmodel-skill/examples/locker.ko.md) and select **동작 흐름**. Switch features to see sequence, activity or state diagrams and the related checks. [Record and launcher guide](vmodel-skill/references/dashboard.md) (Korean).

```sh
python3 -I vmodel-skill/scripts/dashboard.py vmodel-skill/examples/locker.ko.md --serve
```

## Verification

Check **whether tests are linked to the design** and **whether they passed** separately. The optional checker uses the Python 3.9+ standard library.

Run each command from the **repository root** with the [café example](examples/handover.en.md). The skill ZIP includes the locker example only. With the Windows Python launcher, use `py -3` in place of `python3`.

```sh
python3 vmodel-skill/scripts/check_design.py examples/handover.en.md
python3 vmodel-skill/scripts/check_design.py examples/handover.en.md --final
```

| Check | Expected result | Why |
| --- | --- | --- |
| Default | **Pass** `0` | The design is linked to its tests. |
| `--final` | **On hold** `1` | All five required tests are still pending. |

<details>
<summary><strong>Inspect a change or match JUnit results</strong></summary>

Mark `R-01` as changed to see which decisions and checks need review.

```sh
python3 vmodel-skill/scripts/check_design.py examples/handover.en.md --changed R-01
```

Use `--previous` to compare records, `--junit` to match results by project, build, environment, and criteria revision, or `--json` for automation. Invalid input returns `2`.

The checker reads the `vmodel` block. Review the original request for missing requirements, confirm the tests measure the intended outcome, and obtain any necessary user acceptance separately.

Further reading in Korean · [Checker format](vmodel-skill/references/checks.md) · [Record template](vmodel-skill/assets/design-record.md) · [Execution and handover](vmodel-skill/references/execution-modes.md)

</details>

## Contributors

[@GIY0201](https://github.com/GIY0201) · [All contributors](https://github.com/GIY0201/V-model-skill/graphs/contributors)

## License

The skill, checker, tests, documentation, examples, and diagrams in `GIY0201/V-model-skill` are licensed under the [Mozilla Public License 2.0](LICENSE) (MPL-2.0). The [installable skill](vmodel-skill/LICENSE) includes a copy of the license.
