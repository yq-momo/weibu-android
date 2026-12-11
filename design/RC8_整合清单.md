# RC8 整合清单

> 历史记录。[PR #13](https://github.com/yq-momo/weibu-android/pull/13) 已整合 #10 的获批成果与工程修复。随后 [PR #14](https://github.com/yq-momo/weibu-android/pull/14) 已合入[首批架构重构](ARCHITECTURE_WAVE1.md)。以下授权范围及待办均按 RC8 当时记录保留，开发请从最新 `origin/main` 起步。

用户授权：除独立 AI 安全 PR #4 外，其余专项纳入整合。#4 保持独立，不引入 intent_guard；原有事务权限和真实回执不删除。

| 专项 | 源提交 | 保留内容 |
|---|---|---|
| RC7 | edd326aedee49637ce4b1bc850ab28d24c018419 | 共同基线 |
| #1 | 4cd869d3cf5179d6b60dddeb32a609014c06a2ed | 反馈分流、删除/替换事务、审批 |
| #5 | f0dfd10494869491bce2ab316afa3936a4edfa2e | FIFO、原话与回复、恢复、回执、未读 |
| #7 | 85eb665decbf8bd145e30ce24d0f0b0a1e722931 | 隔离 CI、预览、夹具和证据 |
| #2 | 519c4e2595efef964a87d72da31dcfd3963d8d6b | 最新 UI、情境卡片、安全区、审批 |
| #3 | 9621b8c7026fec66c49dc256ec5d0294cd84cc13 | 规划编辑、普通行动直接排期 |
| #9 | 415b2c40788d7a4b61ceb04600dbfae2e2bd161a | 自省独立只读 Skill、七天触发、双入口 |

交叉调整：自省进入同一持久化 worker，普通用户消息优先且保持 FIFO；自省不得读取未发送/取消原话。合并后的 Android 镜像随 Python/HTML 同步。预览仅允许无密钥的本地队列和自省接口，不开放模型配置。

验收边界：情境卡片已支持可选字段展示，但尚无独立行动截止、地点等字段完整持久化契约；不得用模拟投影充当实现。Android 真机、真实模型、覆盖升级、手机在线私有预览尚待核验。整合 CI 必须实际运行并通过，才能合入 main。
