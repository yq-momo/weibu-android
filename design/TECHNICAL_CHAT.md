# 技术契约｜聊天、网关与并发

取证版本见 [技术契约入口](TECHNICAL_ARCHITECTURE.md)。此处解释为什么同一 job 的不同处理阶段不能混同。

## 原话与执行资格（T1）

发送先持久化发件箱，再由 /api/chat-submit 事务保存 raw_inputs、ai_jobs、chat_context、chat_requests 和 chat_delivery；稳定 requestId 对应 text/refs/context/conversation 指纹，重投同一请求返回原 job。取消本地待发副本使用墓碑，服务恢复后入库为已取消；若丢响应且原任务已开始，不能宣称取消。业务 revision 规则见入口「写事务」。产品反馈明确入口独立分流，不生成 AI 行动任务。

把 job 状态解释为三个不同判断，而不是一个「pending」布尔值：
- active：running 且租约有效，截止时刻恰好到达就失效。可恢复：queued/retry 或具备租约身份但已过期的 running，且不含 approval marker/记录。审批待批须 retry + approval_required + pending 审批记录；异常孤立 marker/审批不能转成执行资格。
- 自动领取另受 delivery 来源、队首、退避、错误阻断约束；队首在写事务内重核，不能跳过阻断或延迟的普通消息。自省排在普通消息之后；自省 processing 错误可延迟重试，而非普通消息的阻断策略。运行中有效租约不能取消；拒绝待批与普通取消不同，拒绝在历史中可见。pending 列表仍返回旧消费者需要的 input 字段。
- **兼容例外：** 旧版启动可能给同步消息补过 chat_delivery。只要存在匹配的 MANUAL_RECEIPT（requestId 与 opId、job/input 对应、captureContext、actor=user、指纹相符），即保留投递历史但排除自动队首；经 /api/chat-jobs 显式重试时在领取事务再验来源。成功/待批或失败结算原子清掉旧错误，手动失败不安装新的自动阻断。不匹配/无回执则保持队列规则，真正的队列不能手动绕过 FIFO；当前队列 UI 未新增手动重试按钮。
- 单进程服务通过数据库文件锁排他；获取锁后 init_queue 才恢复遗留 running 聊天，保留已处理和手动来源。进程终止不保证模型继续执行或找回云端回复；只保证本地已持久化事实。

定位：[chat_state.interpret/owns_attempt/queue_wait](../modules/chat_state.py)、[chat_queue.init_queue/delivery_head/_claim_head](../modules/chat_queue.py)、[gateway.save_input/MANUAL_RECEIPT/check_manual_retry/process_chat_job](../modules/gateway.py)、[server.lock_database](../server.py)。复验：[test_chat_state](../tests/test_chat_state.py) 的 migrated manual、fingerprint、HTTP retry；[test_adversarial_recovery](../tests/test_adversarial_recovery.py)、[adversarial_crash](../tests/adversarial_crash.py)。历史 RC8 曾替代普通队列手动重试；#14 独立审查复现旧补录问题，修复 [91637d0](https://github.com/yq-momo/weibu-android/commit/91637d0e7199d68d94c18fe8f6f10d096383cb50)、[9e14ec8](https://github.com/yq-momo/weibu-android/commit/9e14ec83503566884ab826ce48cc7ab897c33b06)。不要仅根据「有 delivery 行」断定来源。

## 尝试归属与配置换代（T2）

领取在 BEGIN IMMEDIATE 中分配 attempt、lease_token、lease_until、base_revision。网络在事务和配置锁外。模型回合发出前与最终提交前检查身份、时限、业务版本等；写入时还查当前权限。失败必须先回滚，再由仍持有有效尝试的执行者在单一事务内登记失败、退避、清租约和 delivery 错误；不能仅按 jobId 补写。成功/待批和清旧错同事务，清错异常整笔回滚。

配置锁总在数据库写事务之前：发布与工作线程领取/错误结算遵循同一顺序。bind_model 捕获 generation；首次发送资格在配置锁内判断。每次成功重存（包括同值、A→B→A）产生新一代。若 A 尚未取得首发资格即换为 B，则不接触 A；已取得资格的 A 可在锁外继续工具对话，不能承诺撤销已经发送的请求。A 迟到的传输/模型错误不应在新一代 B 安装阻断；A 迟到成功仍可在租约、revision、时间窗口与权限有效时提交一次。业务冲突不能因换代一概忽略。

配置文件 os.replace 与 SQLite 清错无法跨介质原子提交。文件替换前失败保留原模型；替换后清错失败停止新领取、config_error=true，同值重新保存可修复。generation 为进程内身份；重启后不能猜测旧认证错误属于哪一代，保留重存恢复路径；断电跨介质恢复未验证。

