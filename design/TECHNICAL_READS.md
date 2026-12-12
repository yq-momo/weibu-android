# 技术契约｜周事实与一致性读取

取证：`35b8d4908abf94aa406648639d93a82654a3c17f`；查实现先核对当前工作树。任务定位：[TECHNICAL_TASKS](TECHNICAL_TASKS.md)。可直读相关单元。

## WEEK

**共享计划事实，不共享全部投影（R1）**

read_week 是单一周事实读取器；调用方决定日期范围与事务。UI 的 state/projection 使用 extended=True（近七天以外还保留过去待处理及未来已安排/完成单元）；intake/plan 模型使用 extended=False（业务日开始连续七天）。方向及日程切片都只取该七天。保底连续前缀、单元成员顺序、跨日事件按用户时区裁剪来自同一函数；UI 不应为了与模型统一而丢远期或逾期，模型也不应调用完整 UI 投影或无条件读取全部历史。规划 candidates 另有 ready、active、overdueUnits 与截断标识。

planning_facts 独立提供真实区间及每日汇总：现实日程重叠按时间并集，明确区分确认与含暂定的占用；行动预计量未知单独计数，容量未配置保留 null，不由 24 小时减日程推断。个人方法按有效作用域检索，首轮字面候选只辅助判断，不能当语义确定；通用规则与方法分开。需要扩大读取时通过定向工具，而非扩大整页默认上下文。

定位：[week_reads.read_week](../modules/week_reads.py)、[Business.state](../modules/business.py)、[ActionBusiness.planning_candidates/methods_for_scope](../modules/personalized.py)、[GatewayBusiness._context_for/planning_facts/relevant_methods](../modules/gateway.py)。复验：[test_week_reads_r1](../tests/test_week_reads_r1.py) 六类库三种投影、页面投影抛错不影响模型；[test_rc3_history_methods](../tests/test_rc3_history_methods.py) 的重叠日程与未知估计、方法范围。

改变排期写入而非查询时查 [ACTION](TECHNICAL_ACTION_HISTORY.md#action)；改变投影消费者时查 [PAGE](TECHNICAL_PAGE.md#page)。

## SNAPSHOT

**同一尝试的时间窗口，不是网络长事务（R2）**

- 普通聊天的 capture_initial_frame 用同一连接短读快照组装规则、引用对象及其 revision、intake candidates/周事实、适用方法、关联推进、近期对话和权限。外层事务拥有者负责结束；read_snapshot 若发现已有事务只复用，不能提交或回滚调用方。独立 query/context 工具各自短读；Review 使用单独只读连接与事务。不承诺所有工具读取同一个 SQLite 快照。
- ReadWindow 固定 stamp、业务日、时区及所有 active 知识最早的下一生效/到期边界（不暴露无关作用域内容）。因为工具可再问任意有效作用域，只追踪首轮出现的方法会漏判；代价是无关作用域跨界也会重新取证。时间过滤和边界沿用 SQLite julianday 语义。业务 revision 没变也可能因当地午夜、时区改变、方法生效/到期或时间倒退失效。
- 普通聊天网络期间不持数据库事务；每次发出模型请求之前检查当前尝试、revision、窗口，最终 commit_proposal 写事务再检查，失效则拒绝后续发送/写入，按原入口重取证。短读可以整体较旧，但不能在同一帧中把行动既列待排又列已排。跨轮读取期间写入允许完成；不能声称预检查和外部网络发送原子，最终写校验仍必要。已合法保存待批提案的用户审批走独立规则，详见 [网关与审批](TECHNICAL_GATEWAY.md#auth)。

定位：[read_snapshot.read_snapshot/ReadWindow](../modules/read_snapshot.py)、[gateway.capture_initial_frame/execute_claimed_chat](../modules/gateway.py)、[Review.snapshot](../modules/review.py)。复验：[test_read_consistency](../tests/test_read_consistency.py) 的事务归属、WAL/DELETE 双连接、首帧、下一轮、方法到期、午夜/时区。故障注入应在 candidates 查询后让写方安排同一 action；WAL 允许写方提交，DELETE 只等写方到达 COMMIT，不持读锁等待写方成功，否则制造死锁。差分时用同一批合成库、固定日期、同完整排序 JSON，分别核对当前工作目录、SHA/树，不以新目录参数代替实际检出。

改变尝试校验与失败恢复时查 [ATTEMPT](TECHNICAL_CHAT.md#attempt)。
