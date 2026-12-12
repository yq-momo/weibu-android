# 时间事实｜现实日程、截止层级与容量依据

## 时间语义

- 现实日程表示用户明确给出的客观时间安排，不是 AI 建议执行时段。必须有真实时间、时区；不清楚询问，不自动移动现实日程。事项截止 ≠ 行动截止 ≠ 阶段目标日 ≠ 建议安排日；不要复制或推断层级的硬截止。
- 时间估算≠实际耗时。按业务时区计算日程区间并集、区分已确认/含暂定占用；已知行动耗时与未知数量分开。没有容量时不得用 24 小时减占用推算可用工作时间。容量明确且计划超量时调整/协商；未知时长不填 0。

## 实现边界

- 当前时间区间支持带时区的开始/结束，结束必须晚于开始且偏移与时区一致；未实现全天/模糊时间/可协商日程及完整前置依赖硬约束。
- 现实日程当前切片也仅近七天；不能宣称远期日程全投影。跨日事件按业务时区切片（午夜边界以当天结束显示 24:00）。现实日程投影为时间切片，无已持久化地点接口。规划中的已知估算硬校验与保护规则见 [规划](planning.md)；历史移走的日程见 [复盘](review.md)；AI 改现实日程的确认见 [授权](authority.md)。

## L3 证据定位

意图：[RC3 §E02](../RC3_历史复盘与个性化修订说明.md)、[RC8 第三轮](../RC8_UI_第三轮_情境化待办契约.md)。实现：[gateway.py](../../modules/gateway.py) planning_facts（日程并集、未知估时、明确容量）；[business.py](../../modules/business.py) _direct（calendar 字段及时间校验）；[week_reads.py](../../modules/week_reads.py) read_week（时区切片）。回归：[test_rc3_history_methods.py](../../tests/test_rc3_history_methods.py) planning_facts_overlapping_calendar_and_unknown_estimates；[test_week_reads_r1.py](../../tests/test_week_reads_r1.py)；[browser_adaptive_intake_rc8.py](../../tests/browser_adaptive_intake_rc8.py)。
