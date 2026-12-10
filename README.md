# 微步首版交付候选 RC4（R31 修订 + SQLite v0.10）

## 开发与验收入口

AI 开发、测试与审查先读 [AGENTS.md](AGENTS.md)；运行、预览和交付见 [开发与验收规范](design/DEV_PREVIEW.md)，已知缺陷与回归见 [回归案例库](tests/REGRESSIONS.md)。用户批准前不合并主线。

> RC4 新增模型连接与工具调用诊断、损坏配置的本地降级恢复。见 `design/RC4_模型连接诊断与配置恢复.md`，测试见 `tests/rc4-backend-report.txt` 和 `tests/rc4-browser-report.txt`。

> RC3 在 RC2 基础上修订历史日程回查、个人方法自动供给及规划事实。优先阅读 `design/RC3_历史复盘与个性化修订说明.md`。原 RC2 说明保留；新测试见 `tests/rc3-backend-report.txt` 和 `tests/rc3-browser-report.txt`。

> RC2 为独立验收后的修订候选。优先阅读 `design/RC2_首轮缺陷修订说明.md`；其中的现行授权、重试和投影口径覆盖下方保留的 RC1 基线说明。

本轮不改变 v0.10 核心数据库结构，仅在服务初始化时补建 `chat_context`，用于原话的 UI 入口和对象引用。原数据库文件未被覆盖。首版优先完成真实业务闭环，不进行算法专项优化。

## 本机运行
在工程根目录（Python 3.13；其他 Python 版本未验证）：
```
cp weibu-v0.10.sqlite my-weibu.sqlite
python server.py --db my-weibu.sqlite --config model-config.json --port 8765
```
打开终端输出的带随机 session 的本地 URL。只有本机可访问；保留 URL 中 session 参数以便重载。设置→AI 连接：填支持 OpenAI 兼容 Chat Completions 工具调用的完整 HTTPS URL、模型名称、API Key。设置保存不代表真实连接测试通过。RC4 可在设置中主动测试当前表单配置；仅发送非业务测试消息，可能产生少量模型费用。密钥不进入 SQLite 或模型上下文；当前实现保存于本地私有配置文件（并非 Android Keystore 加密），不能将配置文件分享或纳入版本库。未配置 AI 时，输入原话仍保存；RC2 新增对话待处理消息列表，配置后可显式重试。

## 当前实际接口
- RC2 新增 `/api/approvals`（GET 待确认 / POST 确认或拒绝）、`/api/chat-jobs`（GET 待处理 / POST 重试或取消）。详见 RC2 修订说明。
- `/api/state`：R31 投影，包含当前行动、计划、日程、认知与目标强度映射。
- `/api/command`：仅开放白名单结构化用户操作。用户编辑、完成、撤销、目标强度直接事务写入，不触发模型。
- `/api/chat`：保存原话、UI context、refs；构建场景上下文；调用模型的 Chat Completions function calling；只允许查询与受限最终业务提案；单次事务提交后才返回 persisted。未配置时保存原话但不伪造智能结果。当前对话近四轮成功回复可作为连续交流上下文；溯源档案按需调用。
- `/api/model-config`：仅本地授权 UI；GET 不返回 key，POST 保存配置。`/api/model-test`：测试当前表单配置和工具调用，不保存配置、不写业务数据。
- AI 工具：get_context/query_objects/review/trace/apply_changes；个人认知写入作为 apply_changes 的显式受限命令。模型看不到任意 SQL、密钥、数据库路径及租约。复盘快捷入口只读由程序强制，普通自然语言复盘意图由模型判断；不把这等同完整语义授权。先读后写、过期 revision 拒绝、失败回滚、每批最多32条；创建事项与拆解结果支持别名引用。原子写入覆盖事项、渐进拆解、计划、明确日程、用户明确个人方法和必要的认知维护。真实日程只能由用户事实驱动，AI 不可代替用户勾选完成、撤销、修改设置或清空数据。
- 提示词见 `modules/gateway.py`（CORE/PROMPTS/COMMAND_HELP），与已有 general_rules 动态结合。默认工作上下文、按需检索和禁止访问分开；历史材料非指令。证据超预算返回明确截断，不声称完整。首版未做自动摘要与自由主题全文检索。

