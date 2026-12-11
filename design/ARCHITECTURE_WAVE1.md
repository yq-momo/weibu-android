# 微步首批架构重构交接

[PR #14](https://github.com/yq-momo/weibu-android/pull/14) 已获用户批准，于 2026-12-11 合入 `main`。首批架构的合并提交为 [e0cae7d](https://github.com/yq-momo/weibu-android/commit/e0cae7d36d1dd476d404e1fb2107be47a4ae088a)。这是核对历史的固定提交，后续开发从包含它的最新 `origin/main` 新建独立分支。

## 已整合范围

| 专项 | 当时的分支 | 已包含的分支头 |
|---|---|---|
| T1 任务状态与动作资格、T2 尝试身份与结算 | `refactor/attempt-settlement-1211` | [8014c8a](https://github.com/yq-momo/weibu-android/commit/8014c8a5836c9ddaeaa8a7a7d8a5a1e1d2495d34) |
| R1 共享计划事实 | `refactor/week-reads-1211` | [aaa0787](https://github.com/yq-momo/weibu-android/commit/aaa0787a9d1f75fdd1d1aa446eb9a5e9fc54a189) |
| R2 读取一致性与上下文保护 | `refactor/read-snapshot-1211` | [d37bbfb](https://github.com/yq-momo/weibu-android/commit/d37bbfb60b3a587a425fa1d539ead7b67cfabd99) |
| F1 前端统一组装 | `refactor/page-assembly-1211` | [5b43ac3](https://github.com/yq-momo/weibu-android/commit/5b43ac3b6e80808d489915ed23fdce66110646d9) |
| 五项整合与独立审查修复 | `integration/architecture-wave1-1211` | [9e14ec8](https://github.com/yq-momo/weibu-android/commit/9e14ec83503566884ab826ce48cc7ab897c33b06) |

以上提交均为合并提交的祖先。保留原分支供追溯，不再合入或逐条摘取。首次外发、历史投递和旧页面兼容修复有一部分只在整合线上。可用以下命令核对后续基线，祖先检查失败时先排查浅克隆或主线变化。

```sh
git fetch origin main
git merge-base --is-ancestor e0cae7d36d1dd476d404e1fb2107be47a4ae088a origin/main
git log -1 --oneline origin/main
```

## 合并验收记录

- 前一基线为 [PR #13](https://github.com/yq-momo/weibu-android/pull/13) 的 [352278c](https://github.com/yq-momo/weibu-android/commit/352278c7e77396d1043ed84fff3e32bb4d7daf40)。实际合并保留了 17 个提交，两个父提交依次为该基线和获批的 [9e14ec8](https://github.com/yq-momo/weibu-android/commit/9e14ec83503566884ab826ce48cc7ab897c33b06)。整合头、模拟合并提交 `08deaa2121c3887358b090bb11cb2675adf125d1` 与实际合并提交的树均为 `33a32625c18ea8affc03ff5c08f41d3925c05a6c`。
- [整合分支](https://github.com/yq-momo/weibu-android/actions/runs/48784960823)、[PR 模拟合并](https://github.com/yq-momo/weibu-android/actions/runs/48784969579) 和 [合并后主线](https://github.com/yq-momo/weibu-android/actions/runs/48791757017) 的 `weibu-quality` 均通过。已核对各次运行的 16 个步骤及证据上传。产物按工作流保留 3 天，过期后可按下文复跑。
- 在 [e0cae7d](https://github.com/yq-momo/weibu-android/commit/e0cae7d36d1dd476d404e1fb2107be47a4ae088a) 的干净检出上，本地 140 项单测通过，20 个受控 Android 镜像文件一致，19 组脚本退出码均为 0。包括 390×844 和 320×640 两组真实环回 HTTP、15 个浏览器脚本、11 个恢复场景及一次进程强杀。使用临时 SQLite 和合成记录。预览测试仍有 SQLite `ResourceWarning`。候选和旧基线出现过浏览器关闭时的 `TargetClosedError`，本次主线本地复跑未复现。
- 这次验收覆盖源码和 Web 行为。Android 编译、WebView 真机、启动恢复、写等待、覆盖升级与数据保留仍待验证。真实模型、配置文件替换与数据库清错之间断电的恢复也未验证。未操作正式签名或发布 APK。

## 修改入口

| 需要判断的事 | 权威入口 | 保留的边界 |
|---|---|---|
| T1 任务还能否恢复、是否待批、能否自动执行 | [chat_state.py](../modules/chat_state.py) 的 `interpret`、`queue_wait`、`owns_attempt`，配合 [gateway.py](../modules/gateway.py) 和 [chat_queue.py](../modules/chat_queue.py) | 可恢复的作业仍须遵守 FIFO、退避、配置与手动入口限制。租约到期时刻已失效。待批由用户接受或拒绝，拒绝记录和普通取消分别展示 |
| T2 谁可领取和结算 | [service.py](../modules/service.py) 的 `claim_in_tx`，队列的 `_claim_head`、`step`，网关的 `execute_claimed_chat`、`commit_proposal`、`retry_attempt` | 成功或待批与清错在同一事务。异常先回滚，然后仅由仍持有有效令牌和尝试号的一方登记失败、退避和释放。同步请求不会凭空增加投递行 |
| T2 哪代配置适用 | [server.py](../server.py) 的 `publish_config`、`bind_model` | 顺序固定为配置锁在前，数据库写事务在后。首发资格在配置锁内判定，网络调用在锁外。每次成功保存都换代，含同值重存 |
| R1 哪些计划事实应出现 | [week_reads.py](../modules/week_reads.py) 的 `read_week`，调用方决定范围 | 保底连续前缀、成员顺序、方向和跨日切片共用。UI 保留过往待处理与已排远期，模型只取业务日起七天。模型不再调用整页投影 |
| R2 上下文是否仍可用 | [read_snapshot.py](../modules/read_snapshot.py) 与网关的 `capture_initial_frame` | 首轮同连接读取，工具各自短读，嵌套不结束外部事务。时钟随尝试，数据库快照随读取。模型调用前与最终写事务内都要复核 |
| F1 页面从何生成 | [page_assets.py](../modules/page_assets.py) 与 [prepare_android.py](../prepare_android.py) | `render_source` 读取单一模板，`render_page` 加一次队列脚本。Android 消费预制页。服务最后注入会话。需要无队列模式的旧桥接测试刻意只读模板 |

## 关键时序和取舍

1. A 已在途时保存 B，旧 A 的认证失败不能阻塞 B。旧 A 返回成功仍按原租约、业务版本、存储场景和当前权限校验。已经开始的工具对话沿用 A。尚未获得首发资格就换代的请求放弃旧调用，仍按原入口恢复。切换并不承诺撤销已经取得发送资格的请求。
2. 没有模型时只在配置和队首均已重核后登记未配置。已存在的投递记录保留。启动补录、队首筛选、显式重试共用 `MANUAL_RECEIPT`。请求、输入、作业、用户回执和指纹相符时，原话只能走同步或手动入口。未能证明来源的历史记录仍沿用旧迁移逻辑。
3. 同步记录被恢复到手动路径后，可经兼容入口重试。队列失效冲突走原有退避并重新取证。人工确认仍使用保存的提案、版本和现行授权。自省的证据范围固定于原始时间，保留专用只读工具。历史 `Review` 使用自己的连接，不与首轮共用事务。
4. `ReadWindow` 固定业务日、时区和知识判断时间。知识工具可读取任意有效作用域，因此只取全部活跃知识最近的生效或到期边界，不把其它作用域内容加入提示。代价是无关作用域跨界也可能触发重取证。业务版本不变仍须检查日期、时区与边界。时间戳用既有 SQLite 日期比较语义。
5. 不改表、种子、配置格式、日志模式、界面布局或 Android 生命周期。配置文件替换与 SQLite 清错之间不能跨介质原子提交。运行中清错失败会停止新模型领取并提示重新保存。崩溃后不推断旧认证错误的归属，保留重存恢复路径。

## 独立审查提出的两个兼容边界

- 两名审查者用旧版补录的空 `chat_delivery` 行复现了自动发送。现在即使投递行存在，只要有匹配的同步回执，也保留投递记录、错误和历史，排除自动领取，不占用普通队首。`/api/chat-jobs` 兼容入口在领取事务内检查来源，允许显式重试。手动尝试结算时原子清除旧队列错误，失败由同步入口返回并保留可重试状态，不安装新的自动队列阻断。真正的队列消息仍不允许手动绕过 FIFO。没有可核实回执的历史行维持原有调度规则。当前队列版页面没有新增手动重试按钮。
- 模型必须在时间窗口内完成提案或写入。已经保存的待批提案可以跨过方法到期或午夜，在版本与权限仍允许时由用户显式确认。独立审查已复现此情形。现行行为不为旧提案新增有效期。若要改变这项语义，应先决定何时提示重算、旧审批如何处理，不能简单复用已释放的模型租约。

## 独立复验

从仓库根目录用 Python 3.13 运行，浏览器环境按 [开发与验收规范](DEV_PREVIEW.md) 准备。只用空种子副本、合成输入和受控模型。

```sh
python prepare_android.py --check
python -m unittest discover -s tests -v
python tests/browser_jobs_rc2.py
python tests/browser_projection_rc2.py
```

- [回归目录](../tests/REGRESSIONS.md) 列出各专项入口。PR 的 `weibu-quality` 另跑两个尺寸的真实 HTTP、RC8 专项、队列、断连及进程强杀。原生桥替身不能证明 Android 覆盖安装或真机后台行为。
- 验证配置时列出 A、B 的实际调用次数以及两条消息终态。只测先失败再保存会漏掉先保存再失败。旧尝试覆盖新错误、写入中途异常、换代前首次发送、同值保存、权限收紧都要独立断言。
- 验证读侧时用两连接在候选查询结束后让另一方排入同一行动。WAL 允许写方先完成，DELETE 只等写方到达 COMMIT。不要在持有 DELETE 读锁时等待写方提交成功。旧快照可以整体较早，但不能同时把同一行动列为待排和已排。
- 版本对照要在同一批合成数据库上分别启动基线和候选进程，对 `projection()`、`context_for('intake')`、`context_for('plan')` 的完整排序 JSON 做哈希对照，避免随机 ID 造成误报。查询行数与写锁等待应分开记录。

## 回退与后续

若出现越权、丢原话、重复执行、错误归属或镜像不一致，暂停交付。先停止领取、保留库和配置、核对在途任务及回执。按依赖逆序回退 R2、R1、T2、T1，F1 可单独恢复同版模板、准备器与消费者。重新生成 Android 镜像并复跑。不要直接修改任务状态、清库或把专项分支当成整合候选。

后续优先测真机写等待、启动恢复和升级保留。持续写入造成的反复重试、配置持久代际与跨进程恢复需另审。F2 前端状态订阅、L1 前台机会与后台调度、W1/W2 写侧拆分均未在本批实施。

## 给开发 Harness 的反馈

| 本轮证据 | 可复用的做法 |
|---|---|
| R1、R2、T2 都要接入网关，F1 与后端又共享 Android 镜像生成流程 | 各负责人在独立分支验证专项行为。指定一人接入重叠调用点，最后统一生成镜像、核对差异。交接列出仅在整合线修正的行为。 |
| 先保存 B 再收到 A 的失败，与 A 已绑定但尚未外发时保存 B，暴露了不同问题。后者由 [f56d127](https://github.com/yq-momo/weibu-android/commit/f56d12700721fd710c8362dbef8bb6c576a3c409) 修复 | 独立审查者改变事件顺序，用屏障控制外发和结算。记录两个模型各自的调用次数、两条消息终态和重启结果。见 [配置切换测试](../tests/test_model_switch.py)。 |
| 两名审查者用旧版补录行复现了手动消息自动发送。[91637d0](https://github.com/yq-momo/weibu-android/commit/91637d0e7199d68d94c18fe8f6f10d096383cb50) 修正来源判定，[9e14ec8](https://github.com/yq-momo/weibu-android/commit/9e14ec83503566884ab826ce48cc7ab897c33b06) 清除手动失败后残留的自动错误 | 同时构造有回执、缺回执、指纹不符的历史数据。检查启动、自动队首、显式重试和结算四处，并验证真正的队列仍不可绕过。独立复验应重放原反例。 |
| 状态测试通过时，旧页面仍因 `input` 被写为 `text` 无法显示原话。[ceb68a0](https://github.com/yq-momo/weibu-android/commit/ceb68a098eb939de2f409560e19a3bf4fde7c5ed) 恢复字段 | 将 [HTTP 字段断言](../tests/test_chat_state.py) 和 [旧版消费端](../tests/browser_jobs_rc2.py) 成对执行。遇到脚本与设计冲突，按有效契约逐项验证，如 [标题、完成标准及可选时长](../tests/browser_projection_rc2.py)。 |
| 对照脚本可在传入新目录后继续读取写死的旧树。当前 CI 也未运行全部旧桥接脚本 | 输出实际工作目录、提交与树，分别核对基线、候选、模拟合并与实际主线。记录每组触发事件、步骤、产物和未测项。分开标明静态建议、独立复现、修复后复验和用户授权。 |
