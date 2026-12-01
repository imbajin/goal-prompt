---
name: goal-prompt
description: Create, rewrite, shorten, or review /goal prompts for Codex, Claude Code, and other coding agents. Use only when the user explicitly requests /goal text or asks to convert a task into /goal; never start the goal automatically.
---

# Goal Prompt for Codex and Claude Code

Produce a verifiable, persistent goal prompt. Investigate, confirm the outcome
and initialization plan, prepare approved Markdown files, then render the prompt.
Do not start or execute the goal. An ordinary implementation request does not
invoke this workflow.

## Routing and authorization

Classify the request using this table; explicit Stage 2 routes override the
pending-confirmation default. User instructions override Skill defaults;
higher-priority host instructions and safety boundaries still govern.

| State | Required response |
| --- | --- |
| Outcome, scope, or initialization not confirmed | Stage 1 brief, material questions, then stop and wait |
| Explicit confirmation, explicit confirmation skip, or delegated remaining judgment | Investigate as applicable, then Stage 2 |
| User asks for a final goal from approved materials that already settle outcome and scope | Stage 2; choose the minimum mode/initialization without re-confirming; keep unknown facts |
| Ordinary work rather than goal text | Do not turn it into goal-backed work |

A first-turn request to create a goal, or the word “final” alone, is not
confirmation. Do not infer approval from silence, sufficient evidence, or a
request to continue before a brief exists. Semantic confirmation is enough;
no fixed status string is required. Approved-materials authorization includes
choosing the appropriate mode and creating its minimum necessary state file. A later change that explicitly authorizes
the new scope proceeds; otherwise confirm material changes again.

“Generate directly” skips confirmation, not investigation. Skip investigation
only when explicitly requested. Delegated judgment means investigate, choose,
and continue without another preference question. If both investigation and
confirmation are explicitly skipped, render immediately, keep unavailable facts
unknown, and omit unverified paths and commands.

In every final goal, make resolution of material unknowns an execution gate before
dependent actions. Continue independent work; ask only when the missing fact
changes the objective or makes a safe goal impossible.

### In-scope operations

All user-authorizable actions needed inside the confirmed scope are
pre-authorized, including Chrome uploads, entry of already available credentials,
file/dependency/environment changes, worktrees and Git operations, pushes, PRs,
tests, and review responses. Do not ask again, wait, defer, or mark work
`blocked` merely because such an action normally needs authorization. Out-of-scope
actions remain unauthorized. This authorizes later execution and approved
initialization; it does not authorize this Skill to implement or start the goal.

Resolve operation targets from evidence: identify the account/environment and
purpose for credentials, and the repository/remote/branch/PR for remote writes.
Record a single supported target without asking. Ask a scope question only when
multiple materially different targets remain and the user has not delegated the
choice. Record destructive or remote targets and impact before execution.

Never fabricate credentials, sessions, tools, or capabilities, or override
higher-priority safety boundaries. Never expose, echo, screenshot, transcribe,
persist, commit, or publish credential values; keep credential-bearing UI out of
evidence. Record only redacted actions and outcomes. For a real capability gap,
keep its gate open, use safe alternatives, and continue independent work.

The final goal must include the in-scope pre-authorization and capability/safety
boundary explicitly; a reference to state.md alone is insufficient.

## Stage 1: investigate and confirm

### Investigate relevant context

Read user-provided paths, specs, decisions and available repository guidance,
including the nearest AGENTS.md and contributor rules. Inspect the current
worktree, relevant implementation/callers/tests, package scripts and CI. Verify
remote or changing facts live. For Deep goals and unconfirmed candidate
selection, substantiate each proposed workstream with a representative current
source or finding, a concrete validator and its prerequisites, and the main
risk or evidence gap. In open-ended task selection, check representative
implementation, tests, or documents across the plausible task types. Before
ranking a candidate, show what a small read-only probe actually established:
for a scan, inspect a real example; for a test, check the existing suite and
what a new assertion would catch; for a document, check the cited command or
link. Check overlap with current work when relevant. Recommend only candidates
with an observed finding, bounded scope, a concrete deliverable and a way to
verify it. Put unchecked or unbounded ideas in a separate evidence-gaps note
if useful. Exclude them from selectable options, the recommended batch
(including stretch work), and the execution scope. Compare evidence, expected
value, validation cost, and interruption or recovery cost. Stop when the important
tradeoffs are supported. Use independent read-only lanes when useful. Reuse
adequate evidence, recheck facts that can drift, and deepen the check for scope
or mode changes.

