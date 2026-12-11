# 微步回归案例库

每个可复现缺陷优先增加可自动执行的案例，保留输入、初始状态、步骤、预期、实际、证据与修复提交。既有测试不能代替探索式验收。不得把未执行的案例标为已通过。

| ID | 场景 | 自动执行入口 | 证据 |
|---|---|---|---|
| WB-PREVIEW-001 | 种子库含个人记录或非默认状态必须拒绝 | tests/test_preview_infrastructure.py | unittest |
| WB-PREVIEW-002 | 私有预览拒绝未授权、异源写入、模型配置/更新 | tests/test_preview_infrastructure.py | unittest |
| WB-PREVIEW-003 | 空态、典型、8行动夹具彼此独立 | tests/test_preview_infrastructure.py | unittest |
| WB-PREVIEW-004 | Android 准备流程使用洁净原始种子 | tests/test_preview_infrastructure.py | unittest；非 APK 安装测试 |
| WB-PREVIEW-005 | 非 watch 预览子进程退出码必须传给调用方，并在成功/失败退出后清理 | tests/test_preview_sync.py | 模拟 Child；无真实服务、无 URL 输出 |
| WB-E2E-001 | 编辑标题与预计用时 | tests/preview_acceptance.py | PNG、Trace、SQLite |
| WB-E2E-002 | 完成、刷新、撤销、刷新及反向事件 | tests/preview_acceptance.py | PNG、Trace、SQLite |
| WB-E2E-003 | 规划、生长、反馈写入 | tests/preview_acceptance.py | PNG、Trace、SQLite |

## 新增缺陷模板（复制后填充）
- ID / 问题标题：
- 来源、实际测试 SHA、环境（Web/Android/模拟模型/真实模型）：
- 初始夹具、输入与操作：
- 预期 / 实际 / 影响：
- 可复现证据（运行、Trace、截图链接）：
- 自动测试入口 / 尚不能自动化的原因：
- 修复提交及复验结果：

测试数据只存在于 tests/ 或临时工作区。不要将测试数据库复制到 APK 正式资产。

## RC8 整合专项
- FIFO、双向持久化、取消、未读和环回断连：tests/browser_chat_queue.py 与 tests/test_adversarial_recovery.py
- 崩溃恢复、回执丢失、并发操作：tests/adversarial_crash.py 与 tests/adversarial_recovery.py
- UI、情境化待办、排期和确认：tests/browser_ui_rc8.py、tests/browser_adaptive_actions_rc8.py、tests/browser_adaptive_intake_rc8.py、tests/browser_experience_rc8.py
- 自省只读、七天触发与历史：tests/test_reflection_skill.py、tests/browser_reflection_rc8.py
- CI 必须验证整合提交而非沿用各分支的历史通过记录。
