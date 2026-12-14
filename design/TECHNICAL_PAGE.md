# 技术契约｜前端与 Android 组装

[任务定位](TECHNICAL_TASKS.md) · [交互规则](product/interaction.md) · [界面设计规范](../DESIGN.md) · [运行与验收](DEV_PREVIEW.md) · [回归案例](../tests/REGRESSIONS.md)

## PAGE

界面按操作定位。先看产品规则，再从表里选一个入口。只改排版时，通常只需看同名样式和视图。

| 想改什么 | 视图与事件 | 数据接口或回归 |
|---|---|---|
| 今日行动、单元进度和达标 | [today](../frontend/views/today.js)、[actions](../frontend/views/actions.js)、[样式](../frontend/styles/actions.css) | [projection](../frontend/core/projection.js) 负责从平台字段得到行动、单元和日期。[字段测试](../tests/browser_adaptive_actions_rc8.py) |
| 一天的顺序、事项进展 | [order](../frontend/ui/order.js)、[trail](../frontend/ui/trail.js)、[planning](../frontend/views/planning.js) | 前端只在同一区域的可移动位置间重排整组。服务 [personalized](../modules/personalized.py) 核验整日单元、锁定位置与基本目标单元数。未安排留下的序号空档需要保留。[顺序和事实](../tests/test_riverside.py) |
| 全局选择、引用与草稿 | [选择模式](../frontend/ui/selection.js)、[引用条](../frontend/ui/references.js)、[草稿](../frontend/chat/dialog.js) | 长按、键盘和对话内入口共用同一选择器。进展使用 `#journey`，导航和选择不随视图卸载。[真实触摸](../tests/browser_action_surface.py) |
| 调整目标与全局浏览 | [goal](../frontend/ui/goal.js)、[矩阵](../frontend/views/matrix.js)、[矩阵事件](../frontend/ui/matrix.js)、[规划事件](../frontend/ui/page-events.js) | 目标只改同一天从第一组起算的单元数，保留完整顺序。提交前复核原版本和单元，再核对写入结果。矩阵日期列固定在横向滚动区，列头跟随纵向视口。只合并同事项连续同文的方向。进入引用时自动展开叠放的行动。[成组、过期和十三列](../tests/browser_river_pages.py) |
| 行动入水、七天回看和一日笺 | [river](../frontend/views/river.js)、[letter](../frontend/views/letter.js)、[print](../frontend/views/print.js) | 勾选有回执后才反馈，减弱动态时保留静态结果。日期与同列的船一起选择。笺上的时间滑杆、横划和记录共用分钟索引。日光和场景由本机绘制。[跨页操作](../tests/browser_riverside.py) |
| 完成、撤销、日期切换和弹层 | [page-events](../frontend/ui/page-events.js)、[navigation](../frontend/ui/navigation.js)、[sheets](../frontend/ui/sheets.js) | `complete` 和 `undoComplete` 收到新快照后更新当前页。[跨页测试](../tests/browser_week.py) |
| 编辑、直接排期与未定待办 | [editor](../frontend/ui/editor.js)、[planning](../frontend/views/planning.js) | `editAction` 仅提交变化字段，`schedule` 由服务校验。[排期与键盘](../tests/browser_experience_rc8.py) |
| 七日生长、勋章、复盘与个人认知 | [growth](../frontend/views/growth.js)、[medals](../frontend/views/medals.js) | [growth.py](../modules/growth.py) 结算，前端呈现已授予成就。真实记录和推测的区分见 [生长](product/growth.md) |
| 选择对象、对话、待确认卡 | [selection](../frontend/ui/selection.js)、[dialog](../frontend/chat/dialog.js)、[history](../frontend/chat/history.js)、[approvals](../frontend/chat/approvals.js) | [队列 UI](../modules/chat_queue_ui.js) 对接 [队列服务](../modules/chat_queue.py)。无队列的嵌入宿主通过 [transport](../frontend/chat/transport.js) 发送。[队列测试](../tests/browser_chat_queue.py) |
| 生长里的设置、权限、模型和建议 | [settings](../frontend/views/settings.js)、[permissions](../frontend/views/permissions.js)、[model-settings](../frontend/views/model-settings.js)、[feedback](../frontend/views/feedback.js) | 通过 [本机服务](../server.py) 分别读取和提交。`readModelConfig()` 只返回公开设置。模型测试、配置保存、真实供应商调用分别验收 |
| 系统栏、输入法、返回和 WebView | [MainActivity](../android/app/src/main/java/com/weibu/local/MainActivity.java)、[WebBackNavigation](../android/app/src/main/java/com/weibu/local/WebBackNavigation.java) | `window.weibuBack` 与 Escape 共用关闭规则。无弹层或选择时交回 Android。需设备操作验证 |

