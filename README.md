# 微步工程入口

本仓库包含微步 Web/Python 服务、Android 工程、产品设计、自动化验收和历史版本材料。手机端长期验收入口见 [产品验收流程](design/PRODUCT_ACCEPTANCE.md)。开始工作前先看 [AGENTS.md](AGENTS.md)，按任务从 [工程知识导航](design/INDEX.md) 定位有效规则、后续修订和历史材料；本机运行、CI 和验收边界见[开发与验收规范](design/DEV_PREVIEW.md)，自动化案例索引见[回归案例库](tests/REGRESSIONS.md)。

## 体验这一版

从仓库根目录启动。需要 Python 3.13。系统没有 IANA 时区数据时，先运行 `python -m pip install tzdata==2025.2`。

```sh
python tools/preview_local.py --open
```

浏览器会打开一周虚构记录。可试试把「选出老街的 6 张照片」改为 30 分钟，勾选、刷新并撤销。长按右下角交流按钮可以跨页选取对象。预览只监听本机，消息留在临时库，不会连接供应商。回到终端按回车结束，下一次运行从新副本开始。加 `--empty` 可体验空库。

[按操作定位源码与回归](design/TECHNICAL_PAGE.md) · [界面设计规范](DESIGN.md) · [构建可并排安装的体验版和候选版](design/DEV_PREVIEW.md#android-准备与构建)

## 当前工作从哪里开始

- [开发 Skills 能力索引](design/DEV_SKILLS.md)：按任务选择排障、架构设计、知识架构与 PR 迭代能力；不替代工程规则或权限。
- 开始开发前运行 `git fetch origin main`，核对 `git status --short --branch` 和 `git log -1 --oneline origin/main`。从更新后的 `origin/main` 新建独立分支。
- [首批架构交接](design/ARCHITECTURE_WAVE1.md) 记录了 #14 已合入的五个专项、代码入口、验收记录与回退顺序。原专项及整合分支仅供追溯。产品规则以用户确认及有效设计为准，RC8 的整合历史见 [RC8 清单](design/RC8_整合清单.md)。
- 产品中的 Skill 架构见 [`modules/SKILL_ARCHITECTURE.md`](modules/SKILL_ARCHITECTURE.md)：它讲通用 Skill、个性化认知、AI 判断和程序权限约束的分工；它不是仓库级 AI 操作指令、测试脚本或 CI 通过记录。自省 Skill 的实现与测试分别见 `modules/reflection_skill.py`、`tests/test_reflection_skill.py`、`tests/browser_reflection_rc8.py`。

## 从运行入口定位改动

- Android 的 [LocalRuntime](android/app/src/main/java/com/weibu/local/LocalRuntime.java) 负责启动，常规构建调用 [server.py](server.py) 的 `start_local`。网页开发使用同一个服务。入口构造 `GatewayBusiness`，行动实现依次经过 `TrackedBusiness`、[personalized.ActionBusiness](modules/personalized.py)、`Business` 和 `Service`。v0.8 的同名旧实现仅在 [历史目录](historical/action_domain_v08.py.txt) 留档。
- 手动命令走 `/api/command → command`。[队列](modules/chat_queue.py) 的 `step` 与同步兼容入口 `process_chat_job` 都在领取后进入 [execute_claimed_chat](modules/gateway.py)。普通聊天提案由 `commit_proposal` 复核权限并结算，失败由调用方通过 `retry_attempt` 处理。`apply_capture`、`apply_action_job` 仅用于旧式非聊天任务。手动与模型的命令集合各有独立边界，差异见 [跨模块回归](tests/test_engineering_contracts.py)。
- 计划事实从 [read_week](modules/week_reads.py) 读取，页面和模型分别决定日期范围。模型首轮读取由 [capture_initial_frame](modules/gateway.py) 组织，事务及时间窗口见 [read_snapshot.py](modules/read_snapshot.py)。
- 界面源码按功能放在 [frontend](frontend)。[index.html](frontend/index.html) 声明装配顺序。[发件箱](modules/chat_queue_ui.js) 负责消息持久化交接。Web 与 Android 共用 [页面组装入口](modules/page_assets.py)，Android 使用预制页面。显式传给 `make_server` 的 `html_path` 必须已经组装完成。源文件变更后运行 `python prepare_android.py` 同步镜像，再用 `python prepare_android.py --check` 复核差异。镜像有多余 Python 文件时，脚本保留文件并报告失败，先核对来源。

## 单独启动开发服务

在仓库根目录使用 Python 3.13（当前 CI 版本），先复制空种子到临时库，再启动服务：

```sh
cp weibu-v0.10.sqlite /tmp/weibu-dev.sqlite
python server.py --db /tmp/weibu-dev.sqlite --port 8765
```

打开终端输出的本机 URL。该命令不配置真实模型；不要把个人数据库或密钥放进自动化验收。`server.py --help` 列出 `--db`（必需）、`--port`（默认 8765）和可选 `--config`。Android 资源准备与构建不是这条 Web 启动命令；其当前检查/构建入口及边界见 [开发与验收规范](design/DEV_PREVIEW.md)。

## 当前验收的含义

开发中使用 `python tools/quality.py quick`。在干净候选运行 `python tools/quality.py full`，按输出位置核对 `summary.md` 和 `report.json`。完整命令、选测、反例与打包见[持续质量与交付](design/QUALITY.md)。

工作流配置和本轮实际通过状态是两件事。只有检查目标 SHA、事件、结论、测试步骤与产物后，才能报告该 SHA 的结果；历史 `tests/rc*-report.txt`、截图和其他提交的绿灯不能证明当前候选通过。浏览器验收覆盖真实 HTTP 和临时 SQLite 的明确断言，仍不等同 Android WebView/真机、真实供应商模型、应用升级或用户体验验收。细项见 [开发与验收规范](design/DEV_PREVIEW.md)。

## 历史材料

RC4 模型连接诊断与配置恢复仍可在 [`design/RC4_模型连接诊断与配置恢复.md`](design/RC4_模型连接诊断与配置恢复.md) 及 `tests/rc4-backend-report.txt`、`tests/rc4-browser-report.txt` 中追溯；它们记录当时的实现与测试，仅作历史参考。各版修订说明、设计基线和旧报告按原路径保留。仍有效的产品规则与后续覆盖关系按 [工程知识导航](design/INDEX.md) 查阅；旧版验收记录仅用于追溯。
