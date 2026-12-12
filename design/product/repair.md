# 行动纠正｜删除、替换与计划退回

## 规则与执行边界

- 用户纠正「这几项本来是同一件事」可使用 replaceActions：同事项、旧行动 pending、新行动默认待排，确认后一次提交；受影响计划单元退回，未删成员回待安排。误建可逻辑删除，不擦除历史；当前 completed 行动不可直接删除，含当前 completed 行动的事项拒绝删除。部分完成单元不得因删除破坏执行；AI 不得退回 core 单元。失败整体回滚，不以完成代替删除。
- 用户直接操作与 AI 确认区分；AI 删除/替换的确认流程见 [授权](authority.md)。replaceActions 是删除旧 pending 行动并生成新行动，不是编辑或合并完成事实。deleteItem 的现行保护检查当前 completed 行动，历史记录仍保留；不能扩大解释为已实现全部历史删除禁令。若要另行改期/重排而非仅退回受影响单元，读 [规划](planning.md)；若涉及已发生的生长信用，读 [生长](growth.md)。

## L3 证据定位

意图：[RC8 业务交接](../RC8_业务接口交接.md)、[#13](https://github.com/yq-momo/weibu-android/pull/13)。实现：[personalized.py](../../modules/personalized.py) remove_pending / return_unit / _direct（deleteAction、deleteItem、replaceActions）；[gateway.py](../../modules/gateway.py) COMMAND_HELP / approval_preview / commit_proposal。回归：[test_rc8_business.py](../../tests/test_rc8_business.py) six_with_one、invalid_replacement_rolls_back、completed_protection、partial_and_core_protected、delete_ai_confirmation。
