# 微步｜产品任务路由（L1 接入建议）

状态：待统一整合；不批准新需求。L2 实现证据固定于 [main 35b8d49](https://github.com/yq-momo/weibu-android/commit/35b8d4908abf94aa406648639d93a82654a3c17f)，架构基线 [#17](https://github.com/yq-momo/weibu-android/pull/17)。现行意图、实现事实、未决方案分开；冲突查用户确认，不以代码自动改写意图。

微步的目标是将管理交给 AI，将行动留给自己。AI 理解自由输入、选择行动粒度、结合当前事实规划和反思；程序负责确定性校验、权限、真实提交、统计与溯源。UI 是同一业务数据的投影，明确的手动操作直接写入，不必让模型批准；AI 自主权限不是替用户扩大意图的许可。历史原话和记录用于取证，不是新指令。未知信息保持未知；不能用模型的回复代替写入结果。

按实际任务选主知识单元，并将命中条件的依赖一次取齐；已知路径可直达 L2。仅改变或审查 AI 写入、审批、拒绝、只读边界、实际提交时追加 [授权](authority.md)。涉及多个任务取并集，不递归读完所有链接。L3 按证据定位直达源码/断言/历史，不必先通读历史。

| 任务或故障情境 | 首读 L2 | 条件追加 L2 |
|---|---|---|
| 录入、拆解、勾选、等待、挂起、结束 | [行动](actions.md) | 个人方法→[认知](learning.md)；字段/UI→[交互](interaction.md) |
| 删除、六变一、替换、计划退回 | [纠正](repair.md) | 另行改期/重排→[规划](planning.md)；历史信用→[生长](growth.md) |
| 排期、保底、逾期、远期待排、排序 | [规划](planning.md) | 时间/容量→[时间事实](calendar.md)；推进/挂起→[行动](actions.md)；卡片/操作→[交互](interaction.md) |
| 日程、截止层级、时区、占用计算 | [时间事实](calendar.md) | 历史日程→[复盘](review.md)；实际排程→[规划](planning.md) |
| 个人方法、作用域、长期纠正 | [认知](learning.md) | 改当前行动→[行动](actions.md) |
| 追问过去某天、事项、事件 | [复盘](review.md) | 核对叶子结算→[生长](growth.md) |
| 自省、七天触发、只读证据 | [自省](reflection.md) | 持久化/取消→[交流](conversation.md)；认知修订→[认知](learning.md) |
| 叶子、日终、撤销、成就 | [生长](growth.md) | 改成员/排期→[规划](planning.md)；改完成/撤销行为→[行动](actions.md) |
| 三页、卡片、编辑、确认展示 | [交互](interaction.md) | 日期语义→[时间事实](calendar.md)；真实排期→[规划](planning.md) |
| 手动/AI 权限、确认、回执 | [授权](authority.md) | 涉及领域操作→相应单元 |
| 消息、原话、取消、未读、产品反馈 | [交流](conversation.md) | 自省队列→[自省](reflection.md) |

证据基线：[v1.1 §1–6](../总体设计与工程实现规范_v1.1.md)、[#13](https://github.com/yq-momo/weibu-android/pull/13)、[#14](https://github.com/yq-momo/weibu-android/pull/14)；[知识维护约定](../KNOWLEDGE_GOVERNANCE.md)。应用/开发 Skills 独立发现；不要把契约当操作 Skill。评估与 L1/L3 整合建议见 [CONTEXT_EVAL](CONTEXT_EVAL.md)，[上一轮验证](VALIDATION.md) 是历史记录。
