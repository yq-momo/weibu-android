# RC6：首批 AI 写入权限与设置精简

基线：RC5；不覆盖历史版本，不改现有 APK 构建分支及签名。

- 移除设置中的 AI 入口位置与大小，保留原悬浮入口。
- 权限覆盖当前网关 WRITE 的全部 20 种业务命令：录入与拆解（createItem/decompose）、计划安排（schedule/unschedule/moveUnit/reorderPlan/setDirection）、事项修改与暂缓（editAction/setItemScope/suspend/resume/waitForFeedback/finishItem/reopenItem）、现实日程（createCalendar/editCalendar/cancelCalendar）、长期个人认知（setMethod/setKnowledge/retireKnowledge）。前三类默认自主，支持确认或禁止。后两类默认确认，只支持确认或禁止。结束/重开事项始终需要确认，复盘快捷入口仍强制只读。
- 权限设置使用独立本地认证 API GET/POST /api/ai-permissions，用户手动业务命令不受影响。权限在当前事务内判定；禁止命令导致整批业务修改不执行，保存真实回复和原话；确认命令仍经 RC2 持久化预览与用户确认。旧提案和在途模型结果因修改权限推进 revision 而失效；拒绝旧提案后可重新提出。模型提示词包含当前有效权限，但程序才是最终执行者。设置持久化到 ai_permission_history 追加式记录，空库使用原默认权限，损坏策略按禁止处理。未改变种子库及 user_version。
- 对新增可确认类别补充已有任务/行动/计划的原值预览；别名仍使用原有提案显示机制。
- 范围：当前正式 HTTP/Chat 网关，不是模型读取隐私隔离，也不开放 AI 修改权限；未接入正式网关的历史研究 worker 不在权限覆盖承诺内。未新增导入导出、后台任务或更新服务。Android 实际安装、真实模型和升级仍待实测。
- 测试：49 项后端（含7项新增），25 项 Chromium 检查（含3项新增）。最初全量浏览器批次在任务投影脚本超时，单独重跑该脚本及剩余 RC1 脚本成功。日志见 tests/rc6-*.txt。
