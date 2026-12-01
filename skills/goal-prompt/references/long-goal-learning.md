# Long-Goal Learning

In Deep mode, briefly assess every productive loop. Record whether the user
expects to repeat similar work, and which results would justify a lessons file.
If recurrence is unknown, ask once at a natural checkpoint or closeout whether
the user expects similar work and what they want to reuse. The reply is not a
completion gate. Create or update `lessons.md` when evidence supports a reusable
practice.

Fast mode creates no learning file by default. Add one only when the user asks or
the task exposes an attributable failure, false assumption, or effective
recovery strategy.

## Capture scope

Capture only:

- user corrections that were validated;
- avoidable failures or blockers;
- material assumptions that evidence disproved;
- effective, reproducible recovery methods;
- repeated workflow friction;
- practices whose effect was validated by examples or tests.

Exclude one-off chronology, ordinary completed work, unvalidated impressions, and
live execution state.

## Classification

- **Repository rule**: stable for one repository; candidate for its `AGENTS.md`.
- **Global preference**: stable across projects; candidate for global
  `AGENTS.md`.
- **Reusable fact or experience**: candidate for Memory, subject to explicit
  platform authorization.
- **Pending candidate**: has evidence but unproven reuse value; retain as
  `pending`.

Do not create `USER.md`; it duplicates global instructions and Memory. Keep an
ordinary one-off observation in the current progress summary or `state.md`, not
in `lessons.md`.

## Promotion gate

At goal completion, candidates may be organized automatically but cannot be
promoted automatically. Each candidate states:

- proposed rule;
- applicable scope and non-applicable cases;
- supporting evidence;
- validation method;
- current status.

Keep it `pending` until the user explicitly accepts it. After acceptance, inspect
the destination for duplicates or conflicts, make the smallest change, and
validate it with a representative example or eval. Mark it `promoted` only after
validation.

Changing repository or global `AGENTS.md`, or writing Memory, requires separate
explicit authorization. Rejected or unstable candidates may remain recorded but
cannot act as established rules in future work.
