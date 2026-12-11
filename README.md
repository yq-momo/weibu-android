# 微步工程入口（RC8 整合候选）

本仓库包含微步 Web/Python 服务、Android 工程、产品设计、自动化验收和历史版本材料。开始工作前先看 [AGENTS.md](AGENTS.md)；本机运行、CI 和验收边界见[开发与验收规范](design/DEV_PREVIEW.md)，自动化案例索引见[回归案例库](tests/REGRESSIONS.md)。

## 当前工作从哪里开始

- 分支、提交和主线都从 Git 实际读取：`git status --short --branch`、`git log -1 --oneline`、`git log -1 --oneline main`、`git branch -avv`。RC 名称、旧报告和本页标题不能代替 SHA 或 CI 证据。
- 工作流/交付规则读 `AGENTS.md`；运行命令及 CI 触发读 `design/DEV_PREVIEW.md`；回归入口读 `tests/REGRESSIONS.md` 和对应测试脚本。产品口径以用户当前确认和有效设计为准，整合候选优先核对 `design/RC8_整合清单.md`、对应 RC8 交接文档与实现。较早 RC 设计用于追溯，不能覆盖当前代码，也不代表当前验收。
- 产品中的 Skill 架构见 [`modules/SKILL_ARCHITECTURE.md`](modules/SKILL_ARCHITECTURE.md)：它讲通用 Skill、个性化认知、AI 判断和程序权限约束的分工；它不是仓库级 AI 操作指令、测试脚本或 CI 通过记录。自省 Skill 的实现与测试分别见 `modules/reflection_skill.py`、`tests/test_reflection_skill.py`、`tests/browser_reflection_rc8.py`。

## 本机启动

在仓库根目录使用 Python 3.13（当前 CI 版本），先复制空种子到临时库，再启动服务：

```sh
cp weibu-v0.10.sqlite /tmp/weibu-dev.sqlite
python server.py --db /tmp/weibu-dev.sqlite --port 8765
```

打开终端输出的本机 URL。该命令不配置真实模型；不要把个人数据库或密钥放进自动化验收。`server.py --help` 列出 `--db`（必需）、`--port`（默认 8765）和可选 `--config`。Android 资源准备与构建不是这条 Web 启动命令；其当前检查/构建入口及边界见 [开发与验收规范](design/DEV_PREVIEW.md)。

## 当前验收的含义

工作流配置和本轮实际通过状态是两件事。只有检查目标 SHA、事件、结论、测试步骤与产物后，才能报告该 SHA 的结果；历史 `tests/rc*-report.txt`、截图和其他提交的绿灯不能证明当前候选通过。浏览器验收覆盖真实 HTTP 和临时 SQLite 的明确断言，仍不等同 Android WebView/真机、真实供应商模型、应用升级或用户体验验收。细项见 [开发与验收规范](design/DEV_PREVIEW.md)。

## 历史材料

RC4 模型连接诊断与配置恢复仍可在 [`design/RC4_模型连接诊断与配置恢复.md`](design/RC4_模型连接诊断与配置恢复.md) 及 `tests/rc4-backend-report.txt`、`tests/rc4-browser-report.txt` 中追溯；它们记录当时的实现与测试，不是当前 RC8 入口或当前通过证明。RC2、RC3、RC5、RC6、RC7 的修订说明、设计基线和旧报告同样按原路径保留，按需查阅。
