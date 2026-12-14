# 微步回归案例库

每个可复现缺陷优先增加可自动执行的案例，保留输入、初始状态、步骤、预期、实际、证据与修复提交。既有测试不能代替探索式验收。不得把未执行的案例标为已通过。

| ID | 场景 | 自动执行入口 | 证据 |
|---|---|---|---|
| WB-ANDROID-001 | 冷启动时先安装根视图再获取系统栏控制器，避免空窗口闪退 | tests/test_android_startup.py | 静态顺序检查。设备复验用空模拟器安装后执行 `adb shell am start -S -W -n com.weibu.local/.MainActivity`，15 秒后确认仍在前台且首页可交互，检查 crash 日志 |
| WB-PREVIEW-001 | 种子库含个人记录或非默认状态必须拒绝 | tests/test_preview_infrastructure.py | unittest |
| WB-PREVIEW-002 | 私有预览拒绝未授权、异源写入、模型配置/更新 | tests/test_preview_infrastructure.py | unittest |
| WB-PREVIEW-003 | 空态、典型、8 行动夹具彼此独立（8 行动共用 1 个计划单元） | tests/test_preview_infrastructure.py | unittest |
| WB-PREVIEW-004 | Android 准备流程使用洁净原始种子 | tests/test_preview_infrastructure.py | unittest；非 APK 安装测试 |
| WB-PREVIEW-005 | 非 watch 预览子进程退出码必须传给调用方，并在成功/失败退出后清理 | tests/test_preview_sync.py | 模拟 Child；无真实服务、无 URL 输出 |
| WB-E2E-001 | 编辑标题与预计用时 | tests/preview_acceptance.py | PNG、Trace、SQLite |
| WB-E2E-002 | 完成、刷新、撤销、刷新及反向事件 | tests/preview_acceptance.py | PNG、Trace、SQLite |
| WB-E2E-003 | 规划与生长页面导航、反馈写入 SQLite | tests/preview_acceptance.py | PNG、Trace、SQLite |

## RC8 补充工程回归

以下对照从 `integration/rc8` 的 `b11d681` 出发。使用空种子临时副本、虚构记录和模拟模型。具体通过状态按对应 PR 的实际运行查看。

| ID | 原问题或故障注入 → 要验证的结果 | 自动入口 |
|---|---|---|
| WB-GW-001 | 新对象别名占用既有 ID 或拆解生成的槽位 → 不写入、不给出错误确认，旧审批也不能换目标，合法提案和队列可继续 | `tests/test_proposal_aliases.py` |
| WB-GW-002 | 旧 Python 接口持有效聊天租约，或调用方漏传只读参数 → 拒绝越界写入，保留普通旧录入 | `tests/test_chat_writer_boundary.py` |
| WB-GW-003 | 优化模式移除断言 → 普通模式和 `-O` 同样拒绝超限正文、非对象、无时区时间和未知查询场景 | `tests/test_runtime_boundaries.py` |
| WB-UI-001 | 展开详情后藤蔓高度未更新 → 保持列表与 SVG 坐标一致 | `tests/browser_adaptive_actions_rc8.py`，沿用原断言 |
| WB-UI-002 | 16001 个码点可能堵住本地发件箱 → 拒绝并留草稿，下一条可提交，含表情的 16000 个码点可保存 | `tests/browser_chat_queue.py`，Chromium 与桥接模拟 |
| WB-PKG-001 | 镜像缺失、漂移或遗留 → 只读检查可检出，准备操作不擅删文件 | `tests/test_android_mirror.py` |
| WB-PKG-002 | 改写脚本注释后重复注入 → Web 与预制页恰好一份队列脚本，模板缺少或重复闭合标记时停止准备 | `tests/test_page_assets.py` |
| WB-CORE-001 | 手动和 AI 指令混淆、追踪触发器缺失 → 单独检查接口集合与模型说明，验证事项创建前、创建后、挂起后三个版本 | `tests/test_engineering_contracts.py` |
| WB-PREVIEW-006 | 整合分支不能被选择 → 仅接受合法分支及其精确 SHA 对应的最近成功 push 运行 | `tests/test_preview_sync.py` |

## 新增缺陷模板（复制后填充）
- ID / 问题标题：
- 来源、实际测试 SHA、环境（Web/Android/模拟模型/真实模型）：
- 初始夹具、输入与操作：
- 预期 / 实际 / 影响：
- 可复现证据（运行、Trace、截图链接）：
- 自动测试入口 / 尚不能自动化的原因：
- 修复提交及复验结果：

