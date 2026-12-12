# 交流与产品反馈｜持久化原话、取消、回执与反馈

## 用户消息

用户原话先持久化（环回不可达则本地发件箱），普通聊天按 FIFO；等待可取消、处理中不可假取消，关闭聊天不阻断服务内工作，完全关闭 App 不保证后台继续。未发送/普通取消原话保留记录但不进入普通模型上下文及复盘。拒绝审批不是取消未发送消息。连接故障退避、阻断错误等配置恢复；未读用原聊天入口呼吸而非新增干扰。回执丢失核对 opId/请求身份，不盲目重发。实现与并发边界查 [首批架构交接](../ARCHITECTURE_WAVE1.md)，不在产品文档复制技术状态机。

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
