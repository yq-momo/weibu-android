# 技术契约｜数据、职责与写入

状态：现行实现的知识提纯候选；核对基线 main `35b8d4908abf94aa406648639d93a82654a3c17f`。下列源码/测试以该提交为取证版本，链接用相对路径便于后续维护。产品意图由产品契约维护，本文只记录改变实现判断的技术约束。

- 改任务、数据库、溯源：本页。
- 改 AI、审批、队列或模型配置：[聊天与网关](TECHNICAL_CHAT.md)。
- 改上下文、投影、前端、Android 镜像：[读取与组装](TECHNICAL_READS_UI.md)。
- 如何启动、验收、授权：见 [README](../README.md)、[AGENTS](../AGENTS.md)、[回归索引](../tests/REGRESSIONS.md)。[首批架构交接](ARCHITECTURE_WAVE1.md) 是 #14 的历史决策和固定复验证据，不是另一个现行实现入口。

## 职责及数据身份

Android WebView 与 Web 预览使用同一个本机 HTTP 服务和 SQLite 业务实现。真实调用链见 README「从运行入口定位改动」。业务类按 GatewayBusiness → TrackedBusiness → ActionBusiness → Business → Service 继承；修改公共规则优先检查共享 _direct，而不是给每个入口加另一套写法。网关是模型提案的协调者，模型不能直接写数据库；用户明确的 UI 命令不需要 AI 审批。确定性校验、数据事实和回执由程序负责，语义和开放判断交给 AI。

| 数据职责 | 关键身份/设计理由 |
|---|---|
| 事项、阶段、行动 | items、可选 stages、actions。事项 ID 表示目标，action ID 表示可执行动作，不是排期位置；行动完成不自动证明事项达成。 |
| 编排 | day_plans、plan_units、plan_unit_actions、day_directions。单元可包含多行动，成员顺序独立；修改排期保留 action ID，必要时关闭旧单元并建立新单元。计划不是现实日程。 |
| 现实日程与个人认知 | calendar_events；personal_knowledge 及 knowledge_revisions。计划估计和现实发生不能混作事实；认知保留范围、版本、有效期和来源，个人方法通过 scope、method_key 定位，不等于通用 Skill。 |
| 输入与运行 | raw_inputs、ai_jobs、chat_context、chat_requests、chat_delivery、chat_approvals、command_receipts。原话、请求身份、尝试、投递和业务修改分别建模，不能仅由某个状态或显示文本推断其他事实。 |
| 历史与事实 | change_log、trace_edges、input_links、decision_log、execution_events、decision_feedback、knowledge_revisions、day_plan_snapshots。统一追溯而非强行同表；普通读取查当前状态，不需要重放历史。 |

当前正式数据库为 v0.10；运行时初始化会添加聊天、权限、等待反馈等扩展表。字段和触发器的事实查洁净 [种子库](../weibu-v0.10.sqlite) 的 sqlite_master/PRAGMA 与 [gateway.init_db](../modules/gateway.py)、[chat_queue.init_queue](../modules/chat_queue.py)。旧 Service 支持其他 schema 不代表正式 Gateway 接受它们；TrackedBusiness 要求 v10。不要把 historical/ 的旧类移植回正式链路。设计理由源自 [v1.1](总体设计与工程实现规范_v1.1.md) §2、4、8，实际定义见 [change_tracking](../modules/change_tracking.py) 的 TRACKED、TrackedBusiness。

## 写事务、不重复提交与溯源

- 用户命令在 BEGIN IMMEDIATE 内先查 opId 回执与规范化指纹，再查 expectedRevision，再执行共享业务校验，最后写版本及回执。相同 opId 相同请求返回重复确认及原提交版本（不保证原业务结果字段）；同 ID 不同指纹冲突；新命令遇旧版本冲突。丢响应应查询 /api/command-status 并回读，不盲目换 ID 或覆写数据库。回执中的版本是当时提交版本，不保证仍是当前版本。
- app_state.revision 是业务乐观锁，不是所有运行记录的流水号。普通异步入队不推进业务 revision（否则后一条原话会无意义地淘汰前一条在途提案）；旧同步录入推进版本并留 captureContext 回执。成功的聊天处理（含无业务命令的回复）会推进版本；待批暂存不推进。权限实际改变推进版本。不要把任意新增日志行都视为业务修改。
- TrackedBusiness.operation 提供可信 actor、命令、引用；tx 使用连接 UDF wb_context、wb_delta 让 SQLite 触发器记录业务字段差异。业务写、journal、真实回执、版本和显式 trace 关联同事务；有跟踪变更时 _finish_trace 要求版本恰好推进一次。普通编辑不重复写 edited 执行事件，完成/撤销仍由 execution_events 表达。没有业务变更的运行事务无需强造 journal。新增被跟踪字段须同时核对 TRACKED、种子触发器、历史重建；触发器不是抵御任意文件访问者的安全机制。
- 因果关联以实际 ID 为准，不用时间相近猜测。版本还原只限可证实的跟踪起点之后；新对象创建前应返回 exists=false，而不是将当前值投影到过去。旧知识快照等兼容重复暂留，不因精简文档就删库或改 schema。

