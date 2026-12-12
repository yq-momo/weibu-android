# 微步｜工程知识维护约定

目的：让未来 AI 找到当时为什么这样做、当前事实是什么、怎样验证；不增加无意义文档维护。适用于开发知识，不是微步应用中用户个人知识的运行时设计。入口见 [工程知识导航](INDEX.md)。

## 各类知识的权威来源

| 类型 | 唯一维护位置 / 事实来源 | 变更权责 |
|---|---|---|
| 产品意图和个人协作偏好 | 用户明确确认的决定及相应设计/协作约定 | AI 可整理带出处的提议；不能将推断、临时指令或未确认偏好升格为正式规则 |
| 架构职责及设计取舍 | 已合并、仍有效的架构或专项设计文档 | AI 在获委托范围内记录技术决定与后果；涉及产品行为或授权边界，遵循 AGENTS.md |
| 实际实现 | 指定 Git SHA 的源代码、数据库结构、运行结果 | 代码证明实现事实，不自动证明符合意图；索引只链接 |
| 开发协作规范 | [AGENTS.md](../AGENTS.md)，细节链接相应规范 | 遵守现有授权；不把旧 PR 的授权复用到新候选 |
| Skills | [开发 Skills 索引](DEV_SKILLS.md)、原始 SKILL.md / 配套资源；应用 Skill 另见 [四原则](../modules/SKILL_ARCHITECTURE.md) | Skill 能力与必要门禁独立；避免在导航复制原文 |
| 工程经验与外部参考 | 对应缺陷回归、架构交接的经验段落或独立短记录 | AI 可自主沉淀有证据、可迁移的经验；外部做法先标为参考 |
| 验证证据与进展 | 对应 PR、Actions、可复跑的 [回归索引](../tests/REGRESSIONS.md) 与测试 | 标注 SHA、环境、实际结果和未测项；历史报告不改写成当前通过 |

没有全局「文档大于代码」或「代码大于文档」：意图、事实、证据分别取证。冲突按 [工程知识导航](INDEX.md) 处理。公共仓库只记录开发协作相关且可公开的经验，不保存个人任务、真实密钥、原始私人聊天或数据库。

## 任务级路由维护

- [INDEX.md](INDEX.md) 是唯一全局入口；[product/README.md](product/README.md) 负责产品任务，[TECHNICAL_TASKS.md](TECHNICAL_TASKS.md) 负责技术症状/符号，[TASK_CONTEXT.md](TASK_CONTEXT.md) 只负责跨域共读关系。
- 路由只维护「任务 → 主知识单元 → 条件依赖」，不复制 L2 规则。单域任务不加载另一侧；跨域任务先取两侧主单元，再按条件补读，不能递归展开所有链接。
- 只有当某条依赖会改变判断、实现或验收，且在真实任务中反复出现/风险较高时才加入路由。新增知识单元时同步检查路由、相邻单元和链接测试；不要按一句规则一个文件拆分。
- 评估路由时看任务总上下文成本与决策正确性，不以单文件长度或静态覆盖率单独判优。产品与技术专项的指标口径不同，见 [CONTEXT_EVALUATION.md](CONTEXT_EVALUATION.md)，不得直接合并计算。

## 工作结束时的知识整理

1. 检查本次工作是否改变已确认契约、架构入口、可复用方法或验证方式。没有实质变化就不新增文档。
2. 优先更新对应权威来源和必要导航。同一规则只写一次，其他文件链接；原版本记录留在 Git/PR。不得在历史交接中悄悄抹除曾经的决策或未测项。
3. 对重要且可独立追溯的技术决定，可在 design/ 新增一份短记录（不必为每个改动创建 ADR）。记录状态（提议/有效/被替代/历史）、背景、决定、取舍、影响、PR/提交和验证；替代时双向链接，历史内容保留。已有专项交接足以记录时不再创建。
4. 经验先记录「现象与条件 → 证据/反例 → 可复用做法 → 适用边界」。微步自身实例优先从 [首批架构交接](ARCHITECTURE_WAVE1.md) 的开发 Harness 反馈学习。外部成熟经验附来源，先结合本仓库验证，再由合适的规范、Skill 或确定性检查承接。重复可检测的失误优先用程序检测，而非不断增厚 AGENTS.md。
5. 用户纠正涉及产品意图或长期协作偏好时，记录为带来源的候选；只有用户已明确确认的范围才进入相应规范。AI 自行推断的个人偏好不得成为硬约束。短期任务约束留在当期 PR/任务记录。
6. 提交前检查入口及链接是否仍可定位；检查受影响的「现行」/「待实现」描述与实际变更是否一致。没有证据不要升级状态。把无法确定的冲突列在 PR，不以新增一份相互冲突的文档规避判断。

索引链接的确定性检查：从仓库根目录运行 `python -m unittest discover -s tests -p test_knowledge_navigation.py -v`。它只验证入口和相对链接，不验证语义、状态或验收真实性。普通全量 unittest 也会执行。

## 本次借鉴（研究参考，不是强制规范）

- [OpenAI Harness Engineering](https://openai.com/index/harness-engineering/)：短入口、按需读取、知识库作为记录系统、机械检查和文档维护。微步复用既有 design/、tests/ 和 GitHub PR，不照搬大型项目的目录树或后台维护系统。
- [OpenAI Agents Python SDK 的实际 AGENTS.md](https://github.com/openai/openai-agents-python/blob/main/AGENTS.md) 与 [Skills 维护经验](https://developers.openai.com/blog/skills-agents-sdk)：操作入口描述适用情境，验证与具体资料独立；微步遵循自己已确定的自主选用原则，不直接引入 SDK 的强制 Skill 规则。
- [Nygard ADR 模板](https://github.com/architecture-decision-record/architecture-decision-record.github.io/blob/main/src/content/templates/decision-record-template-by-michael-nygard.md)：只在重要决策需要单独追溯时采用状态、背景、决定和后果。
- [OpenAI Codex 工程迭代示例](https://developers.openai.com/cookbook/examples/codex/iterating-development-workflows-with-codex)：按重要性沉淀经验，并把改进归到规范、计划、Skill、参考或机械校验中；微步用 PR 和已有交接材料代替额外的计划日志系统。
