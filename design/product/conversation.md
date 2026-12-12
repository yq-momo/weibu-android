# 交流与产品反馈｜持久化原话、取消、回执与反馈

## 用户消息

用户原话先持久化（环回不可达则本地发件箱），普通聊天按 FIFO；等待可取消、处理中不可假取消，关闭聊天不阻断服务内工作，完全关闭 App 不保证后台继续。未发送/取消原话保留记录但不进入普通模型上下文及复盘。连接故障退避、阻断错误等配置恢复；未读用原聊天入口呼吸而非新增干扰。回执丢失核对 opId/请求身份，不盲目重发。实现与并发边界查 [首批架构交接](../ARCHITECTURE_WAVE1.md)，不在产品文档复制技术状态机。

若改变 AI 提案审批或业务实际提交，读 [授权](authority.md)；若变更自省调度或专属证据可见性，读 [自省](reflection.md)。

## 产品反馈

「微步使用建议」是产品反馈，不是个人认知或行动。显式入口或已支持前缀直接保存原文、时间、版本及稳定 ID，可查看/导出，不走模型、不增加业务 revision；同 ID 重试不重复。普通自然语言尚不能保证全部识别。产品反馈与针对当前任务的纠正、长期认知明确分离。

现行支持显式 product_feedback 入口或前缀「关于微步，我想反馈」「关于微步，反馈」「微步使用建议」「微步产品反馈」（匹配细节见 server.py）；不把普通未识别文字自动分类为反馈。用户可以从设置查看并导出。

## L3 证据定位

意图：[RC7](../RC7_产品反馈与版本更新.md)、[用户确认消息机制](../RC8_异步消息队列审议修订.md)、[#13](https://github.com/yq-momo/weibu-android/pull/13)、[首批架构交接](../ARCHITECTURE_WAVE1.md)。实现：[server.py](../../server.py) /api/chat、/api/chat-submit 分流；[chat_queue.py](../../modules/chat_queue.py)；[release_info.py](../../modules/release_info.py) record_feedback / export_feedback。回归：[browser_chat_queue.py](../../tests/browser_chat_queue.py)、[test_rc8_business.py](../../tests/test_rc8_business.py) feedback_chat_no_model_and_exact_retry、[test_release_feedback_rc7.py](../../tests/test_release_feedback_rc7.py)。
