# 技术契约｜架构演进及工程复验

取证：`35b8d4908abf94aa406648639d93a82654a3c17f`；查实现先核对当前工作树。任务定位：[TECHNICAL_TASKS](TECHNICAL_TASKS.md)。可直读相关单元。

## EVOLUTION

**架构演进边界**

#14 已实现 T1/T2/R1/R2/F1；未实现 F2（订阅）、L1（宿主前台机会/后台调度）、W1/W2（写侧拆分）。不把旧研究候选当成现行设计；不因某个模块大就重构全部链路。若需回退，先停止领取、保留库/配置/回执，按依赖逆序 R2→R1→T2→T1；F1 可单独恢复同版模板及消费者。具体历史提交、兼容反例、固定树与验收记录查 [ARCHITECTURE_WAVE1](ARCHITECTURE_WAVE1.md) 的「已整合范围」「合并验收记录」「回退与后续」。原专项已纳入整合，不重复合并。

## VERIFY

**证据与变更方式**

固定历史验收、整合只在线上修复的行为见 [ARCHITECTURE_WAVE1](ARCHITECTURE_WAVE1.md)「合并验收记录」「给开发 Harness 的反馈」。#14 的整合、模拟合并、实际合并树一致才允许继承该批证据。当时主线在 `35b8d4908abf94aa406648639d93a82654a3c17f` 上的 [weibu-quality 运行](https://github.com/yq-momo/weibu-android/actions/runs/48793678881) 已核对 16 步通过；这是该 SHA 的历史验收记录，不代表当前主线或本候选已通过 CI。它也不证明真机或真实供应商模型。

跨专项重叠网关、模板和镜像时，由整合者接入共同调用点，最后统一生成资产、检验树。按 [DEV_PREVIEW](DEV_PREVIEW.md) 与 [REGRESSIONS](../tests/REGRESSIONS.md) 从同一干净候选复验。发现问题保留最小复现、实际输入/断言、环境与版本；不要把无法复现的旧失败当当前缺陷，也不降低断言来换绿色。