### Android 与页面之间

- [PendingChat](../android/app/src/main/java/com/weibu/local/PendingChat.java) 保留原有 `pending_chat_v1` 私有存储及 `put/remove/list` 接口，WebView 换端口后仍能继续投递。不要把服务器回执与发件箱写入混为一谈。
- [FeedbackFiles](../android/app/src/main/java/com/weibu/local/FeedbackFiles.java) 发起文档选择并异步写入。选择、取消和写入结果返回发起导出的页面。仅当页面已经离开时用系统提示。浏览器只能确认发起下载，不能替用户确认文件落盘。
- [WebBackNavigation](../android/app/src/main/java/com/weibu/local/WebBackNavigation.java) 在调整顺序、弹层或引用选择期间接管返回。Android 13 起用系统返回回调，旧系统走 Activity。拖动时按返回取消本次移动，编辑中按返回提示未保存变更，明确取消才放弃。

### 写入如何抵达页面

1. [HTTP 适配器](../frontend/core/http.js) 负责本机会话、可用命令和传输。[projection](../frontend/core/projection.js) 将 `/api/state` 映射成页面可读结构。优先使用服务的 `readyActionIds`、`overdueActions` 和 `nextDecisions`。未知时长保持空值。
2. [business](../frontend/core/business.js) 保存当前快照，读请求按发起顺序丢弃过时结果。写入携带 `opId` 与 `expectedRevision`，回执丢失时由发起写入的适配器查询。默认 HTTP 适配器在同一 API 根路径下请求 `command-status?opId=…`。通过 `weibuData.mount(adapter)` 接入的宿主可提供 `commandStatus(opId) → {committed, state}`。只有明确提交并带快照时才确认成功。缺少回执接口或查询失败时保留原错误，同版本同载荷重试复用操作 ID，禁止切回默认库取快照。今日页还保留本次会话内未核对的勾选与撤销。两个响应都丢失后，如果后台先读到新版本，原触点先核对现状，不发出反向命令。没有新版本时仍可重试原命令。更换适配器、换日或行动离开今日会清除对应提示。见 [同步和重试的两种先后](../tests/browser_river_pages.py)。事务由 [服务](TECHNICAL_ARCHITECTURE.md#tx) 处理。验证见 [手动命令丢回执](../tests/adversarial_recovery.py) 与 [适配器隔离](../tests/browser_week.py) 的 `adapter_receipts`。
3. 只有 pending 可编辑。[单字段和整条编辑](../frontend/ui/editor.js) 共用校验、版本、未保存提醒和重试。`minutes` 可清空为 `null`。表单保存期间锁住退出，失败保留输入。`renderUpdates` 更新当下所见视图，尽量保留滚动位置和已展开的行动。
4. [服务端引用](../modules/reference_context.py) 从统一快照解析对象，未定池中的行动与安排中的行动共享 ID。输入交给持久发件箱后才消耗引用和草稿。例如，页面选中的日程、行动和日期以 `event`、`action`、`date` 发出，服务将其存为 `calendar`、`action`、`day`。消息到达服务后按请求 ID 去重，得到持久化回执再移出发件箱。浏览器使用同源存储，Android 使用应用私有的 `WeibuPendingChat`，重启后不依赖原端口。已读跟踪 `jobId/replyVersion` 对应的可见回复。处理状态、待确认、已提交各有依据。详见 [JOB](TECHNICAL_CHAT.md#job)。
5. 展示层不直接调用外部模型。正式队列经过 [gateway](../modules/gateway.py) 执行、校验和结算。反馈走单独接口。浏览器和离线体验包的样例通过真实命令构造，存放在独立数据库。常规页面不在读失败时补演示数据。
6. [提案比较](../frontend/chat/comparison.js) 仅对照待批时保存的字段。移动、取消安排与当日调序的行动标题来自 [审批快照](../modules/gateway.py) 内按组冻结的 `memberTitles`。旧提案缺字段时保留原位置或原文，不从新状态拼接。移动未指定 `baseline` 时依照命令语义展示为可选行动。创建并安排的同批提案按前序别名匹配标题，确认前不生成可引用的行动。提交失败时保留决定入口，重试继续使用同一提案和版本。[回执与重试](../tests/browser_receipts.py)
7. [消息记录](../modules/chat_queue.py) 的 `appliedKinds` 只描述成功任务通过同一操作、决策和结果边关联到的 `chatApply` 变更类别。仅有肯定回复、提案、已保存原话或等待配置，都不足以显示已写入。复盘通过 `entry.type=review` 限制写入。草稿按入口保留文字、引用和场景，切换时不从输入文本猜测授权。
8. [生长记录](../modules/growth.py) 的 `completedPlan` 仅含最近七天可验证的已完成单元。使用同一快照的可见行动 ID 解析标题。只有成员都存在唯一有效回执，且最后勾选落在当日，才提供业务时区的 `markedAt`。不能把勾选时间解释为行动发生时间或用时。个人认知的来源与依据只取当前修订，模型读取路径不附加界面证据。

### 从源码到离线页面

- [index.html](../frontend/index.html) 是有序清单。`core` 管理状态、字段投影和数据边界，`views` 放页面与设置，`ui` 放导航和共享行为，`chat` 放对话，`styles` 与 [assets](../frontend/assets/) 放样式及离线素材。脚本仍共享同一页面作用域。增加文件时同步更新清单，避免重复顶层名字。
- [page_assets.py](../modules/page_assets.py) 的 `read_template` 读原始清单，`render_source` 顺序展开 CSS、JS、字体和插画，`render_page` 在唯一的 `</body>` 前加入一次队列。桥接测试使用 `render_source` 验证兼容接口，完整 HTTP 页面另验。历史上 [旧消费端字段丢失](https://github.com/yq-momo/weibu-android/commit/ceb68a098eb939de2f409560e19a3bf4fde7c5ed) 就需要两侧同时检查。
- 浏览器请求到达时组装。Android 在构建前用 [prepare_android.py](../prepare_android.py) 同步 Python、已组装页面、干净种子和版本渠道。服务使用显式 `html_path` 时只替换本机会话。`python prepare_android.py --check` 检查字节差异，保留并报告多余的 Python 文件。[页面测试](../tests/test_page_assets.py) 覆盖各类资源漂移、重复、缺失及真实 HTTP，另有 [镜像检查](../tests/test_android_mirror.py)。
- [LocalRuntime](../android/app/src/main/java/com/weibu/local/LocalRuntime.java) 串行完成资源准备与 Python 启动。页面和版本渠道随包刷新。已有数据库不被种子替换。体验版独用 [preview_runtime](../preview/preview_runtime.py) 与 [week](../preview/week.py)。[本机浏览器预览](../tools/preview_local.py) 复用离线策略，用完清理临时库。打包前、体验版首次生成样例前与测试夹具复用 [空种子检查](../modules/seed_guard.py)，已存在的体验库直接保留。

### 取舍与参照

按操作组织索引参考了 Super Productivity 的 [仓库地图](https://github.com/super-productivity/super-productivity/blob/master/docs/repository-map.md) 与 [职责边界说明](https://github.com/super-productivity/super-productivity/blob/master/src/app/README.md)。微步保留现有 Python 组装和 WebView，前端没有新增运行时依赖。参照其 [端到端测试指引](https://github.com/super-productivity/super-productivity/blob/master/e2e/AGENTS.md)，需要外部服务的验证与本地可重复的测试分别记录。

页面为常用操作预留稳定触点，状态变化靠文字、图形和可访问名称共同表达，系统选择减少动效时保留操作结果。设计参考 Apple HIG 的 [布局](https://developer.apple.com/design/human-interface-guidelines/layout) 和 [反馈](https://developer.apple.com/design/human-interface-guidelines/feedback)。平台行为以 [Android WebView](https://developer.android.com/reference/android/webkit/WebViewClient) 和实际设备表现为准。
