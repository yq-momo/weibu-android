# 技术契约｜行动与历史事实

取证：`35b8d4908abf94aa406648639d93a82654a3c17f`；查实现先核对当前工作树。任务定位：[TECHNICAL_TASKS](TECHNICAL_TASKS.md)。可直读相关单元。

## ACTION

**行动、计划与推进：易破坏的存储不变量**

- 排期通过 assign/return_unit/remove_pending/reorderPlan：只分配 active 事项的 pending 行动，不能同时有两个活跃成员关系；每日上限是 8 个 scheduled/completed **单元**，不是 8 个 action；保底单元构成连续前缀。AI 有明确容量时不得使已知预计量超限；未知时长保持 null，不补造时长；用户手动与 AI 保护边界不同。
- 完成由用户命令写真实执行事件；单元全员完成才关闭。撤销引用被反转的原完成事件；已关闭单元保留其身份与历史，必要时生成新单元并连接旧单元；已确认结束的事项在撤销其完成时恢复 active。删除/替换只处理允许的未完成记录，不能伪造完成或销毁部分完成的单元。return_unit 允许过去日期的部分完成单元按既有修复规则退回待安排；当前/未来部分完成单元需显式修复。AI 不可移动/替换受保护 core 单元，reorderPlan 也锁定完成/部分完成的单元位置及保底位。
- 等待反馈是 item_waits 中的依据指纹，不是 job 状态。advancement_basis 以事项、非删除行动、完成/撤销事件和有效方法版本为基础；无关业务 revision 变化不应解除等待。next_decisions 是候选，不是自动任务。新增个人方法关联校验真实 ID、版本、范围；decision_method_uses 记录模型**声明**采用，不证明真实模型实际采用。当前 _audit_ids[-1] 关联依赖拆解审计顺序，显式决策身份拆分 W1 尚未实施。

源码：[Business._direct](../modules/business.py)、[ActionBusiness.assign/return_unit/remove_pending/_direct](../modules/personalized.py)、[advancement_basis/next_decisions/commit_proposal](../modules/gateway.py)。复验：[test_rc8_business](../tests/test_rc8_business.py)、[test_rc5_progress_growth](../tests/test_rc5_progress_growth.py) 的推进、等待、撤销、容量、方法范围；[test_rc3_history_methods](../tests/test_rc3_history_methods.py) 的历史和作用域。业务展示细节由产品契约决定，不在技术文档复制。

改变持久化命令时同时查 [TX](TECHNICAL_ARCHITECTURE.md#tx)；触及模型授权时查 [AUTH](TECHNICAL_GATEWAY.md#auth)。

## HISTORY

**历史检索与生长投影**

Review 只读连接按时间、事项、事件和 trace 定向读取，有范围、深度、数量、缺失标记；通过网关限制非本轮未成功聊天原话可见性。calendar_history 按现实日程区间查已提交的旧状态（不是日志发生日期），同一事务内中间值不当作历史事实；缺跟踪起点或超扫描限时显式报告缺失。计划及日程不是出席/完成的证据。

project_growth 与 UI 状态共用快照。过往日期的单元集合及成员由 journal 在当地次日午夜前的事实重建，有效完成事件须早于 cutoff 且未被撤销；跨日补做不补造昨天完成，后续撤销可修正历史。缺少可验证的创建/成员/历史覆盖时抑制该日期并报告 unknownDates，不按零活跃合并到连续记录。今日可用当前单元事实。成长/成就由计算投影，不另存主观进度事实。

定位：[Review.input_filter/calendar_history/period/history_at/finish](../modules/review.py)、[growth.project_growth/evaluate](../modules/growth.py)、[Business.state](../modules/business.py)。复验：[test_rc3_history_methods](../tests/test_rc3_history_methods.py)（移出旧区间、同事务中间状态），[test_rc5_progress_growth](../tests/test_rc5_progress_growth.py)（午夜、撤销、逾期及重启、阈值）。长周期读性能、历史缺失修复与真机写等待不能从空库测试推断。

改变追踪字段或事务边界时查 [TX](TECHNICAL_ARCHITECTURE.md#tx)。
