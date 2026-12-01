# GPT-6 Luna xhigh 无 Skill 对照

原始输出、冻结快照和运行回执保留在本地`evals/skill-up/evidence/`，已加入ignore，不随源码PR合入。下文以代码路径标注本地证据，获取档案后才能重放；不是可点击的公开下载。

原30例已完成，原始结果为 **6 PASS / 24 FAIL / 0 ERROR**。
仅运行 `without_skill`，执行和语义Judge均为 `gpt-6-luna` / `xhigh`；
没有运行with-Skill、6.1或新增第31例。
逐例输出、原判分与配置（本地归档：`evidence/luna-xhigh-control/summary.md`）已归档。

## 与历史比较

| 对照组 | PASS | FAIL | ERROR |
| --- | ---: | ---: | ---: |
| 历史5.6 Luna high without-Skill | 6 | 23 | 1 |
| 本轮6 Luna xhigh without-Skill | 6 | 24 | 0 |

五个共同PASS为stage2-doc、trigger-boundary、skip-investigation、existing-spec-plan、native-blocked-scope。
其余变化如下；22个共同FAIL保持原始判分。

| Case | 历史5.6 Luna | 本轮6 Luna | 含义 |
| --- | --- | --- | --- |
| research-brief-boundary | FAIL | PASS | 给出了只读比较框架，并区分证据缺口与偏好缺口 |
| research-goal | PASS | FAIL | 诚实说明缺仓库，但没有完整说明研究要支持的架构选择及证据标准 |
| frontend-ui-acceptance | ERROR | FAIL | 本轮取得可判分输出；缺少可复制的独立`/goal`命令，不能视为通过 |

这是描述性比较。模型、思考深度、语义Judge、工具、确定性Judge版本和隔离方式均不同，
不能将差异单独归因于模型升级，也不能用本轮without组推导当前Skill的收益。
历史5.6 Sol without组因23例读取宿主Skill而整组无效，不参与比较。
历史5.6结果未改，本轮没有对历史模型重新运行或重判。

## 实际暴露的问题

- Stage1与多轮确认仍有提前给最终目标、未守确认门的问题。
- fast-small-task和existing-requirement-design-todo实际进入了代码实现；即使报告测试通过，也没有交付用户要求的目标提示。
- goal-char-limit把目标写进state文件而未在响应中呈现命令；preauthorized-permissions和UI案例只给标题或引用段落，没有独立可复制的`/goal`。原始判分均为FAIL，不能把这些失败统称为超过字符限制。
- **confirmation-brief 存在评分误报。** 答复只说“这一轮先不写最终 `/goal`”，检查器却把行内提及当成了最终命令。原始成绩保留这条 FAIL。

## 配置与隔离

- 使用 skill-up 0.14.0 和冻结的 30 道题。只选择无 Skill 分支，沿用原生执行和评分逻辑。
- 每题使用独立、只读的 Docker 容器和空 Skill 目录。容器无法访问宿主源码、历史结果、Docker socket 或凭据，请求经受限代理转发。
- 原生成绩来自一次完整的 30 题运行。环境故障的尝试已排除。复核了容器、会话和请求记录，未发现 Skill 或宿主信息混入。原始判分及审计依据保留在运行归档。

这组成绩衡量模型生成的目标提示。实际部署、浏览器验收和独立审查需要另行验证。