测试数据只存在于 tests/ 或临时工作区。不要将测试数据库复制到 APK 正式资产。

## RC8 整合专项
- FIFO、双向持久化、取消、未读和环回断连：tests/browser_chat_queue.py 与 tests/test_adversarial_recovery.py
- 崩溃恢复、回执丢失、并发操作：tests/adversarial_crash.py 与 tests/adversarial_recovery.py
- UI、情境化待办、排期和确认：tests/browser_ui_rc8.py、tests/browser_adaptive_actions_rc8.py、tests/browser_adaptive_intake_rc8.py、tests/browser_experience_rc8.py
- 自省只读、七天触发与历史：tests/test_reflection_skill.py、tests/browser_reflection_rc8.py
- CI 必须验证整合提交而非沿用各分支的历史通过记录。

## 首批架构回归

[实现边界、并发复验与回退](../design/ARCHITECTURE_WAVE1.md)。从根目录运行 `python -m unittest discover -s tests -v`，以下浏览器脚本另跑。

| ID | 应保持的行为 | 可复验入口 |
|---|---|---|
| WB-T1-01 | 到期前、恰好到期、到期后判定一致。待批不被重领，队列不能绕过自动调度。重启保持手动入口，旧版错误补录的同步消息不自动派发，指纹不符不能绕过队列。待处理接口保留 `input` | `test_chat_state.py`、`browser_jobs_rc2.py` |
| WB-T2-01 | A 迟到认证错误不封锁 B，A 迟到成功至多生效一次。覆盖 A→B→A、同值重存、连续换代、首次外发、工具回合、取消及权限收紧 | `test_model_switch.py` |
| WB-T2-02 | 旧持有者不得覆盖后续尝试。失败和退避同事务，成功清错失败整笔回滚。配置文件替换前后分别注入故障 | `test_attempt_settlement.py` |
| WB-R1-01 | 六类合成库核对 UI 和两个模型入口，保留保底、跨日、逾期和远期。页面投影抛错不阻断模型 | `test_week_reads_r1.py` |
| WB-R2-01 | 双连接交错、事务归属、记录与版本、首轮和跨轮失效、网络期间写入、午夜、时区和方法到期 | `test_read_consistency.py` |
| WB-F1-01 | 模板或脚本单独漂移均可发现。真实 HTTP 与 Android 预制页一致，缺源失败。旧桥接卡片未知时长不造值，设定与清空同步入库 | `test_page_assets.py`、`browser_projection_rc2.py` |

## 并行开发与扩展回归

| ID | 应保持的行为 | 可复验入口 |
|---|---|---|
| WB-TEAM-01 | 同基线创建隔离工作树，拒绝占用的名称和目录，保留已有工作 | `test_team_worktrees.py` |
| WB-TEAM-02 | 源码交集和 Android 派生文件分别处理。落后基线、未提交工作与不完整的 PR 列表均有提示 | `test_iteration.py` |
| WB-TEAM-03 | 同目录第二次运行来源检查曾把上轮生成的字节码当作新增源码。只排除缓存目录里的 .pyc，新增源码仍要核对 | `test_development_skills.py` |
| WB-TEAM-04 | Windows 开启自动换行转换时，固定来源的 21 个文件仍逐字节匹配上游 Git 对象 | `test_development_skills.py` 中的 `test_discovery_entries_and_source_lock`，在全新 Windows 检出中复验 |
| WB-DATA-01 | 新建行动记录所选业务字段。改标题后可还原两个版本，漏记字段必须暴露 | `test_journal_fields.py` |
| WB-GW-004 | 普通模型的四个读取工具各自返回对应回执，最终提案只结算一次。使用模拟提供方 | `test_tool_dispatch.py` |

## 跨页面与移动端

