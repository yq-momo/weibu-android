---
name: weibu-codebase-design
description: "微步模块边界、接口深度、架构审查、重构与可测试性设计；当职责耦合或重复跨调用者时优先考虑。Deep-module design, deletion test, seams and interface-based verification; not a mandatory step for routine fixes."
license: MIT
---

# 微步 · Codebase design

Matt Pocock 的原版方法见 [UPSTREAM.md](UPSTREAM.md)。有实际候选后再按需要读取 [DEEPENING.md](DEEPENING.md) 或 [DESIGN-IT-TWICE.md](DESIGN-IT-TWICE.md)。保留源文件和许可证；见 ../sources.json。

- 自主选择：先用当前真实代码、变更热点与 design/ARCHITECTURE_WAVE1.md 定位职责，再用删除测试判断模块是否提供封装价值。记录调用者必须知道的事实、反例、接口和测试表面。没有证据时允许结论为“不改”，不为拆分而拆分。
- 原文的“两个适配者”是经验判断，不是硬门禁；安全隔离和数据所有权可能即使只有一个实现也必须保留。不要为了方便 mock 把原子事务、业务授权或写入分散，也不要机械删除内部回归测试。
- 只读评审不直接修改产品、ADR、数据库或权限。若任务允许实施，保留已有产品行为和独立验收；沿用仓库真实术语及现有设计文件，无需另建术语表。
- 如宿主有可用且获准的子 Agent，DESIGN-IT-TWICE 可用于独立设计；否则比较少量明确标注的单模型备选，不假装独立审评。不因原文提到并行工具而自动派发或要求用户逐项确认。

输出应服务当前任务：保留/修正/暂缓建议及可核实证据、取舍、失败时回退或验证方式。不强制生成额外报告。
