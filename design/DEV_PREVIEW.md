# 微步运行与验收

本页保留本地开发、自动化检查与手动诊断入口。手机 Web + APK 的日常验收流程、Codespaces 设置及交付方式，以[产品验收流程](PRODUCT_ACCEPTANCE.md)为唯一说明入口。每次报告仍须核对实际运行的 SHA、事件、结论、测试步骤和产物；此页和历史报告不声明当前分支或主线已通过。

## 入口与阅读顺序

1. 先读仓库根目录 `AGENTS.md`，确认分支、授权、数据隔离和交付边界。
2. 产品行为以用户当前确认及有效设计为准。首批架构的主线落点、专项状态和并发复验见 [架构交接](ARCHITECTURE_WAVE1.md)。追溯 RC8 范围时查 [整合清单](RC8_整合清单.md) 与对应的 `RC8_*` 交接文档。
3. 本页说明如何启动及验收；`tests/REGRESSIONS.md` 是案例索引，实际覆盖以测试脚本的可执行断言为准；旧 RC 说明和报告只用于追溯。
4. 产品中的 Skill 分工见 `modules/SKILL_ARCHITECTURE.md`，自省 Skill 的实现/测试见 `modules/reflection_skill.py` 和 `tests/test_reflection_skill.py`、`tests/browser_reflection_rc8.py`。Skill 架构说明不定义仓库操作流程，也不替代 CI 或程序权限检查。

可按任务选择 [开发 Skills](DEV_SKILLS.md)，仅加载相关能力；不改变本页验收要求。

## PR 生命周期与清理

PR 列表是当前工作队列，不是历史档案。Open PR 必须有明确的负责人、下一步和继续保持开放的理由；已完成、已替代或暂缓的工作应关闭，历史通过关闭的 PR、提交和 Issue 保存。

### 创建与推进

- 一个 PR 对应一个可审查、可验收的交付目标。描述应包含目的/范围、目标分支、关键改动、验收方法及当前下一步；跨专项整合时明确列出来源 PR，避免多个 PR 重复承载同一成果。
- **Draft** 仅用于正在积极推进但尚未准备好审查的工作；准备好审查后转为 Ready。Draft 不是长期停车场。
- 保持 Open 的条件：仍有明确的近期行动（实现、审查、修复、验收或用户决定），且有人负责推进。等待外部依赖或用户决定、当前没有可执行下一步的工作，转为 Deferred，而不是无限期挂起。

### 关闭分类

关闭前在 PR 留言说明原因、去向及保留的提交 SHA；关闭不会删除 PR、讨论或提交历史。

| 结果 | 处理 |
|---|---|
| Merged | 合并后核验 main 与合并提交 CI；确认无后续用途后可删除已合并分支 |
| Superseded / Included | 链接替代它的 PR、提交或整合 PR；关闭旧 PR，禁止重复合并 |
| Deferred | 记录原因、head/base SHA、值得保留的提交、恢复条件和后续 Issue；关闭 PR，保留分支直到恢复材料已记录 |
| Duplicate | 指向唯一的规范 PR，关闭重复项 |
| Not planned / Out of scope | 说明决定与原因后关闭 |

### 旧工作重新启动

- 先比较旧 PR 的 base/head 与当前 main，检查其独有提交和文件差异；旧分支通过过 CI 不代表适用于当前主线。
- 若范围仍相同且改动可干净地更新到当前 main，可更新原 PR 并重新验收；若基线已明显分叉、接口或实现已变化，优先从最新 main 建新分支，只移植仍有价值的提交，并链接旧 PR/Issue。不得整条合并过时的整合分支。
- 同一交付目标只保留一个活跃 PR。来源 PR 已纳入整合候选后，应关闭来源 PR并指向规范整合 PR。

### 定期清理

- 每周及每次发布/里程碑前检查 Open PR：逐项确认负责人、下一步、base 是否仍合理、是否已被其他 PR 覆盖、CI 是否对应当前 head SHA。
- 超过 7 天无更新只触发复查，不自动判定过时或自动关闭。复查后若仍有明确下一步，更新状态和计划；若没有，按 Deferred / Superseded 等原因关闭并归档。
- 旧分支不等于活跃 PR。只有在已合并且 main 验收完成，或 Deferred 工作的恢复 SHA/证据已在 Issue 留档后，才考虑删除分支；删除前再次确认没有其他 PR 或工作区依赖它。

