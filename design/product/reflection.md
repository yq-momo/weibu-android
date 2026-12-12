# 微步自省｜协作反思、触发与只读证据

## 决策与生命周期

- 自省回答「我们怎样配合得更好」而非评价用户努力程度；反思 AI 的理解、拆解、规划、交流，依据真实证据指出不足或无需改进，提出可检验建议并邀请讨论。它既不是任务复盘的同义词，也不直接更新认知/Skill。
- 用户确认的双入口：生长「渐渐懂你」手动自省，及本地服务运行时七天未成功后的自动触发。两者同一只读 Skill、同一持久化队列，普通用户消息优先；已有自省不重复创建。模型未配置不自动触发，失败有冷却；进程终止不承诺系统唤醒，下次启动补查。自动自省不等于自动推进事项。
- 当前证据窗口固定于原始触发时间的过去七天，当前有效知识例外（按触发时间判断有效期，不是完整历史快照）；执行、规划变更、决定、对话、反馈、认知变更、当前认知七类，至少读各类首屏，按需分页并处理截断。专属读取和结果工具，无通用写工具；完成只保存反思回复，后续用户同意的认知变化仍经普通交流与确认。
- 现行对话证据包括成功、待批及已拒审批的原话（拒绝审批不是取消未发送消息）；未发送和普通取消的输入不应进入。改变队列/取消时追加 [交流](conversation.md)；后续修订个人方法时追加 [认知](learning.md) 和 [授权](authority.md)。自省规则与普通事实复盘的区别见 [复盘](review.md)，不是每次自省都须读取复盘实现。

## L3 证据定位

用户确认：[PR #9](https://github.com/yq-momo/weibu-android/pull/9)，经 [#13](https://github.com/yq-momo/weibu-android/pull/13) 整合；实现：[reflection.py](../../modules/reflection.py) request/start；[reflection_skill.py](../../modules/reflection_skill.py) SOURCES / read / run / finish；[首批架构交接](../ARCHITECTURE_WAVE1.md)。回归：[test_reflection_skill.py](../../tests/test_reflection_skill.py) evidence_real_history_and_pagination、no_unread_evidence_or_generic_tools、review_then_confirm_knowledge_separately；[browser_reflection_rc8.py](../../tests/browser_reflection_rc8.py)。
