# 个人认知｜作用域、反馈与方法迭代

## 规则与实现边界

- 通用 Skill 沉淀稳定方法，不装入某个用户的习惯；独立个人认知保存方法、偏好、规律、情境、适用范围、确定性和有效期。一次执行结果或纠正不自动成为长期规则；当前任务可修订，长期知识需明确用户意愿及 AI 写入确认（手动修改无需 AI 审批）。不把一个学科的方法泛化到另一个。过期情境不再作为当前知识。
- 拆解前优先读取已确认相关方法，范围明确用精确 scope 或 all；输入字面/所引用事项匹配产生候选，不等于方法必然适用。隐含范围由 AI 识别后按需查询。decompose 的 methodRefs 应只列实际采用且读取的当前有效 id/version；程序验证范围及版本，记录模型声明的采用，不证明语义执行质量。
- 保留修订与来源证据，不用 AI 推断覆盖用户已确认方法；反馈可以改善当下动作并在另行确认后改变长期认知。普通对话+确认是现行入口，review_learn/apply_feedback_job 的研究接口不意味着已有自动学习 worker。当前方法读取精确范围+全局、有分页/截断，不保证同义词或指代召回。应用 [Skill 四原则](../../modules/SKILL_ARCHITECTURE.md) 是独立权威：通用流程慢迭代（研究、回归、发布），个人认知快迭代；AI 灵活选用 Skill，程序守权限与事实底线。
- 变更长期知识的批准与实际写入见 [授权](authority.md)。如果反馈只改变当前行动，读 [行动](actions.md)；自省产生建议但未写入知识时，读 [自省](reflection.md)。

## 手动修正与短期尝试

- 用户改了估时，能确定的是这次保存的新分钟数。变更可能来自工作量变化、修正录入或重新估计。保留原话、实际写入和其后每次改动的区别，不能据此推断真实耗时或稳定偏好。
- 当用户选中未填估时的行动并明确问同类记录时，本机可核对近 90 日内已完成、描述相同、保留用户手填估时的行动。每天至多取一个，最多五天。样本足够且相近才给可点选的参考。采纳值不能循环充当手填证据。
- 七天反思在有足够独立线索时可以提出一次「试排多留余量」。只在用户选择并确认后启用，七天后失效，设置中可提前停止。它只增加一个精简方案，不会自动改动计划。

见[估时修正](../../modules/mind_estimates.py)、[同类参考](../../modules/mind_reference.py)、[试用边界](../../modules/mind_trials.py)和[生效与停止验证](../../tests/browser_trial.py)。

## L3 证据定位

意图：[RC3](../RC3_历史复盘与个性化修订说明.md)、[RC5](../RC5_持续推进与生长结算.md)、[应用 Skill 四原则](../../modules/SKILL_ARCHITECTURE.md)。实现：[personalized.py](../../modules/personalized.py) methods_for_scope / decomposition_context / write_method；[gateway.py](../../modules/gateway.py) relevant_methods / context_for / commit_proposal（methodRefs）。回归：[test_rc3_history_methods.py](../../tests/test_rc3_history_methods.py) feedback_next_conversation_and_unrelated_scope、global_and_scope_deduplicated_and_current_only；[test_rc5_progress_growth.py](../../tests/test_rc5_progress_growth.py) wait_persists_and_method_use_trace、unrelated_method_rejected。模拟模型验证供给及隔离，尚不能证明真实模型采用方法。
