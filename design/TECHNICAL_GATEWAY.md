# 技术契约｜模型权限、提案及自省

取证：`35b8d4908abf94aa406648639d93a82654a3c17f`；查实现先核对当前工作树。任务定位：[TECHNICAL_TASKS](TECHNICAL_TASKS.md)。可直读相关单元。

## AUTH

**权限、提案与审批**

本机接口和模型工具是两条独立授权链。服务监听 127.0.0.1；页面 session 与 API X-Weibu-Session 校验、POST 同源 Origin（允许非浏览器无 Origin）、JSON 类型/大小/对象校验；不在请求日志中泄露 token、prompt、key。模型接口要求 HTTPS、禁止重定向，配置读取不返回密钥；probe 只发送固定合成标记和单一测试工具，不接触业务。它验证基础工具调用格式，不证明实际模型业务能力。此边界不是多用户认证、模型可读数据的细粒度隐私隔离或设备文件加密。

- 手动 DIRECT 与模型 WRITE 列表独立；不能从其中之一生成另一张。新增动词必须同步检查业务入口、模型 schema/说明、权限分组与测试，敏感最低确认不被 auto 覆盖。日程/知识只允许 confirm/deny；其他组可 auto/confirm/deny；删除、替换、结束/重开等 CONFIRM_REQUIRED 保留确认底线。损坏权限记录降为 deny；权限只限制模型业务写入，不限制用户手动操作。
- apply_changes 是结构化提案而非写权限；最终提交必须独占工具调用，普通自然语言回复以空 commands 持久化。commit_proposal 事务复核 stored scene（调用方漏传 read_only 也不能给复盘写权限）、所有命令、当前策略、证据 ID 和别名。任一 deny 拒绝整批业务写并保存真实无修改回复；普通校验失败整笔回滚并按尝试结算。模型不能伪造用户挂起来源或以自称 user_stated 绕开确认。别名先预留所有名称及派生槽位，不能覆盖真实事项/行动 ID、已有别名；保存旧审批再次检查。旧 apply_capture/apply_action_job 拒绝 chat_context 标识的聊天 job，即使租约有效；正常旧非聊天录入仍可用。
- 含需确认命令的整批提案保存 preview/proposal/base_revision，释放租约、不执行命令。用户确认只传审批 ID、决定和版本，不传替代 payload；接受必须基于保存的提案、当前匹配 revision、当前权限和业务校验。重复接受已 applied 的审批返回回执，不再次执行。拒绝保留历史。
- **时间例外：** 普通聊天模型生成中的提案/写入必须通过本次 ReadWindow 校验（见 [读取一致性](TECHNICAL_READS.md#snapshot)）；已经合法保存待批的提案可以跨午夜/方法到期，由用户明确确认，仍受当前版本、权限及业务校验。不是复用已释放的租约；没有单独的审批 TTL。若要改成过期自动重算，须先确认产品行为。

定位：[server.Handler](../server.py)、[gateway.WRITE/CONFIRM_REQUIRED/PERMISSION_GROUPS/commit_proposal/resolve_approval/Model](../modules/gateway.py)、[proposal_aliases](../modules/proposal_aliases.py)、[change_tracking._require_legacy_job](../modules/change_tracking.py)。复验：[test_engineering_contracts](../tests/test_engineering_contracts.py)、[test_runtime_boundaries](../tests/test_runtime_boundaries.py)（含 Python -O）、[test_chat_writer_boundary](../tests/test_chat_writer_boundary.py)、[test_proposal_aliases](../tests/test_proposal_aliases.py)、[test_permissions_rc6](../tests/test_permissions_rc6.py)、[test_approval_rc2](../tests/test_approval_rc2.py)、[test_read_consistency](../tests/test_read_consistency.py) 的 pending approval after expiry。独立审查已复现时间例外，出处 [ARCHITECTURE_WAVE1](ARCHITECTURE_WAVE1.md)「两个兼容边界」。

调整结算或重领时查 [ATTEMPT](TECHNICAL_CHAT.md#attempt) 与 [JOB](TECHNICAL_CHAT.md#job)；新增业务动词涉及持久化时查 [TX](TECHNICAL_ARCHITECTURE.md#tx)。

## REFLECTION

**自省是程序选择的特殊只读回合**

collaborationReflection 使用 ReflectionSkill 的专属证据/结束工具而非普通 TOOLS；原始 captured_at 固定七天证据窗口，要求各类别首屏后才结束，分页、截断及轮数限制见实现。它可提出改进建议，但只保存回复，不直接改个人认知/通用 Skill。后续实际调整走普通用户确认流程。Reflections 复用现有队列和租约、未完成任务优先复用；手动触发可重置合格自省重试，周期触发受上次成功与重试间隔限制。程序活着才有调度机会。

定位：[reflection.Reflections](../modules/reflection.py)、[reflection_skill.ReflectionSkill](../modules/reflection_skill.py)、[应用 Skill 四原则](../modules/SKILL_ARCHITECTURE.md)。复验：[test_reflection_skill](../tests/test_reflection_skill.py)、[browser_reflection_rc8](../tests/browser_reflection_rc8.py)。自省使用专属固定证据时间范围，不使用普通聊天的 ReadWindow，也不等于全回合持有一个数据库快照。

改变调度或重试时查 [JOB](TECHNICAL_CHAT.md#job) 与 [ATTEMPT](TECHNICAL_CHAT.md#attempt)；调整历史查询时查 [HISTORY](TECHNICAL_ACTION_HISTORY.md#history)。
