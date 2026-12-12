# 交互与授权

## 页面与信息契约

现行三页「今日、规划、生长」＋悬浮交流入口（不是早期四页原型）。今日以行动为中心，现实日程独立列出真实时刻，无勾选；行动完成与撤销对应实际记录，顺序不强制。规划按日期、矩阵、未定池展示当前事实；普通 pending 行动可直接安排日期或请 AI 协助，待推进事项/待反馈/逾期沿用语义明确的推进路径。生长展示进展和「渐渐懂你」，设置位于生长页；展开个人认知后「补充与纠正」「微步自省」并排等宽、无内部箭头，收起隐藏。

行动卡片在今日、规划和确认中共用信息语义：短标题、独立完成标准、实际存在的必要约束及估时；没有值则不造值（现行列表缺时长不显示，编辑留空）。标题、标准、备注长内容只摘要，展开可读全量；不永久截断。双击或明确编辑入口编辑 pending 行动，规划可用键盘触发，单击不误编辑；保存只写改动字段，取消不写。确认卡以真实操作、前后事实、受影响日期和完整提案为准；缺失不猜，待确认尚未写入。AI 回复避免把结构化卡片再抄一遍。

普通建议安排日不进单行动元数据；日期属于规划/确认上下文。事项级截止只标「事项截止」，近两日及逾期可提示，远期在详情；行动硬截止、阶段截止和目标日区分层级，已完成仍可回查。地点、必要条件、明确优先级只在真实有值且影响执行时显示。不得把日期推为优先级。必要条件收起只显示前两条与剩余数量，展开完整；不以固定颜色替代真实语义。

实现差距：当前 action 投影仅 id/itemId/title/status/minutes/note/completionCriterion，事项有 due_at；阶段、行动硬截止、地点、必要条件、优先级等是 UI 对拟议字段的兼容展示，不是完整业务持久化。现实日程投影当前为时间切片，无已持久化地点接口。prerequisites 可被对象查询读取，但现行行动生成/编辑不支持完整结构化依赖及调度门禁。标题摘要 32（矩阵 24）等是 UI 阈值；历史第二轮建议的 AI 32 字硬校验、结构化纠正重试未接入，不能据此拒绝用户长标题。新业务字段需要用户确认语义后同步命令、校验、投影、确认与测试。

## 写入确认与真实回执（其他领域共用）

- 用户明确的手动操作走直接业务命令和真实回读；AI 走 apply_changes 提案。五组 AI 权限：录入拆解、规划、行动修改默认 auto，可改 confirm/deny；现实日程、长期个人认知默认 confirm，只可 confirm/deny。无论组权限，AI 删除/替换行动或删除事项、结束/重开事项、现实日程、长期认知一律须确认。AI 不可完成/撤销、改设置/规则；复盘快捷入口及自省只读。
- 同批存在禁止则整批不写；存在必须确认或 confirm 则整个提案暂存，拒绝不写；确认只能接受保存的原提案、当前版本与权限，不接受篡改或用新 revision 套旧提案。业务数据变化或权限变化会使旧提案失效；当前已保存提案仅跨午夜或方法到期未必失效（确认时仍校验适用方法等），额外提案有效期未定。空提案可回复但不能声称改了任务，程序给零业务修改回执；committedCommandCount 不是验证 AI 所有自由文本。
- 直接操作包含完成/撤销、创建行动、设置强度等；AI 专用 finishItem/reopenItem/setDirection/waitForFeedback 并非同名手动 HTTP 命令。保持两套权限语义，不把模型提示词当程序门禁。

## 交流与反馈

用户原话先持久化（环回不可达则本地发件箱），普通聊天按 FIFO；等待可取消、处理中不可假取消，关闭聊天不阻断服务内工作，完全关闭 App 不保证后台继续。未发送/取消原话保留记录但不进入普通模型上下文及复盘。连接故障退避、阻断错误等配置恢复；未读用原聊天入口呼吸而非新增干扰。回执丢失核对 opId/请求身份，不盲目重发。实现与并发边界查 [首批架构交接](../ARCHITECTURE_WAVE1.md)，不在产品文档复制技术状态机。

「微步使用建议」是产品反馈，不是个人认知或行动。显式入口或已支持前缀直接保存原文、时间、版本及稳定 ID，可查看/导出，不走模型、不增加业务 revision；同 ID 重试不重复。普通自然语言尚不能保证全部识别。产品反馈与针对当前任务的纠正、长期认知明确分离。

依据：[RC2](../RC2_首轮缺陷修订说明.md)、[RC6](../RC6_AI权限与设置精简.md)、[RC7](../RC7_产品反馈与版本更新.md)、[RC8 第二轮](../RC8_UI_第二轮_生成与展示契约.md)、[第三轮](../RC8_UI_第三轮_情境化待办契约.md)、[用户确认消息机制](../RC8_异步消息队列审议修订.md)、[#3](https://github.com/yq-momo/weibu-android/pull/3)、[#9](https://github.com/yq-momo/weibu-android/pull/9)、[#13](https://github.com/yq-momo/weibu-android/pull/13)、[#14](https://github.com/yq-momo/weibu-android/pull/14)。源码 [frontend/index.html](../../frontend/index.html) taskInfo/projectBusiness/editTask/openPoolSchedule/growth，[gateway.py](../../modules/gateway.py) WRITE/PERMISSION_GROUPS/commit_proposal，[server.py](../../server.py) DIRECT/聊天分流。复验 [browser_adaptive_actions_rc8.py](../../tests/browser_adaptive_actions_rc8.py)（真实库与拟议投影夹具分开）、[browser_projection_rc2.py](../../tests/browser_projection_rc2.py)、[browser_experience_rc8.py](../../tests/browser_experience_rc8.py)、[test_permissions_rc6.py](../../tests/test_permissions_rc6.py)、[test_engineering_contracts.py](../../tests/test_engineering_contracts.py)、[test_rc8_business.py](../../tests/test_rc8_business.py)、[browser_chat_queue.py](../../tests/browser_chat_queue.py)。
