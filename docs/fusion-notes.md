# Design Lineage and Decisions

This project combines selected ideas from four references without copying any
one workflow verbatim:

- OpenAI `define-goal`: <https://github.com/openai/skills/blob/main/skills/.curated/define-goal/SKILL.md>
- `win4r/goal-prompt-builder`: <https://github.com/win4r/goal-prompt-builder>
- `michaelpersonal/goal-forge`: <https://github.com/michaelpersonal/goal-forge>
- `KKKKhazix/leader`: <https://github.com/KKKKhazix/khazix-skills/blob/main/leader/SKILL.md>

## Retained

From OpenAI `define-goal`:

- concrete outcomes instead of activity descriptions;
- explicit evidence and honest binary or quantitative thresholds;
- bounded scope and conditions that genuinely require stopping to ask;
- questions only when missing information changes the goal;
- the prompt builder does not execute the goal.

From `goal-prompt-builder`:

- a copy-pasteable `/goal`;
- outcome, scope, constraints, conjunctive gates, and exceptional stop conditions;
- repository investigation and scenario-specific rules;
- a brief explanation of grounded decisions after generation.

From `goal-forge`:

- measurable completion gates and a fast feedback loop for long-running work;
- durable working state that survives compaction;
- explicit runtime readiness and capability checks before execution.

From `leader`:

- verify repository commands and baselines instead of trusting plausible prose;
- guard against fake-green acceptance and preserve measurable evidence;
- define non-overlapping parallel ownership and one writer for shared files;
- keep resumable state concise enough for the next session to continue.

The fixed SPEC/GOAL document stacks, hidden acceptance tests, rigid section
templates, and project-specific voice from those references were not adopted.
The research and audit boundary in 1.2 came from this project's own regression
failures, where read-only requests were incorrectly given implementation and
code-review gates.

## Major modifications

- Replace one-stage generation with "investigate and confirm, then initialize and
  render" as the default flow.
- Recommend fast or deep mode automatically, with user confirmation by default.
- Honor an explicit request to skip investigation or confirmation, or to
  delegate the remaining judgment, while preserving unknowns and
  higher-priority host constraints.
- In deep mode, create approved `.goal-task/<slug>/` Markdown files after
  confirmation.
- Keep one-time environment preparation out of the enduring prompt. Put
  unfinished work under `state.md`'s "Initialization TODO", then simplify or
  remove it after completion.
- Derive gate and stop-condition counts from actual requirements.
- By default, end Stage 1 with a clear semantic request for confirmation,
  without requiring a fixed status string. When the user explicitly skips
  confirmation or delegates judgment, continue without that extra round. Use
  the final `/goal` code block itself as the Stage 2 completion signal, with no
  extra status suffix.
- Ground commands, paths, and constraints in repository or user evidence.
- Include a token budget only when the user explicitly requests it.

## Initialization file design

Select files by responsibility, not task complexity:

- approved Fast goals initialize one compact `state.md` when writes are allowed;
- Deep goals add phase gates and recovery checkpoints to `state.md`;
- use `todo.md` only for large or frequently changing work items;
- use `design.md` only for confirmed decisions that need durable authority;
- create `lessons.md` only for evidence-backed reusable learning.

Do not create `goal.md` or mechanically add `progress.md`, `blockers.md`, or
`decisions.md`. A large report or formal spec may be a task artifact, but is not
a default initialization file.

`state.md` is live state and an index; it cannot override an authoritative spec
or design. Within task materials use:

```text
latest user confirmation > authoritative spec/design > issue/todo > state
```

## Persistent execution and state

- Try an ordinary failed item at most three times by default, then record and
  defer it while continuing independent work.
- In-scope user-authorizable actions are pre-authorized; ordinary authorization
  prompts do not cause another question, wait or `blocked`. Record genuine
  capability gaps separately and continue independent work.
- Address resource limits first by reducing concurrency or batch size, or
  adjusting resource use.
- A deferred item's completion gate remains active, so progress cannot be
  reported as `100%`.
- Use overall `blocked` only when all meaningful remaining work shares one
  verified blocker after recovery and independent work are exhausted, and the
  current host status rules are satisfied. User rules cannot bypass the host.

## Progress, review, and commits

- After each productive loop report completed work/evidence, remaining work and
  one next primary action; include a milestone commit when one was created.
- Use a percentage only for a verified fixed denominator. Otherwise report
  completed items and remaining evidence without an estimated percentage.
- Use 1 independent reviewer for focused low-risk fast-mode behavior changes;
  use 3 by default at deep/major behavior milestones and final integration.
  Preserve a user-specified count and re-review affected changes after fixes.
- Use 1 independent reviewer by default for pure documentation, read-only
  research, or analysis.
- Run at most 3 fix/re-review rounds by default. Record and defer unresolved
  work; do not call it complete.
- After validation and review pass, create a local commit promptly for persistent
  repository changes. Do not create empty commits for read-only work and do not
  push by default.
- A required downstream baseline may be checkpointed with explicit risks, but
  that does not mean review passed.

## Learning

Deep mode briefly summarizes learning after each productive loop, but writes
`lessons.md` only for real, reusable, evidence-backed content. Fast mode enables
it only after a user request or concrete failure.

Learning may become a candidate for repository rules, global rules, or Memory,
but cannot be promoted automatically. Changing AGENTS instructions or Memory
requires separate explicit authorization.

These decisions address premature finalization, repeated initialization,
overlapping sidecars, premature blocking after ordinary failure, idle waits,
unstable progress reporting, insufficient independent review, and loss of
cross-loop learning.
