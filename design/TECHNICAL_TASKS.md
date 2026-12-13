# 技术任务路由（供 L1 整合）

按任务/符号直达 L2，不是必读顺序。支持范围读取时取 `## ID` 到下一同级标题；否则读所属包。并取所需单元/包，已读不重复。补读仅当触及条件；不递归加载所有引用。具体 L3 源码、测试函数与历史证据见单元，修改时查当前源码。未覆盖情境沿调用者/被调用者扩大范围，不猜测契约。涉及用户行为时补读 [产品任务路由](product/README.md)；两侧同时变化时用 [跨域任务路由](TASK_CONTEXT.md)。纯技术故障不必加载全部产品知识。

## ID → 知识包

| ID | design/ 下文件 |
|---|---|
| DATA, TX | [ARCHITECTURE](TECHNICAL_ARCHITECTURE.md) |
| JOB, ATTEMPT, REFLECTION | [CHAT](TECHNICAL_CHAT.md) |
| AUTH | [GATEWAY](TECHNICAL_GATEWAY.md) |
| WEEK, SNAPSHOT | [READS](TECHNICAL_READS.md) |
| ACTION, HISTORY | [ACTION_HISTORY](TECHNICAL_ACTION_HISTORY.md) |
| PAGE | [PAGE](TECHNICAL_PAGE.md) |
| EVOLUTION, VERIFY | [EVOLUTION](TECHNICAL_EVOLUTION.md) |

## 任务 / 代码线索 → 首读 + 条件补读

| 情境 / 定位符号 | 首读 | 条件补读 |
|---|---|---|
| 丢回执、重复写、revision 冲突 / command-status、command | TX | UI→PAGE；聊天→JOB |
| 队列停滞、取消、重启、旧补录 / delivery_head、MANUAL_RECEIPT、interpret | JOB | 同步回执/版本→TX；领取/错误→ATTEMPT；待批→AUTH |
| 模型换代、迟到错误、租约 / bind_model、publish_config、retry_attempt | ATTEMPT, JOB | 提案或权限→AUTH；上下文过期→SNAPSHOT |
| 新增命令、审批、别名 / commit_proposal、check_aliases、DIRECT/WRITE | AUTH, TX | 公共动词→DATA,ACTION；派发→JOB；结算→ATTEMPT |
| 午夜、知识到期、读撕裂 / ReadWindow、capture_initial_frame | SNAPSHOT | 周事实→WEEK；提案/审批→AUTH；重试→ATTEMPT |
| 候选、七天窗口、日程切片 / read_week、planning_facts、state | WEEK, SNAPSHOT | 写排期→ACTION,TX；UI→PAGE；AI 动词→AUTH |
| 撤销、保护、等待反馈、方法引用 / assign、_direct、advancement_basis | ACTION | 改写→TX；AI→AUTH；生长→HISTORY；展示→PAGE |
| 历史复盘漏召回、生长缺证 / calendar_history、history_at、project_growth | HISTORY | 跟踪→DATA,TX；撤销→ACTION；模型复盘权限→AUTH |
| 自省 / Reflections、ReflectionSkill | REFLECTION | 权限→AUTH；调度→JOB,ATTEMPT；时间一致性→SNAPSHOT；历史证据→HISTORY |
| 字段、触发器、追踪 / TRACKED、sqlite_master | DATA, TX | 行动→ACTION；历史→HISTORY；展示→PAGE；模型写→AUTH；上下文→WEEK,SNAPSHOT |
| 界面、时长、发件箱、镜像 / taskInfo、projectBusiness、chat_queue_ui、render_page、prepare_android | PAGE | 写→TX；聊天→JOB；行动→ACTION；计划→WEEK；打包验收→VERIFY |
| 离线样例、空库与种子隔离 / prepare_demo、require_empty_seed、preview_server | PAGE | 构建→[开发与验收](DEV_PREVIEW.md#android-准备与构建)；预览隔离→[用例](../tests/test_offline_preview.py) |
| 回退、整合、验证证据 / ARCHITECTURE_WAVE1、preview-ci.yml | EVOLUTION, VERIFY | 受影响契约；镜像→PAGE |

gateway.py 等多职责文件按符号而非目录自动匹配。整合者可摘入全局 L1，不在 L0 复制本表；旧 #19 的 READS_UI 按单元迁至 READS/PAGE/ACTION_HISTORY/EVOLUTION。
