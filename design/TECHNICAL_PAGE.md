# 技术契约｜前端与 Android 组装

取证：`35b8d4908abf94aa406648639d93a82654a3c17f`；查实现先核对当前工作树。任务定位：[TECHNICAL_TASKS](TECHNICAL_TASKS.md)。可直读相关单元。

## PAGE

**前端、回执与单一组装（F1）**

- UI 的权威数据为 /api/state 的 projection，经 frontend/index.html 的 projectBusiness/applyBusiness 映射。真实业务模式使用服务数据，不能将演示/本地状态回写成事实；优先尊重 readyActionIds/overdueActions/nextDecisions 等权威字段。未知时长可清空为 null；不因旧桥接字段兼容而造时间。refreshBusiness 用读取 epoch 阻止迟到刷新覆盖较新状态，commandBusiness 以 opId、expectedRevision 提交，丢回执走 command-status；见 [写事务](TECHNICAL_ARCHITECTURE.md#tx)。
- 聊天 JS 的 outbox 仅为本地环回失败的持久化缓冲，服务保存后才移除；Android 使用私有 WeibuPendingChat（SharedPreferences，不随随机端口改变），浏览器 localStorage 回退。请求 ID 防重；未读是 jobId/replyVersion 对应的实际可见回执，不靠页面打开就全部清除。输入限制按 Unicode 码点，超限保留草稿，不能把下一条消息堵死。普通业务投影与发件箱/历史刷新是不同职责，F2 尚未统一订阅。
- 修改源码从 frontend/index.html、modules/chat_queue_ui.js 或 modules/*.py/server.py 入手，不直接维护 android 镜像。render_source 只读模板；render_page 在唯一 </body> 前注入一次队列脚本；缺源码、模板闭合标记不合法或已嵌入同一脚本均失败。Web 服务调用 render_page，显式 html_path（Android）已经预制，服务最后注入 session，不二次组装。无队列旧桥接测试刻意使用 render_source，不能用其代替正式队列验收。
- prepare_android.py 从唯一映射生成受控 Python/HTML/洁净 seed/channel；--check 只读字节核对，发现额外 .py 时报告而不擅删。MainActivity 初始化时只在数据库不存在才复制 seed，页面/版本通道每次覆盖资产；这解释为何不应通过重置用户数据库解决 UI 问题。WebView 仅本机同端口导航，外部用户手势 HTTPS 交外部浏览器。实际 Android 构建、覆盖升级保留、后台/前台机会仍需真机验收。

定位：[frontend/index.html](../frontend/index.html) 的 projectBusiness/refreshBusiness/commandBusiness、[chat_queue_ui.js](../modules/chat_queue_ui.js)、[page_assets](../modules/page_assets.py)、[prepare_android](../prepare_android.py)、[MainActivity](../android/app/src/main/java/com/weibu/local/MainActivity.java)。复验：[test_page_assets](../tests/test_page_assets.py)（模板或脚本漂移、缺失、HTTP 与资产一致）、[test_android_mirror](../tests/test_android_mirror.py)、[browser_projection_rc2](../tests/browser_projection_rc2.py)（旧桥接字段、时长）、[browser_chat_queue](../tests/browser_chat_queue.py)、[browser_lost_response_rc2](../tests/browser_lost_response_rc2.py)。历史反例：状态单测绿但旧页面因 input 改 text 丢原话，[ceb68a0](https://github.com/yq-momo/weibu-android/commit/ceb68a098eb939de2f409560e19a3bf4fde7c5ed) 恢复字段。因此 HTTP 消费契约与真实旧消费端需成对验证。

改变发件箱、取消或回执传输时查 [JOB](TECHNICAL_CHAT.md#job)；改变计划事实时查 [WEEK](TECHNICAL_READS.md#week)。

局部待办显示先定位 frontend/index.html 的 taskInfo（渲染 .fact-time）与 projectBusiness 内 convert（字段投影）；仅改显示不读 commandBusiness。单页含长内嵌资源，按符号定位窄行段，不以固定行数估算上下文大小。若工具仅支持整文件，先本地筛选再返回命中片段。
