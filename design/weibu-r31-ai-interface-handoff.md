# 微步 2.0｜R31 UI—数据库—AI 接口交接

版本：R31；视觉基线 R30，不重新设计界面。此文件面向数据库、业务后端、AI 规划与部署负责人。

## 0. 总原则

网页呈现数据库，不构造另一套事实。用户、静默 AI、主动 AI 通过同一授权业务层读写；程序负责校验、并发、幂等、叶片及成就判定，AI 负责理解、规划、复盘与个性化。自然语言是用户意图，结构化入口只提供上下文提示。不要将浏览器显示文字、截图、示例数据或历史聊天中的旧对象当成最新数据库事实。

状态说明：R31 已实现前端投影与请求桥接，并用隔离模拟 adapter 验证；以下新增服务字段及命令是**拟定的正式接入契约**，不是现有线上服务已经支持的能力。沿用 R22 交接中已知的 `/api/state` 和 `/api/command`，不另建数据库。实际后端字段若不同，由 adapter 统一映射，不改各 UI 组件。

## 1. 页面与业务接口总表

| 展示/操作 | 数据来源/写入 | AI 如何使用 |
|---|---|---|
| 设置：今日目标强度 | `planningSettings.intensity`，新增 `setPlanningIntensity` | 长期软性规划倾向；每次规划重新读取 |
| 规划：现实日程 | `schedules`（兼容旧 `commitments`）；AI 解析用户原话，经日程业务命令写入 | 硬性时间、可用时段及容量估计，不把课表当待办 |
| 今日：任务及完成标准、预计用时、必要信息 | `tasks`、`actions`、`plans`；`editAction` 扩展 | 任务边界、依赖、时间预算；不按标题猜 ID |
| 今日：勾选/撤销 | `complete` / `undoComplete` | 读取确认后的完成事实，判断进度与后续计划 |
| 今日：保底线、叶片、花 | `plans.units`、`baselineActionIds`、行动完成状态；历史 `growthDays` | AI 安排行动单元与保底线；程序判定，不让 AI 写叶片数/花朵 |
| 规划：当日行动、矩阵方向、未定待办 | `plans`、`directions`、`actions`；原有 schedule/unschedule/reorderPlan/setDirection/suspend/resume | 精确安排近期，远期提供推进方向，避免强制具体钟点 |
| 生长：七天植物与成就 | `growthDays`、`achievements`、内嵌规则 | 客观历史材料；成就不由 AI 颁发 |
| 生长：回看与反思 | 全局聊天 `context.entry.type=review`，kind 及可选建议日期 | 依自然语言确定范围/对象，按需查询真实历史 |
| 生长：渐渐懂你 | `preferences`；AI 通过偏好业务命令提出并更新认知 | 读取有效认知与策略、尊重纠正、追溯来源 |
| 长按引用对象 | `refs[]`，稳定 ID、版本、必要日期 | 先解析最新对象，再回答或修改 |
| 全局 AI 入口 | `weibuChatRespond(payload, callbacks)`；离线捕获 `capture` 或新增 `captureContext` | 统一理解任务、日程、状态、计划、偏好、复盘与反馈 |
| 悬浮入口尺寸/位置 | 纯 UI 局部状态 | 不给 AI 规划模型，不影响行动数据 |
| AI 连接、数据管理 | 部署端配置及授权业务层 | 不向 AI 提示词传递密钥；导入/清空须由专门权限接口实现 |

## 2. 今日目标强度：语义与读写

**沿用用户已经确认的设定：长期软性倾向，而非仅今日一次性的定量配额。** UI 文字仍为“今日目标强度”；选择低/中/高在网页实际显示为轻松/适中/进取。

| UI | 稳定枚举 | 规划语义 |
|---|---|---|
| 轻松 | `low` | 保底和明确截止优先，降低可推迟事项的密度，允许较多余量 |
| 适中 | `medium` | 平衡重要事项、合理的推进幅度和恢复余量 |
| 进取 | `high` | 在真实容量许可时安排更多进阶推进；不牺牲硬约束、恢复及计划可行性 |

状态片段：
```json
{"revision":42,"today":"2026-12-10","timeZone":"Asia/Shanghai","planningSettings":{"intensity":"medium"}}
```
保存调用（`POST /api/command`）：
```json
{"type":"setPlanningIntensity","intensity":"low","expectedRevision":42,"opId":"唯一操作标识"}
```
服务端验证枚举，持久化并更新 revision，返回确认后的 state（或允许客户端重新读 state）。前端根据回读显示新档位；失败保留原选项，不伪造成功。R31 需部署方显式启用 `setPlanningIntensity`，未启用时报接口未开放。没有真实字段时显示“未设置”，不将本地原型的适中当作已保存偏好。

AI 规划优先顺序建议：真实硬性日程/可行性和截止约束 → 当日明确状态、临时要求 → 长期个性化偏好和目标强度 → 可推迟进阶事项。冲突不可满足时揭示取舍并协商。强度不是强制时长、叶数、完成率；8 叶上限与容量规则是独立产品约束。不要因档位变更悄悄撤销已完成行动。保存不自动调用模型或覆写现有计划；下一次规划读取最新设置，若需即时调整由用户提出或后续静默规划机制处理。当天特殊状态通过自然语言写入有时间范围的临时约束，不修改长期设置，除非用户明确要求。

