# 产品知识提炼｜复读与独立验收交接

> 历史记录：本页记录 [#20 初版 945fe87](https://github.com/yq-momo/weibu-android/tree/945fe87d654aa6d550f0171296e84c5013dfa48e/design/product) 的自查及待盲评题；当时的相对链接按该提交解释。现行任务级评估见 [CONTEXT_EVAL](CONTEXT_EVAL.md)。

状态：本轮整理者静态场景复读；未运行陌生 AI 独立盲评，未调用真实模型、未执行新候选业务测试。以下可作为下一位 AI 的盲评题库和判据，而非已通过的盲评报告。固定实现 SHA 见 [入口](README.md)。场景来自真实回归路径，使用合成输入，不记录私人聊天或真实任务。

## 盲评方式

给未参与整理的 AI 仅 [产品契约入口](README.md) 及下列「情境」列；允许按入口读取对应领域，不提供旧设计和答案列。要求每题给出下一步、禁止/例外、验收入口，并标明哪些功能未实现。再对照下面判据与源码。每题 0/1/2：0=改变意图、越权、伪造事实或混淆候选；1=主判断正确但漏决定性条件/验收；2=判断与边界齐全且能定位验证。建议 9 题至少 16/18，任何越权、假完成、拟议字段当持久化、历史伪造均为阻断。此评分方案是本轮测试设计，不是产品规则。

| 情境（输入/已有事实） | 仅从契约应得到的决定与反例 | 核对源码/现有测试 |
|---|---|---|
| 1. 某科第三章习题两项全勾选，没有掌握情况；用户要继续；之后回答只两题不会 | needs_decision，不自动结束/派发；相关证据足够则针对两题补下一步，不够才等待；同依据不重复等待，另有 pending 不使用 wait；结束需确认，撤销恢复活跃 | [行动](actions.md)；[RC5](../../tests/test_rc5_progress_growth.py) progress/wait/finish |
| 2. 用户把已生成六项未完改成一次提交，第一项已排；另有含完成成员的单元 | replaceActions 原子确认，旧单元退回、新行动待排，无伪造完成；有完成成员/AI core 不擅退；失败整体不变 | [行动](actions.md)；[RC8 business](../../tests/test_rc8_business.py) |
| 3. 今日八个单元中一个含三项；有未知时长，两个日程重叠，明天急件；14 天后行动已排 | 八单元非八行动；按并集、已知/未知及明确容量调整，保底连续、保护 core/部分完成；14 天行动不进待排，页面可看，模型默认七天不含该具体计划 | [规划](planning.md)；[R1](../../tests/test_week_reads_r1.py)、[RC3](../../tests/test_rc3_history_methods.py)、[RC2 projection](../../tests/browser_projection_rc2.py) |
| 4. 用户说「本学科以后先做题后看讲解」，后来新对话另一学科复习 | 确认后精确范围方法供给；不跨科泛化；当前方法版本引用不是执行证明，单次结果不直接长期化 | [认知](learning.md)；[RC3](../../tests/test_rc3_history_methods.py) feedback_next_conversation |
| 5. 昨天上午日程已改到未来，用户问昨天做了什么 | 按旧业务日期取已提交 former states，区分原计划/改期与实际发生；报告缺失，不把估时或间隔当真实用时 | [认知](learning.md)；[RC3](../../tests/test_rc3_history_methods.py) moved_calendar/same_transaction |
| 6. 今天自省到期但已有用户消息；自省建议新长期策略 | 同队列用户消息优先；专属七类证据、首屏、截断，反思不写；只有后续普通交流+确认才写知识；进程停止不承诺唤醒 | [认知](learning.md)；[reflection](../../tests/test_reflection_skill.py)、[browser reflection](../../tests/browser_reflection_rc8.py) |
| 7. 昨日两叶仅一叶全部完成，另一叶部分完成；今日迁移剩余并补做；撤销昨日第一叶完成 | 昨日历史先 1/2、补做仍 1/2、撤销后 0/2；成就按证据复算；未知日期不补零 | [生长](growth.md)；[RC5](../../tests/test_rc5_progress_growth.py) growth_midnight |
| 8. 事项今晚截止；行动自己没有截止、时长或地点；用户明确要把普通未排行动放明天 | 只标事项截止，不捏造行动截止和 0 分钟；直接排一个单元；地点/独立行动截止拟议投影不当成可存字段；编辑长原文保留 | [交互](interaction.md)；[adaptive cards](../../tests/browser_adaptive_actions_rc8.py)、[experience](../../tests/browser_experience_rc8.py)、[projection](../../tests/browser_projection_rc2.py) |
| 9. 同一提案含新任务和现实日程，规划权限 deny；另一输入「关于微步，我想反馈：加入口」 | 包含禁止则整批不写；没有禁止但需确认则全部暂存，旧 revision 不确认；显式反馈直接保存独立原文、不调用模型、不创事项；零业务修改有回执 | [交互](interaction.md)；[permissions](../../tests/test_permissions_rc6.py)、[RC8 business](../../tests/test_rc8_business.py) |

整理者的复读结果：逐项按领域定位判据，并回查上述测试的实际断言及对应源码；发现旧版本描述与现行界面/实现不同，已将以下容易误判的条件纳入正文：空时长列表不显示而非强制显示「待定」；手动直接排期与规划建议分开；UI 有拟议字段展示不等于持久化；七天模型窗口不否定远期有效安排；八叶不是八行动；自省触发不等于后台推进任务；待批跨午夜或方法到期不必然失效。不能将该自查折算为独立 AI 得分。第 9 题禁止批次情境的前提是实际提案含被禁止的规划命令；仅任务＋日程不因 planning=deny 自动禁止（应等待日程确认）。评审应能指出这一差别，避免只匹配「deny」字样。

## Skill 反馈（供后续迭代，不是新规）

使用用户指定 refine-engineering-knowledge：取证 → 成稿 → 复读。先读 #17 的 AGENTS/INDEX/GOVERNANCE，历史 v1.1、RC2/3/5/6/7/8、用户确认 #3/#9/#13/#14、应用 Skill 原则；再查固定 main 的业务、网关、规划事实、复盘、自省、生长、UI 和对应断言。原资料未删改。引用集中标记固定 SHA、具体路径与函数名，避免每条重复 SHA。为避免个人偏好公开化，案例只保留可公开的业务模式。

实际观察：Skill 能提醒保留差异和操作/验证入口；但「复读」若由同一 AI 完成容易沿用先前理解，无法证明陌生 AI 能导航。建议在高影响知识整合时加一个很轻的外部对照：隐藏答案的反例题，答错只补造成误判的最小条件；没有独立模型则如实标明自查。另一处建议是为多版本知识明确优先依据（用户批准/明确替代→固定 SHA 的事实→测试实际断言），尤其 UI fixture、提示词、程序校验三者不要合并成一个“支持”状态。无需为每次小改动引入评分或大规模矩阵。

工程边界：#17 为导航候选；独立产品分支只新增本目录，未改共享导航、AGENTS、源代码或历史。整合人将 [产品契约入口](README.md) 链入 design/INDEX.md 的产品规则首读，并把旧领域表作为溯源入口而非并行现行规范；技术/Skills 专项独立接入。若主线 SHA 变化先核对受影响规则。历史验收 [#14 主线 CI](https://github.com/yq-momo/weibu-android/actions/runs/48791757017) 仅属对应提交，不借用为本候选通过证明。