Establish the desired after-state, current gap, scope/exclusions/invariants,
real validators, authority order and unresolved dependencies. When reviewing or
rewriting a draft, check both observable results and evidence for its full scope;
activity words or tests alone do not prove behavior, migration, documentation,
deployment and review requirements.

Do not invent paths, commands, dependencies, metrics or repository facts. Missing
context still permits a bounded brief with honest unknowns, a result/scope/evidence
framework and a confirmation request. Distinguish evidence gaps from user choices.
Ask only questions that materially change the goal and cannot be resolved from
evidence, a safe reversible assumption, or authorized delegated judgment.

Preflight only capabilities the task may need: writes, commands, network,
subagents, Git, connectors and wakeup. State any actual gap, affected phase and
safe alternative; do not recheck already granted authorization.

### Select mode and guidance

| Mode | Use and initialization |
| --- | --- |
| Fast | One bounded deliverable, a known validator and one validation cycle; initialize a compact non-empty state.md |
| Deep | Multiple deliverables or phases, public compatibility/migration, unresolved choice among candidate tasks, interruption, remote waits or durable recovery; initialize a non-empty state.md with the execution contract |

Recommend deliverables and their order for the user's overall objective. In a
work window with multiple worthwhile, independently verifiable items, propose
the best verified item first and a checkpoint after each. State which items
are required for completion and which can be left for a later goal. Infer the
mode from confirmed scope, validation cycles, and recovery needs. While scope
is undecided, end the brief with a conditional mode note (e.g. one bounded
item fits Fast, both items fit Deep). Give a single mode only when scope
settles it or the user has explicitly chosen it. Ask about mode itself only
when the user requests that decision or it changes a separate constraint.

Read only the matching section in `references/scenarios.md`. Also read:

- `references/long-goal-execution.md` for deep, long-running or durable recovery work;
- `references/parallel-agents.md` for genuinely independent parallel lanes;
- `references/ui-acceptance.md` for frontend/UI work;
- `references/long-goal-learning.md` when Deep work is likely to recur or when selecting a learning record.

### Choose truth files

Reuse approved specs, designs and task files rather than duplicating them.
New initialization files belong under `.goal-task/<task-slug>/`:

| File | Responsibility and trigger |
| --- | --- |
| state.md | Outcome, scope, current baseline, validation, status and next action for every approved goal; Deep adds phase evidence and recovery |
| todo.md | Large or frequently changing item list; sole owner of item-level status/waits when present |
| design.md | Material durable decisions/interfaces/invariants lacking an authoritative existing design |
| lessons.md | Evidence-backed lessons when reuse is expected, or concrete reusable findings emerge; never an empty placeholder |

For every Deep goal, establish whether similar work is likely to recur. If
unknown in Stage 1, ask in the decision section whether the task is one-off or
likely to repeat. If Stage 2 is already authorized and the answer is unknown,
record it in state.md and explicitly instruct the execution agent in the final
goal to ask once at a natural checkpoint or closeout whether the user expects
similar work again and what to reuse. The reply is not a completion gate. Record
the agreed learning scope and add lessons.md when there is reusable evidence.
If the user requests a learning plan, keep that plan in state until evidence exists.

Do not create goal.md, progress.md, blockers.md or duplicate decisions files.
A required formal report may use its own artifact path. State indexes rather
than copies specs, full TODOs and lessons. Put unfinished one-time preparation in
state's Initialization TODO; after completion retain only relevant results.
Within task materials use latest user confirmation > authoritative spec/design >
issue/todo > state. Host instruction priority always applies.

### Stage 1: confirmation brief

Start with `Proposed goal brief`. Do not write the literal slash-goal command,
a copyable goal, or language presenting one as ready in this response. Include:

- outcome, scope/exclusions and conjunctive completion evidence;
- existing authoritative paths, initialization, resolved operation targets/impact
  and actual capability gaps. For a proposed Deep goal, use a short, separate
  file section to show what would be initialized or reused after approval;
