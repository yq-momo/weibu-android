# 微步开发预览与验收（独立 RC7 基线）

## 使用入口
- 独立分支 dev/preview-ci；不改变 Android 构建、签名、正式发布、main。
- 工作流适用于包含验收代码的 main、dev/**、fix/** 推送；PR 到 main、dev/rc7-baseline、dev/integration/** 时验证 GitHub 的模拟合并 SHA。合并后 main 再验。无 paths 过滤，避免必需检查因路径过滤而缺失。尚未合入主线的分支不会凭空获得工作流；不为触发测试而合并 main。
- main 是正式主线；其他分支是候选。记录 checkout SHA、事件类型、PR head/base SHA。先验证、后发布。未来若账户套餐支持，在用户批准后将 weibu-quality 设为必需检查并禁止直接推送，当前没有修改分支保护。
- GitHub Actions 结果必须核对 head SHA、conclusion、实际测试和产物；绿色之外不能写“通过”。新推送取消本分支旧运行，故禁止引用旧截图作为新版本证据。
- 浏览器验收使用真实 HTTP、独立临时 SQLite、无真实模型；不是 Android WebView 或实际供应商模型验收。
- 产物为私有 Actions artifact（3天）：页面 PNG、WebM、Trace ZIP、result.json、后端日志。失败也尝试收集，若浏览器尚未启动则没有截图或录像；报告必须区分。
- 不将 Trace 或测试库发布到公开仓库。Trace 内可能含已失效的测试 session、请求和页面内容。不要将真实 API key 或个人数据用于此流水线。

## 本地运行
Python 3.13：
```sh
python -m pip install playwright==1.57.0
python -m playwright install --with-deps chromium
python -m unittest discover -s tests -v
WEIBU_PREVIEW_OUT=/tmp/weibu-preview-evidence python tests/preview_acceptance.py
```
本地 Chromium 管理策略若禁止访问环回地址，改由 GitHub Actions；已有桥接测试仅作辅助，不能冒充真实 HTTP 浏览器通行。

## 手机交互预览：私有 Codespaces（需要一次实际开通与验收）
1. 从 dev/preview-ci 创建个人 Codespace，使用本分支 .devcontainer/devcontainer.json（Python 3.13、自动转发 8765），选最小机器，确认剩余额度和预算；不添加任何个人秘密或模型 key。
2. 终端运行 `python tools/preview_sync.py`（默认 main）；首次基础设施尚未合入 main 时明确指定 `--ref dev/preview-ci`。仅运行远程分支当前 SHA 对应的成功 push CI；未通过或无法核验则拒绝首次启动。使用 `--watch` 每120秒检查，只有新 SHA 通过 CI 才更新；更新会清空本次测试数据，不适合正在进行长场景验收。默认不自动重启，验收完重新运行命令即可同步。可用 `--fixture empty|typical|full` 切换夹具。
3. 在 Ports 面板转发 8765，确认 Visibility=Private、Protocol=HTTP（GitHub 外部 URL 为 HTTPS）。不改 Public/Org。
4. 收藏终端输出的私有 /preview 地址（包含本 Codespace 独有的长期随机测试 session，不要分享）。同一 Codespace 重启、切换候选与同步后地址不变；入口展示运行 SHA、远程 SHA、验收运行号及状态，再点击进入真实微步。先验今日，再编辑、完成、刷新、撤销、规划、生长。核对网络 POST 成功；异源 POST、模型配置/模型测试和更新检查必须被拒绝。
5. 关闭后 Ctrl-C，停止 Codespace 以免累计计算费用。下次重开服务重新生成虚构数据，保留同一 Codespace 私有入口 token。删除 Codespace 或更换实例后地址变化。
6. 尚未实测 Codespaces 转发；如果反代改变 Origin 造成失败，核对实际 Host/Origin 与官方转发域名，不得直接取消校验或公开服务。

## 普通 Chat 的开发交付标准
提交 SHA、运行链接、测试结论、通过/失败项目、截图/录像/trace 可用性、尚需验证的 Android 真机行为；若能下载并检查 artifact，直接展示真实截图。下载/解包不可用则给真实运行链接，不捏造预览。禁止将 Web 浏览器结果等同于 Android 输入法、权限、文件选择器、安装升级或真模型效果。

## 成本
优先使用私有仓库既有 Actions 配额（账户实际余额待核对），固定 Ubuntu 24.04 + Chromium，12分钟超时、并发取消、3天产物保留。手机预览按需运行，勿把 Actions runner 当长期主机。GitHub Free 个人计划 Codespaces 120 core-hours/月，2核折合60小时，实际剩余和超额预算需要账户端核对。
官方文档：
- https://playwright.dev/python/docs/ci-intro
- https://playwright.dev/python/docs/trace-viewer
- https://docs.github.com/en/codespaces/developing-in-a-codespace/forwarding-ports-in-your-codespace
- https://docs.github.com/en/billing/reference/product-usage-included

## 已验证的首轮结果
运行 48541422042 / commit 467cce7：55项后端测试通过；6项真实 HTTP 浏览器检查通过；7张 PNG、WebM 和 Trace ZIP 已上传并由普通 Chat 下载解包核对。后续修改必须使用新运行证据，不可引用首轮代替。

## 版本选择与更新边界
- 默认跟随 main，不把未合并候选当主线；显式 --ref 才运行指定开发分支。必须由可信开发者审查该分支，CI 绿色不是安全审查。预览不继承模型或 GitHub token 环境变量，但 Codespace 本身不是不可信代码沙箱。
- 检查 GitHub Actions API 的 workflow path、push 事件、分支、精确 SHA 和最新运行结论；新版本待验/失败时，watch 模式保留当前已验版本并标出远程状态。不伪称最新。
- 使用 detached worktree，不污染开发工作区。不自动 push、发布或修改 GitHub 设置。Codespaces 真正开通、gh API 权限、手机登录和跨重启访问仍需 Work 实测。
- 两种移动端尺寸（390×844 / 320×640）运行核心验收；浏览器不替代 Android 真机。
- [回归案例库](../tests/REGRESSIONS.md) 管理新增问题；测试夹具模块独立于 APK，并验证 Android 准备流程拷贝原始空种子。
