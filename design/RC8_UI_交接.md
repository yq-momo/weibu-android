# RC8 UI 专项候选｜修改清单与业务接口交接

基线：云空间 weibu-app-rc7-source.zip（同名副本一致）；共享 Git 基线 edd326aedee49637ce4b1bc850ab28d24c018419。独立 UI 分支 dev/rc8-ui，业务分支 dev/rc8-business；不改 main，不发布、不改版本号/签名/数据库。源 HTML 与 Android asset 必须字节一致，合并时先整合 frontend/index.html，再执行 prepare_android.py。

## 修改清单
- 启动：原生叶子图标轻呼吸、减少动效设置、失败仍明确提示；网页本地读取阶段同样改用状态图标。
- 安全区：Android 30+ root 消费 systemBars/displayCutout/IME 的联合 inset，系统状态栏与导航栏透明且深色图标；旧系统使用 adjustResize 默认窗口适配。Web 侧保留 safe-area 与 visualViewport，非原生设备仍可用；未在 iOS 真机验证。
- 聊天：消息独立滚动、composer 不参与压缩，键盘出现时收起快捷入口，输入与发送保持可见；初始历史无入场动画/平滑滚动，直接定位末尾，用户阅读历史时不强制拉回；新增关闭入口、关闭后保留草稿，优化转场。停止图标中心矩形 10→14（SVG 24 单位），不改变请求取消语义。
- API 配置：保留现有 endpoint / model / key / timeout / reasoning effort 语义及真实保存、测试机制；逐项帮助，说明 OpenAI-compatible Chat Completions 完整 URL、精确模型 ID、Bearer key、兼容与可选参数限制；没有更改服务端路由或供应商预设，也没有用真实 key 测试。
- 生长：移除左上重复标题，设置按钮保持可达，植物装饰不抢占设置按钮点击区域。
- 规划：紧凑卡片、预计用时、标题及完成标准摘要；超长字段只做显示层截断，可展开原文，不改变数据或生成规则。
- 确认卡片：按现有 approvals.changes 展示操作类型、名称、日期、时长、完成标准；只显示已提供事实，未提供的值不推断。原话和完整 payload/before 可展开。复用原有确认/拒绝/过期机制，不新增写入。

## 与业务分支对接
1. 前端保留 RC7 API 与原有命令语义；数据库、待办删除/合并、反馈分流、AI prompt/规划权限均由业务分支负责。合并必须保留业务新增 handler、状态字段和真实结果，不要用 UI 版本整文件覆盖业务 HTML。UI 差异仅 frontend/index.html、Android manifest、MainActivity.java、对应 asset、UI 测试与本说明。
2. 建议 AI 输出结构化精简标题（行动动词 + 对象 + 必要结果，优先不超过约 25–35 个中文字符）、completionCriterion、minutes；原始约束保存在完整字段。当前只是 UI 截断兼容历史脏数据，不是 AI 已完成标题重写。请勿把长任务内容永久截断。
3. 确认卡片使用现有 proposal ID/changes/type/payload/before/stale；希望排期变动提供稳定 actionId、title、estimated_minutes、day、可选起止时刻和变更前/后事实。已存在字段直接复用；缺少名称或时长时明确缺省或待解析，禁止假装已排期。删除、合并等新操作由业务方提供 type 及可审查 before/after，UI 按真实数据扩充标签与详情；未接入的新业务动作不要默认显示为已完成。
4. 新会话、上传附件等截图中提及的功能不是这次 UI 分支的现有真实接口；需要业务侧明确会话 ID、持久化与文件解析合同后对接，不造按钮假功能。AI 文本与卡片重复输出由业务方优化生成；前端不擅自删除自由文本或隐瞒业务结果。

## 验收
- Python unittest discover: 55/55；与原始 RC7 后端一致。
- Chromium 390×844、320×640 及缩小模拟键盘的 390×440、320×320；真实本地 HTTP + 临时 SQLite、模拟外部模型。六项测试通过：卡片原文可恢复、设置可点及参数帮助、聊天直达最新、键盘时可输入/发送及草稿保留、真实排期确认前不写入且拒绝有效、窄屏输入框可见。参见 tests/browser_ui_rc8.py、tests/rc8-ui-browser-report.txt 与候选预览。
- 本机未安装 Android SDK/Gradle，不宣称编译 APK 或真机通过；Android IME、三键/手势导航、刘海屏、旋转、升级保留数据和真实模型连通性由整合阶段验收。特别确认 Android 30+ 消费联合 inset 后 WebView 不重复缩放、键盘切换/系统返回不遮挡、深浅色系统栏对比清晰。