| ID | 操作与预期 | 可复验入口 |
|---|---|---|
| WB-UI-003 | 已完成条目只读。只改标题时保留备注空白。取消不写，保存进行中不接受关闭 | `browser_week.py` 中的 `editor`，`browser_rc1.py` |
| WB-UI-004 | 合并单元全部完成只计一片叶。完成请求延迟时切页，落库后当前页和生长同步 | `browser_week.py` 中的 `completion` |
| WB-UI-005 | 同日两个推进方向均保留，矩阵小屏可横移。真实 CSP 下点按前进、键盘返回，分别核对按钮状态与实际滚动位置。过去日期和满额日期不写入，成功排期实际入库 | `browser_week.py` 中的 `planning` |
| WB-UI-006 | 引用模式不误完成，普通续聊不带上次引用。引用对象与常用表达可按分组名称找到。关闭重开保留草稿，发出后刷新能读到引用 | `browser_week.py` 中的 `conversation`，`browser_chat_queue.py` |
| WB-UI-007 | 旧模型读取不覆盖新表单，脏草稿需要明确取消。权限修改与反馈提交中不能返回。建议开头换行保留，16000 个 Unicode 码点可写，16001 个须提示 | `browser_week.py` 中的 `settings` 和 `settings_writes` |
| WB-UI-008 | 首屏读取失败可重试。无行动、无未定待办、无生长事实时没有虚构记录，空白日可以带日期打开交流 | `browser_week.py` 中的 `empty_state` |
| WB-UI-009 | 模拟移除部分新版 DOM 接口，编辑取消后弹层清空、主页可访问、系统返回不再被拦截。另在 Android 11 的 WebView 83 实测，不以模拟代替兼容验证 | `browser_week.py` 中的 `session` 和 `editor` |
| WB-UI-010 | 从数据管理进入建议后返回原页。安卓导出取消、成功、失败的结果回到发起页面，离开后回执不改写另一页。浏览器下载的 Markdown 排除其他任务 | `browser_week.py` 中的 `settings`、`settings_writes`（系统选择器模拟），`browser_release_feedback_rc7.py`。原生流程另需 Android 实操 |
| WB-UI-011 | 568×320 横屏今日并排显示水面和完整的首个行动。规划里可完整查看首条日程。140% 字号聊天快捷入口之间保留空隙。日程时刻不压到文字，放大到 200% 后日期仍在对应列内 | `browser_week.py` 中的 `short_screen`、`large_text`。系统字体另在 Android 11 上复验 |
| WB-UI-012 | 四组成就的 17 个等级和未获奖时的幼芽各有对应图案。点开已获成就核对事实，不能把未达成的里程碑列作已获得 | `browser_week.py` 中的 `award_art`、`empty_state` |
| WB-UI-013 | 切换数据适配器后模拟写回执丢失，不能把默认服务的快照写入当前页。同一操作重试从原适配器取回执并应用新版本 | `browser_week.py` 中的 `adapter_receipts` |
| WB-PKG-004 | 设计规范的基础颜色与 CSS 同名变量一致。离线插画保留生成提示和时间 | `test_page_assets.py` 中的 `test_design_palette_and_illustration_sources` |
| WB-PKG-003 | 页面清单顺序唯一，样式、脚本及插画漂移触发镜像差异。缺失、空文件和错误标记阻止打包 | `test_page_assets.py` |
| WB-PREVIEW-007 | 浏览器预览临时库隔离，体验 APK 首启建样例，重启不覆盖修改，拒绝模型和版本外连。额外表含合成记录时，打包和首次样例生成均在写出前拒绝 | `test_offline_preview.py` |
| WB-HTTP-002 | 系统分配浏览器禁用的 2049 等端口时先关闭再重选，重试有上限。显式端口不被替换 | `test_runtime_boundaries.py` 中的 `BrowserPortTests` |
| WB-HTTP-001 | 刚超限的请求获得可读 400。声明超大长度而未上传正文也立即拒绝。普通模式、优化模式均无原话写入 | `test_runtime_boundaries.py` |

## 持续质量与交付

[执行与证据范围](../design/QUALITY.md)。以下场景使用临时库和虚构数据，CI 成功不会替代产品验收。

