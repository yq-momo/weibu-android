# 微步｜手机 Web + APK 长期验收

目标：每次主线产品更新后，用同一个 main SHA 完成两种真实验收。Web 负责快速业务/界面体验；APK 负责 Android WebView、系统 UI、输入法、生命周期和本地持久化。它们互补，不互相替代。

## 合入前先体验

登录 GitHub 后打开 PR 对应的成功运行，在“手机体验”里选一个 APK 直接下载，无需解压。AI 应先确认这是 PR 当前版本，给出对应文件链接。一般选 `weibu-preview-…apk`，可离线体验一周虚构生活记录。`weibu-candidate-…apk` 用来核对全新安装的空库。两者都可以与原应用并存。PR 链接保留 7 天，过期后由研发者在当前版本重新验证。只用虚构数据，不输入真实模型密钥。

验收者只需说明符合或不符合预期的体验。AI 负责核对来源、诊断失败和回归。体验认可、允许合并和允许正式发布分别确认。

## 每轮自动流程

1. 用户明确批准合并后，整合负责人复核最新候选并合入 main。
2. `Weibu browser acceptance (isolated)` 对 main push SHA 运行后端、真实 HTTP、手机宽度和 RC8 集成验收。
3. 只有上述工作流对该 SHA 的 push CI 成功，Codespaces 预览监督器才将 Web 预览切换到该 SHA；Android 工作流也只在同一成功事件后构建 APK。
4. Web 预览页显示实际运行 SHA；APK 的 `BUILD-INFO.json` / `BUILD-INFO.txt` 记录相同来源 SHA。两边 SHA 不一致时，不开始体验验收。

## 一次性设置：创建专用 Codespace

1. 打开 [在 GitHub Codespaces 创建微步工作区](https://codespaces.new/yq-momo/weibu-android)，选择 `main` 分支及仓库提供的 `.devcontainer/devcontainer.json`。
2. 采用可用的最小机器规格（通常从 2 核配置开始）。创建后，`postStartCommand` 会自动启动预览监督器；它只跟随 main 上**精确 SHA 对应的成功 push CI**，不会预览未验收提交。
3. 端口 `8765` 自动转发时打开浏览器；GitHub Codespaces 的转发端口默认是 **Private**。首次在 Ports 面板确认 Visibility 为 Private；若不是，右键端口选择 Port Visibility → Private。
4. 在 Codespaces 的 Ports 面板复制 8765 的转发根地址（只含站点根地址，不含路径或查询参数）并收藏。浏览器打开后会跳转到带会话保护的入口；不要收藏地址栏中带 `session` 参数的落地页 URL。以后重启同一个 Codespace，继续打开从 Ports 复制的根地址即可，不必重新创建。
5. 预览监督器每 120 秒检查 main。新 SHA 只有在 push CI 成功后才替换预览；替换时会重建临时测试数据库。

**Web 预览边界：** 使用虚构典型数据、临时 SQLite、不配置真实模型，不读取个人数据库或密钥。main 更新切换预览时测试数据会重置。端口必须保持 Private，不要公开端口或分享带 `session` 参数的地址；只收藏从 Ports 面板复制的无参数根地址。

Stop Codespace 后会停止计算资源的运行计费，但持久化存储仍可能按 GitHub Codespaces 规则计费；不使用时可 Stop，下次从列表重新打开同一个工作区即可恢复。首次创建/重建容器需要等待依赖安装。

如果预览未启动，在 Codespace 终端查看 `~/.local/state/weibu-preview/supervisor.log`。需要手动重启时运行：

```bash
bash tools/start_preview_supervisor.sh
```

若端口不是 Private，可在 Codespace 终端运行 `gh codespace ports visibility 8765:private -c "$CODESPACE_NAME"`。若日志提示 GitHub CLI 未认证，运行 `gh auth status`；必要时完成 `gh auth login`，再重启预览监督器。

## APK：自动构建与下载

- main 的预览 CI 成功后，`Build Weibu Android acceptance APK` 自动构建同一 SHA 的 debug APK。
- 打开 [Android APK 构建记录](https://github.com/yq-momo/weibu-android/actions/workflows/android.yml)，进入最新成功的运行，在 Artifacts 下载 `weibu-android-acceptance-...`，解压后安装其中的 APK。
- 包内 `BUILD-INFO.txt`、`BUILD-INFO.json` 和 `SHA256SUMS` 记录来源 SHA、版本及校验值。安装前将 SHA 与 Web 预览页对照。
- 主线测试包保留 30 天。手动重建要选择 `main`，仅接受当前主线最近一次 push 验证成功且证据仍完整的版本。证据过期时重跑对应 push CI，不能复用过期报告。
- 所有验收包都使用测试签名。不同运行默认可能更换签名。若提示签名不一致，保留原安装和数据，请研发者核对签名或改用隔离设备。卸载会清除本地数据。连续覆盖测试需要维护者在主线单独配置[稳定的测试签名](QUALITY.md#测试签名与授权)。

## 每轮验收分工

| 入口 | 重点检查 |
|---|---|
| 手机 Web 预览 | 录入、拆解、规划、执行、撤销、复盘、生长、页面布局和主要交互 |
| 真实 APK | Android WebView、状态栏/导航栏安全区、键盘、返回键、后台恢复、数据库持久化、网络及真实模型配置 |

Web 测试数据是一次性的；APK 数据保存在手机本地。只有在 APK 中才配置真实模型/API。不要把 API Key、个人数据库或真实聊天内容提交到仓库、Issue 或 CI Artifact。

## 首次与后续成本

- 首次：创建一次 Codespace，确认端口 Private，收藏端口地址。
- 后续：打开同一个 Codespace 即可获得最新 CI 通过的 Web 预览；从最新 Android 工作流下载同 SHA 的 APK。
- 不需要每轮重新配置端口、重新创建 Codespace或手动运行预览脚本。
