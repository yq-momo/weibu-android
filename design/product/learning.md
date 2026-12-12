# 个性化、复盘与自省

## 个性化

- 通用 Skill 沉淀稳定方法，不装入某个用户的习惯；独立个人认知保存方法、偏好、规律、情境、适用范围、确定性和有效期。一次执行结果或纠正不自动成为长期规则；当前任务可修订，长期知识需明确用户意愿及 AI 写入确认（手动修改无需 AI 审批）。不把一个学科的方法泛化到另一个。过期情境不再作为当前知识。
- 拆解前优先读取已确认相关方法，范围明确用精确 scope 或 all；输入字面/所引用事项匹配产生候选，不等于方法必然适用。隐含范围由 AI 识别后按需查询。decompose 的 methodRefs 应只列实际采用且读取的当前有效 id/version；程序验证范围及版本，记录模型声明的采用，不证明语义执行质量。
- 保留修订与来源证据，不用 AI 推断覆盖用户已确认方法；反馈可以改善当下动作并在另行确认后改变长期认知。普通对话+确认是现行入口，review_learn/apply_feedback_job 的研究接口不意味着已有自动学习 worker。当前方法读取精确范围+全局、有分页/截断，不保证同义词或指代召回。应用 [Skill 四原则](../../modules/SKILL_ARCHITECTURE.md) 是独立权威：通用流程慢迭代（研究、回归、发布），个人认知快迭代；AI 灵活选用 Skill，程序守权限与事实底线。

## 事实复盘

- 问「那天/这件事发生了什么」时，按时段、事项、事件定向读 review/trace；区分现在状态、当时已提交状态、真实执行、推断与缺失。关联来自明确记录，不用时间相邻臆断因果；完成间隔不是实际用时，日程安排/取消不是实际发生。只读入口不自动改行动或认知。
- 当前 review_period 按业务日期选证据，包含日程当前和曾经占用该区间的已提交历史版本（即使现已移走）；事务内部中间状态不是历史事实。带 coverage、缺失及截断；超过历史扫描或图范围，或迁移前缺原始计划，不得称完整。AI 通常看不到未发送/取消或未成功的其他普通聊天输入。历史读取不是任意主题的完整语义检索，也不承诺重放全库。

## 微步自省

- 自省回答「我们怎样配合得更好」而非评价用户努力程度；反思 AI 的理解、拆解、规划、交流，依据真实证据指出不足或无需改进，提出可检验建议并邀请讨论。它既不是任务复盘的同义词，也不直接更新认知/Skill。
- 用户确认的双入口：生长「渐渐懂你」手动自省，及本地服务运行时七天未成功后的自动触发。两者同一只读 Skill、同一持久化队列，普通用户消息优先；已有自省不重复创建。模型未配置不自动触发，失败有冷却；进程终止不承诺系统唤醒，下次启动补查。自动自省不等于自动推进事项。
- 当前证据窗口固定于原始触发时间的过去七天，当前有效知识例外（按触发时间判断有效期，不是完整历史快照）；执行、规划变更、决定、对话、反馈、认知变更、当前认知七类，至少读各类首屏，按需分页并处理截断。专属读取和结果工具，无通用写工具；完成只保存反思回复，后续用户同意的认知变化仍经普通交流与确认。

依据：[RC3](../RC3_历史复盘与个性化修订说明.md)、[RC5](../RC5_持续推进与生长结算.md)、用户确认 [#9](https://github.com/yq-momo/weibu-android/pull/9) 经 #13 整合；源码 [personalized.py](../../modules/personalized.py) methods_for_scope/decomposition_context/write_method，[gateway.py](../../modules/gateway.py) relevant_methods/context_for/commit_proposal，[review.py](../../modules/review.py) period/calendar_history，[reflection_skill.py](../../modules/reflection_skill.py)、[reflection.py](../../modules/reflection.py)。复验 [test_rc3_history_methods.py](../../tests/test_rc3_history_methods.py)、[test_rc5_progress_growth.py](../../tests/test_rc5_progress_growth.py)、[test_reflection_skill.py](../../tests/test_reflection_skill.py)、[browser_reflection_rc8.py](../../tests/browser_reflection_rc8.py)。模拟模型只验证供给与写入边界，尚不能证明真实模型理解和采纳方法。