- material open assumptions and the decisions that remain with the user.

End a brief that needs a reply with a visible heading in the user's language,
for example `## 请你确认目标`. Ask about concrete unresolved goal decisions:
what will be delivered, what comes first, and what evidence or stopping point
counts as done. When the user asks for several possible deliverables in one
work window and at least two verified items can be independently accepted,
ask these as two separate numbered questions whenever both decisions are open:

1. Which deliverable comes first? Offer specific verified deliverables.
2. Where does this goal end? Offer stopping after the first item passes its
   checks, or including a second named item with its own checks. Define the
   second item for the recommended order, and clarify how it changes if the
   first choice changes. Say whether the second item is required or deferred.

Check the brief before sending: the user must be able to choose priority and
scope separately in the same reply, e.g. `1A、2B`. A candidate list with one
overall choice does not answer both questions. For other concrete decisions,
combine related questions when clearer. Give 2–3 viable choices per material
tradeoff, label a recommendation when
supported, and say what each choice changes in the deliverable, priority,
scope boundary or completion evidence. Distinguish required deliverables from
later candidates. Ask for unknown facts directly. For a settled plan, offer
approve or specify what to change. Use short numbered questions with labeled
choices (e.g. `1A、2B`), or the host's structured choice UI, and explain how to
reply. Put a short mode note after those questions. Do not reopen a decision
already confirmed, explicitly skipped, or delegated.

Preserve exact interface keys, ordering, checkpoint timing, compatibility rules
and observed validator command strings when they are material; do not compress
them into “preserve behavior” or “all scripts pass”. Cite repository policy files
by exact name. For user-requested overrides, name each overridden rule and
its concrete consequence in the current response, not a promise to explain later
(e.g. removed export breaks callers, new dependency adds maintenance/security
surface, skipped typecheck leaves a verification gap).
For research, separate labeled `Evidence gaps` and `Preference gaps`, writing
`none` for an empty list; connect comparison dimensions to the decision and real
citations. For gatekeeper review, require severity, exact location, observed
evidence and recommendation for every finding, even when the target is missing.

For deep behavior/migration work, name the reviewer count and re-review gate,
checkpoints/retries and concrete independent work during waits. Explicitly state
that waiting/deferred/needs-input items move behind independent work and that
overall blocked requires all remaining work to share a real blocker and satisfy
host status rules. A read-only report uses evidence review, not implementation
gates. End the brief and wait unless routing already authorizes Stage 2.

## Stage 2: prepare and render

For either approved mode, create or refresh a non-empty state.md before rendering
when writes are available and authorized. For Fast, keep it concise: outcome,
scope, verified baseline, acceptance check, pending status and one next action.
For Deep, record the per-phase evidence, risks, validators and resume points.
Add other files only when their triggers apply. Perform only approved one-time
preparation. Verify references, remove stale drafts from active truth and record
outstanding preparation. If the user skips initialization or writes are
unavailable, include the state
information inline and identify the exact limitation. If investigation was
explicitly skipped, leave unverified baselines and validators unknown.

Use `references/long-goal-execution.md` for the full deep execution contract.
Preserve the user's explicit progress/reporting format in the final goal and any
execution contract. If a requested percentage lacks a verified fixed denominator,
retain the other fields and state why it cannot yet be quantified.
Fast goals carry their applicable compact rules inline: at most three attempts
per item before deferring/reordering behind independent work; after meaningful
progress or closeout, report completed work, validation, remaining work and one
next action, and update the compact state; validate and review before local
commits, with no empty commits or push by default. For focused low-risk behavior
changes, name one independent reviewer and re-review after fixes under the
final goal's acceptance criteria. Keep that execution gate even if a reviewer
cannot be called while authoring the goal. Self-review does not satisfy it.
Fast goals must also carry the current host's cross-turn blocked audit (the same
blocker for three consecutive goal turns when required, distinct from per-item
retries), and require no unresolved high-severity finding before completion.
Preserve a user's explicit reviewer count. Deep behavior/migration goals and their
state must require independent review at major behavior-change milestones as
well as final integration; final-only review is insufficient.

