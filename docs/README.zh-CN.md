# goal-prompt [![EN](https://img.shields.io/badge/-EN-555)](../README.md)

[![Version](https://img.shields.io/badge/version-1.4-1684C7)](../CHANGELOG.md)
[![Validate](https://github.com/imbajin/goal-prompt/actions/workflows/validate.yml/badge.svg)](https://github.com/imbajin/goal-prompt/actions/workflows/validate.yml)
[![License](https://img.shields.io/badge/license-Apache%202.0-D96C2C)](../LICENSE)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-compatible-2E8B57)](https://agentskills.io/)

`goal-prompt` 将任务整理成边界清楚、可验证的 `/goal`。它先了解仓库、澄清关键问题，再经确认生成目标；你也可以明确跳过调查、跳过确认或委托判断。Skill 只生成 prompt，执行由后续 Agent 承担。

![goal-prompt 如何解决常见的 /goal 问题](../assets/overview-zh.png)

## 1.4 更新

- 用 skill-up 0.16 一条命令换模型，按需选题或跑全量。
- 新增两道有仓库证据的用例，覆盖测试环境暂不可用和用户确认更改公开 API。

详见[更新说明](../CHANGELOG.md)。

## 为什么用它？

自己写 `/goal` 时，最难拿捏的是尺度：
- 写短了，Agent 很快就做完 or 做到一半就提前标记完成
- 写长了，或引入复杂 spec（需求/设计/TODOs 和规则全挤在一起），非常耗时 + 执行时约束过多

| 常见做法 | 实际问题 | goal-prompt 的处理 |
| --- | --- | --- |
| 直接手写 `/goal` | 篇幅难，范围和完成条件容易漏 | 保持精炼，优先保留结果、范围、完成门槛和必要执行语义 |
| 只参考 Codex/CC 官方说明 | 官方文档解释了命令和基础规则，但不会结合具体仓库判断范围、风险和验证方式 | 先调查真实上下文，再决定目标里该留什么 |
| 使用较早的开源方案 | 有的没有跟上 `/goal` 的变化；有的依赖多 SPEC 文档，准备时间很长 | 目标确认后先初始化一份简短状态，按需增加其他文件 |
| 一次生成后直接执行 | 错误假设会原样进入长任务 | 先规划、提问和确认，再生成最终 `/goal` |
| 小失败，提前终止 | CI 等待、权限缺口或单项失败就让整体 `blocked` | 只要还有独立工作就继续，只有全部剩余工作共同受阻才停止 |
| 只依赖历史 context  | 踩坑/经验没有沉淀，下一轮重复试错 | 在深度 state 中连接结果评价与下一步；仅在值得复用时记录经验 |
| 写法绑定单一 Agent | 换到其他 Agent 后，调用方式/目录或指令对不上 | 指令/保持通用，只对平台入口做少量适配 |

## 快速开始

最简安装，运行后选择目标 Agent：

```bash
npx skills add imbajin/goal-prompt
```

（可选）全局安装到 Codex + Claude Code：

```bash
npx skills add imbajin/goal-prompt -g -a codex -a claude-code
```

已安装旧版本时，在原安装范围更新：

```bash
npx skills update goal-prompt
```

如果原来使用 `-g` 全局安装，运行 `npx skills update goal-prompt -g -y`

（可选）把下面的 prompt 发给任意 Agent：

```text
请按照 https://github.com/imbajin/goal-prompt#quick-start 安装 goal-prompt
```

直接使用：

```text
# Codex / Claude Code
/goal-prompt 帮我给当前目录的认证模块定一个任务计划, 参考 XX 设计实现
```

需求沟通时，Agent 可自动调用这个 skill，你也可以用 `/goal-prompt` 手动调用。无论哪种方式，它只生成 prompt，不会直接执行

## 实测结果

下图的 33 题成绩来自此前的 1.4 评测。当前套件使用 skill-up 0.16.0，新增确认与文件交接用例。

用 GPT-6.2 Sol / high 和 Codex 0.172.0 跑了五项定向回归，覆盖分开确认优先级与范围、Deep 文件清单与标题、Fast 简版状态、文档范围和已确认 SPEC 的复用，均通过。

![有无 Skill 的通过题数。GPT-6.1 Sol：11/33 和 29/33。GPT-6.0 Luna：6/33 和 24/33。](../assets/eval-results-zh.png)

- **GPT-6.1 Sol / high** 的有无 Skill 两组使用同一份 1.4 快照，在 Docker 中跑完 33 题。[逐题结果和失败原因](https://github.com/imbajin/goal-prompt/pull/6#gpt-61-sol-无-skill-全量回测)
- **GPT-6.0 Luna / xhigh** 汇总历史和本轮补测，两批使用不同快照和评分模型。[历史成绩](../evals/skill-up/luna-with-skill-paired.md)

迁移语义评分仍标为 `uncalibrated`。CI 检查配置、评分路由和回执一致性。详见[评测说明](../evals/skill-up/README.md)和[恢复边界](goal-recovery.md)。

<details>
<summary>历史 GPT-5.6 成绩</summary>

使用 skill-up 0.9.1 和早期评分规则。GPT-5.6 Luna / high 无 Skill 通过 6/30，有 Skill 通过 24/30，无 Skill 组另有一次超时。GPT-5.6 Sol / high 有 Skill 通过 28/30。

![历史 GPT-5.6 评测，非 1.3 完整复测](../assets/eval-comparison-zh.png)

</details>

## 核心设计

`goal-prompt` 目标是高效率 + 尽可能提高质量的前提下，保留执行期间必须有的信息

- 事实优先：先读仓库和已有文档，不用猜测补齐空白
- 用户控制：用户可以确认、修改、委托判断，也可以明确跳过调查或确认
- 状态最小：获准后初始化一份简短状态文件，Deep 增加分阶段检查点
- 证据闭环：范围内的完成门槛必须全部通过，测试成功不能代替其他交付证据
- 阻塞从严：只要还有独立工作就继续，只有全部剩余工作共同受阻时才停止

```mermaid
flowchart LR
    A["用户意图"] --> B{"明确跳过调查或确认？"}
    B -->|是| F["保留未知项，形成最小执行契约"]
    B -->|否| C["调查仓库与已有文档"]
    C --> D["一次性目标摘要"]
    D --> E{"确认、修改或委托判断"}
    E -->|修改| C
    E -->|确认或委托| F
    F --> G["输出可验证的 goal prompt"]
    G -.->|交给执行 Agent| H["执行、验证、恢复与复审"]
```

## 工作方式

### 两阶段流程

```text
+--------------------------- Step 1: goal-prompt ----------------------------+
|  真实任务 -> 调查上下文 -> 关键问题 -> 确认或委托 -> 生成最终 prompt
+----------------------------------------------------------------------------+

                              ⬇️  执行 /goal

+---------------------------- Step 2: 执行 Agent ----------------------------+
|  执行迭代 -> review + 小结 -> 归纳经验（可选）
+----------------------------------------------------------------------------+
```

**第一阶段**给出预期结果、范围和完成证据。批次任务分别确认先做哪项、是否将下一项纳入本轮验收，最后说明适合的执行模式。

用户确认、委托判断或明确跳过确认后，进入**第二阶段**。最终 prompt 只保留执行需要的内容：

- 预期结果、范围和排除项；
- 必须全部满足的完成条件和验证证据；
- 遇到 CI、测试或外部依赖阻塞时如何调整顺序；
- 全部剩余工作确实无法继续时，允许停止的条件；
- 行为变更代码所需的独立审查

Fast 和 Deep 在获准初始化后都使用 `.goal-task/<task-slug>/state.md`。Deep 在可复制目标的开头列出执行文件及读写时机，正文用 `#` 标题分隔范围、验收和恢复。已有 requirement、design、SPEC 和 TODO 继续作为权威事实。

只有职责明确且不会重复时，才增加其他文件：

- `state.md`：记录当前阶段、证据、阻塞、事实入口和下一步；
- `todo.md`：维护大量或频繁变化的事项级任务；
- `design.md`：没有更权威设计文档时，保存已经确认的设计决定；
- `lessons.md`：保存有证据且值得复用的经验

如果新增文件会重复 `state.md` 或已有文档，就不要创建

## 兼容说明

核心内容位于 `skills/goal-prompt/`，使用通用的 [Agent Skills](https://agentskills.io/) 目录结构。Codex 通过 `skills/goal-prompt/agents/openai.yaml` 提供入口信息，Claude Code 使用标准 skill frontmatter；两者都允许自动选择和手动调用

Codex 可以把生成的文本交给原生 `/goal` 持续执行。Claude Code 可以调用 `/goal-prompt` 并生成同样的结构化目标文本，但没有 Codex 原生 `/goal` 的运行语义，需要通过 Claude Code 的普通执行流程继续任务。其他支持 Agent Skills 的 Agent 也可以复用

## 参考资料

为了避免闭门造车 or 重复造轮，先广搜并实测了 4 个 goal-skills，并参考了下面引用的部分思路和设计。对比评测的方法、结果和复现方式统一收录在 [skill-up 评测说明](../evals/skill-up/README.md)
- OpenAI 官方 [`define-goal`](https://github.com/openai/skills/blob/main/skills/.curated/define-goal/SKILL.md) skill
- [`goal-prompt-builder`](https://github.com/win4r/goal-prompt-builder) skill
- [`goal-forge`](https://github.com/michaelpersonal/goal-forge) skill
- [`leader`](https://github.com/KKKKhazix/khazix-skills/blob/main/leader/SKILL.md) skill

>设计细节见 [`fusion-notes.md`](fusion-notes.md)，版本历史见 [CHANGELOG.md](../CHANGELOG.md)

## 许可证

Apache License 2.0，详见 [`LICENSE`](../LICENSE)