| ID | 场景与可观察结果 | 入口 |
|---|---|---|
| WB-DATA-001 | 修改默认规则或删除仍残留字节的记录，源库与镜像即使一致也必须拒绝 | `test_seed_integrity.py` |
| WB-DATA-002 | 第二个写入者未提交时备份，恢复后只能读到已提交数据，同一回执不能重复写 | `test_recovery.py` |
| WB-DATA-003 | 版本拒绝、损坏、外键异常、缺表列或触发器、回执写入失败时释放连接，不部分提交，不覆盖已有快照 | `test_recovery.py` |
| WB-QA-001 | 变更选测需覆盖直接导入、专属场景和未知输入，完整验收拒绝范围参数 | `test_quality.py` |
| WB-QA-002 | 漏跑、重复、错轮次、截图截断、缺少故障结果或证据漂移均停止交付，导出 Trace 去除会话 | `test_quality.py` |
| WB-QA-003 | 环、反向依赖、重复案例编号与导航失效阻断，引用数和重复代码只是复核线索 | `test_health.py` |
| WB-QA-004 | 真实历史回执异常和三项受控故障均需匹配具体错误，正常对照必须通过 | `quality_challenges.py`，单独运行 |
| WB-PKG-005 | 新检查失败、非主线来源、错误包名、私有文件、字节码或签名不符均停止 | `test_delivery.py` |
| WB-PKG-006 | 已签名的正式包须与批准提交和未签名内容一致，拒绝调试身份、错误指纹、版本倒退、未配置渠道及主线前移 | `test_release.py`，另在隔离环境演练 |
| WB-PKG-007 | Linux 构建的渠道、页面和空库从 Windows 自动换行检出后仍与 APK 逐字节相同，不能只比较仓库内两份副本 | `test_android_mirror.py`，另用独立克隆复核成品 |
| WB-ANDROID-002 | 新装体验包完成、冷启动、撤销后核对反向事件。引用日历发送离线消息，核对唯一落库及所选对象 ID。另装候选包仍为空库 | `android_smoke.py`，仅专用模拟器 |
| WB-ANDROID-003 | 改估时后系统返回提示未保存。取消后冷启动版本和回执不变，保存后只新增一次编辑，备注和标准不变 | `android_smoke.py`，仅专用模拟器 |
| WB-ANDROID-004 | 仅在读取进程已知崩溃且应用进程未变时补读一次。输入失败或再次崩溃必须停止 | `test_android_observation.py` |
| WB-DATA-004 | 同名空触发器、被改写的视图和索引、额外写入钩子或校验中途出现的恢复日志都不能生成已验证快照 | `test_recovery.py` |
| WB-UI-014 | 320 px 下有改动时返回，警告在顶部、中部和底部滚动位置均不遮住编辑控件。旧 WebView 把编辑入口放在屏外时应先滚动再点 | `browser_week.py`、`test_android_observation.py`、`android_smoke.py` |
| WB-HTTP-003 | Windows 上预览拒绝配置时偶发 10053。拒绝 POST 先发回完整 403，再限时、限量丢弃请求体，模型和配置仍未设置 | `test_offline_preview.py` |
| WB-PKG-008 | Windows 的 aapt 收到含中文的路径曾误报缺少清单。中文目录、中文文件名及以连字符开头的 APK 均须按原始字节检查，临时副本用后清理 | `test_delivery.py`，另用 Windows SDK 实测 |
| WB-RIVER-001 | 长按正文、移动序号、键盘调整次日计划。取消和跨基本目标分界松手均不写入。今日与 SQLite 顺序一致，已开始的成组行动保持原位 | `browser_riverside.py`、`test_riverside.py` |
| WB-RIVER-002 | 先做自选行动不算达标。基本目标达标后增加自选行动仍保留印记。七日船只与成组行动一一对应，撤销后跨日补做不补入昨天 | `browser_riverside.py`、`test_riverside.py` |
| WB-RIVER-003 | 留下只读复盘草稿，从全局引用两项行动后发普通对话。再换回原稿发复盘，逐条查 SQLite 的场景与引用。复盘内部选择引用仍只读 | `browser_riverside.py` |
| WB-RIVER-004 | 只按当前有效个人认知修订及明确关联的决策显示依据。待确认的提案和无业务变更的肯定回复不显示已写入 | `test_riverside.py` |
| WB-RIVER-005 | Android 11 的 320×568 可用区域中，展开第二个行动后，直接点编辑的中心进入编辑页，底部规划入口不能接到这次点击 | `browser_riverside.py`、`android_smoke.py` |
| WB-RIVER-006 | 小笺在 07:26 与 21:08 之间双向划动，船数随当时回执变化。紧接着轻点翻页能到达无记录日，控件不移位。翻看已获得的纪念物能打开相应日期 | `browser_riverside.py` |
| WB-RIVER-007 | 两份复盘草稿与普通引用能分别找回。首次离线交流从等待配置回到原输入，已入队消息不重发 | `browser_riverside.py` |
| WB-RIVER-008 | 没有基本目标时，手动安排的两个行动共用一个单元。第一项完成不出船，两项完成共用一份记录，撤销后收回。不出现达标印记 | `browser_riverside.py` |
| WB-RIVER-009 | 小屏长提案从待确认标题读起。方法变更分开显示适用对象和前后措辞。拒绝不改版本，确认只改一次。相同的模型回复仅在真实写入时有提交回执 | `browser_receipts.py` |
| WB-RIVER-010 | 打开详情后标题可继续双击编辑。取消后在页尾再次双击，收起内容不挤走触点。空白页和有行动的今日页共用待办区域 | `browser_experience_rc8.py`、`browser_week.py`、`browser_adaptive_intake_rc8.py` |
| WB-RIVER-011 | 提案请求先于历史请求返回时，同一任务的等待提示应立即退场。第二条消息保留其排队与处理状态。两条消息的状态与执行回执不能互串 | `browser_receipts.py` |
| WB-RIVER-012 | 长按将第二项移到第三项，两处数字随落点预览。取消时两个序号复原，跨区域不预览换位也不写入 | `browser_riverside.py` |
| WB-RIVER-013 | Android 11 系统字号 155% 时，320 px 的未定待办标题在地图前完整显示，带引用入口的聊天标题不会单字落行 | 隔离模拟器手测。旧版 WebView 的系统字号会放大以视口或像素为上限的文字，桌面浏览器只改根字号无法等效复现 |
| WB-RIVER-014 | 改目标时保留原序，已开始的组不能跨区。取消、失败、重试与页面更新后的过期预览都不误写。没有基本目标时可以主动设定 | `browser_river_pages.py` |
| WB-RIVER-015 | 从今日选择行动，天光切换后保留选择，再到规划引用日程。从行动进展辨认来源。水面选日后时间滑杆与船同步，复盘指向当天，空白日没有虚构的行动 | `browser_river_pages.py` |
| WB-RIVER-016 | 十三列并排时能浏览到独立行动列，列头滚动时仍与事项对齐。最后一个真实事项能打开全名和进展 | `browser_river_pages.py` |
| WB-RIVER-017 | 改时长并跨日时要能读出原行动、日期与基本目标归属。提交中锁住两个决定，模拟失败后没有写入或成功回执，重试同一提案只生效一次 | `browser_receipts.py`、`test_riverside.py` |
| WB-RIVER-018 | 依次展开三条引用中的两条，前一条收起，移除按钮保持独立。关闭再打开草稿后，提交的对象顺序与数量不变 | `browser_week.py` |
| WB-RIVER-019 | 完成或撤销已经写入，但响应与操作回执都丢失。若后台先同步，原位置只核对当前状态，不能把重试误写为反向操作。若没有新快照，重试仍使用原操作 ID，版本只加一 | `browser_river_pages.py`、`adversarial_recovery.py` 的 A03–A05 |
| WB-RIVER-020 | 320 宽度放大字号时风景完整，标题与画面不重叠，完整日程可在规划里阅读和引用。恢复字号后仍保留达成状态。一日笺的题签按从上到下的顺序阅读。Android 11 WebView 83 需另核系统字号及竖排 | `browser_river_pages.py` |
| WB-RIVER-021 | 复盘一步时留下文字，再去纠正一条理解。两个入口分别恢复用户的文字、引用和用途，不能把复盘内容追加进可写的纠正草稿 | `browser_river_pages.py` |
| WB-RIVER-022 | 基本单元只留折线，额外完成才出现星光。先完成可选行动、达标、再新增待办，已获船与同日生长一一对应。横屏、窄屏和八个单元的触点仍落在水面内 | `browser_riverside.py`、`browser_action_surface.py` |
| WB-RIVER-023 | 独立行动只有标题也能安排，引用和编辑都无虚构的上级目标。给内部占位记录添加下属行动应被拒绝。名称相同的真实事项仍保留归属 | `test_reference_actions.py`、`browser_action_surface.py` |
| WB-RIVER-024 | 标题、标准、时长和备注分开改，每次只写一个字段。失败重试复用操作，回退不丢字，另一处已改则保留草稿，版本冲突不覆盖 | `browser_action_surface.py` |
| WB-RIVER-025 | 长按后从时间轴到矩阵、规划日程、七天和认知，按身份去重，可取消增删或清空后只发文字。勾选、编辑和拖动均不能误触 | `browser_action_surface.py`、`browser_week.py` |
| WB-RIVER-026 | 日期能读出真实安排及跨日事件。排队后改日、退役认知、伪造标签或超长对象，重查当下有效事实，不复述失效认知，不丢引用身份 | `test_reference_actions.py` |
| WB-RIVER-027 | 同批提案新建并安排一个独立行动，审批前能看见名称及归属。拒绝规划权限不遗留写入，确认后只有一个行动 | `test_reference_actions.py`、`browser_receipts.py` |
| WB-RIVER-028 | 规划周历可手势翻周、键盘翻周、跳到指定日。日程重叠与首尾相接区别标示，长标题、12 段日程、每组多项行动和两倍文字下不越界 | `browser_week.py`、`browser_planning_art.py` |
| WB-RIVER-029 | 14 列中仅有方向的事项也能找到，25 条方向只合并真实连续段。折角按行动展开，保留正常编辑和引用。另一周的第七天有真实行动，跨过午夜后第四天的方向仍在 | `browser_planning_art.py`、`browser_river_pages.py` |
| WB-RIVER-030 | 待安排遇有效方向日不写入。无历史的待反馈事项只展示真实问题，不虚构进度。暂放可取消或明确恢复，不自动排期或生成行动 | `browser_planning_art.py` |
| WB-RIVER-031 | 日历行动的正文支持鼠标直接拖，手指长按允许轻微漂移，越过末项少许仍能落在末项。短屏上直接划过正文滚动，跨区和取消不写入。核对单次调序、今日与落库顺序 | `browser_riverside.py` |
| WB-RIVER-032 | 同日基本达成后追加、调序或晚间再做不抹去印记，改小目标、撤销与重做按证据重算。早先的一周只读七天并校验日期和版本 | `test_riverside.py`、`browser_riverside.py` |
| WB-RIVER-033 | 今日与生长随钟表变色，午夜没有日月跳位。连续切换系统动态偏好时水面与纸船同步停下和恢复，离开水面、打开小笺暂停持续绘制；触水不选日期。当前夜色下小笺仍能留住早晨，拨到夜晚可沿印记回去 | `browser_river_pages.py`、`river_clock.py` |
| WB-RIVER-034 | 翻七天遇失败与延迟，选择日期优先。跨周翻笺、纪念物追溯、旧周与行动引用、放大文字换排、复盘和自省各有可操作入口 | `browser_riverside.py`、`browser_river_pages.py`、`browser_week.py`、`browser_reflection_rc8.py` |
| WB-RIVER-035 | 新聊天不带旧原话，草稿、附件、引用、提案和迟到回复各自留在原处。共享业务事实。重复点自省不重复发起 | `test_chat_parcels.py`、`browser_chat_letters.py` |
| WB-RIVER-036 | 选取真实图片、PDF 和文稿，验证格式与大小、待发预览、发件箱中断后重试、模型请求内容和确认前后落库差异。普通后续消息不重发文件 | `test_chat_parcels.py`、`browser_chat_letters.py` |
| WB-RIVER-037 | 信封快滑后第一下点击有效，半途取消或拉回不误开。转场期间立即拖序号、滑日期，快速换页后仍在最后点选的位置。帮助在本机打开，不派发模型请求 | `browser_chat_letters.py`、`browser_riverside.py` |
| WB-RIVER-038 | 180% 字号下同时引用两个对象、带两份附件并误选超长文稿，键盘上方只剩 320×260 或 568×240 时仍能看到错误、编辑和发送，移除附件保留草稿 | `browser_chat_letters.py` |
| WB-RIVER-039 | 展开长标题时首帧就能读到完整标题和原始标准，收起同步恢复短标题。覆盖原生详情控件在稍后才发出切换通知的情形 | `browser_ui_rc8.py` |
| WB-RIVER-040 | 320 像素宽、160% 字号的日历中，把第 4 个单元沿屏幕边缘拖到屏外的第 8 位。松手后新位置整行可见，序号反馈不遮标题，读屏保留结果，只写一次并保留基本目标 | `browser_planning_art.py` |
| WB-RIVER-041 | 首次读取尚未返回时，快捷键和长按信封可先进入选择，也可取消。读到真实行动后再选中一项，既不触发完成，也不发送消息 | `browser_action_surface.py`、`browser_river_pages.py` |
| WB-RIVER-042 | Android 忙时按下与首次大幅移动可能接连送达。按原始时刻判断先按住再拖，已出现拾起效果才收到的早期滑动仍是滚动。轻微漂移后拖动仍只写一次。同区次序及基本目标一致。系统取消时恢复原位并提示，重新拾起时不遮住落点 | `browser_riverside.py` |
