# RC8 业务专项（基于云空间 RC7）

- `POST /api/command` 支持 `deleteAction(actionId)`、`deleteItem(itemId)`、`replaceActions(itemId,actionIds,actions,outcome?)`，仍带 `opId`、`expectedRevision`。
- AI `apply_changes` 同样支持三项，归入 actions 权限，且始终需要确认；拒绝或失败不写业务数据。
- 删除为逻辑删除；完成记录不可通过删除伪造或抹除。关联计划单元退回，未删除成员回待安排；包含已完成成员的单元暂拒绝删除，AI 不得调整 core 单元。替换后新行动默认未排期。
- UI 需在待办及事项详情提供删除确认；`replaceActions` 的 actions 数组与 decompose 相同。`/api/approvals` 的 preview.before 包含 actions、affectedUnits 和（如适用）item；请展示旧行动、新行动、受影响日期，明确确认后旧计划退回。不要以完成替代删除。
- `/api/chat` 对显式反馈前缀（关于微步，我想反馈 / 关于微步，反馈 / 微步使用建议 / 微步产品反馈）或 context.entry.type=product_feedback 直接写独立 product_feedback 表，保存整段原文。返回 productFeedback 和 committedCommandCount:0，不产生任务或个人知识，不调用模型。未识别的普通自然语言反馈仍需入口或分类优化。
- `committedCommandCount` 来自真实提交；零业务修改时回复加程序回执。不是对模型自然语言全部声明的验证。
- UI 分支负责显示删除、排期确认及操作回执；本批次未修改 HTML 或正式发布配置。现有 AI planning 权限未改为强制确认，后续需与 UI 对接。
- 测试：`python -m unittest discover -s tests -v`；新增 7 组 RC8 后端测试，覆盖六变一、事务回滚、删除保护、确认拒绝、反馈原文与重试、空提案回执。真实 Android 与模型未验收。