本仓库暂不引入 stale-bot 或自动关闭机制。小规模仓库先用每周轻量分诊；只有人工分诊持续失效且有明确误关保护策略时，再考虑自动化。

## CI 触发与结果核对

配置来源：`.github/workflows/preview-ci.yml`。

| 事件 | 当前匹配范围 |
|---|---|
| push | `main`、`dev/**`、`fix/**`、`integration/**` |
| pull_request | 目标分支 `main`、`dev/rc7-baseline`、`dev/integration/**`、`integration/**`、`acceptance/**`；创建、更新提交、重新打开时运行。草稿转为 Ready 时复用同一模拟合并提交已有的结果，缺少有效结果时重跑对应的 PR 检查 |
| workflow_dispatch | 手动触发 |

工作流没有路径过滤。CI checkout 后要求 `git rev-parse HEAD == GITHUB_SHA`。PR 结果对应 GitHub 生成的 PR 测试提交；记录 run 页面展示的实际 SHA、事件、PR head/base、各测试步骤结论和 artifact。只看绿色徽章不足以证明预期测试或产物已成功。新推送会取消同组旧运行，旧截图不能充当新 SHA 的证据。

当前 `preview-ci.yml` 使用 Ubuntu 24.04、Python 3.13、Playwright 1.57.0 和 Chromium。[完整验证](QUALITY.md)统一运行工程检查、单测发现、390×844 和 320×640 真实 HTTP、浏览器专项及故障注入。PR 和手动验证在此基础上构建并检查两个隔离 APK。运行失败时查看本次诊断和日志。普通分支 push 证据保留 3 天，主线证据 30 天，PR 的双包、校验记录及验证证据保留 7 天，访问范围遵循仓库 Actions 权限。

`tests/preview_acceptance.py` 的可见断言包括：典型夹具下经真实 HTTP 编辑行动并核对 SQLite，完成/刷新/撤销/刷新并核对反向事件，计划与生长页导航，以及反馈写入 SQLite。该脚本中的“计划/生长”检查只核对导航页状态，不证明计划或生长数据写入。案例索引见 `tests/REGRESSIONS.md` 的 WB-E2E-003。

CI 绿色也不等同于 Android WebView/真机、真实供应商模型、真实用户体验或应用升级验收。RC8 整合清单明确列出的真机、真实模型、覆盖升级及 Codespaces 手机访问边界仍需各自实测。不要把旧的 `tests/rc*-report.txt` 或之前 SHA 的 Actions 结果写成当前结果。

## 本地 Web 开发和自动化验收

快速预览用 `python tools/preview_local.py --open`，空库加 `--empty`。程序每次创建临时目录，只提供本机随机端口，阻止配置模型、测试连接和版本检查。它使用正式队列和 SQLite。浏览器中的编辑可以刷新验证，结束预览后会清理临时数据库。不要分享带 session 的地址。

若需保留多次启动间的记录，从仓库根目录复制空种子到新的开发目录后单独启动服务。请确认目标路径未使用。

```sh
cp weibu-v0.10.sqlite /tmp/weibu-dev.sqlite
python server.py --db /tmp/weibu-dev.sqlite --port 8765
```

终端输出的本机 session URL 用于打开页面。`python server.py --help` 是当前命令行参数来源；服务不配置真实模型。Python 3.13 与工作流保持一致。

日常验证使用 [持续质量与交付](QUALITY.md) 的 `python tools/quality.py quick`。干净提交交付前运行 `python tools/quality.py full`。以下命令用于准备浏览器环境和单独定位失败，单项成功不能用于发包。

```sh
python -m pip install playwright==1.57.0 tzdata==2025.2
python -m playwright install --with-deps chromium
python -m unittest discover -s tests -v
python tests/browser_week.py
WEIBU_PREVIEW_OUT=/tmp/weibu-preview-evidence python tests/preview_acceptance.py
WEIBU_VIEWPORT=320x640 WEIBU_PREVIEW_OUT=/tmp/weibu-preview-compact python tests/preview_acceptance.py
```

