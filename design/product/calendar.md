# 时间事实｜现实日程与截止层级

## 时间语义

- 现实日程表示用户明确给出的客观时间安排，不是 AI 建议执行时段。必须有真实时间、时区；不清楚询问，不自动移动现实日程。事项截止 ≠ 行动截止 ≠ 阶段目标日 ≠ 建议安排日；不要复制或推断层级的硬截止。

## 实现边界

- 当前时间区间支持带时区的开始/结束，结束必须晚于开始且偏移与时区一致；未实现全天/模糊时间/可协商日程及完整前置依赖硬约束。
- 规划日历呈现从今天起七天的日程切片。今日页只呈现行动，日程和日期仍可在规划中加入同一条引用。跨日事件按业务时区切片（午夜边界以当天结束显示 24:00）。地点和备注按日程版本存入独立记录，周视图仍按天切片。编辑用 `mind.eventIntervals` 中的完整起止与原时区。日程占用并集、估时与容量判断集中在 [规划](planning.md)；历史移走的日程见 [复盘](review.md)；AI 改现实日程的确认见 [授权](authority.md)。

从「规划 → 日历」可以直接记日程、编辑和取消，无需模型。起止时间由用户填写，跨午夜需明确结束日期。遇到不存在或有歧义的本地时间，请重新确认。只改地点或备注会保留原始时间精度。取消前展示整场范围，需用户确认。详见[编辑器](../../frontend/ui/event-editor.js)、[版本与时区](../../modules/mind_calendar.py)、[跨日回归](../../tests/browser_event_editor.py)和[时区测试](../../tests/test_mind_calendar.py)。

日历按日内起始时间阅读。至少三段可确定时间或发生重叠时出现时段尺，重叠依据日内区间交集，边界相接不算冲突。色条只表达时段，不能据此推算空闲或可工作时间。多于四重重叠时共用末轨，完整列表始终保留。

## L3 证据定位

意图：[RC3 §E02](../RC3_历史复盘与个性化修订说明.md)、[RC8 第三轮](../RC8_UI_第三轮_情境化待办契约.md)。实现：[gateway.py](../../modules/gateway.py) planning_facts（真实日程区间）；[business.py](../../modules/business.py) _direct（calendar 字段及时间校验）；[week_reads.py](../../modules/week_reads.py) read_week（时区切片）。回归：[test_rc3_history_methods.py](../../tests/test_rc3_history_methods.py) planning_facts_overlapping_calendar_and_unknown_estimates；[test_week_reads_r1.py](../../tests/test_week_reads_r1.py)；[browser_adaptive_intake_rc8.py](../../tests/browser_adaptive_intake_rc8.py)。
