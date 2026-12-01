# goal-prompt [![中文](https://img.shields.io/badge/-%E4%B8%AD%E6%96%87-555)](docs/README.zh-CN.md)

[![Version](https://img.shields.io/badge/version-1.4--dev-1684C7)](CHANGELOG.md)
[![Validate](https://github.com/imbajin/goal-prompt/actions/workflows/validate.yml/badge.svg)](https://github.com/imbajin/goal-prompt/actions/workflows/validate.yml)
[![License](https://img.shields.io/badge/license-Apache%202.0-D96C2C)](LICENSE)
[![Agent Skills](https://img.shields.io/badge/Agent%20Skills-compatible-2E8B57)](https://agentskills.io/)

`goal-prompt` turns a task into a concise, verifiable `/goal` prompt. It reads the repository, resolves material questions, and confirms the outcome before rendering; you can explicitly skip investigation or confirmation, or delegate judgment. It generates the prompt and leaves execution to the consuming agent.

![How goal-prompt addresses common /goal problems](assets/overview-en.png)

## New in 1.4 (unreleased)

- Run selected cases or the full suite with a new model on skill-up 0.16.
- Add repository-backed cases for a staging outage and an API change confirmed mid-conversation.

See the [release notes](CHANGELOG.md).

## Why use it?

Writing `/goal` by hand makes prompt size hard to judge:

- Too short, and the agent may rush to completion or stop halfway.
- Too long, or wrapped in a heavy spec workflow, and requirements, design, TODOs, and rules crowd the prompt before execution starts.

| Common approach | What goes wrong | How goal-prompt handles it |
| --- | --- | --- |
| Write `/goal` by hand | Length is hard to control, and scope or completion criteria are easy to miss | Keep the prompt concise and preserve the outcome, scope, completion gates, and essential execution rules |
| Follow only Codex or Claude Code docs | General docs cannot inspect your repository or choose task-specific scope, risks, and evidence | Read the real context before deciding what belongs in the goal |
| Use an older open-source workflow | Some predate current `/goal` behavior; others require several SPEC files and a long setup | Create no extra files by default and give complex work the smallest useful state |
| Generate once and execute immediately | Wrong assumptions flow straight into a long-running task | Investigate, ask, and confirm before generating the final `/goal` |
| Stop after a small failure | A CI wait, permission gap, or failed item can mark the whole goal `blocked` | Keep doing independent work and stop only when all meaningful remaining work is jointly blocked |
| Depend on chat history | Lessons disappear with the conversation, so the next run repeats the same mistakes | Deep state connects results, assessment and the next action; reusable lessons are optional |
| Tie the workflow to one agent | Commands, paths, or instructions break when moving to another agent | Keep the instructions portable and adapt only the platform entrypoint |

## Quick Start

Install and choose a target:

```bash
npx skills add imbajin/goal-prompt
```

(Optional) Install globally for Codex and Claude Code:

```bash
npx skills add imbajin/goal-prompt -g -a codex -a claude-code
```

To update an existing installation in its original scope:

```bash
npx skills update goal-prompt
```

For an installation created with `-g`, run `npx skills update goal-prompt -g -y`.

(Optional) Send this prompt to any Agent:

```text
Install goal-prompt by following https://github.com/imbajin/goal-prompt#quick-start
```

Use it directly:

```text
# Codex / Claude Code
/goal-prompt help me define a goal for implementing the authentication design in this repository
```

The agent can select the skill automatically when your request matches, or you can invoke it manually with `/goal-prompt`. Either way, it generates the prompt without executing it.

## Evaluation

The 1.4 development suite uses skill-up 0.16.0 with 33 cases. Each result applies to the model, snapshot, and grading configuration used for that run.

| Model | Evidence |
| --- | --- |
| GPT-6.1 Sol / high, skill-up 0.16 | The frozen 1.4 suite ran without Skill. 11 of 33 cases passed and 22 failed. [Case results and failure reasons](https://github.com/imbajin/goal-prompt/pull/6#gpt-61-sol-无-skill-全量回测). |
| GPT-6.1 Sol / high, skill-up 0.14 | [Targeted with-Skill tests](evals/skill-up/gpt61-refresh.md) covered 17 unique cases across snapshots. Checker errors were replayed on the original outputs. |
| GPT-6 Luna / xhigh | [Isolated with/without cohorts and small version comparisons](docs/luna-xhigh-trial.md) retain original failures and local rejudges. Selected pairs improved loop-feedback contract retention; downstream execution remains untested. |

The migration semantic Judge remains `uncalibrated`. CI checks configuration, routing, and evidence receipts. A full with-Skill run against the same 1.4 snapshot is still pending. Claude Code installation is checked, with live runtime evaluation skipped for 1.3. See the [evaluation guide](evals/skill-up/README.md) and [recovery boundaries](docs/goal-recovery.md).

<details>
<summary>Historical GPT-5.6 results</summary>

With skill-up 0.9.1, GPT-5.6 Luna / high passed 6 of 30 cases without Skill and 24 of 30 with Skill. The without-Skill run also recorded one timeout error. GPT-5.6 Sol / high passed 28 of 30 with Skill. These runs used the earlier suite and its legacy checkers.

![Historical GPT-5.6 evaluation](assets/eval-comparison-en.png)

</details>

## Core design

goal-prompt aims for both efficiency and quality by keeping only the information that must remain true throughout execution.

- Facts first: read the repository and existing documents instead of filling gaps with guesses.
- User control: confirm, revise, delegate judgment, or explicitly skip investigation or confirmation.
- Minimal state: create no files by default; add focused state only when recovery requires it.
- Evidence closes the goal: all scoped gates must pass, and tests cannot stand in for other deliverables.
- Blocking is exceptional: continue independent work and stop only when everything meaningful that remains is jointly blocked.

```mermaid
flowchart LR
    A["User intent"] --> B{"Skip investigation or confirmation?"}
    B -->|Yes| F["Keep unknowns visible and form the minimum execution contract"]
    B -->|No| C["Read the repository and existing documents"]
    C --> D["Disposable goal brief"]
    D --> E{"Confirm, revise, or delegate judgment"}
    E -->|Revise| C
    E -->|Confirm or delegate| F
    F --> G["Output a verifiable goal prompt"]
    G -.->|Hand off to the execution agent| H["Execute, validate, recover, and review"]
```

## How it works

### Two stages

```text
+--------------------------- Step 1: goal-prompt ----------------------------+
|  Real task -> Context -> Key questions -> Confirm or delegate -> Final prompt
+----------------------------------------------------------------------------+

                               ↓  Run /goal

+-------------------------- Step 2: Execution agent -------------------------+
|  Execute in loops -> Review and report -> Capture useful lessons
+----------------------------------------------------------------------------+
```

**Stage one** returns a temporary goal brief with the outcome, scope, exclusions, and completion evidence. It does not generate `/goal` while an assumption that can change the goal remains unresolved.

After the user confirms, delegates judgment, or explicitly skips confirmation, **stage two** keeps only what the executor needs:

- the expected outcome, scope, and exclusions;
- completion criteria that must all pass, with supporting evidence;
- how to reprioritize around CI, test, or external-dependency blockers;
- when all remaining work is genuinely blocked and stopping is allowed;
- independent review for behavior-changing code.

Ordinary tasks create no extra files by default. Deep or cross-session work uses `.goal-task/<task-slug>/state.md` as the live execution record. Existing requirements, designs, specs, and TODOs remain authoritative and are linked rather than copied.

Create another file only when it has a distinct responsibility:

- `state.md`: current phase, evidence, blockers, active-truth links, and next action;
- `todo.md`: large or frequently changing item-level work;
- `design.md`: confirmed design decisions when no stronger design document exists;
- `lessons.md`: evidence-backed lessons worth reusing.

Do not create a file that duplicates `state.md` or an existing document.

## Compatibility

The installable Skill lives under `skills/goal-prompt/` and follows the shared [Agent Skills](https://agentskills.io/) layout. Codex reads `skills/goal-prompt/agents/openai.yaml`; Claude Code reads the standard Skill frontmatter. Both support automatic selection and manual invocation.

Codex can pass the generated text to its native `/goal` runtime for continuous execution. Claude Code can invoke `/goal-prompt` and generate the same structured goal text, but it does not provide Codex's native `/goal` runtime. Continue through Claude Code's normal execution flow instead. Other agents can reuse the Skill when they support Agent Skills.

## References

To avoid designing in isolation or rebuilding existing work, we surveyed and tested four goal-related Skills, then incorporated selected ideas from the references below. The [skill-up evaluation guide](evals/skill-up/README.md) documents the comparison method and results.

- OpenAI's [`define-goal`](https://github.com/openai/skills/blob/main/skills/.curated/define-goal/SKILL.md) Skill
- the [`goal-prompt-builder`](https://github.com/win4r/goal-prompt-builder) Skill
- the [`goal-forge`](https://github.com/michaelpersonal/goal-forge) Skill
- the [`leader`](https://github.com/KKKKhazix/khazix-skills/blob/main/leader/SKILL.md) Skill

See [`fusion-notes.md`](docs/fusion-notes.md) for design details and
[CHANGELOG.md](CHANGELOG.md) for version history.

## License

Apache License 2.0. See [`LICENSE`](LICENSE).