定位：[service.claim_in_tx](../modules/service.py)、[gateway.execute_claimed_chat/commit_proposal/retry_attempt](../modules/gateway.py)、[chat_queue.step/_retry](../modules/chat_queue.py)、[server.bind_model/publish_config](../server.py)。复验：[test_model_switch](../tests/test_model_switch.py)（首次发送前、A→B→A、迟到成功/失败、工具回合、权限变更）；[test_attempt_settlement](../tests/test_attempt_settlement.py)（旧尝试不得覆盖新错误、清错失败回滚、替换前后故障）。#14 的首发遗漏由 [f56d127](https://github.com/yq-momo/weibu-android/commit/f56d12700721fd710c8362dbef8bb6c576a3c409) 修复；测试换代顺序不能只测 A 先失败再保存 B，要控制双方事件顺序并检查实际调用次数及终态。

## 权限、提案与审批

本机接口和模型工具是两条独立授权链。服务监听 127.0.0.1；页面 session 与 API X-Weibu-Session 校验、POST 同源 Origin（允许非浏览器无 Origin）、JSON 类型/大小/对象校验；不在请求日志中泄露 token、prompt、key。模型接口要求 HTTPS、禁止重定向，配置读取不返回密钥；probe 只发送固定合成标记和单一测试工具，不接触业务。它验证基础工具调用格式，不证明实际模型业务能力。此边界不是多用户认证、模型可读数据的细粒度隐私隔离或设备文件加密。

- 手动 DIRECT 与模型 WRITE 列表独立；不能从其中之一生成另一张。新增动词必须同步检查业务入口、模型 schema/说明、权限分组与测试，敏感最低确认不被 auto 覆盖。日程/知识只允许 confirm/deny；其他组可 auto/confirm/deny；删除、替换、结束/重开等 CONFIRM_REQUIRED 保留确认底线。损坏权限记录降为 deny；权限只限制模型业务写入，不限制用户手动操作。
- apply_changes 是结构化提案而非写权限；最终提交必须独占工具调用，普通自然语言回复以空 commands 持久化。commit_proposal 事务复核 stored scene（调用方漏传 read_only 也不能给复盘写权限）、所有命令、当前策略、证据 ID 和别名。任一 deny 拒绝整批业务写并保存真实无修改回复；普通校验失败整笔回滚并按尝试结算。模型不能伪造用户挂起来源或以自称 user_stated 绕开确认。别名先预留所有名称及派生槽位，不能覆盖真实事项/行动 ID、已有别名；保存旧审批再次检查。旧 apply_capture/apply_action_job 拒绝 chat_context 标识的聊天 job，即使租约有效；正常旧非聊天录入仍可用。
- 含需确认命令的整批提案保存 preview/proposal/base_revision，释放租约、不执行命令。用户确认只传审批 ID、决定和版本，不传替代 payload；接受必须基于保存的提案、当前匹配 revision、当前权限和业务校验。重复接受已 applied 的审批返回回执，不再次执行。拒绝保留历史。
- **时间例外：** 普通聊天模型生成中的提案/写入必须通过本次 ReadWindow 校验（见 [读取与组装](TECHNICAL_READS_UI.md)）；已经合法保存待批的提案可以跨午夜/方法到期，由用户明确确认，仍受当前版本、权限及业务校验。不是复用已释放的租约；没有单独的审批 TTL。若要改成过期自动重算，须先确认产品行为。

定位：[server.Handler](../server.py)、[gateway.WRITE/CONFIRM_REQUIRED/PERMISSION_GROUPS/commit_proposal/resolve_approval/Model](../modules/gateway.py)、[proposal_aliases](../modules/proposal_aliases.py)、[change_tracking._require_legacy_job](../modules/change_tracking.py)。复验：[test_engineering_contracts](../tests/test_engineering_contracts.py)、[test_runtime_boundaries](../tests/test_runtime_boundaries.py)（含 Python -O）、[test_chat_writer_boundary](../tests/test_chat_writer_boundary.py)、[test_proposal_aliases](../tests/test_proposal_aliases.py)、[test_permissions_rc6](../tests/test_permissions_rc6.py)、[test_approval_rc2](../tests/test_approval_rc2.py)、[test_read_consistency](../tests/test_read_consistency.py) 的 pending approval after expiry。独立审查已复现时间例外，出处 [ARCHITECTURE_WAVE1](ARCHITECTURE_WAVE1.md)「两个兼容边界」。

## 自省是程序选择的特殊只读回合

collaborationReflection 使用 ReflectionSkill 的专属证据/结束工具而非普通 TOOLS；原始 captured_at 固定七天证据窗口，要求各类别首屏后才结束，分页、截断及轮数限制见实现。它可提出改进建议，但只保存回复，不直接改个人认知/通用 Skill。后续实际调整走普通用户确认流程。Reflections 复用现有队列和租约、未完成任务优先复用；手动触发可重置合格自省重试，周期触发受上次成功与重试间隔限制。程序活着才有调度机会。

定位：[reflection.Reflections](../modules/reflection.py)、[reflection_skill.ReflectionSkill](../modules/reflection_skill.py)、[应用 Skill 四原则](../modules/SKILL_ARCHITECTURE.md)。复验：[test_reflection_skill](../tests/test_reflection_skill.py)、[browser_reflection_rc8](../tests/browser_reflection_rc8.py)。自省使用专属固定证据时间范围，不使用普通聊天的 ReadWindow，也不等于全回合持有一个数据库快照。
