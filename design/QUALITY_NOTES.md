# 质量工程的取舍

本页解释为什么采用这些机制。日常命令见[持续质量与交付](QUALITY.md)，当次结论以对应提交的运行证据为准。

| 参考实现或经验 | 在微步中的选择 |
|---|---|
| [Super Productivity 的 E2E 指引](https://github.com/super-productivity/super-productivity/blob/master/e2e/AGENTS.md)区分普通用例与外部服务，[Playwright 配置](https://github.com/super-productivity/super-productivity/blob/master/e2e/playwright.config.ts)避免靠重试隐藏不稳定 | 保留服务模拟、真实 HTTP 和数据库断言的不同边界。CI 禁用未声明的跳过，不配置供应商凭据。 |
| [Super Productivity 的 Android 验证](https://github.com/super-productivity/super-productivity/blob/master/tools/android-verify/README.md)单列键盘和系统边缘场景 | 微步直接安装已核验的 WebView APK，读取无障碍树并观察重启。桌面 Chromium 负责高频覆盖，模拟器负责平台差异。 |
| [Now in Android 的构建工作流](https://github.com/android/nowinandroid/blob/main/.github/workflows/Build.yaml)分别处理依赖、截图、单测、构建变体和上传 | 把 APK 实物校验前移到 PR。依赖和截图的变动留给审查，不在失败时自动更新基线。继续使用原工程的 Gradle 和 Python。 |
| [OpenAI Harness Engineering](https://openai.com/index/harness-engineering/)倡导简短入口、仓库内可发现知识和可执行边界 | 复用任务导航、工程 Skills 和回归索引。把导入环、错误依赖方向和失效路由变成可复现失败。 |
| [Maintainability Sensors](https://martinfowler.com/articles/sensors-for-coding-agents.html)区分即时反馈与长期退化，[The Practical Test Pyramid](https://martinfowler.com/articles/practical-test-pyramid.html)按粒度配置反馈 | 直接导入和风险场景联合选测。全量发现不依赖回归索引是否完备。高引用和结构重复只提示人工判断。困难缺陷先做有对照的窄范围变异。 |
| [Google SRE 的发布工程](https://sre.google/sre-book/release-engineering/)强调可重复、可追溯和策略控制 | 区分测试提交、父提交、真实主线、运行轮次和报告摘要。成品校验字节、身份及签名。签名和构建时间会变化，不承诺跨环境逐字节复现 APK。 |
| [Anthropic 的智能体评测](https://www.anthropic.com/research/demystifying-evals-for-ai-agents)区分过程记录、最终状态和分工评分 | 用已有模型替身激活写入、权限和重试路径，独立看 SQLite 和回执。推理质量、开放式表达和审美仍需产品判断。暂不引入线上模型裁判或通用评测平台。 |

## 容易漏掉的实现细节

- [GitHub PR 事件](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#pull_request)的测试对象通常是模拟合并提交。在可选的同伴路径提示之前独立核对两个父提交。主线打包在编译前后检查最新 push 的最终状态。
- [GitHub 安全使用建议](https://docs.github.com/en/actions/reference/security/secure-use)与[缓存访问边界](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching#restrictions-for-accessing-a-cache)决定了第三方 Action 固定到提交、PR 不接触签名秘密、调试私钥不写共享缓存。[下载动作](https://github.com/actions/download-artifact/blob/v8.0.2/action.yml)显式设置摘要错误即失败。
- [直接上传单个文件](https://github.com/actions/upload-artifact/blob/v7.0.2/README.md#upload-an-individual-file-unzipped)让手机可以单独下载体验版。上传摘要必须等于本次校验的 APK 摘要。签名记录单独保存，避免重复传输大文件。
- [SQLite 在线备份](https://www.sqlite.org/backup.html)避免简单拷贝主文件时漏掉 WAL。[完整性检查](https://www.sqlite.org/pragma.html#pragma_integrity_check)与外键检查互补。分发种子另核对未经修改的文件摘要。
- [apksigner 验证](https://developer.android.com/studio/command-line/apksigner#usage-verify)和证书指纹可以确认签名情况。继续检查应用 ID、资源、嵌入的来源记录和模块，以免把另一个合法签署的 APK 交给用户。

[Android 版本控制](https://developer.android.com/studio/publish/versioning)、[应用签名](https://developer.android.com/studio/publish/app-signing)和 [APK 签名方案 v2](https://source.android.com/docs/security/features/apksigning/v2)决定了更新检查中的版本递增、证书固定和签名前后条目比对。当前只生成本地发布草稿。若日后启用在线发布，优先使用[受保护环境](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments)隔离密钥并要求独立审批。需要对外证明构建者身份时再评估[产物证明](https://docs.github.com/en/actions/how-tos/secure-your-work/use-artifact-attestations/use-artifact-attestations)，不能用自行计算的文件摘要代替。

## 何时追加投入

先从 `report.json` 判断哪些阶段变慢，比较相同平台和缓存条件。对用户可感知的启动、交互卡顿再采样，不能把 CI 墙钟时间当成应用性能。真实模型评测需独立授权、合成输入、固定预算、重复采样和最终状态评分。数据库版本变更前先补真实历史 schema 的迁移与回退演练。只有定位到具体瓶颈后，才考虑分片、完整依赖锁或更昂贵的分析工具。