本机环境若禁止 Chromium 访问环回地址，使用 GitHub Actions 的真实 HTTP 浏览器任务；不能将桥接测试写成浏览器验收通过。基本验收产物写入 `WEIBU_PREVIEW_OUT`，默认目录为 `preview-evidence`；分享前确认截图、Trace、视频与日志不含会话信息或个人数据。

真实 HTTP 页面保留内容安全策略（CSP）。优先用 Playwright 的定位器断言等待界面就绪，再读实际几何值。页面内反复执行字符串的 `wait_for_function` 可能触发 CSP，不能靠开启 `unsafe-eval`、绕过 CSP 或固定休眠解决。本机无头浏览器与 CI 的完整 Chromium 可能表现不同。复现 CI 时先按工作流指定浏览器，再运行同一脚本。

```sh
export CHROMIUM="$(python -c 'from playwright.sync_api import sync_playwright; p=sync_playwright().start(); print(p.chromium.executable_path); p.stop()')"
python tests/browser_week.py
```

## Android 准备与构建

`prepare_android.py` 将模块、服务、界面、渠道和种子同步到 Android 工程。写入前对即将打包的种子副本做语义、完整性和整文件摘要校验。只读 `--check` 同时核对原种子摘要与镜像字节，并报告缺失、漂移和多余的顶层 Python 文件。修改通用规则或默认状态也需要单独审查空库来源。更新与审查见[数据保障](QUALITY.md#数据保障)。镜像校验与 APK 编译、安装是独立步骤。

```sh
python prepare_android.py
python prepare_android.py --check
gradle -p android :app:assembleDebug --no-daemon
```

在 JDK 17、Gradle 8.9、Android SDK 35 和 Python 3.13 下，还可以单独构建两个本机验收包。

```sh
gradle -p android :app:assemblePreview :app:assembleCandidate --no-daemon
gradle -p android :app:lintDebug :app:lintPreview :app:lintCandidate --no-daemon
```

| 产物，位于 `android/app/build/outputs/apk/` | 应用 ID | 可验证的范围 |
|---|---|---|
| `preview/app-preview.apk` | `com.weibu.local.preview` | 首次启动生成一周虚构记录。重开保留修改。消息只保存，模型配置和外部版本检查关闭 |
| `candidate/app-candidate.apk` | `com.weibu.local.candidate` | 从干净种子开始，保留原有模型配置与业务接口。未配置时消息会排队 |
| `debug/app-debug.apk` | `com.weibu.local` | 沿用原应用 ID。覆盖回归只在专用测试设备和虚构库进行 |

三个本机构建都用调试签名，支持 x86_64 和 arm64-v8a。前两者可与原应用并排安装。调试包仅供评估，请使用虚构记录，不要填写正式模型密钥。体验包的 `preview/` Python 源集独立于 `src/main`，候选包和发布包不打入一周样例。

验收证据需要分别说明浏览器 CSS 视口、Android dp 与实际像素、WebView 版本、系统键盘和所用模型。`browser_week.py` 走完整 HTTP 页面，设定 320×640 与 390×844，使用同一套独立样例。需要连接模型的分支另用受控替身验证。桌面 Windows 上跳过的 POSIX 文件锁与权限案例应在 POSIX 环境复验。

手机 Web + APK 的自动构建规则、同 SHA 核验、APK 下载与验收分工，统一见[产品验收流程](PRODUCT_ACCEPTANCE.md)。本节只说明本地 Android 准备与构建命令；工作流或本地构建成功不代表 APK 已在真机安装。

## Codespaces 私有预览

日常手机 Web 预览与 Codespaces 的自动启动方式见[产品验收流程](PRODUCT_ACCEPTANCE.md)。开发调试时，`python tools/preview_sync.py --help` 是当前命令行参数来源；同步器支持 `main`、`dev/**`、`fix/**`、`integration/**` 分支，以及 `--fixture empty|typical|full` 和 `--watch`。手动选择分支时，它只取指定远端分支的精确 SHA，并要求该 SHA 对应的 `.github/workflows/preview-ci.yml` **push 事件**运行成功；PR 合并模拟提交的通过记录不能替代 push 运行。`--watch` 每 120 秒检查，新 SHA 通过后切换并重置预览数据。

手动调试命令要求在 Codespaces 中运行，且仓库 remote 必须是脚本中配置的 `yq-momo/weibu-android`。同步器创建 detached worktree、不推送，也不修改仓库设置。使用前核对目标 ref 符合 `tools/preview_sync.py` 的 `valid_ref`，并核对可用的 `gh api` 权限。CI 触发范围与同步器接受的 `--ref` 范围不同，不能仅凭某分支会触发 CI 就推断它可被预览。

调试预览前确认 Codespaces Ports 中 8765 为 **Private**，不要分享或收藏含 `session` 参数的地址。日常体验使用的根地址保存方式见[产品验收流程](PRODUCT_ACCEPTANCE.md)。预览使用临时虚构 SQLite 且无模型配置，不是生产数据隔离沙箱。浏览器访问也不等同 Android WebView。关闭服务后停止 Codespace；运行费用、当前额度和组织策略需在 GitHub 账户端核对。

## 从反馈到验收

用户给一句反馈或一张图即可。由负责整合的 AI 写出可观察的预期、复现当前行为并确定最小改动。已确认的意图直接沿用，只有影响结果的取舍才问用户。应用内建议默认留在设备上，只处理用户主动交给本次任务的内容。公开记录只写脱敏后的复现条件和虚构例子。

小改动直接在独立分支处理。有多项可独立验证的工作时，先固定最新 `origin/main`，再按预计写入路径分工。以下命令由 AI 在仓库根目录使用，角色和路径均可换。

```sh
git fetch origin main
python tools/iteration.py --lane ui frontend/index.html --lane plan modules/week_reads.py modules/gateway.py --lane chat modules/gateway.py modules/chat_queue.py
python tools/team_worktrees.py planning ui plan chat
python tools/iteration.py --team planning --json
```

- 开工时把共用文件交给一人接入，其他人并行做各自实现、用例或反例。示例中 plan 与 chat 都会碰到 `modules/gateway.py`，约定网关接口后只由整合者修改该文件。独立工作树从同一提交起步，团队分支用于分工，同一需求通常只交一份整合 PR。普通 Chat 仅有 GitHub 接口时，可从同一 SHA 创建独立分支，直接核对各自变更路径。
- 整合前用 `--team` 查看该主题下仍挂载的本地工作树，含未提交改动和非忽略新文件。无参数只检查当前工作树，`--committed` 只看已提交的差异。先更新基线，若某路落后，在整合分支结合新主线复验。Android 生成文件统一从最终源码准备与校验。核对专项提交和未提交改动后再按需清理工作树，程序不代删。
- PR 的 Actions 摘要提示其他开放候选的同路径改动和相关回归。文件交集可能来自有意整合，不能据此认定冲突、内容等价或关闭旧 PR。结果基于运行时点的可见路径。跨文件的行为依赖仍要按[任务路由](TASK_CONTEXT.md)复查。查询不全时由 AI 补查，提示不影响原有必需检查。
- 能稳定复现的新问题优先写成测试，重要用例在[回归索引](../tests/REGRESSIONS.md)登记。程序按变更文件、测试直接导入及常用页面和种子入口召回相关案例，未命中不减少全量验收。重复经验按[知识维护约定](KNOWLEDGE_GOVERNANCE.md)回到原位置，不另写每轮总结。已授权的技术问题由 AI 修复并复验，向用户集中展示行为变化、验证结果、未测项及必要决定。合并仍需明确授权。

## 历史与外部文档

旧 RC4—RC7 设计和报告保留在原路径以便追溯。首轮预览记录 `48541422042 / 467cce7` 仅说明该旧提交当时的记录，不证明本页对应基线或当前 main 的结果。Codespaces、CI 与费用条款会变化，按需复核以下官方页面：

- [Playwright Python: CI](https://playwright.dev/python/docs/ci-intro)
- [Playwright Python: Trace Viewer](https://playwright.dev/python/docs/trace-viewer)
- [GitHub Docs: Forwarding ports in your codespace](https://docs.github.com/en/codespaces/developing-in-a-codespace/forwarding-ports-in-your-codespace)
- [GitHub Docs: Product usage included with each plan](https://docs.github.com/en/billing/reference/product-usage-included)
