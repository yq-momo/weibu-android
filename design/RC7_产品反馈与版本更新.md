# RC7：产品反馈与版本检查

## 范围
基于 RC6 独立修订，不覆盖既有版本；不改变任务、计划、个人知识及 AI 权限规则，不提供完整数据库备份或导入。

## 产品反馈
设置和交流快捷入口进入独立反馈表单，直接保存原文、UTC 时间、记录 ID、实际安装版本名及版本号。无模型调用，不增加业务 revision；重试同一 ID/同一原文不会重复写入，ID 不同的反馈保留为独立记录。仅导出专用入口保存的内容，旧普通聊天原文不自动迁移/归类。Markdown 中原文按代码块缩进，UI 以 textContent 显示，不执行原文。Android 使用系统 ACTION_CREATE_DOCUMENT 保存用户选择的文件；浏览器使用 Blob 下载。Android 原生选择器尚待真机验证，单次原生导出大小上限 8 MB。

## 版本更新
Android 从 PackageManager 读取实际安装版本；本地开发默认 0.1-rc7/code 7。保持 applicationId com.weibu.local，暂将 Gradle 版本号设为 7，发布负责人须核对既有实际发布的 versionCode 与签名，必要时调整为更大的值。prepare_android.py 将 release-channel.json 随资源同步；在构建前由发布负责人填写可信 HTTPS JSON 清单地址（不要填密钥或认证 URL）。默认留空，明确显示发布渠道未配置。只在用户点击时请求清单，无个人数据、无模型 API Key、禁止重定向，最多 64 KiB，校验应用 ID、整数版本、HTTPS 下载链接和说明。版本号高才提示更新，低于安装版本不提示降级。Android 将下载链接交给外部浏览器，用户下载 APK 后使用系统安装器覆盖安装，不实施静默安装，不自动卸载、不承诺自动备份。最终 APK 签名和安装完整性由 Android 安装器验证；签名仍须由部署端保持一致。清单并非 APK 签名验证器，发布渠道必须由可信发布者控制。

发布清单示例（占位地址，不能直接用于生产）：
```json
{"schemaVersion":1,"applicationId":"com.weibu.local","versionCode":8,"versionName":"0.1-rc8","notes":"本次修复说明","downloadUrl":"https://example.invalid/weibu-release"}
```
发布顺序：构建并签名 APK → 验证覆盖安装/数据保留 → 发布 APK → 更新清单。私有仓库可继续保持私有；清单必须能够在设备上无密钥访问，下载地址可以是用户可登录访问的发布页面。此处未创建真实发布服务、未修改远端仓库、未验证真实联网下载。

## 验收
55 项 Python unittest 全部通过（49 原有，6 新增）；新增 5 项 Chromium 检查通过，其中实际下载 Markdown。版本检查使用模拟清单响应；无渠道时不联网。Android SDK/Gradle 及实际 APK 安装升级未在本环境验证。导出文件只包含独立反馈数据，但用户自己写入的私人信息仍会随建议原文导出，分享前应检查。
