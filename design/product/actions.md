# 行动｜录入、拆解与持续推进

## 录入与粒度

- 事项（item）承载要达成的结果、范围与截止；行动（action）是用户实际可执行的下一步，有名称、独立完成标准、可空预计用时、备注；计划单元是编排而不是另一份行动。简单事项可直接形成一个行动；复杂事项近细远粗、按进展继续，不预生成不确定步骤。用户明确要求一次完成时尊重该粒度，不能为多叶子、标题短或套用模板而拆。
- 区分事项、现实日程、个人认知、产品反馈和单纯交流。自由输入保留原话；不重复建已有对象；不凭录入位置推断语义。只录入且未要求排期时，不擅自排期或反复询问。先确认是否近期启动：暂不推进的事项挂起，不生成行动、不设自动复查。
- 行动标题以立即可执行的动词＋对象为主；完成标准是可检验结果，复杂条件、材料、详细步骤放备注。估时有依据才填；不要发明时间、地点、截止、依赖或状态。具体呈现及可选字段边界见 [交互](interaction.md)。

## 生成边界

- 确实只有一个动作时，可用 `createSingleAction`。允许只有标题，可加完成标准、分钟、备注及实际截止。无须创造「日常生活」之类的上级分类。AI 录入与排期沿用各自的授权，完成、撤销和删除也遵守既有约束。
- 已存在的事项即使只剩一步，也保留真实归属。独立行动完成后不会产生待推进事项。对 AI 新建的独立行动，未完成且名称、完成标准、备注归一化后相同、截止相同的记录应复用。新的实际成果边界由用户决定。
- [独立行动实现](../../modules/single_actions.py) 和 [对象与权限回归](../../tests/test_reference_actions.py) 覆盖写入、排期、撤销、引用、退役和识别同名事项。

- 当前 createItem 支持 active/suspended；decompose 仅活跃事项、每批 1–16 行动。AI 对同事项中归一化后相同 title＋criterion 的 pending 行动去重；语义近似仍需 AI 判断（无自动语义去重），已经完成的重复工作不一概禁止。完整结构化前置依赖约束未实现；行动编辑与独立截止能力见 [交互](interaction.md)。

## 推进、完成与等待

- 用户勾选完成记录行动事实，不代表事项目标达成或已经掌握。用户可撤销；已结束事项的行动被撤销时，事项恢复活跃。AI 不能代用户勾选/撤销。
- 活跃事项有 pending 行动时，优先处理现有行动；没有 pending 时才成为 nextDecisions 候选（也可能从未拆解）。候选不等于启动授权，不自动派模型。用户要求继续、规划或提供相关反馈时读取单事项上下文：目标、现有行动、最近执行、决策、明确关联原话及适用方法。证据支持下一步则补拆；确需改变决策的关键反馈才询问并可记录 waitForFeedback；同一依据下不重复追问。等待反馈仍是活跃事项，不等于挂起。
- 达成证据充分且无未完成行动，才提出 finishItem；结束和重新开启均需确认。未达成不能用删除、挂起或批量勾选伪装完成。用户挂起的事项不能由 AI 自动恢复；AI 可在授权内协商/处理非用户锁定的挂起，但不把新信息等同明确恢复意图。
- nextDecisions 派生 needs_decision / waiting_feedback；wait 的依据包含事项、行动、完成/撤销、适用方法版本，非全局 revision；同依据不新增等待记录。相关反馈在用户交流中处理，不承诺反馈自动触发重拆。suspend 当前只改变事项状态及挂起字段，不承诺自动撤除已排单元。
结束/重开/等待使用 AI 网关命令而非普通 HTTP 手动命令；手动完成、撤销、编辑使用业务命令。未实现后台主动推进。若判断依赖个人方法，读 [认知](learning.md)；若改变已有行动集合，读 [纠正](repair.md)；若改变 AI 提案确认、完成权限或真实回执，读 [授权](authority.md)。

## L3 证据定位

意图：[v1.1 §1、6](../总体设计与工程实现规范_v1.1.md)、[RC2 §四](../RC2_首轮缺陷修订说明.md)、[RC5](../RC5_持续推进与生长结算.md)。实现：[gateway.py](../../modules/gateway.py) PROMPTS.intake / COMMAND_HELP / next_decisions / advancement_context / commit_proposal；[personalized.py](../../modules/personalized.py) _direct（createItem/decompose/suspend/resume）；[business.py](../../modules/business.py) _direct（complete/undoComplete）。回归：[test_rc5_progress_growth.py](../../tests/test_rc5_progress_growth.py) progress_detected、wait、finish_needs_confirmation、reopen；[browser_adaptive_intake_rc8.py](../../tests/browser_adaptive_intake_rc8.py) 模拟生成与真实写入，不证明真实模型理解。