## 3. 现实日程：不能只传显示字符串

候选状态对象（例子仅为接口示范，非真实个人安排）：
```json
{"id":"event-123","title":"实验课","date":"2026-12-10","startTime":"14:00","endTime":"16:00","startAt":"2026-12-10T14:00:00+08:00","endAt":"2026-12-10T16:00:00+08:00","timeZone":"Asia/Shanghai","allDay":false,"constraint":"fixed","status":"confirmed","source":"user"}
```
- `id` 稳定唯一，`date` 是用户业务时区内的日期。`startTime/endTime` 是按日期的本地显示时间，`startAt/endAt` 是带时区的精确时间；两组字段由后端保证一致。跨午夜/多日事件由后端提供相应日期投影，不能重复计入占用时间。
- `constraint` 建议枚举 `fixed`（确定占用）、`flexible`（可协商）、`unknown`（尚不明确）。`status` 建议 `confirmed/tentative/cancelled`。时间不明时用 null/缺失，前端显示“时间待定”；全天并不天然意味着占用24小时，AI 应结合事件性质确认。
- R31 实际显示支持 `startTime/endTime`、`start/end`（HH:mm），旧 `time` 展示文本，全天及取消过滤；目前不在前端计算跨时区/跨午夜区间。AI 必须读取结构化真实事件，而不是解析旧 `time` 文本作为硬约束。若日程数据尚未接入，空数组不等于确证没有现实安排。
- 日程进入方式沿用全局自然语言，例如“明天下午两点到四点有实验课”。AI 识别相对时间时以服务端 `today/timeZone` 为准；明确且无冲突时写入；模糊时保留不确定性或追问。建议业务命令 `upsertSchedule` / `cancelSchedule`（新增待实现）；有外部日历时仍先归一为同一事件模型并记录来源、外部 ID、同步版本。R31 不承诺 QQ/钉钉/第三方日历已连通。
- 规划时先合并硬性日程时间区间（避免重叠重复扣减），考虑用户明确的休息、通勤、准备、状态等，再进行容量估计。不假设空余时间全部可用于行动，不凭空定具体时刻。行动安排与现实日程是不同的实体：普通行动只排日期、执行顺序、估计时长；不因时间预算自动生成一套钟点课表。

## 4. 今日与规划的写回逻辑

AI 读取有效事项及行动、真实日程、状态和设置，然后形成近三日行动方案及后四日方向（沿用现有全局矩阵粒度）。保留实际完成的事实，优先保护明确不可动摇的任务，新增紧急任务时优先替换可替换部分。行动具备稳定 ID、所属事项 ID、标题/完成标准、估计分钟、备注、可选依赖、优先/约束等。原工程命令已知名称为 capture/schedule/unschedule/complete/undoComplete/setDirection/reorderPlan/suspend/resume；具体 payload 必须以真实服务契约为准，不凭空新增命令语义。

`plans` 投影字段已支持日期、行动 ID、`units` 内行动 ID、`baselineActionIds`。一个叶子对应一个行动单元，可含多条小行动；只有全部成员完成时才计一叶。保底线的 ID 必须是当前清单的明确前缀；UI 不推测保底线。所有行动完成且非空才开花；历史成就采用结算事实，而不是今天临时重算历史计划。`editAction` 前端已预留，实际支持后才启用。建议后端提供整体方案原子提交接口，或以同一事务落实一组现有命令，避免修改一半的计划。

## 5. 全局 AI 请求契约

R31 实际发送（例）：
```json
{
  "text":"我想复盘近期的状态变化、采取的措施及实际效果。",
  "refs":[],
  "expectedRevision":42,
  "context":{
    "schemaVersion":1,
    "source":"business",
    "page":"growth",
    "entry":{"type":"review","kind":"state","suggestedRange":{"startDate":"2026-12-04","endDate":"2026-12-10"}}
  },
  "history":[]
}
```
`context` 仅表达从何处进入；规划页附 `view`、`viewDate`。快捷入口 `review.kind` 包括 period/task/state/free；period 和 state 附最近七天建议范围，**不是限制范围**。用户文字明确说近3天、上月或某项任务时以其为准；不要求在前端填表。偏好入口 `definePreference`/`correctPreference`，未定待办入口 `advancePool`。同一聊天首条发送后不再重复赋予入口意图。普通 AI 交流也可以触发上述任意业务。

引用 `refs[]` 保留 `{type,id,label,revision?,date?,startDate?,endDate?}`。现有类型：action=行动 ID；group=事项 ID；pool=未安排的行动 ID（与 action 指向同一底层实体）；event=日程 ID；date=业务日期（`day:YYYY-MM-DD`）；preference=认知 ID；period=绝对起止日期（兼容旧引用）。label 只用于显示。后端在本用户授权域内按 ID 解析；删除或版本过期时重新读并必要时澄清；不按文字猜目标，不自动批量修改所有引用。

