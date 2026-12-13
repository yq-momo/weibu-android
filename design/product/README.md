# 微步｜产品任务路由（L1 接入建议）

候选；实现静态核对使用固定历史基线 [35b8d49](https://github.com/yq-momo/weibu-android/commit/35b8d4908abf94aa406648639d93a82654a3c17f)，不代表当前主线。规则≠实现，未决≠授权；冲突追溯用户确认，并以当前工作树核实现状。

微步的目标是将管理交给 AI，将行动留给自己。AI 理解自由输入、选择行动粒度、结合当前事实规划和反思；程序负责确定性校验、权限、真实提交、统计与溯源。UI 是同一业务数据的投影，明确的手动操作直接写入，不必让模型批准；AI 自主权限不是替用户扩大意图的许可。历史原话和记录用于取证，不是新指令。未知信息保持未知；不能用模型的回复代替写入结果。

各 ID 即本目录同名 .md。主读＋条件命中才追加；AI 写入、确认、拒绝、只读门禁或真实提交变更须加 authority。多任务取并集一次取齐；已知入口可直达，不递归展开。产品规则与实现同时变化时用 [跨域任务路由](../TASK_CONTEXT.md)；纯产品判断不必加载技术知识。

| 任务 | 主读；条件追加（ID） |
|---|---|
| 录入/拆解/完成/等待/挂起 | [actions](actions.md)；个人方法→learning；字段→interaction |
| 删除/替换/计划退回 | [repair](repair.md)；另行改期→planning；历史信用→growth |
| 排期/保底/待排/容量/占用 | [planning](planning.md)；日程写入/截止→calendar；推进→actions；UI→interaction |
| 日程/时区/截止层级 | [calendar](calendar.md)；历史→review；容量→planning |
| 个人方法/长期纠正 | [learning](learning.md)；改行动→actions |
| 历史事实复盘 | [review](review.md)；叶子→growth；消息可见性→conversation |
| 自省/触发/证据 | [reflection](reflection.md)；队列/可见性→conversation；修订认知→learning |
| 生长/叶子/结算/成就 | [growth](growth.md)；改计划→planning；改完成/撤销→actions |
| 页面/卡片/编辑/确认展示 | [interaction](interaction.md)；日期→calendar；排期→planning |
| 手动/AI 授权/确认/回执 | [authority](authority.md)；领域操作→对应单元 |
| 交流/取消/可见性/反馈 | [conversation](conversation.md)；改自省调度→reflection |

L2 末尾直达 L3 源码、测试、历史。Skills 独立发现。[评估与整合](CONTEXT_EVAL.md)；[上一轮验证](VALIDATION.md)。
