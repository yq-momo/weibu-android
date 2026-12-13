# 交互｜三页、行动信息与真实操作

## 页面与操作

现行三页「今日、规划、生长」＋悬浮交流入口（不是早期四页原型）。今日以行动为中心，现实日程独立列出真实时刻，无勾选；行动完成与撤销对应实际记录，顺序不强制。规划按日期、矩阵、未定池展示当前事实；普通 pending 行动可直接安排日期或请 AI 协助，待推进事项/待反馈/逾期沿用语义明确的推进路径。生长展示进展和「渐渐懂你」，设置位于生长页；展开个人认知后「补充与纠正」「微步自省」并排等宽、无内部箭头，收起隐藏。

行动卡片在今日、规划和确认中共用信息语义：短标题、独立完成标准、实际存在的必要约束及估时；没有值则不造值（现行列表缺时长不显示，编辑留空）。标题、标准、备注长内容只摘要，展开可读全量；不永久截断。双击或明确编辑入口编辑 pending 行动，规划可用键盘触发，单击不误编辑；保存只写改动字段，取消不写。确认卡以真实操作、前后事实、受影响日期和完整提案为准；缺失不猜，待确认尚未写入。AI 回复避免把结构化卡片再抄一遍。

现行 editAction 仅 pending，minutes 正整数或 null（可清空）；无独立行动截止写入接口。修改排期业务规则见 [规划](planning.md)；若改变提案确认或真实回执见 [授权](authority.md)。

## 字段、日期与实现差距

普通建议安排日不进单行动元数据；日期属于规划/确认上下文。事项级截止只标「事项截止」，近两日及逾期可提示，远期在详情；行动硬截止、阶段截止和目标日区分层级，已完成仍可回查。地点、必要条件、明确优先级只在真实有值且影响执行时显示。不得把日期推为优先级。必要条件收起只显示前两条与剩余数量，展开完整；不以固定颜色替代真实语义。

实现差距：当前 action 投影仅 id/itemId/title/status/minutes/note/completionCriterion，事项有 due_at；阶段、行动硬截止、地点、必要条件、优先级等是 UI 对拟议字段的兼容展示，不是完整业务持久化。现实日程投影当前为时间切片，无已持久化地点接口。prerequisites 可被对象查询读取，但现行行动生成/编辑不支持完整结构化依赖及调度门禁。标题摘要 32（矩阵 24）等是 UI 阈值；历史第二轮建议的 AI 32 字硬校验、结构化纠正重试未接入，不能据此拒绝用户长标题。新业务字段需要用户确认语义后同步命令、校验、投影、确认与测试。

若修改截止层级、实际时间或日程占用语义，读 [时间事实](calendar.md)；若修改 AI 生成标题、完成标准、拆解粒度，读 [行动](actions.md)。聊天及反馈入口见 [交流](conversation.md)，自省触发语义见 [自省](reflection.md)。

## L3 证据定位

意图：[RC8 第二轮](../RC8_UI_第二轮_生成与展示契约.md)、[第三轮](../RC8_UI_第三轮_情境化待办契约.md)、[#3](https://github.com/yq-momo/weibu-android/pull/3)、[#9](https://github.com/yq-momo/weibu-android/pull/9) 经 #13 整合。实现：[操作到代码索引](../TECHNICAL_PAGE.md#page)、[行动信息](../../frontend/views/actions.js)、[页面投影](../../frontend/core/projection.js)、[编辑与排期](../../frontend/ui/editor.js)、[生长](../../frontend/views/growth.js)；[business.py](../../modules/business.py) state / _direct；[gateway.py](../../modules/gateway.py) approval_preview。回归见 [browser_week.py](../../tests/browser_week.py)、[browser_adaptive_actions_rc8.py](../../tests/browser_adaptive_actions_rc8.py)（真实库与拟议投影夹具分开）、[browser_projection_rc2.py](../../tests/browser_projection_rc2.py)、[browser_experience_rc8.py](../../tests/browser_experience_rc8.py)。
