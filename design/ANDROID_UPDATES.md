# 微步 Android 正式版更新

用户从[正式版本页](https://github.com/yq-momo/weibu-android/releases)首次安装后，后续版本可以在应用内检查、下载，再交给 Android 确认安装。正式版包名为 `com.weibu.local`。只有发布负责人在 GitHub Releases 把含完整文件的版本设为 Latest，安装了该功能的设备才会发现它。合并主线、上传 Actions 构建物和创建草稿都不会发布。

## 用户会看到什么

打开应用、回到前台、重新联网及连续使用期间检查是否到期。成功检查后间隔 6 小时，网络异常后间隔 1 小时。应用关闭时不运行常驻服务，不请求通知权限。用户随时可以从「生长 → 设置 → 版本检查与更新」关闭自动检查、手动检查或跳过本版。检查只访问公开更新地址，网络服务能看到请求 IP 等常规连接信息。不会随请求上传任务、消息、模型密钥或设备标识。

检测到新版时，底部出现一条可暂时收起的提醒，生长页的设置入口也有标记。用户先查看说明和下载大小，再决定是否下载。下载中断可以重新下载。用户点「确认安装」后，应用再读取发布状态、检查文件和证书。系统可能要求允许微步安装此来源的应用。若选择授权，返回后再点确认安装。安装前请保存正在编辑的内容。

如签名不符、空间不足、无法联网或版本已撤回，先保留原应用，切勿通过卸载或清除存储解决。更新前会保留最近一次本机数据库副本。它与当前数据一起受应用私有目录保护，不能代替换机备份。当前流程不包含跨应用导入、云端同步、后台推送或静默安装。

## 发布前

1. 固定包名与签名身份。首个正式版本由发布负责人在受保护环境生成并保管长期签名密钥，离线保存可恢复副本，并单独记录公开证书的 SHA-256。不要把私钥、口令或密钥库交给聊天、仓库、构建日志或用户。后续发行重复使用同一身份。当前客户端拒绝换证。若今后采用应用商店，应改用商店升级机制并移除本工程的直接安装权限。
2. 仅把最终发行 APK 发给真实用户。离线示例和候选包有独立的应用 ID，主线调试包虽然使用相同 ID，却由测试密钥签名。三者都不接入正式更新。不要用测试包建立正式用户数据。旧的无渠道安装不能自行发现新版本。
3. 核对已分发过的最高版本码，包含已撤回版本。更新 `android/app/build.gradle` 和 `modules/release_info.py` 中的名称与严格递增的正整数版本码。运行 `python prepare_android.py` 后提交镜像。版本码决定升级顺序，显示名只供人阅读。当前支持 Android 7.0 起的 arm64-v8a 和 x86_64。
4. 取得明确批准的主线提交和对应最新成功 push 的 `weibu-preview-运行号-轮次` 完整验收目录。使用[持续质量与交付](QUALITY.md#授权后的交付)指定的环境，在该提交的干净检出执行下列命令。将示例路径替换成仓库外的实际文件位置。

```sh
python tools/quality.py verify --out PROOF --push-run RUN_ID ATTEMPT
python tools/release.py unsigned --proof PROOF
```

审查输出的 `source_sha`、未签名包摘要、`payload_sha256` 与版本。签名负责人仅签署已批准的同一文件。Android SDK Build Tools 的 apksigner 支持交互式口令输入。该流程使用 v2 签名，不增加 JAR v1 文件。请在签名前完成所有对齐和构建工作。

## 生成发布文件

在仓库外准备 JSON 复核文件。字段如下。

| 字段 | 值及来源 |
| --- | --- |
| source_sha | 已批准的 40 位主线提交 |
| payload_sha256 | 已复核的未签名包内容摘要 |
| certificate_sha256 | 预先独立保管的正式证书 SHA-256，64 位小写十六进制 |
| previousCode | 曾发布的最高整数版本码，首次正式发布填 0 |
| notes | 面向用户的纯文本改动说明，请勿包含内部材料或个人记录 |

安装并登录 GitHub CLI，使用具备仓库和 Actions 读取权限的账户。下列命令会复核主线、来源、构建内容、包名、正式签名、版本码和更新清单。输出目录必须尚不存在且位于仓库外。命令只写本地文件。

```sh
python tools/release.py package --proof PROOF --signed SIGNED.apk --settings PRIVATE.json --out NEW_DIRECTORY
```

例如版本码 8 的输出是 `weibu-8.apk` 和 `weibu-update.json`。前者为经过核验的 APK，后者包含版本、更新说明、大小、下载链接、Android 最低版本、证书及文件摘要。不要更名或手改。工具不会替发布人证明 `previousCode` 填写正确。

## 发布和撤回

1. 使用独立测试设备从上一个正式 APK 原位更新，验证任务、进展、时间安排、聊天、反馈与配置仍在，重复启动不改写记录。首发则验证全新安装。再检查空间不足、弱网与中断后重试。保留验收结果和签名指纹。
2. 在 [Releases](https://github.com/yq-momo/weibu-android/releases) 创建草稿，标签、目标提交和文件名严格使用工具输出的 `tag`、`target` 与 `assets`。例如标签 `weibu-v8`。只上传两份发行文件，确认两份都上传成功。先检查草稿内容，再按发布批准标记为最新正式版并发布。不要把其他类型的 Release 设为此仓库的 Latest。
3. 回读[固定更新清单](https://github.com/yq-momo/weibu-android/releases/latest/download/weibu-update.json)，确认下载包的 SHA-256、签名与本地一致。用上个正式版手动检查及试装。GitHub 网络不可达时客户端显示无法验证，不会判为最新。首次发布前这个地址可能不可用。
4. 有问题先撤回 Latest 或把上个正常版本设为 Latest，并复核清单和安装入口。客户端在下载安装前都会复查，已交给系统安装器的操作不受远端撤回控制。已升级的用户应收到版本码更大的修复版。禁止降级覆盖或清空用户数据。避免在相同标签下悄悄替换现有文件。

## 数据恢复边界

仅在第一次安装且没有旧库痕迹时复制空种子。`modules/upgrade_guard.py` 在进程拿到数据库锁、工作线程启动前，利用 SQLite 备份接口保存已提交数据，包括 WAL。新版本在临时库执行当前 v0.10 的增量初始化，核对完整性、外键、业务版本和原记录，成功后以 SQLite 备份事务写回。启动时的聊天恢复允许释放中断的运行租约。已有配置和待发送材料存放在其他私有文件，更新不重置它们。

旧库副本位于应用私有的 `files/upgrade/before-update.sqlite`，仅保留最近一次。它含敏感信息，不会随包上传。迁移失败或数据库版本不支持时，停止启动并保留原记录。优先释放空间、重试或发布前向修复版。出现异常不要用旧副本自动覆盖可能已有新记录的主库。经用户单独授权并能安全访问副本时，可在独立目录用 `tools/db_snapshot.py` 生成新文件核验，保留原库及日志。应用没有开放从任意外部数据库导入，也无法恢复已被卸载或清除的数据。

技术依据见 [Android 更新条件](https://developer.android.com/google/play/app-updates)、[应用签名](https://developer.android.com/studio/publish/app-signing)、[GitHub 最新发布文件地址](https://docs.github.com/en/repositories/releasing-projects-on-github/linking-to-releases) 和 [SQLite 备份接口](https://www.sqlite.org/backup.html)。
