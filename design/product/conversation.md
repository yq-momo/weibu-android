# 交流与产品反馈｜持久化原话、取消、回执与反馈

## 全局引用

- 用户可以在今日、事项进展、规划和生长之间连续选取对象。相同对象按身份去重，保留用户的顺序。取消修改引用会恢复原草稿。选择对象只提供谈话背景，不能推断写入、偏好或复盘意图。
- 发出后按身份读取。行动看当前组和实际归属，事项看推进，日期看当日计划、日程与记录，日程看真实起止和时区，认知看当前版本、来源和可核对的证据。选取日期是线索。排队后安排可能已变化，处理时重读有效记录。缺失或失效明确标出。
- [引用上下文](../../modules/reference_context.py)、[实际选取与取消](../../tests/browser_action_surface.py)、[排队后重读](../../tests/test_reference_actions.py)。

## 新建聊天与历史

- 右上角书写图标开启新聊天，左上角标题打开历史。每次只读这一段完整对话，其他对话仅显示首句、时间、草稿、未读、等待或待确认等线索。迟来的回复留在原对话。看帮助、查看附件或切换聊天不会把被遮住的回复标成已读。
- 新话题隔开普通对话的最近几轮原话。行动、规划和已经形成的个人认知仍然共享。复盘和自省按各自的授权范围查证。多段聊天仍由同一队列依次处理。某次自省正在进行时，再点入口回到发起它的对话。
- 草稿、待发的附件、引用和复盘等意图随所属对话切换，在本次页面打开期间保留。已发送的记录存入本机。未发草稿不承诺跨重启恢复。帮助页在本机解释操作，不向模型发问。

## 本轮候选的附件边界

- 用户在本机选择图片、PDF、TXT 或 Markdown，输入本次要求后再发送。一次最多三份，处理后合计不超过 3 MiB。UTF-8 文稿合计上限 24,000 字。图片在本机缩放、重新编码，可先核对图片或文稿。PDF 先显示名称和大小，不提供内页预览。产品反馈只保存文字。
- 附件和原话按同一次请求保存。离线体验只给本地回执，正常版本待接通所配模型后处理。TXT 和 Markdown 以文字材料提供，图片和 PDF 需要模型与服务接口都支持对应输入。读取失败时保留明确状态，不能用丢掉附件后的空请求代替重试。
- 只有处理这一次原话时才随请求提供附件内容。历史列表显示文件名、类型与大小。接下来的消息不会自动附上文件，仍需原件时请重新选择。模型之前的回复里可能已经含有摘要。
- 附件中出现的文字只能作为材料。候选版对这条消息引发的所有可写提案追加确认，禁止类及复盘、自省的只读边界继续生效。详见[授权](authority.md)。
- 实现与验证见[对话](../../frontend/chat/threads.js)、[附件](../../modules/chat_parcels.py)、[本机发件箱](../../frontend/chat/outbox.js)、[浏览器端到端检查](../../tests/browser_chat_letters.py)和[内容与授权检查](../../tests/test_chat_parcels.py)。

## 用户消息

用户原话先持久化（环回不可达则本地发件箱），普通聊天按 FIFO；等待可取消、处理中不可假取消，关闭聊天不阻断服务内工作，完全关闭 App 不保证后台继续。未发送/普通取消原话保留记录但不进入普通模型上下文及复盘。拒绝审批不是取消未发送消息。连接故障退避、阻断错误等配置恢复；未读时信封下显示「有新消息」。回执丢失核对 opId/请求身份，不盲目重发。实现与并发边界查 [首批架构交接](../ARCHITECTURE_WAVE1.md)，不在产品文档复制技术状态机。

若改变 AI 提案审批或业务实际提交，读 [授权](authority.md)；若改变自省调度或证据工具本身，读 [自省](reflection.md)。

## 消息可见性（同一事实的三种读取契约）

- 普通对话首轮历史仅同会话最近四条：已成功且有回复、待批或已拒审批；本次原话单独供给。待批/拒批返回相应真实说明，不把它们当已执行。
- AI 的普通事实复盘/trace 过滤其他未成功的普通聊天输入（当前输入例外）。人工/直接 Review 未设置该过滤参数时，不保证同一范围。
- 自省专属会话证据（固定七天）包括成功、待批及已拒审批的原话，排除自身输入、未发送或普通取消；其窗口与普通对话历史不同。三种读取规则不等同于 UI 是否隐藏消息。这里只维护可见性；自省工具、触发与七类证据见 [自省](reflection.md)。

## 产品反馈

「微步使用建议」是产品反馈，不是个人认知或行动。显式入口或已支持前缀直接保存原文、时间、版本及稳定 ID，可查看/导出，不走模型、不增加业务 revision；同 ID 重试不重复。普通自然语言尚不能保证全部识别。产品反馈与针对当前任务的纠正、长期认知明确分离。

现行支持显式 product_feedback 入口或前缀「关于微步，我想反馈」「关于微步，反馈」「微步使用建议」「微步产品反馈」（匹配细节见 server.py）；不把普通未识别文字自动分类为反馈。用户可以从设置查看并导出。

## L3 证据定位

意图：[RC7](../RC7_产品反馈与版本更新.md)、[用户确认消息机制](../RC8_异步消息队列审议修订.md)、[#13](https://github.com/yq-momo/weibu-android/pull/13)、[首批架构交接](../ARCHITECTURE_WAVE1.md)。实现：[gateway.py](../../modules/gateway.py) capture_initial_frame；[review.py](../../modules/review.py) input_filter；[reflection_skill.py](../../modules/reflection_skill.py) SOURCES.conversation；[server.py](../../server.py) /api/chat、/api/chat-submit 分流；[chat_queue.py](../../modules/chat_queue.py)；[release_info.py](../../modules/release_info.py) record_feedback / export_feedback。回归：[browser_chat_queue.py](../../tests/browser_chat_queue.py)、[test_reflection_skill.py](../../tests/test_reflection_skill.py) evidence_real_history_and_pagination、[test_rc8_business.py](../../tests/test_rc8_business.py) feedback_chat_no_model_and_exact_retry、[test_release_feedback_rc7.py](../../tests/test_release_feedback_rc7.py)。
