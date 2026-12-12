# 微步运行与验收

本页对应仓库内当前脚本和 `.github/workflows/`。每次报告验收结果仍须核对实际运行的 SHA、事件、结论、测试步骤和产物；此页和历史报告不声明当前分支或主线已通过。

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
| pull_request | 目标分支 `main`、`dev/rc7-baseline`、`dev/integration/**`、`integration/**`；opened、synchronize、reopened、ready_for_review 时运行 |
| workflow_dispatch | 手动触发 |

工作流没有路径过滤。CI checkout 后要求 `git rev-parse HEAD == GITHUB_SHA`。PR 结果对应 GitHub 生成的 PR 测试提交；记录 run 页面展示的实际 SHA、事件、PR head/base、各测试步骤结论和 artifact。只看绿色徽章不足以证明预期测试或产物已成功。新推送会取消同组旧运行，旧截图不能充当新 SHA 的证据。

当前 `preview-ci.yml` 使用 Ubuntu 24.04、Python 3.13、Playwright 1.57.0 和 Chromium。它依次运行 `unittest discover`、真实 HTTP 浏览器验收（默认 390×844）、紧凑视口验收（320×640），并启动 RC8 UI/情境待办/体验/自省、队列与崩溃恢复专项脚本。专项脚本独立于 `unittest discover`；本地只运行 unittest 不代表这些浏览器专项已通过。失败运行也尝试上传当次已有证据；artifact 保留 3 天，实际可见范围遵循仓库 Actions 权限。

`tests/preview_acceptance.py` 的可见断言包括：典型夹具下经真实 HTTP 编辑行动并核对 SQLite，完成/刷新/撤销/刷新并核对反向事件，计划与生长页导航，以及反馈写入 SQLite。该脚本中的“计划/生长”检查只核对导航页状态，不证明计划或生长数据写入。案例索引见 `tests/REGRESSIONS.md` 的 WB-E2E-003。

CI 绿色也不等同于 Android WebView/真机、真实供应商模型、真实用户体验或应用升级验收。RC8 整合清单明确列出的真机、真实模型、覆盖升级及 Codespaces 手机访问边界仍需各自实测。不要把旧的 `tests/rc*-report.txt` 或之前 SHA 的 Actions 结果写成当前结果。

## 本地 Web 开发和自动化验收

从仓库根目录运行。使用空种子副本，以免服务修改仓库内的数据库：

```sh
cp weibu-v0.10.sqlite /tmp/weibu-dev.sqlite
python server.py --db /tmp/weibu-dev.sqlite --port 8765
```

终端输出的本机 session URL 用于打开页面。`python server.py --help` 是当前命令行参数来源；服务不配置真实模型。Python 3.13 与工作流保持一致。

浏览器验收的本地依赖和命令：

```sh
python -m pip install playwright==1.57.0
python -m playwright install --with-deps chromium
python -m unittest discover -s tests -v
WEIBU_PREVIEW_OUT=/tmp/weibu-preview-evidence python tests/preview_acceptance.py
WEIBU_VIEWPORT=320x640 WEIBU_PREVIEW_OUT=/tmp/weibu-preview-compact python tests/preview_acceptance.py
```

本机环境若禁止 Chromium 访问环回地址，使用 GitHub Actions 的真实 HTTP 浏览器任务；不能将桥接测试写成浏览器验收通过。基本验收产物写入 `WEIBU_PREVIEW_OUT`，默认目录为 `tests/preview-evidence`；分享前确认截图、Trace、视频与日志不含会话信息或个人数据。

## Android 准备与构建

`prepare_android.py` 将当前模块、服务、界面和种子拷入 Android 源码目录。`python prepare_android.py --check` 只读比较 Android 镜像与当前源文件的字节内容，并报告缺失、不同及多余的顶层 Python 镜像；它不检查源种子是否含个人数据，也不编译或安装 APK。仓库一致性单测校验 Python、界面与种子，渠道配置在资源准备后用完整的 `--check` 核对。要实际刷新镜像，运行不带参数的准备命令；随后构建命令为：

```sh
python prepare_android.py
python prepare_android.py --check
gradle -p android :app:assembleDebug --no-daemon
```

`.github/workflows/android.yml` 由 `workflow_dispatch` 手动运行；脚本会先跑 unittest，再准备资源、安装 SDK 35、编译并验证 debug APK。它是独立工作流，不由 `preview-ci.yml` 的分支 push/PR 触发。工作流定义不代表当前候选已编译或已在真机安装；需要报告真实运行链接和产物。

## Codespaces 私有预览

`.devcontainer/devcontainer.json` 使用 Python 3.13 并自动转发 8765。`python tools/preview_sync.py --help` 是此仓库版本的参数来源；默认 `--ref main`，支持 `dev/**`、`fix/**`、`integration/**` 候选，以及 `--fixture empty|typical|full` 和 `--watch`。预览主线用 `python tools/preview_sync.py --ref main`。同步器只取指定远端分支当前 SHA，并要求对应的 `.github/workflows/preview-ci.yml` **push 事件**运行成功；PR 合并模拟提交的通过记录不能替代该 push 记录。`--watch` 每 120 秒检查，新 SHA 通过后切换并重置预览数据。

该命令要求在 Codespaces 中运行，且仓库 remote 必须是脚本中配置的 `yq-momo/weibu-android`。同步器创建 detached worktree、不推送；不自动修改仓库设置。使用前核对目标 ref 符合 `tools/preview_sync.py` 的 `valid_ref`，并核对可用的 `gh api` 权限。当前工作流触发范围与同步器可接受的 `--ref` 范围是两件事，不能仅凭 CI 会触发就推断 Codespaces 一定可预览该分支。

确认 Codespaces Ports 中 8765 为 **Private**，再使用终端输出的私有 `/preview` 地址；不要分享含 session 的 URL。预览使用临时虚构 SQLite 且无模型配置，不是生产数据隔离沙箱。浏览器访问也不等同 Android WebView。关闭服务后停止 Codespace；运行费用、当前额度和组织策略需在 GitHub 账户端核对。

## 历史与外部文档

旧 RC4—RC7 设计和报告保留在原路径以便追溯。首轮预览记录 `48541422042 / 467cce7` 仅说明该旧提交当时的记录，不证明本页对应基线或当前 main 的结果。Codespaces、CI 与费用条款会变化，按需复核以下官方页面：

- [Playwright Python: CI](https://playwright.dev/python/docs/ci-intro)
- [Playwright Python: Trace Viewer](https://playwright.dev/python/docs/trace-viewer)
- [GitHub Docs: Forwarding ports in your codespace](https://docs.github.com/en/codespaces/developing-in-a-codespace/forwarding-ports-in-your-codespace)
- [GitHub Docs: Product usage included with each plan](https://docs.github.com/en/billing/reference/product-usage-included)
