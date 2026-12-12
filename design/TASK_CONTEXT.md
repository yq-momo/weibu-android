# 微步｜跨域任务路由

仅当任务同时影响用户可见业务行为与代码、数据、权限、读取或界面时读取。纯产品判断走 [产品路由](product/README.md)；已知技术故障/符号走 [技术路由](TECHNICAL_TASKS.md)。本表只给共读关系，不复制规则；主单元先读，条件命中才补读。

| 跨域任务 | 产品 L2 主读 | 技术 L2 主读 | 条件补读 |
|---|---|---|---|
| 事项录入、拆解、推进、完成/撤销 | [actions](product/actions.md)、必要时 [repair](product/repair.md) | [ACTION](TECHNICAL_ACTION_HISTORY.md#action) | 数据/事务→[DATA/TX](TECHNICAL_ARCHITECTURE.md#data)；AI 写入→[AUTH](TECHNICAL_GATEWAY.md#auth)；排期事实→[WEEK](TECHNICAL_READS.md#week)；展示→[PAGE](TECHNICAL_PAGE.md#page)；历史/生长→[HISTORY](TECHNICAL_ACTION_HISTORY.md#history) |
| 排期、容量、现实日程与截止 | [planning](product/planning.md)、[calendar](product/calendar.md) | [WEEK](TECHNICAL_READS.md#week) | 单元状态/撤销→[ACTION](TECHNICAL_ACTION_HISTORY.md#action)；快照/时间窗口→[SNAPSHOT](TECHNICAL_READS.md#snapshot)；数据/事务→[DATA/TX](TECHNICAL_ARCHITECTURE.md#data)；AI 改写→[AUTH](TECHNICAL_GATEWAY.md#auth)；展示→[PAGE](TECHNICAL_PAGE.md#page) |
| 删除、替换、纠正 | [repair](product/repair.md) | [ACTION](TECHNICAL_ACTION_HISTORY.md#action) | 事务/历史→[TX](TECHNICAL_ARCHITECTURE.md#tx)、[HISTORY](TECHNICAL_ACTION_HISTORY.md#history)；AI 提案→[AUTH](TECHNICAL_GATEWAY.md#auth) |
| 个人方法与长期认知 | [learning](product/learning.md) | [ACTION](TECHNICAL_ACTION_HISTORY.md#action) | 数据版本→[DATA](TECHNICAL_ARCHITECTURE.md#data)；AI 写入→[AUTH](TECHNICAL_GATEWAY.md#auth)；方法范围读取→[SNAPSHOT](TECHNICAL_READS.md#snapshot) |
| 自省、交流、反馈与消息队列 | [reflection](product/reflection.md)、[conversation](product/conversation.md) | [REFLECTION](TECHNICAL_CHAT.md#reflection) | 队列/重试→[JOB](TECHNICAL_CHAT.md#job)、[ATTEMPT](TECHNICAL_CHAT.md#attempt)；证据窗口→[SNAPSHOT](TECHNICAL_READS.md#snapshot)；持久化认知→[AUTH](TECHNICAL_GATEWAY.md#auth) |
| 历史复盘与生长结算 | [review](product/review.md)、[growth](product/growth.md) | [HISTORY](TECHNICAL_ACTION_HISTORY.md#history)、[SNAPSHOT](TECHNICAL_READS.md#snapshot) | 消息可见性→[JOB](TECHNICAL_CHAT.md#job)；完成/撤销→[ACTION](TECHNICAL_ACTION_HISTORY.md#action) |
| AI 权限、提案、审批与回执 | [authority](product/authority.md) + 受影响的业务单元 | [AUTH](TECHNICAL_GATEWAY.md#auth) | 队列/重试→[JOB](TECHNICAL_CHAT.md#job)、[ATTEMPT](TECHNICAL_CHAT.md#attempt)；提交原子性→[TX](TECHNICAL_ARCHITECTURE.md#tx) |
| 页面、卡片、编辑与 Android 组装 | [interaction](product/interaction.md) + 被展示的业务单元 | [PAGE](TECHNICAL_PAGE.md#page) | 聊天 UI→[JOB](TECHNICAL_CHAT.md#job)；数据投影→[WEEK](TECHNICAL_READS.md#week)、[SNAPSHOT](TECHNICAL_READS.md#snapshot)；新增持久化字段→[DATA/TX](TECHNICAL_ARCHITECTURE.md#data) |
| 新字段、命令、触发器或端到端能力 | 定义该行为的产品单元 | [DATA/TX](TECHNICAL_ARCHITECTURE.md#data) | 行动/历史→[ACTION](TECHNICAL_ACTION_HISTORY.md#action)、[HISTORY](TECHNICAL_ACTION_HISTORY.md#history)；模型访问→[AUTH](TECHNICAL_GATEWAY.md#auth)；读取→[WEEK](TECHNICAL_READS.md#week)、[SNAPSHOT](TECHNICAL_READS.md#snapshot)；展示→[PAGE](TECHNICAL_PAGE.md#page) |
| 架构回退、整合与验收 | 仅当用户行为改变时补对应产品单元 | [EVOLUTION](TECHNICAL_EVOLUTION.md#evolution)、[VERIFY](TECHNICAL_EVOLUTION.md#verify) | 按受影响技术契约补读；测试入口见 [开发与验收](DEV_PREVIEW.md) |

## 读取规则

- 同一任务先合并两侧主读及命中的条件依赖，去重后一次取齐；已读单元不重复加载。
- 不因某单元的 L3 链接继续递归加载全部引用。修改实现或验证实现事实时，才读取对应源码、测试和当前候选证据。
- 只改变文案/展示且不改变业务字段、命令或读取投影时，不加载无关数据事务、权限和历史知识。
- 若产品规则未确定，提交用户确认；不能用当前实现替代产品意图。若实现与契约不一致，记录差异并核对授权。
