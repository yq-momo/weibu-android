# 规划｜计划单元、安排、保底与待排

## 安排粒度与保护

- 拆解产生可执行行动，规划决定哪些行动何日推进。目标强度（轻松/适中/进取）是 AI 决策输入，不是完成率命令或固定工作小时数。以当前可执行行动、已有安排、现实日程、明确截止与容量、个人方法为依据；已排远期不是待安排，过期未完需要调整，不自动视为完成或悄悄删除。
- 近期三天具体编排，后四天给粗略推进方向；这是计划方法，不是禁止远期具体安排的存储约束。保底是当天连续前缀，后续是进阶；顺序表达建议，用户可跳做。保护已完成、部分完成及 core（不可动摇）单元，normal/flexible 提供调整空间。出现紧急任务先考虑可调整安排或协商，不无条件追加。
- 一个计划单元可含一个或多个行动，一个单元对应一个叶子。每天最多 8 个有效单元，不等于 8 条待办或固定六小时；多余行动留待安排。过大事项按行动拆，过小且适合一起执行的行动可共享单元；不要为填满叶子强行拆/塞。现实日程不是行动单元。

## 容量事实与程序门禁

- 时间估算≠实际耗时。按业务时区计算日程区间并集、区分已确认/含暂定占用；已知行动耗时与未知数量分开。没有容量时不得用 24 小时减占用推算可用工作时间。容量明确且计划超量时调整/协商；未知时长不填 0。
- 日程占用按业务日裁剪跨日区间后计算；计划事实由程序提供。
- schedule 仅非过去日期、活跃事项的唯一 pending 行动且未在其他有效单元；上限八单元为程序校验。保底只能形成连续前缀，reorderPlan 必须提供整日有效单元的完整顺序及 baselineCount；完成/部分完成单元位置与保底标记锁定，AI 还受 core 保护。AI 新建单元（含 moveUnit 重新安排）校验已知估算和不超明确容量，手动排期不受这条估算硬限制；不是所有编辑的全局容量不变量。
- unschedule/moveUnit 保留旧单元历史；当天或未来部分完成单元不能普通退回，过去的部分完成单元可将剩余 pending 移至新日期，不移动完成事实。setDirection 仅第 4–7 天（今天+3 至 +6）。
- 每个日期只使用一种精度。数据库禁止在有效方向日写入具体单元，也禁止在明细日写入有效方向。手动安排遇到已有方向的日期需在写入前说明冲突，不得静默撤销或把方向标成行动。日期进入前三天，仍保留原有方向。新建方向仍限第 4–7 天。
- 具体排期允许用户直接操作：普通未安排行动选择日期生成一个非保底单元，不需要模型；待判断事项和过期计划走原协商/调整路径。参见 [交互](interaction.md)。
- 仅在修改现实日程写入、时区校验或截止层级时追加 [时间事实](calendar.md)。若变更事项推进/挂起语义，读 [行动](actions.md)；若变更 AI 写入或确认，读 [授权](authority.md)。

## 手动目标、试排与采纳

- 「时间与目标」分开记录可用分钟和基本目标组数。自动、0 组和明确组数含义不同。当天还没排第一件事也可以先定目标。调整目标前可核对影响，修改容量不改变已有顺序。
- 试排只展示建议。用户选择整份、第一项或精简选项时，按展示的行动、日期、顺序、权限和当前版本再次核验。调换顺序仍是试排。时间段只用于展示能够连续完成的安排，采纳时按日保存。需要固定时段须另记现实日程。
- 用户明确改期时处理完整行动组。超出明确容量可查看整组减量方案，确认后退回待安排，保留原行动。主动退回的当天避免自动填回，用户点名重排可以解除。已开始、受保护或需要变更保底的组另作核验。

实现与回归见[单日试排](../../modules/mind_planner.py)、[跨日分配](../../modules/mind_horizon.py)、[连续时间段](../../modules/mind_windows.py)、[减量](../../modules/mind_relief.py)、[选择并采纳](../../tests/browser_choices.py)和[手动调整](../../tests/browser_rebalance.py)。

## 读取范围与待排池

- UI 和模型共享计划事实读取，但范围不同：页面包含近七日、过往未处理单元及存在有效单元的已排远期；模型 intake/plan 默认具体计划/方向/日程为业务日开始七天，候选可含远期截止及逾期摘要。readyActionIds 是程序权威待排集合，不能用七日窗口反推；UI 将 overdue 与待决事项、挂起事项分辨呈现。
- 现实日程范围及跨日时间切片见 [时间事实](calendar.md)。

## 七日矩阵与未定待办

- 七日内仅有方向的事项也有对应列。点列头可读真实的事项历史。确有完成、但未取得日期的记录单列在此前完成，不推断日期。独立行动不归到虚构事项。详情放宽到页面宽度，列名和进展不在每张卡上重复。
- 未定事项依照真实状态分别呈现原日期、问题、目标、暂放原因和已完成的历史。恢复暂放事项调用已有的手动 `resume`，确认清除暂放原因后按原版本写入。不主动发消息，不代替用户确定下一步，不自动排期。
- 回归覆盖 [横向浏览、跨日和高密度](../../tests/browser_planning_art.py) 与 [拖动、目标和回执](../../tests/browser_river_pages.py)。

## L3 证据定位

意图：[RC3 §E02](../RC3_历史复盘与个性化修订说明.md)、[RC2 §三](../RC2_首轮缺陷修订说明.md)、[RC5](../RC5_持续推进与生长结算.md)、[#3](https://github.com/yq-momo/weibu-android/pull/3) 经 #13 整合、[R1/R2](../ARCHITECTURE_WAVE1.md)。实现：[personalized.py](../../modules/personalized.py) assign / return_unit / _direct / planning_candidates；[gateway.py](../../modules/gateway.py) PROMPTS.plan / planning_facts / context_for / setDirection；[week_reads.py](../../modules/week_reads.py) read_week；[business.py](../../modules/business.py) state。回归：[test_rc3_history_methods.py](../../tests/test_rc3_history_methods.py) planning_facts_overlapping_calendar_and_unknown_estimates；[test_rc5_progress_growth.py](../../tests/test_rc5_progress_growth.py) ai_cannot_exceed_explicit_capacity、growth_midnight；[test_week_reads_r1.py](../../tests/test_week_reads_r1.py)；[browser_projection_rc2.py](../../tests/browser_projection_rc2.py)；[browser_experience_rc8.py](../../tests/browser_experience_rc8.py)。
