# 微步 APP RC2 · 首轮缺陷修订说明

基线：原始 `weibu-app-rc1-source.zip`（843691 bytes，云空间 version 2）。本候选不覆盖 RC1、R31 原件、SQLite v0.10 种子或真实个人数据。工程目标是修复严重缺陷而非扩展功能。历史 v0.10/RC1 测试报告保留，不能代替 RC2 实测日志。

## 修订一：E04/E07 现实日程与个人知识授权

- AI 网关 (`modules/gateway.py`) 对 create/edit/cancelCalendar、setMethod、setKnowledge、retireKnowledge 强制暂存。若一个原子提案含这些命令，整个提案暂存而非部分提交。模型的 `source=user_stated` 不再作为授权依据。
- 初始化新增 `chat_approvals` 支撑表：保存原始提案、程序生成的预览、基础版本、状态、创建/确认或拒绝时间。正式业务表和种子版本不变。`/api/approvals` 受环回 session 保护；确认只接受 ID、布尔确认和版本，无法替换提案内容。原提案通过同一事务提交并更新批准状态，重复批准幂等；版本变化必须拒绝旧提案后重发，禁止用新版本绕过旧提案校验。拒绝保留原话和决定，不写正式业务数据。
- `Service.claim` 排除 awaiting approval 的 job；通用任务重试不能绕过确认。UI 对话展示原话、当前知识/日程值、拟写入内容、确认与拒绝。重载后从数据库恢复，不依赖 WebView 消息缓存。
- 普通事项、拆解和计划仍走原自动化路径；用户直接操作不增加 AI 审批。本策略只保证敏感写入的显式确认，不保证模型能完美理解自然语言授权，不解决所有提示注入或误规划。混合提案需要整体确认，任何全局 revision 改变会使旧提案失效，属于首版保守取舍。

## 修订二：E09 提交恢复

- 新增 `chat_requests` 支撑表：稳定 requestId -> 原话、job、内容指纹。首次提交校验 revision，同一请求的重放忽略新 revision 但严格核对内容、引用、上下文和会话。不同请求 ID 的相同文字仍允许正常记录。重复请求查询现状，不自动再次运行模型。
- `/api/chat-jobs` 列出已保存的待处理、失败和正在运行的对话 job；显式重试或不再处理。重试从已保存原话和 UI 上下文重新构建当前数据，不复制原话；保留只读入口约束；并发 worker lease 确保同一 job 不会同时执行；陈旧提案保护仍生效。原话采集时间传入模型上下文以帮助正确解析相对日期，语义准确度仍需真实模型验证。
- UI 对话提供重试原话、停止处理、刷新状态、未确认提交的同 ID 重传。已保存的待处理输入可跨重启恢复。停止等待不是服务端取消，未收到响应的提交可以核对。若请求尚未抵达服务端且整个 APP 被杀死，则暂不保证未送达原话的跨进程恢复；尚无原生持久化发件箱。崩溃遗留运行租约最长 900 秒后才能重新认领。完整对话历史恢复仍非本轮范围。

## 修订三：E01 远期行动与未安排池

- `modules/business.py` 在七日 UI 投影之外补充实际存在有效单元的远期未来计划；前端优先使用 SQLite 投影 `readyActionIds`，不再从有限日期窗口反推是否未安排。
- AI 默认近七天计划上下文继续限制到七日，UI 日历仍可浏览远期真实行动。历史计划、远期现实日程、规模性能不在本修订范围。

## 修订四：E05 行动字段完整性

- 保留独立 `completionCriterion`，今日、日历行动、全局矩阵和未安排池的标题行内组合显示，避免标准丢失。编辑中同一任务区域分别编辑名称与标准，保存时只发送实际变更字段。
- 预计时长 `null` 不转换为 0；显示“时长待定”，可只修改备注，也可设置正整数时长或清空。`editAction` 支持明确 null，仍拒绝零/负数/非整数。原有完成/撤销等流程保持。

## 同步、复现和发布边界

运行：

```
python -m unittest discover -s tests -p 'test_*.py' -v
python tests/browser_rc1.py
python tests/browser_approval_rc2.py
python tests/browser_jobs_rc2.py
python tests/browser_projection_rc2.py
python tests/browser_lost_response_rc2.py
python prepare_android.py
```

Python 测试使用临时种子库及脚本模型。Chromium 390×844 通过桥接请求实际 HTTP 服务和 SQLite；不是 Android 真机测试。`prepare_android.py` 同步前端、后端、种子库到 Android 打包目录，不修改原始数据库版本。新支撑表在启动时以 CREATE TABLE IF NOT EXISTS 自动创建（兼容既有 RC1 数据；不迁移或重写业务表）。RC2 尚未实际编译 APK、安装或调用真实模型；不将通过本机测试称为发布通过。

剩余：E02 日程完整契约与远期投影；E03 历史复盘覆盖；E06 日结算与成就；E08 真实模型连接诊断；真机、真实模型联调和升级保存。优先下一轮修复复盘错误覆盖声明；复杂业务语义只择最关键问题评审。此轮未改核心调度、整体视觉、个人方法学习算法、增长结算、数据库种子或 Android 工具链。