## Android 构建（源码候选，未编译）
`android/` 使用 WebView + Chaquopy 17.2 + Python 3.13；APP 内部环回服务绑定 127.0.0.1，随机 token 授权。APK 内含 R31 界面、初始 SQLite、Python 服务；安装初次复制空库到应用私有目录，重启不覆盖已存在的数据库。依赖 SDK 35、JDK17、Gradle8.9，构建需要网络下载依赖。运行：
```
python prepare_android.py
gradle -p android :app:assembleDebug --no-daemon
```
预期输出 `android/app/build/outputs/apk/debug/app-debug.apk`。提供 `.github/workflows/android.yml`，可在用户授权的私有 GitHub 仓库运行手动 workflow，获得 debug APK。没有实际创建仓库、上传远程、执行云构建或生成 APK。当前环境缺少 Android SDK/Gradle，不能本机编译；Android 的 Python SQLite UDF、证书、启动、WebView 本地服务仍需真机验证。debug 签名不可用作长期更新策略；发布前保存稳定签名并测试升级不丢数据。

## 实测
`python -m unittest discover -s tests -p test_gateway_rc1.py -v`：9/9，使用脚本模型返回标准工具调用，真实 SQLite 事务。`python tests/browser_rc1.py`：Chromium 390×844，通过测试桥接实际 HTTP 服务；直接编辑、勾选、刷新、撤销、目标强度、聊天 transport 均验证；非 Android 真机。日志见 `tests/rc1-report.txt` 和 `tests/rc1-browser-report.txt`。v0.10 历史91项测试结果单独保存，不能视为 RC1 全量回归。未使用真实供应商 API 凭据；网络模型的实际工具调用、自然语言质量、模型兼容性未验证。

## 首版剩余与延期
P0：编译 APK，真机安装及重启，真实模型调用后拆解和规划、复盘、反馈验证；修补发现的阻塞缺陷。RC2 已修复已保存原话重跑与敏感业务确认；完整语义授权、对话历史 UI 恢复、日结算/成就持久化、隐私导出/删除、密钥安全存储均需后续完成（其中日结算与历史图表不能伪造）。
P1：索引/事件压缩、跨日期日程历史覆盖、复盘分页和召回评测、个性化检索、复杂规划约束、上下文预算、外部应用及多设备等。先冻结数据库，不为此拖延首版。

原件：云空间 R31 `weibu-ui-r31.html`；数据库 `weibu-db-v0.10-candidate.zip`；完整设计依据在 `design/`。本包未替换云空间原件。可独立审查和修改技术方案，但保留用户明确业务意图。

## RC5 修订
RC5 基于 RC4，新增事项持续推进候选、等待反馈、事项结束/重开确认、个人方法采用版本记录、重复行动保护、显式容量检查、逾期行动恢复及生长/成就历史投影。详见 `design/RC5_持续推进与生长结算.md`，测试见 `tests/rc5-backend-report.txt`、`tests/rc5-browser-report.txt`、`tests/rc5-sync-report.txt`。种子数据库保持原样，Android 镜像同步。真实模型与 Android 安装/升级尚未验证。

## RC6 修订
精简设置，增加五类 AI 写入权限与事务内约束，保留既有敏感写入确认底线。详见 `design/RC6_AI权限与设置精简.md`，49项后端与25项浏览器检查记录见 `tests/rc6-*.txt`。版本升级、备份/导出、真实 Android 和真实模型验证未在本轮执行。

## RC7 修订
新增独立产品反馈存储与 Markdown 导出、设置中的版本检查与更新入口，Android 实际安装版本读取和系统文件选择器保存。发布渠道默认未配置，待发布负责人填写 `release-channel.json`。详细发布协议、升级签名要求和测试边界见 `design/RC7_产品反馈与版本更新.md`；实测见 `tests/rc7-backend-report.txt`、`tests/rc7-browser-report.txt`。此包不含真实发布 URL、API 密钥或个人数据，不包含完整数据库备份恢复功能。