连接态 AI 从数据库读取当前规划强度、日程及其他事实；前端不发送可能过期的第二份规划设置作为权威。`source=local_preview` 为独立本地预览，额外 `localPlanningIntensity` 仅是本地偏好；演示任务/成就不能当真实事实。若本地版正式部署，需另行指定真实持久化 adapter 并明确本地数据权限。

部署端注入 `window.weibuChatRespond`，或调用 `window.createWeibuChatTransport(真实已实现的端点)`。HTTP 返回 JSON `{text,persisted}`，或 NDJSON `status/delta/done/error`，done 可带 text、persisted。服务端应持久化用户消息及回复并执行授权业务命令；只有确认后才能向用户声称保存/修改成功。前端收到回复后 `refreshBusiness()` 重新投影数据库。停止等待不能证明服务端事务已撤销。无 AI 时，普通原话走原有 `capture`；携带引用、特定入口或规划视图上下文时，需新增 `captureContext`，未开放则保留输入并提示，不悄悄丢弃上下文。连接态尚无跨设备草稿持久化保证。

## 6. 复盘与状态材料

AI 根据自然语言确认对象和范围，直接查数据：短周期细看逐日事实；长周期按周/阶段聚合、展开关键事件，不机械地使用同一详细度。复盘不只陈述成功，应包含原计划、实际完成、未完成/延期、计划调整、受阻、任务结果和记录缺口，并区分事实、推断、用户感受。任务复盘按事项及行动的稳定 ID 查询全生命周期；状态复盘需要状态发生时间、用户反馈、采取措施及后续行动的关联。状态无记录时询问，不以完成率猜心情，不把相关性说成因果。

建议后端具备按日期及事项查询历史、原计划快照、变更记录、状态反馈及措施关联的能力（新增待确认）；首版可从可用 state/history 读取，不虚构材料。七日植物仅是可视化窗口，不限制 AI 查询范围。保留复盘原话及事实来源；只有经过用户明确纠正/确认或多次可靠证据支持才固化长期偏好。

## 7. 渐渐懂你

`preferences[]` 现有投影支持 id、title/text、source、evidence、strategy、status、active。建议后端扩展 evidenceRefs、effectiveFrom、updatedAt、version、scope；明确用户陈述与 AI 推断的区别。用户纠正后，旧条目保留历史并标为 superseded/rejected，新条目经统一业务命令写入，不能只改聊天文字。建议 `upsertPreference` / `supersedePreference`（待实现）；不把一次临时疲惫固化成长期偏好。UI 展开读取真实认知；AI 下次规划使用 active 记录。目标强度是独立全局软性控制，不在此重复配置。

## 8. 成就及程序职责

R30 的成就计算和 SVG 仍完整内嵌在 R31，不另交付运行依赖。`growthDays` 每日事实含 date/plannedUnits/completedUnits/goalMet/allMet/settled；缺失日期和明确零完成不同。成就采用四系列累计/恢复规则及特别纪念；程序按事实判定，AI 不生成奖章或改写历史。连接态建议将已经确定的成就持久化到 `achievements`（稳定规则 ID、达成日期、证据、规则版本），由统一业务层校验、幂等保存；前端确认数据变化后播放全局反馈。当前跨设备永久去重、日结算及历史查询尚未联调，不能声称已上线。

## 9. 联调顺序与验收

1. 确认 `/api/state` 返回真实 revision、today、timeZone、planningSettings、tasks/actions/plans/directions；对缺失字段按未知处理，不填演示数据。
2. 实现并启用 `setPlanningIntensity`，验证数据库回读后显示新档位；两次会话规划均读取该档位；模拟冲突或失败不伪造成功。
3. 结构化日程写入/修改/取消，含未知时间、重叠、跨日、时区和来源；AI 不把日程当可随意推迟的行动。
4. 启用全局 AI transport，确认 refs、context、revision 传递与服务端持久化；必要时实现 `captureContext`，不丢上下文。
5. 验证计划/保底线/叶片写回、撤销、版本冲突、opId 幂等、跨端刷新；先读后写，所有写入均服务端验证权限。
6. 验证四类复盘自然语言覆盖建议范围；按对象取真实历史；偏好纠正与后续规划生效；状态材料缺失明确说明。
7. 验证正式成就持久化、日结算及去重；不依赖 AI 判定。

部署示意（仅在后端实现扩展后开启）：
```js
await window.weibuData.mount(window.createWeibuDataAdapter('/api',[
  'setPlanningIntensity','editAction','captureContext'
]));
// 使用部署方确认的真实聊天端点，不是默认存在的 /api/chat。
window.weibuChatRespond = window.createWeibuChatTransport(confirmedChatEndpoint);
```
正式入口应在首屏之前注入数据 adapter，防止先展示演示数据。没有真实线上服务的扩展命令不可提前启用。R31 已通过 Chromium 390px 模拟接口测试：强度读写及 revision、日程已知/未知/取消、离线 rich capture、复盘入口与建议日期、AI 请求及连接态不重复传递本地强度。未连接真实后端、未测试外部日历、未验证 AI 的实际规划能力及后端事务。R30 UI、SVG、成就逻辑保留。
