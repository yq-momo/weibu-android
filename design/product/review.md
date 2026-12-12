# 事实复盘｜时间、事项、事件与历史证据

## 规则与覆盖边界

- 问「那天/这件事发生了什么」时，按时段、事项、事件定向读 review/trace；区分现在状态、当时已提交状态、真实执行、推断与缺失。关联来自明确记录，不用时间相邻臆断因果；完成间隔不是实际用时，日程安排/取消不是实际发生。只读入口不自动改行动或认知。
- 当前 review_period 按业务日期选证据，包含日程当前和曾经占用该区间的已提交历史版本（即使现已移走）；事务内部中间状态不是历史事实。带 coverage、缺失及截断；超过历史扫描或图范围，或迁移前缺原始计划，不得称完整。AI 通常看不到未发送/取消或未成功的其他普通聊天输入。历史读取不是任意主题的完整语义检索，也不承诺重放全库。
- 复盘关注发生了什么；反思 AI 如何协作是 [自省](reflection.md)。若核对的是叶子与成就，读 [生长](growth.md)；若变更历史聊天可见性，读 [交流](conversation.md)；若改变复盘只读门禁，读 [授权](authority.md)。

## L3 证据定位

意图：[v1.1 §5](../总体设计与工程实现规范_v1.1.md)、[RC3 §E03](../RC3_历史复盘与个性化修订说明.md)、[R2](../ARCHITECTURE_WAVE1.md)。实现：[review.py](../../modules/review.py) period / calendar_history / item / event / _build / input_filter；[gateway.py](../../modules/gateway.py) PROMPTS.review / review、trace 工具。回归：[test_rc3_history_methods.py](../../tests/test_rc3_history_methods.py) moved_calendar_is_recalled_by_original_business_date、same_transaction_multiple_updates_not_fake_history。
