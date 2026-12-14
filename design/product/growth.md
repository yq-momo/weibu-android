# 生长

## 规则

生长鼓励真实行动和持续恢复，不通过勋章促使用户虚增任务、不以缺失记录或零计划日评价用户。叶子=有效计划单元（见 [规划](planning.md)），单元所有成员完成才算一片完成叶；不按行动条数、现实日程、预计用时或模型声称计数。今日清单、完成进度和生长应与同一事实对应。

历史日终结算依据业务时区当地午夜之前有效的计划与执行事实；日终前取消的单元不计，日终后迁移不改变当时安排。逾期后补做不回填昨天，撤销修正旧信用，再完成不冒充原完成。未排入当天单元的行动完成不额外生成叶；没有可靠历史的日期为未知，不伪造零完成或连胜/中断。

保底达成为存在明确保底且全部达成；全完成为有计划且全部完成。二者不可互换。生长展示与成就按真实记录计算，不让 AI 直接发放或伪造达成。用户可回顾进展，不强制逐日完成。

## 当前实现与未决

- growth.py 从当前有效执行事件（扣除被撤销完成）、单元成员及变更日志重建历史日终状态；今日使用当前有效单元。历史创建或成员证据不足，异常/扫描超限降级 coverage。growthDays 给 plannedUnits、completedUnits、goalMet、allMet、settled；未来不结算。已连接 UI 使用服务端成就；历史缺失以未知呈现。今日页面可从真实当前单元计算进度。
- 小笺的详情窗口为七天。更早的日期使用同一结算逻辑，由带会话校验的 `GET /api/growth-week?end=YYYY-MM-DD` 读取，详情与页面的业务日和 revision 必须吻合。时间采用业务时区。当日基本目标已达成且证据完整时，`goalAt` 取所有当前有效基本单元完成与最近一次基本成员集合改变两者中较晚的时刻。达标后新增可选行动或同区调序不影响印记。撤销会按有效事实重算。缺少必要凭据就不补时间。
- 成就现行采用 r30.1 既有规则：行动日累计、全完成日累计/连续、保底日累计、明确中断后的恢复；阈值和证据以 growth.py 的 SERIES/evaluate 为准，不在此重复一份。稳定 ID 去重，重启可复算。未知日期断开连续判定；明确中断要求有计划却零完成，不将缺失日视为中断。不存在独立永久发放账本，规则阈值与长期性能仍可后续评审，不预设用户接受新规则。
- 不因历史叶子不足自动修改计划或增加勋章。叶子展示的后续改进须独立验证（RC8 已保留未整合的叶子研究）。若修改计划成员/移动规则，读 [规划](planning.md)；若修改完成/撤销及事项恢复，读 [行动](actions.md)。

## L3 证据定位

依据：[RC5](../RC5_持续推进与生长结算.md)、[RC8 整合清单](../RC8_整合清单.md)、[#13](https://github.com/yq-momo/weibu-android/pull/13)；源码 [growth.py](../../modules/growth.py) project_growth/evaluate、[business.py](../../modules/business.py) state、[今日与进度](../../frontend/views/today.js)、[生长页面](../../frontend/views/growth.js) growthData/growth；复验 [test_rc5_progress_growth.py](../../tests/test_rc5_progress_growth.py) test_growth_midnight_reversal_overdue_and_restart、test_achievement_thresholds_and_gap。
