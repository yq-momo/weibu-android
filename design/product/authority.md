# 写入授权｜手动操作、AI 提案、确认与回执

## 规则与实现边界

- 用户明确的手动操作走直接业务命令和真实回读；AI 走 apply_changes 提案。五组 AI 权限：录入拆解、规划、行动修改默认 auto，可改 confirm/deny；现实日程、长期个人认知默认 confirm，只可 confirm/deny。无论组权限，AI 删除/替换行动或删除事项、结束/重开事项、现实日程、长期认知一律须确认。AI 不可完成/撤销、改设置/规则；只讨论、复盘快捷入口及自省只读。快速录入和采纳建议最终都使用现有业务命令校验，模型不能授予自己权限。
- 本轮候选额外要求携带原件或摘录的消息如涉及业务写入，须在原聊天中查看并确认整批提案。附件不赋予任何新权限。无改动的阅读和总结照常回复。测试见[附件与提案](../../tests/test_chat_parcels.py)。
- 同批存在禁止则整批不写；存在必须确认或 confirm 则整个提案暂存，拒绝不写；确认只能接受保存的原提案、当前版本与权限，不接受篡改或用新 revision 套旧提案。业务数据变化或权限变化会使旧提案失效；当前已保存提案仅跨午夜或方法到期未必失效（确认时仍校验适用方法等），额外提案有效期未定。空提案可回复但不能声称改了任务，程序给零业务修改回执；committedCommandCount 不是验证 AI 所有自由文本。
- 直接操作包含完成/撤销、创建行动、设置强度等；AI 专用 finishItem/reopenItem/setDirection/waitForFeedback 并非同名手动 HTTP 命令。保持两套权限语义，不把模型提示词当程序门禁。
- 确认卡应显示真实变更及前后信息，具体展示查 [交互](interaction.md)；消息交付、取消与操作回执恢复查 [交流](conversation.md)。本单元只规定产品授权，涉及租约、配置换代、快照、事务结算等实现时直查 [首批架构交接](../ARCHITECTURE_WAVE1.md)，不把技术协议复制成产品规则。

## L3 证据定位

意图：[RC2 §一](../RC2_首轮缺陷修订说明.md)、[RC6](../RC6_AI权限与设置精简.md)、[RC8 业务交接](../RC8_业务接口交接.md)、[#14](https://github.com/yq-momo/weibu-android/pull/14)（已保存审批跨时间窗口的兼容边界）。实现：[gateway.py](../../modules/gateway.py) WRITE / CONFIRM_REQUIRED / PERMISSION_GROUPS / commit_proposal / resolve_approval；[server.py](../../server.py) DIRECT。回归：[test_approval_rc2.py](../../tests/test_approval_rc2.py)、[test_permissions_rc6.py](../../tests/test_permissions_rc6.py)、[test_engineering_contracts.py](../../tests/test_engineering_contracts.py)、[test_rc8_business.py](../../tests/test_rc8_business.py)。
