# 技术契约｜读一致性、前端与交付组装

取证版本见 [技术契约入口](TECHNICAL_ARCHITECTURE.md)。

## 共享计划事实，不共享全部投影（R1）

read_week 是单一周事实读取器；调用方决定日期范围与事务。UI 的 state/projection 使用 extended=True（近七天以外还保留过去待处理及未来已安排/完成单元）；intake/plan 模型使用 extended=False（业务日开始连续七天）。方向及日程切片都只取该七天。保底连续前缀、单元成员顺序、跨日事件按用户时区裁剪来自同一函数；UI 不应为了与模型统一而丢远期或逾期，模型也不应调用完整 UI 投影或无条件读取全部历史。规划 candidates 另有 ready、active、overdueUnits 与截断标识。

planning_facts 独立提供真实区间及每日汇总：现实日程重叠按时间并集，明确区分确认与含暂定的占用；行动预计量未知单独计数，容量未配置保留 null，不由 24 小时减日程推断。个人方法按有效作用域检索，首轮字面候选只辅助判断，不能当语义确定；通用规则与方法分开。需要扩大读取时通过定向工具，而非扩大整页默认上下文。

定位：[week_reads.read_week](../modules/week_reads.py)、[Business.state](../modules/business.py)、[ActionBusiness.planning_candidates/methods_for_scope](../modules/personalized.py)、[GatewayBusiness._context_for/planning_facts/relevant_methods](../modules/gateway.py)。复验：[test_week_reads_r1](../tests/test_week_reads_r1.py) 六类库三种投影、页面投影抛错不影响模型；[test_rc3_history_methods](../tests/test_rc3_history_methods.py) 的重叠日程与未知估计、方法范围。

## 同一尝试的时间窗口，不是网络长事务（R2）

- 普通聊天的 capture_initial_frame 用同一连接短读快照组装规则、引用对象及其 revision、intake candidates/周事实、适用方法、关联推进、近期对话和权限。外层事务拥有者负责结束；read_snapshot 若发现已有事务只复用，不能提交或回滚调用方。独立 query/context 工具各自短读；Review 使用单独只读连接与事务。不承诺所有工具读取同一个 SQLite 快照。
- ReadWindow 固定 stamp、业务日、时区及所有 active 知识最早的下一生效/到期边界（不暴露无关作用域内容）。因为工具可再问任意有效作用域，只追踪首轮出现的方法会漏判；代价是无关作用域跨界也会重新取证。时间过滤和边界沿用 SQLite julianday 语义。业务 revision 没变也可能因当地午夜、时区改变、方法生效/到期或时间倒退失效。
- 普通聊天网络期间不持数据库事务；每次发出模型请求之前检查当前尝试、revision、窗口，最终 commit_proposal 写事务再检查，失效则拒绝后续发送/写入，按原入口重取证。短读可以整体较旧，但不能在同一帧中把行动既列待排又列已排。跨轮读取期间写入允许完成；不能声称预检查和外部网络发送原子，最终写校验仍必要。已合法保存待批提案的用户审批走独立规则，详见 [聊天与网关](TECHNICAL_CHAT.md)。

定位：[read_snapshot.read_snapshot/ReadWindow](../modules/read_snapshot.py)、[gateway.capture_initial_frame/execute_claimed_chat](../modules/gateway.py)、[Review.snapshot](../modules/review.py)。复验：[test_read_consistency](../tests/test_read_consistency.py) 的事务归属、WAL/DELETE 双连接、首帧、下一轮、方法到期、午夜/时区。故障注入应在 candidates 查询后让写方安排同一 action；WAL 允许写方提交，DELETE 只等写方到达 COMMIT，不持读锁等待写方成功，否则制造死锁。差分时用同一批合成库、固定日期、同完整排序 JSON，分别核对当前工作目录、SHA/树，不以新目录参数代替实际检出。

## 历史检索与生长投影

Review 只读连接按时间、事项、事件和 trace 定向读取，有范围、深度、数量、缺失标记；通过网关限制非本轮未成功聊天原话可见性。calendar_history 按现实日程区间查已提交的旧状态（不是日志发生日期），同一事务内中间值不当作历史事实；缺跟踪起点或超扫描限时显式报告缺失。计划及日程不是出席/完成的证据。

project_growth 与 UI 状态共用快照。过往日期的单元集合及成员由 journal 在当地次日午夜前的事实重建，有效完成事件须早于 cutoff 且未被撤销；跨日补做不补造昨天完成，后续撤销可修正历史。缺少可验证的创建/成员/历史覆盖时抑制该日期并报告 unknownDates，不按零活跃合并到连续记录。今日可用当前单元事实。成长/成就由计算投影，不另存主观进度事实。