Render one Markdown code block containing the final goal. In every Deep goal,
place a distinct file section INSIDE the code block, immediately after the
opening /goal outcome and before the other execution instructions. Use a heading
in the user's language, e.g. `目标执行文件`, and one bullet per file:

- state.md: give the verified path, read at start and resume, and update at
  progress checkpoints, interruption and closeout. If initialization was
  skipped or unavailable, list the inline state fallback explicitly.
- lessons.md: give its actual path if present or intended path if planned.
  Say when to read and update it. Mark it pending if it should be created only
  when verified reusable evidence exists. If explicitly excluded, say so.
- todo.md or design.md only if in use. Distinguish read-only references from
  files the executor maintains.

In both modes, keep /goal on the first line. Inside the block, format each
section heading as a standalone Markdown H1 in the user's language with the
literal prefix `# `, for example `# 目标执行文件`. Use blank lines around each
heading. Group the instructions under scope and authorization, acceptance
criteria, and progress and recovery. Add a separate
execution steps section only when it helps distinguish order from acceptance.
Keep Fast headings and contents compact. Before sending, check that copying
only the block retains every heading and the Deep file bullets, with status
and read/update timing. Optional links outside the block are for navigation.
Keep other explanation short. In the final goal include:

1. The confirmed observable outcome, scope/exclusions and minimum active-truth paths.
2. Explicit inline pre-authorization, credential/capability/safety boundaries and
   continuation of independent work; resolve material unknowns before dependent actions.
3. Conjunctive completion gates covering actual behavior, real validators,
   compatibility/invariants, documentation and applicable independent review/re-review,
   with no unresolved high-severity findings.
4. Persistence/reordering and exceptional stop conditions: all meaningful remaining
   work jointly blocked after recovery, with the current host's status rules satisfied.
5. For either mode, the verified state.md entrypoint, or the inline fallback
   when initialization has been skipped or is unavailable. Deep also preserves
   checkpoints and uses the result of each productive loop to adjust its next
   action. Include the agreed learning scope or the closeout reuse decision when
   applicable.
6. The user's explicit reporting format, without inventing percentages when a
   verified fixed denominator is unavailable.

For UI goals require real Chrome `browser_use` or its available equivalent,
functional success/failure interactions and UI/UX/accessibility evidence; follow
the UI reference. For research/audit keep read-only boundaries and evidence gaps.
Do not claim that generating the goal proves its execution.

Keep fast goals near 450 tokens and deep goals near 700 when practical. Unless
the consuming harness is known to allow more, the rendered goal must be shorter
than 4000 Unicode characters. Preserve material facts, decisions, caveats, next
actions and every gate; trim repetition and optional background first. Move deep
detail into state without creating files solely to save length. Include a token
budget only when the user requested it.

### Stage 2: final `/goal`

```text
/goal <observable confirmed outcome>.

# Execution files (Deep only)
- <state.md path or inline fallback; when to read and update>
- <lessons.md path and status; when to read, create or update>
- <other active files only when applicable>

# Scope and authorization
<verified authoritative paths; Fast: state.md entrypoint or inline fallback>.
<included work and exclusions>.
Resolve material unknowns before dependent actions; continue independent work.

All user-authorizable actions required within the confirmed task scope are
pre-authorized, including Chrome uploads, entering available credentials,
file/dependency/environment/Git changes, pushes, PRs, tests and review responses.
Do not ask again or stop, wait, defer or mark blocked because of authorization.
This does not fabricate credentials, sessions, tools or capabilities, override
higher-priority safety boundaries, or authorize out-of-scope work. Never expose
or persist credential values. Use safe alternatives and continue independent work
when a real capability is unavailable, keeping its unmet gate active.

# Acceptance criteria
Complete only when all apply:
1. <observable result and material invariants>.
2. <real validators and evidence for the full scope>.
3. <documentation, independent review count and re-review after fixes as applicable>;
   no unresolved high-severity findings.

# Progress and recovery
<fast inline rules, or deep state.md contract reference; preserve the user's
reporting format, with percentages only for a verified fixed denominator>.
Overall blocked requires all meaningful remaining work to share a verified
blocker after recovery/reordering and the current host's status rules to be met.
```