源码：[Service.tx/command](../modules/service.py)、[Business.command](../modules/business.py)、[ActionBusiness.command](../modules/personalized.py)、[TrackedBusiness.operation/tx/_finish_trace](../modules/change_tracking.py)、[Handler.do_GET/do_POST](../server.py)、[save_input/commit_proposal/set_permissions](../modules/gateway.py)。复验：[test_engineering_contracts](../tests/test_engineering_contracts.py) 的触发器与创建前历史；[test_approval_rc2](../tests/test_approval_rc2.py) 的整批回滚；[丢响应浏览器案例](../tests/browser_lost_response_rc2.py)、[对抗恢复](../tests/test_adversarial_recovery.py)。

## 行动、计划与推进：易破坏的存储不变量

- 排期通过 assign/return_unit/remove_pending/reorderPlan：只分配 active 事项的 pending 行动，不能同时有两个活跃成员关系；每日上限是 8 个 scheduled/completed **单元**，不是 8 个 action；保底单元构成连续前缀。AI 有明确容量时不得使已知预计量超限；未知时长保持 null，不补造时长；用户手动与 AI 保护边界不同。
- 完成由用户命令写真实执行事件；单元全员完成才关闭。撤销引用被反转的原完成事件；已关闭单元保留其身份与历史，必要时生成新单元并连接旧单元；已确认结束的事项在撤销其完成时恢复 active。删除/替换只处理允许的未完成记录，不能伪造完成或销毁部分完成的单元。return_unit 允许过去日期的部分完成单元按既有修复规则退回待安排；当前/未来部分完成单元需显式修复。AI 不可移动/替换受保护 core 单元，reorderPlan 也锁定完成/部分完成的单元位置及保底位。
- 等待反馈是 item_waits 中的依据指纹，不是 job 状态。advancement_basis 以事项、非删除行动、完成/撤销事件和有效方法版本为基础；无关业务 revision 变化不应解除等待。next_decisions 是候选，不是自动任务。新增个人方法关联校验真实 ID、版本、范围；decision_method_uses 记录模型**声明**采用，不证明真实模型实际采用。当前 _audit_ids[-1] 关联依赖拆解审计顺序，显式决策身份拆分 W1 尚未实施。

源码：[Business._direct](../modules/business.py)、[ActionBusiness.assign/return_unit/remove_pending/_direct](../modules/personalized.py)、[advancement_basis/next_decisions/commit_proposal](../modules/gateway.py)。复验：[test_rc8_business](../tests/test_rc8_business.py)、[test_rc5_progress_growth](../tests/test_rc5_progress_growth.py) 的推进、等待、撤销、容量、方法范围；[test_rc3_history_methods](../tests/test_rc3_history_methods.py) 的历史和作用域。业务展示细节由产品契约决定，不在技术文档复制。

## 架构演进边界

#14 已实现 T1/T2/R1/R2/F1；未实现 F2（订阅）、L1（宿主前台机会/后台调度）、W1/W2（写侧拆分）。不把旧研究候选当成现行设计；不因某个模块大就重构全部链路。若需回退，先停止领取、保留库/配置/回执，按依赖逆序 R2→R1→T2→T1；F1 可单独恢复同版模板及消费者。具体历史提交、兼容反例、固定树与验收记录查 [ARCHITECTURE_WAVE1](ARCHITECTURE_WAVE1.md) 的「已整合范围」「合并验收记录」「回退与后续」。原专项已纳入整合，不重复合并。
