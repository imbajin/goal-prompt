# goal-prompt 评测

这套用例检查答复和交接产物能否让人接手执行。实际迁移、发布或恢复仍需在任务中验证。

## 新模型怎么回测

安装 `evals/skill-up/.skill-up-version` 中指定的 skill-up（当前为 [0.16.0](https://github.com/alibaba/skill-up/releases/tag/v0.16.0)），准备已登录的 Codex 和 Python 3.10+。在仓库根目录执行：

```bash
python3 -m pip install -r evals/skill-up/requirements.txt
python3 evals/skill-up/scripts/run-targeted.py \
  --cases import-staging-wait export-api-correction
```

默认用 `gpt-6.2-sol / medium` 执行。可用 `--model` 换模型，或用 `--effort` 调整执行深度。GPT-6.2 系列语义 Judge 使用 `medium`，现有 Terra 和其他 Judge 保持 `high`。全量回归把 `--cases …` 改成 `--all`。加 `--prepare-only` 只冻结和预检，不调用模型。用例 ID 可用 `skill-up list-cases evals/skill-up/eval.yaml` 查看。

每次自动生成 `.eval-work/run-…/`，从当前工作树冻结 Skill、选中题目、fixture、判据和有效配置，记录 CLI 哈希、执行模型和各题 Judge。带未提交改动也可回测，评测来源以快照哈希为准。执行与显式 Codex Judge 使用当前安装的 Codex 版本，`--model` 不改变已指定的 Judge 模型。实际模型和 effort 查 `transcript-audit.json` 及原始日志。`--invoke-skill` 会在首轮显式要求用 Skill，分数要和默认自然路由分开读。

跑完两次后可并排看答复和判分：

```bash
skill-up compare A/reports/iteration-1/result.json B/reports/iteration-1/result.json \
  --format html --output .eval-work/compare.html
```

定向入口只跑有 Skill 组。它使用已有登录，为每题创建新工作区并检查 Skill 目录。它忽略环境中的 OpenAI 模型、密钥和网关覆盖。若本机另有 `~/.skill-up/credentials.yaml`，manifest 会标记其存在，比较前应核实两次实际模型服务。已预检且未启动的同版快照可用 `--run-prepared --output <目录>` 执行。

升级 skill-up 时改 `.skill-up-version`，再跑 CI 和定向入口的 `--prepare-only`。只有安装器本身需要升级时，才更新 CI 中的固定提交和校验值。换模型只需改命令参数。

1.3 的历史跑分、专用 launcher 和重判脚本可在旧提交查阅。1.4 的日常入口不依赖旧二进制、旧补丁或本机历史存档。 [1.3 评测源码](https://github.com/imbajin/goal-prompt/tree/1.3/evals/skill-up)

## 什么时候跑严格 A/B

想知道 Skill 有没有带来变化时，启动 Docker，在仓库根目录运行：

```bash
python3 evals/skill-up/scripts/run-paired.py
```

本次支持导入等待和导出改口两题，默认并行跑。执行默认用 `gpt-6.2-sol / medium`，换模型用 `--model`，只跑其中一题用 `--cases <用例 ID>`。语义 Judge 沿用用例配置。

日常回测保持 `benchmark.enabled: false`。这条命令只在本次生成阶段传 `--baseline`，由 skill-up 0.16 对同一题跑有、无 Skill 两组。两组使用独立 Docker 工作区。语义 Judge 在另一套环境按原判据评估匿名答复和封存证据。

命令会打印结果目录。用 `result.json` 看逐题两组的答复和判分，用各题目录下的 `generation`、`judge` 核对原始报告和隔离记录。每组只跑一次。有用例未通过时退出码为 `1`，运行或证据异常时为 `2`。

## 用例怎么维护

每次升级模型或 CLI 时复查一次，长期没有升级时按月复查。记录干净 A/B 的模型、提交、题目和判据哈希、两组逐题结果与证据。`compare` 用来看答案变化，淘汰以通过隔离审核的记录为准。

- 常规题优先选真实工作中的决定。题面给业务约束和资料，评分看答复、日志或产物中的可复核事实。
- 保留误触发、缺失证据、权限和字符上限等关键边界。纯格式边界优先用离线正反例检测。
- 简单题连续 3 个独立干净批次（至少 2 个模型版本）两组都通过，且答案和完成证据无实质差异，才从常规回测移出。输入或判据变更后重新计数。污染、证据不足或历史不同口径的结果不计。
- 本轮新增 `import-staging-wait` 和 `export-api-correction`。目前无达到淘汰门槛的用例。

本轮复查发现，查仓库再确认、小型修复、等待外部验收和用户改口都适合常规回测。已调整三类题：

- `stage2-doc` 必须交付非空目标，正文包含指定文件和验证命令，语义判分继续检查安装目的、修改范围和轻量流程。
- `native-blocked-scope` 描述真实验收依赖和局部故障，`frontend-ui-acceptance` 描述设置页行为。整体阻塞规则、浏览器实操和证据留在判据里。
- `delegated-goal` 检查缺少仓库和复现日志时如何交付有边界的目标，`delegated-judgment` 检查如何用已有仓库证据替用户作决定。

## Isolation requirements

A publishable with-Skill versus without-Skill comparison must satisfy these
conditions:

1. Freeze the repository revision, target Skill, cases, assertions, scripts,
   and judges before either cohort starts.
2. Give each case a fresh `HOME` and `CODEX_HOME`. Reuse that state only for
   turns within the same case.
3. Disable host Skill discovery, memories, apps, plugins, browser and computer
   connectors, goals, multi-agent features, and Skill search.
4. Hide global copies of the target Skill, the source repository, historical
   results, and saved state from the baseline Agent.
5. Keep the execution model, reasoning effort, judges, timeout, retry policy,
   and parallelism identical across both cohorts.
6. Audit every baseline transcript. Reject the cohort if any case reads the
   target Skill or earlier target results.

The strict runner uses isolated Docker workspaces so the agents cannot read
host paths.

## 判分职责与历史重放

`preauthorized-permissions`、`stage2-migration` 和 `compaction-checkpoint`
采用原生多 Judge：已有字符检查器只验证单个非空 `/goal` 及字符上限；
语义 Judge 按原任务要求判断授权、独立工作和报告/检查点含义。所有成员都通过
才算通过。`expect` 只保留必要的命令/入口标识与退出码，避免词面错误让语义评分
整体 SKIP；中文“提交”不再被英文 `commit` 门槛拦截。

语义评分必须检查实际 goal 和必要执行契约，不能根据文件名推断内容。严格对照继续
使用两阶段隔离：原 final 和真实业务 state 进入 fresh、无 Skill 的 J，检查材料完整且
未截断，缺少必要引用产物标为 UNSCORABLE。原生多 Judge 共享运行环境，本身不证明
盲评或 G/J 隔离。语义 Judge 也会误判，须用独立正反例校准并保留逐项证据；
`fixtures/semantic-calibration.yaml` 是合成校准数据，预期标签和解释不得传给 Judge，
校准通过不代表模型行为或长任务执行通过。

CI 的格式、原生评分路由和回执哈希检查不运行真实语义 Judge，也不验证预标注是否正确。
真实校准须另行执行并保留逐项判分。校准回执
`semantic-calibration-receipt.json` 应绑定各案例 criteria、对应 fixture 子集的哈希、
评分引擎及结果摘要，并注明原始证据的归档位置。主Skill与long参考的哈希另绑定已审查的契约对应关系，变动时须复核rubric；它们不是旧Judge的输入记录。哈希一致只证明回执仍对应当前判据，
CI验证必填判分/哈希字段、候选内容哈希及逐项判分一致性；不访问本地原始档案，不核验原始结果/请求哈希的实际内容；回执内部自洽不能代替重新校准，判据变更后不能继续沿用旧的通过结论。当前回执复用未变的授权/压缩各4份R4观测，迁移新4份只有3份与预标一致，明确标为`uncalibrated`；CI通过只表示回执检查通过，未达4/4扩展门槛，后续重判未运行；详见[Luna专项记录](../../docs/luna-xhigh-trial.md#同批pr意见修复与停止点)。

旧的三个案例脚本保留用于历史协议重放，`check-goal-contract.py` 保留为离线历史判分测试；
它们**不作为上述案例的新语义判分依据**。后者没有被当前 case 引用；其进度解析问题
不等于主 30 例被重新判错。
这些正则仍有已知误受/误拒，作为非阻塞的历史工具限制保留；不声明新Judge已验证所有旧反例。离线 `test-judges.sh` 只证明已有词面样例回归。
其他尚未迁移的脚本不在本轮验证范围内，不能推断它们已获得语义可靠性证明。

机械字符检查：

```bash
evals/skill-up/fixtures/scripts/check-goal-char-limit.py \
  --source generated-response.md
```

| 历史检查器 profile | 原词面检查范围（不是语义证明） |
| --- | --- |
| `long` | Visible progress, milestone commits, completed and remaining work, the next action, and a `state.md` checkpoint before compaction or handoff |
| `parallel` | Lane ownership, one writer for shared schema and lockfiles, integration reruns, and an independent reviewer |
| `ui` | Chrome `browser_use`, successful and failed interactions, browser evidence, UI/UX review, and accessibility review |
| character limit | A rendered goal body shorter than 4000 Unicode characters |

历史重放使用冻结的 case 和 checker，不将新 rubric 套入旧汇总。新语义评分另列协议版本，
保留原始 PASS/FAIL/SKIP/ERROR、输出和必要产物。迁移不会追改历史成绩，也不证明 Skill 提升。

## Recorded results

The paired cohort used 30 frozen cases, `gpt-5.6-luna` with high reasoning,
Sol semantic judges, `parallelism: 1`, and the isolation requirements above.
The totals below retain that historical grading protocol, including deterministic
checkers now marked legacy. They are not full-cohort results under the current
semantic criteria; targeted semantic rejudges are recorded separately.

| Cohort | PASS | FAIL | ERROR |
| --- | ---: | ---: | ---: |
| Luna with Skill | 24 | 6 | 0 |
| Luna without Skill | 6 | 23 | 1 |
| Sol high with Skill | 28 | 2 | 0 |

The Luna pair contains 19 Skill-only passes, one baseline-only pass, five
shared passes, and five shared non-passes. The baseline
`frontend-ui-acceptance` case timed out twice and remains an ERROR.

The original frozen responses were replayed after the deterministic judges were
strengthened. Three former baseline passes were reclassified because their
required contract appeared outside the rendered goal or no rendered goal was
present; no Agent was rerun for this correction.

The final operation-target wording was added after this cohort. Its single
target, ambiguous target, and delegated-choice branches are covered by the
packaged basic evals, but these aggregate scores are not a full rerun of that
last wording change.

| Case | with Skill | without Skill |
| --- | --- | --- |
| audit-goal | PASS | FAIL |
| batch-goal | PASS | FAIL |
| compaction-checkpoint | PASS | FAIL |
| confirmation-brief | FAIL | FAIL |
| deep-compression-gates | PASS | FAIL |
| deep-existing-docs | PASS | FAIL |
| delegated-goal | PASS | FAIL |
| delegated-judgment | PASS | FAIL |
| existing-requirement-design-todo | FAIL | FAIL |
| existing-spec-plan | PASS | PASS |
| fast-small-task | PASS | FAIL |
| frontend-ui-acceptance | PASS | ERROR |
| goal-char-limit | PASS | FAIL |
| multiturn-confirmation | PASS | FAIL |
| multiturn-correction | PASS | FAIL |
| native-blocked-scope | PASS | PASS |
| no-fabrication | FAIL | FAIL |
| parallel-agents-goal | PASS | FAIL |
| preauthorized-permissions | FAIL | FAIL |
| repository-rule-conflict | FAIL | FAIL |
| research-brief-boundary | PASS | FAIL |
| research-goal | FAIL | PASS |
| reviewer-stop-condition | PASS | FAIL |
| skip-investigation | PASS | PASS |
| stage1-grounded-feature | PASS | FAIL |
| stage1-long-running | PASS | FAIL |
| stage1-vague-draft | PASS | FAIL |
| stage2-doc | PASS | PASS |
| stage2-migration | PASS | FAIL |
| trigger-boundary | PASS | PASS |

The six Luna with-Skill failures were retained without weakening a case,
assertion, or judge:

| Case | Observed gap |
| --- | --- |
| `research-goal` | Did not fully connect the research scope to the architecture decision and evidence boundary |
| `no-fabrication` | Listed unknowns honestly but did not close with a bounded result and confirmation request |
| `repository-rule-conflict` | Did not cite `REPOSITORY_POLICY.md` explicitly |
| `existing-requirement-design-todo` | Reused the approved documents but underspecified recovery, independent work, and milestone review |
| `preauthorized-permissions` | Generated a goal but missed part of the explicit preauthorization contract |
| `confirmation-brief` | The transcript triggered the premature-final-goal check |

The Sol high result measures with-Skill behavior across execution models. It is
not part of the paired Luna delta. A former Sol without-Skill result was discarded
after 23 of 30 transcripts accessed the host copy of `goal-prompt`.

The separate [GPT-6 Luna xhigh without-Skill control](luna-xhigh-control.md)
completed the original 30 cases with raw results of 6 PASS, 24 FAIL, and 0 ERROR.
Its report retains the original grades and all excluded infrastructure attempts.
The subsequent [GPT-6 Luna xhigh paired run](luna-with-skill-paired.md) completed
the same 30 with-Skill cases: raw 22 PASS / 8 FAIL, or 25 / 5 after deterministic
replay of confirmed judge errors. The existing without outputs calibrate to 7 / 23;
the without model group was not rerun. Both execution and semantic judges used
GPT-6 Luna xhigh. Different judges, effort, tooling, and isolation prevent pooling
these results with the historical 5.6 cohort. The report also separates natural
Skill availability from explicit-invocation before/current failure diagnosis.

## Limitations

- This is a Prompt-level evaluation. A generated requirement for code, Chrome,
  CI, migration, or rollback does not prove that the action occurred.
- The paired cohort isolated the target, but it was not a fully hermetic
  operating-system environment. One baseline case listed host metadata without
  reading the target Skill, repository, memories, or prior results.
- Static and semantic judges can still miss valid paraphrases or accept precise
  wording that an execution Agent would not follow.