定位：[Review.input_filter/calendar_history/period/history_at/finish](../modules/review.py)、[growth.project_growth/evaluate](../modules/growth.py)、[Business.state](../modules/business.py)。复验：[test_rc3_history_methods](../tests/test_rc3_history_methods.py)（移出旧区间、同事务中间状态），[test_rc5_progress_growth](../tests/test_rc5_progress_growth.py)（午夜、撤销、逾期及重启、阈值）。长周期读性能、历史缺失修复与真机写等待不能从空库测试推断。

## 前端、回执与单一组装（F1）

- UI 的权威数据为 /api/state 的 projection，经 frontend/index.html 的 projectBusiness/applyBusiness 映射。真实业务模式使用服务数据，不能将演示/本地状态回写成事实；优先尊重 readyActionIds/overdueActions/nextDecisions 等权威字段。未知时长可清空为 null；不因旧桥接字段兼容而造时间。refreshBusiness 用读取 epoch 阻止迟到刷新覆盖较新状态，commandBusiness 以 opId、expectedRevision 提交，丢回执走 command-status；见 [写事务](TECHNICAL_ARCHITECTURE.md#写事务不重复提交与溯源)。
- 聊天 JS 的 outbox 仅为本地环回失败的持久化缓冲，服务保存后才移除；Android 使用私有 WeibuPendingChat（SharedPreferences，不随随机端口改变），浏览器 localStorage 回退。请求 ID 防重；未读是 jobId/replyVersion 对应的实际可见回执，不靠页面打开就全部清除。输入限制按 Unicode 码点，超限保留草稿，不能把下一条消息堵死。普通业务投影与发件箱/历史刷新是不同职责，F2 尚未统一订阅。
- 修改源码从 frontend/index.html、modules/chat_queue_ui.js 或 modules/*.py/server.py 入手，不直接维护 android 镜像。render_source 只读模板；render_page 在唯一 </body> 前注入一次队列脚本；缺源码、模板闭合标记不合法或已嵌入同一脚本均失败。Web 服务调用 render_page，显式 html_path（Android）已经预制，服务最后注入 session，不二次组装。无队列旧桥接测试刻意使用 render_source，不能用其代替正式队列验收。
- prepare_android.py 从唯一映射生成受控 Python/HTML/洁净 seed/channel；--check 只读字节核对，发现额外 .py 时报告而不擅删。MainActivity 初始化时只在数据库不存在才复制 seed，页面/版本通道每次覆盖资产；这解释为何不应通过重置用户数据库解决 UI 问题。WebView 仅本机同端口导航，外部用户手势 HTTPS 交外部浏览器。实际 Android 构建、覆盖升级保留、后台/前台机会仍需真机验收。

定位：[frontend/index.html](../frontend/index.html) 的 projectBusiness/refreshBusiness/commandBusiness、[chat_queue_ui.js](../modules/chat_queue_ui.js)、[page_assets](../modules/page_assets.py)、[prepare_android](../prepare_android.py)、[MainActivity](../android/app/src/main/java/com/weibu/local/MainActivity.java)。复验：[test_page_assets](../tests/test_page_assets.py)（模板或脚本漂移、缺失、HTTP 与资产一致）、[test_android_mirror](../tests/test_android_mirror.py)、[browser_projection_rc2](../tests/browser_projection_rc2.py)（旧桥接字段、时长）、[browser_chat_queue](../tests/browser_chat_queue.py)、[browser_lost_response_rc2](../tests/browser_lost_response_rc2.py)。历史反例：状态单测绿但旧页面因 input 改 text 丢原话，[ceb68a0](https://github.com/yq-momo/weibu-android/commit/ceb68a098eb939de2f409560e19a3bf4fde7c5ed) 恢复字段。因此 HTTP 消费契约与真实旧消费端需成对验证。

## 证据与变更方式

固定历史验收、整合只在线上修复的行为见 [ARCHITECTURE_WAVE1](ARCHITECTURE_WAVE1.md)「合并验收记录」「给开发 Harness 的反馈」。#14 的整合、模拟合并、实际合并树一致才允许继承该批证据；当前主线有独立 [weibu-quality 运行](https://github.com/yq-momo/weibu-android/actions/runs/48793678881)（35b8d49，已核对 16 步通过）。它证明对应 SHA 的自动化环境，不是本知识候选的 CI 结果，更不证明真机或真实供应商模型。

跨专项重叠网关、模板和镜像时，由整合者接入共同调用点，最后统一生成资产、检验树。按 [DEV_PREVIEW](DEV_PREVIEW.md) 与 [REGRESSIONS](../tests/REGRESSIONS.md) 从同一干净候选复验。发现问题保留最小复现、实际输入/断言、环境与版本；不要把无法复现的旧失败当当前缺陷，也不降低断言来换绿色。
