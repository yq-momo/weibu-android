# 技术契约｜数据职责与写入

取证：`35b8d4908abf94aa406648639d93a82654a3c17f`；查实现先核对当前工作树。任务定位：[TECHNICAL_TASKS](TECHNICAL_TASKS.md)。可直读相关单元。

## DATA

**职责及数据身份**

Android WebView 与 Web 预览使用同一个本机 HTTP 服务和 SQLite 业务实现。真实调用链见 [README](../README.md)「从运行入口定位改动」。业务类按 GatewayBusiness → TrackedBusiness → ActionBusiness → Business → Service 继承；修改公共规则优先检查共享 _direct，而不是给每个入口加另一套写法。网关是模型提案的协调者，模型不能直接写数据库；用户明确的 UI 命令不需要 AI 审批。确定性校验、数据事实和回执由程序负责，语义和开放判断交给 AI。

| 数据职责 | 关键身份/设计理由 |
|---|---|
| 事项、阶段、行动 | items、可选 stages、actions。事项 ID 表示目标，action ID 表示可执行动作，不是排期位置；行动完成不自动证明事项达成。 |
| 编排 | day_plans、plan_units、plan_unit_actions、day_directions。单元可包含多行动，成员顺序独立；修改排期保留 action ID，必要时关闭旧单元并建立新单元。计划不是现实日程。 |
| 现实日程与个人认知 | calendar_events；personal_knowledge 及 knowledge_revisions。计划估计和现实发生不能混作事实；认知保留范围、版本、有效期和来源，个人方法通过 scope、method_key 定位，不等于通用 Skill。 |
| 输入与运行 | raw_inputs、ai_jobs、chat_context、chat_requests、chat_delivery、chat_approvals、command_receipts。原话、请求身份、尝试、投递和业务修改分别建模，不能仅由某个状态或显示文本推断其他事实。 |
| 历史与事实 | change_log、trace_edges、input_links、decision_log、execution_events、decision_feedback、knowledge_revisions、day_plan_snapshots。统一追溯而非强行同表；普通读取查当前状态，不需要重放历史。 |

当前正式数据库为 v0.10；运行时初始化会添加聊天、权限、等待反馈等扩展表。字段和触发器的事实查洁净 [种子库](../weibu-v0.10.sqlite) 的 sqlite_master/PRAGMA 与 [gateway.init_db](../modules/gateway.py)、[chat_queue.init_queue](../modules/chat_queue.py)。旧 Service 支持其他 schema 不代表正式 Gateway 接受它们；TrackedBusiness 要求 v10。不要把 historical/ 的旧类移植回正式链路。设计理由源自 [v1.1](总体设计与工程实现规范_v1.1.md) §2、4、8，实际定义见 [change_tracking](../modules/change_tracking.py) 的 TRACKED、TrackedBusiness。

## TX

**写事务、不重复提交与溯源**

- 用户命令在 BEGIN IMMEDIATE 内先查 opId 回执与规范化指纹，再查 expectedRevision，再执行共享业务校验，最后写版本及回执。相同 opId 相同请求返回重复确认及原提交版本（不保证原业务结果字段）；同 ID 不同指纹冲突；新命令遇旧版本冲突。丢响应应查询 /api/command-status 并回读，不盲目换 ID 或覆写数据库。回执中的版本是当时提交版本，不保证仍是当前版本。
- app_state.revision 是业务乐观锁，不是所有运行记录的流水号。普通异步入队不推进业务 revision（否则后一条原话会无意义地淘汰前一条在途提案）；旧同步录入推进版本并留 captureContext 回执。成功的聊天处理（含无业务命令的回复）会推进版本；待批暂存不推进。权限实际改变推进版本。不要把任意新增日志行都视为业务修改。
- TrackedBusiness.operation 提供可信 actor、命令、引用；tx 使用连接 UDF wb_context、wb_delta 让 SQLite 触发器记录业务字段差异。业务写、journal、真实回执、版本和显式 trace 关联同事务；有跟踪变更时 _finish_trace 要求版本恰好推进一次。普通编辑不重复写 edited 执行事件，完成/撤销仍由 execution_events 表达。没有业务变更的运行事务无需强造 journal。新增被跟踪字段须同时核对 TRACKED、种子触发器、历史重建；触发器不是抵御任意文件访问者的安全机制。
- 因果关联以实际 ID 为准，不用时间相近猜测。版本还原只限可证实的跟踪起点之后；新对象创建前应返回 exists=false，而不是将当前值投影到过去。旧知识快照等兼容重复暂留，不因精简文档就删库或改 schema。

源码：[Service.tx/command](../modules/service.py)、[Business.command](../modules/business.py)、[ActionBusiness.command](../modules/personalized.py)、[TrackedBusiness.operation/tx/_finish_trace](../modules/change_tracking.py)、[Handler.do_GET/do_POST](../server.py)、[save_input/commit_proposal/set_permissions](../modules/gateway.py)。复验：[test_engineering_contracts](../tests/test_engineering_contracts.py) 的触发器与创建前历史；[test_approval_rc2](../tests/test_approval_rc2.py) 的整批回滚；[丢响应浏览器案例](../tests/browser_lost_response_rc2.py)、[对抗恢复](../tests/test_adversarial_recovery.py)。

涉及历史重建时查 [HISTORY](TECHNICAL_ACTION_HISTORY.md#history)；改变模型写入口时查 [AUTH](TECHNICAL_GATEWAY.md#auth)。
