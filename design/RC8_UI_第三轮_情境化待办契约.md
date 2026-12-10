# RC8 UI 第三轮：情境化展示与可重复验收

## UI 变化（仅前端与 Android HTML 镜像）
- 使用墨灰正文、天青时间/地点、暖金父级截止与必要条件、陶红行动截止；保留植物、生长、完成和导航的绿色。取消规划待办的常态重边框。
- 今日、日历、全局、未定待办、已有行动的排期确认复用 taskInfo。收起展示行动、短完成标准、真实存在的必要约束、预计用时与优先级；详情使用一个展开图标。旧长标题和完成标准原文不改写，展开可读；今日可在详情中明确编辑，兼容原双击。
- 普通 AI 安排日期不进入单行动元数据；规划日历和排期提案本身仍应显示所选日期。已过期计划的原安排保留明确待调整提示。
- 固定现实日程在今日单独列出，以真实时间优先；不加入行动勾选、叶片或计划容量。地点仅在真实提供时展示。
- 当前事项级 due_at 只标作事项截止。远期父级日期在详情，距今天 2 天以内（含已过期）可在清单提示，行动硬截止始终展示（完成后保留详情）。2 天是初始 UI 策略，不是业务规则。阶段 target_date 是目标日，不冒充硬截止。优先级仅接受明确 high/urgent 语义，不从日期推测。
- 详情完整保留所属事项/阶段、完整名称/完成标准、截止日期、备注、前置条件。必要条件展示前两条及其余数量，展开查看全部；不得无提示省略。

## 业务接口待对接（本轮不改 Python、数据库、AI 提示词）
目前 `/api/state` 返回 `tasks[].due_at`、`actions[].itemId`、`completionCriterion`、`minutes`、`note`；`schedules[]` 返回日期、起止时刻。数据库有 `actions.stage_id`、`stages.target_date`，但没有投影。现有 action/calendar 命令不支持独立截止或地点等字段。请业务负责人评估以下可选结构并统一命令、确认提案、投影及编辑校验：
- `actions[].stageId` 与 `stages[] {id,itemId,title 或 outcome,targetDate?,dueAt?}`。同一事项内才能关联，`targetDate` 代表目标日，`dueAt` 才是明确硬截止。
- `actions[].actionDueAt`（ISO 日期或带时区日期时间）、`location`（仅对执行有意义）、`essentialConditions`（字符串数组，必要条件）、`priority`（high/urgent，可空）、`prerequisites`（当前 UI 支持字符串，业务最终类型需对齐）。
- `schedules[].location` / `note` 可空，固定时间仍由现实日程拥有，不能把建议执行时间写成日程。
- 数据时间需按业务时区规范化后投影。父级截止不复制到行动，AI 计算的最晚建议启动时间不写成用户指定的截止。未知字段保持空，禁止根据自由文本自动假造。
- AI 提示词应生成精简可执行标题、短完成标准，结构化日期/地点/必要条件。程序必须校验字段、层级引用、时区、格式与时间逻辑；不合格提案修正后再确认，保留原始输入。具体阈值由业务实测决定。
- 确认卡片中的新增字段需同步包含在 before/after 真实快照中。当前 UI 仅用现有行动快照关联展示上下文，新增/编辑字段仍需业务确认契约扩展。

## 验收
1. `python -m unittest discover -s tests -q`（55项）
2. `WEIBU_SCREENSHOTS=/tmp/ui python tests/browser_ui_rc8.py`（既有8项浏览器回归，外部模型 mock）
3. `WEIBU_SCREENSHOTS=/tmp/ui python tests/browser_adaptive_actions_rc8.py`（9项检查：真实 DB 5 项，拟议字段模拟投影与隔离 4 项）
4. `python tests/browser_adaptive_intake_rc8.py`（3条自然语言经 UI/实际聊天 API/模拟模型/SQLite，日程确认前不写入）
测试使用临时数据库、Chromium，不使用真实模型；模拟投影不持久化，不能据此声称新增业务已上线。真机未复测。
