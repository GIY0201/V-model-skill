<!-- SPDX-License-Identifier: MPL-2.0 -->

[한국어](README.md)　·　[English](README.en.md)　·　[日本語](README.ja.md)　·　**简体中文**

![V-Model Skill · 从目标到可验证的设计](docs/images/banner.zh-CN.svg)

[1.6.0 审查功能](vmodel-skill/references/review.md) 支持按需启用领域审查、文档导出、CI 检查和 Cobertura 对照。

**说出你想实现的目标。AI 会先和你确认关键决策，再把开发顺序和每一步的验证方法写进同一份 `design.md`。**

[快速开始](#快速开始) · [安装](#安装) · [设计示例](examples/handover.zh-CN.md) · [检查工具](#验证)　|　[v1.6.0](https://github.com/GIY0201/V-model-skill/releases/tag/v1.6.0) · [MPL-2.0](LICENSE)

同一个技能既能用于开发独立应用，也能用于设计由传感器、固件和软件组成的系统。无需安装 GitHub Spec Kit，在普通对话中就能开始。

**安装后调用**　在 Codex 中输入 `$vmodel-skill`，在 Claude Code 中输入 `/vmodel-skill`，然后写下你的目标。

[韩文示例](vmodel-skill/examples/lesson.ko.md)展示如何区分新测试和已保存的记录。设置 `"exact": true` 可检测额外和重复的操作。

**v1.6.0**　已开启自动更新的 1.5.1、1.5.2、1.5.4 和 1.5.5 会在下次定时检查时更新。自动更新版保留没有行为验证计划的旧记录的判定及退出码，并提示行为尚未验证。报告完成前请使用 `--require-assurance`。完整版 ZIP 和 Python 包支持 `--run`，最终检查默认要求行为验证。 [验证说明](vmodel-skill/references/assurance.md) · [自动更新](README.updates.md)

**在授权范围内连续执行**　委托完整实现后，AI 会逐步验证，在已授权的范围内继续修复和复测。每次汇报进度后无需重新授权。到达指定的确认节点时会停下等待。如果只暂缓某项验收，其他独立工作仍可继续。[执行示例（韩语）](vmodel-skill/references/execution-modes.md)

**v1.5.1**　架构图中的方框和连接现在带有易懂的名称、一句话说明和术语解释。技能的触发条件收窄为与设计记录相关的工作。参考文档拆分为[自动记录](vmodel-skill/references/progress.md)、[原始资料与管理格式](vmodel-skill/references/evidence.md)和[执行控制](vmodel-skill/references/execution-control.md)，并新增管理格式 4 的[完整示例](vmodel-skill/examples/locker.form4.ko.md)。

**自 1.4.0 以来的更改**　仅提升记录修订号不再使过去的测试结果失效。[管理格式 4](vmodel-skill/references/evidence.md) 为每项验证一次性固定判定基准，并同时保留该基准所依赖的需求与接口内容。只有当单位或失败行为确实改变时，才保留该项判定。原始观测与当前判断分两行显示，并区分“此刻读不到资料”与“设计已更改”。

**v1.4.0**　使用韩语仪表板查看架构、运行流程和验证依据。为项目[启用自动记录](vmodel-skill/references/progress.md)后，可将工作交接给另一个 AI。

[自动更新版 ZIP](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/vmodel-skill-v1.6.0.zip) · [完整版 ZIP](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/vmodel-skill-full-v1.6.0.zip) · [PyPI](https://pypi.org/project/vmodel-skill/1.6.0/) · [Python wheel](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/vmodel_skill-1.6.0-py3-none-any.whl)

Python 包为可选项。在全新的虚拟环境中从 PyPI 安装，使用 `vmodel-skill path` 查看技能位置。注册到 AI 工具和连接项目需要分别操作。

```sh
python -m pip install vmodel-skill==1.6.0
vmodel-skill path
```

**离线查看示例**　使用源码或技能 ZIP 时，解压后在上级目录运行第一条命令。使用 wheel 时，将第二条命令中的 SKILL_PATH 替换为上面输出的路径。Windows 用户可将 python3 换成 py -3。

```sh
python3 -I vmodel-skill/scripts/dashboard.py vmodel-skill/examples/locker.ko.md -o locker.html
```

```sh
vmodel-skill dashboard "SKILL_PATH/examples/locker.ko.md" -o locker.html
```

打开 locker.html，选择 **동작 흐름 → 문 열림 확인 → 응답 유실**（操作流程 → 确认开门 → 响应丢失）。在 **검증 근거**（验证依据）中查看 V-missing 受阻的原因，打开 **오픈소스 및 글꼴 고지** 查看许可证。

## 快速开始

上传 [SKILL.md](vmodel-skill/SKILL.md) 或将全文粘贴到对话中。如果编程助手已[安装技能](#安装)，可以直接发送下面的请求。

```text
交班后，店员有时会按旧订单制作饮品。
我想减少这类错误。请先只做设计。
关键决策请先和我商量，再建议开发顺序
和每一步的验收标准。请用简体中文回答。
```

**一个会影响设计的问题**　“顾客最晚什么时候还能修改订单？”

假设店员开始制作前顾客都能修改订单。只在打开页面时检查一次，就可能漏掉后续的修改。因此，方案建议在**开始制作时再次核对订单版本**。

![咖啡店交班示例。G-01 核实实际制作的饮品，R-01 拦截旧订单，I-01 要求重新确认修改，D-01 验证版本不一致时订单状态不变。](docs/images/v-model.zh-CN.svg)

从左到右看每一行。使用 V 模型时，团队在做出设计决策的同时就确定如何验证它。

| 设计记录 | 示例中的具体做法 |
| --- | --- |
| **目标** · `G-01` | 接班店员按照顾客的最终订单制作饮品。 |
| **开发顺序** · `M-01 → M-02` | 先在服务器上实现版本检查，再接入订单页面，处理订单变更和重新确认。 |
| **实际使用验证** · `V-01` | 交班前把热饮改为冰饮，观察接班店员实际制作的是否为冰饮。 |

[查看完整设计记录和五项测试 →](examples/handover.zh-CN.md)

<details>
<summary><strong>涉及硬件时，设计有什么不同？</strong></summary>

以自动浇水系统为例，界面颜色可以目视检查。如果水泵故障可能导致水箱溢出，就要进一步分析故障原因和后果。

- **控制器** — 模拟传感器信号中断，确认控制器撤销运行请求。
- **实物设备** — 发出停止指令后，测量水流是否真的停止。如果没有水泵，保留这项待验证任务。
- **变更影响** — 传感器改用其他单位时，重新检查换算公式、阈值和相关测试。独立的界面样式保持不变。

[设计深度和故障分析示例（韩文）](vmodel-skill/references/design-workflow.md)

</details>

## 安装

**可选的自动更新**　下载[更新工具](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/skill-updater.pyz)，在下载目录中使用 Python 3.9 或更高版本运行一次 `python3 -I skill-updater.pyz enable`，安装或注册用户级副本，每天检查兼容的稳定版本。Windows 请使用 `py -3`。项目内的副本保持不变。[迁移与回退（韩文）](README.updates.md)

**普通对话**只需按照[快速开始](#快速开始)操作，无需 Python。换到新对话时，请同时提供技能说明和最新的设计记录。

**编程助手**可以在项目内安装。

1. 下载并解压安装包 [vmodel-skill-v1.6.0.zip](https://github.com/GIY0201/V-model-skill/releases/download/v1.6.0/vmodel-skill-v1.6.0.zip)。如需示例和测试，请下载[此版本的源代码](https://github.com/GIY0201/V-model-skill/archive/refs/tags/v1.6.0.zip)。
2. 将整个 `vmodel-skill/` 文件夹复制到下列一个位置。

**从旧版本升级**　备份本地修改，将旧的技能文件夹或链接移出项目级和用户级技能目录。仅安装新 ZIP 中的 `vmodel-skill/`，然后开启新会话。已有的 `design.md` 可继续使用。

[最新版本](https://github.com/GIY0201/V-model-skill/releases/latest) · [版本历史](https://github.com/GIY0201/V-model-skill/releases)

| 工具 | 相对于项目根目录的最终位置 |
| --- | --- |
| [Codex](https://learn.chatgpt.com/docs/build-skills) | `.agents/skills/vmodel-skill/` |
| [Claude Code](https://code.claude.com/docs/en/skills) | `.claude/skills/vmodel-skill/` |
| [Gemini CLI](https://geminicli.com/docs/cli/skills/) | `.gemini/skills/vmodel-skill/` |

新建会话，输入“请用 `vmodel-skill` 设计咖啡店交班流程”。如果找不到技能，请确认 `SKILL.md` 就在上述目录下，并检查项目信任设置。

技能说明和检查工具的默认提示为韩文。你可以指定 AI 的回复语言，或用 `--json` 获取结构化检查结果。

## 推进方式

要在 Claude Code 中每次验证后收到报告，请在项目根目录运行 `python3 -I vmodel-skill/scripts/stage_reports.py`，并在新会话中提出实现请求。[用法与限制（韩语）](vmodel-skill/references/execution-modes.md)。普通会话中的进度报告可能会延迟。

| 目的 | 请求示例 |
| --- | --- |
| 逐步审查 | “只实现第一步，给我看测试结果后暂停。” |
| 按目标推进 | “按商定的设计和测试方法实现全部功能，逐步汇报验证结果。暂缓部署。” |
| 分析变更 | “订单修改的截止时间变了。哪些设计决策和测试需要重新检查？” |

如果 AI 无法写入文件，请让它以 Markdown 返回记录。移交给其他 AI 时，请保留未决问题、授权范围和未能执行的测试。

## 项目看板

打开[储物柜示例](vmodel-skill/examples/locker.ko.md)，选择 **동작 흐름**。根据功能和场景查看时序图、活动图、状态图及对应的验证项。[记录和启动文件说明](vmodel-skill/references/dashboard.md)（韩语）。

```sh
python3 -I vmodel-skill/scripts/dashboard.py vmodel-skill/examples/locker.ko.md --serve
```

## 验证

分开检查**设计是否关联了测试**以及**测试是否通过**。检查工具使用 Python 3.9 或更高版本的标准库。

请在包含[咖啡店示例](examples/handover.zh-CN.md)的**仓库根目录**分别执行下列命令。技能 ZIP 仅包含储物柜示例。使用 Windows Python 启动器时，请用 `py -3` 替换 `python3`。

```sh
python3 vmodel-skill/scripts/check_design.py examples/handover.zh-CN.md
python3 vmodel-skill/scripts/check_design.py examples/handover.zh-CN.md --final
```

| 检查 | 示例结果 | 原因 |
| --- | --- | --- |
| 默认 | **通过** `0` | 设计和测试已关联。 |
| `--final` | **暂缓** `1` | 五项必测项目都还没有执行记录。 |

<details>
<summary><strong>分析变更或核对 JUnit 测试结果</strong></summary>

假设 `R-01` 已更改，列出需要重新检查的设计决策和测试。

```sh
python3 vmodel-skill/scripts/check_design.py examples/handover.zh-CN.md --changed R-01
```

用 `--previous` 比较两份记录，用 `--junit` 按项目、构建版本、环境和验收标准版本匹配测试结果。使用 `--json` 输出结构化数据。输入格式无效时退出码为 `2`。

工具只读取 `vmodel` 代码块。请对照原始需求检查是否有遗漏，确认测试能够验证实际目标，并单独取得必要的用户验收确认。

韩文资料 · [检查格式](vmodel-skill/references/checks.md) · [记录模板](vmodel-skill/assets/design-record.md) · [执行与移交](vmodel-skill/references/execution-modes.md)

</details>

## 贡献者

[@GIY0201](https://github.com/GIY0201) · [全部贡献者](https://github.com/GIY0201/V-model-skill/graphs/contributors)

## 许可证

`GIY0201/V-model-skill` 中的技能、检查工具、测试、文档、示例和图表均采用 [Mozilla 公共许可证 2.0](LICENSE)（MPL-2.0）。[技能安装包](vmodel-skill/LICENSE)中也包含许可证全文。
