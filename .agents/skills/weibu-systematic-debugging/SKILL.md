---
name: weibu-systematic-debugging
description: "微步排障、测试失败、异常行为、集成故障、竞态及性能异常；当根因不清或修复反复失败时优先考虑。Systematic debugging and root-cause investigation; not for simple factual questions or planned feature work."
license: MIT
---

# 微步 · Systematic debugging

本入口适配 Superpowers。实际方法直接读取同目录 [UPSTREAM.md](UPSTREAM.md)（原文），再按其路由读取必要的辅助材料；不需要同时载入全部文件。来源和许可证见 ../sources.json、LICENSE。

- 根据任务风险自主选择本 Skill；选用后按原文四阶段调查，先证据和可复现条件，再单变量假设、修复及复验。只读审查止于证据和建议，未经许可不写代码。
- 以仓库 AGENTS.md、design/DEV_PREVIEW.md、tests/REGRESSIONS.md 和当前产品契约为准。使用合成夹具和临时库；只记录必要、脱敏的状态和计数，不执行上游关于密钥、签名、环境变量内容的示例。保留失败证据，不靠增大超时、删断言或改语义获得绿灯。
- 对时序问题优先使用 Event/barrier、可控时钟及有界条件等待；上游 TypeScript 示例和 find-polluter.sh 针对 npm 项目，在本仓库仅参考，不默认执行。遇到明确重复失败，先重新审查假设和调用链，不自动扩大重构范围。
- 上游提到的 test-driven-development/verification-before-completion 若宿主已有可用同类 Skill 可自主选用，否则使用微步现有 unittest、浏览器脚本及证据规则。禁止为了调用 Skill 而安装整套 Superpowers。
- 普通 Chat 无 shell 时读实际源码、提交、CI 原始日志，必要时用隔离小实验；明确静态判断与实测差异。仅在实际执行后声称验证。Work/Codex 用所在环境的现有工具。

反馈仅在发现新反例、真实遗漏或明显节省时间时简短记录于相关 PR/回归案例；不另建日常日志负担。
