# 微步｜工程知识导航

入口地图，不是第二份规范。微步面向个人行动管理：将管理交给 AI，将行动留给自己。开发者从 [AGENTS.md](../AGENTS.md) 进入，核对最新主线与工作分支后，只打开与任务有关的下一层。下列链接随有效契约和实际入口变化维护，不以本文代替源文件。

## 按问题选择下一层

| 想知道什么 | 首读 | 下一步 |
|---|---|---|
| 微步想解决什么问题、程序与 AI 如何分工？ | [总体设计 v1.1](总体设计与工程实现规范_v1.1.md) §1–6（产品意图及早期架构基线） | 按下表查有关后续修订，用户确认的行为优先 |
| 要修改哪层代码，如何找到真实调用链？ | [README](../README.md) 的「从运行入口定位改动」 | [首批架构交接](ARCHITECTURE_WAVE1.md) 的「修改入口」「关键时序和取舍」，再读相应代码 |
| 如何运行、隔离数据、验证候选？ | [开发与验收](DEV_PREVIEW.md) | [回归案例索引](../tests/REGRESSIONS.md) → 实际测试及 [CI 定义](../.github/workflows/preview-ci.yml) → 当前 PR 的实际运行 |
| 曾经为何这样做，有哪些失败经验？ | [首批架构交接](ARCHITECTURE_WAVE1.md) 的「给开发 Harness 的反馈」 | 其中的固定提交、原反例、复验入口；按需追溯旧版本 |
| 微步应用内部的 Skill 是什么？ | [应用 Skill 四原则](../modules/SKILL_ARCHITECTURE.md)（用户已确认） | [自省实现](../modules/reflection_skill.py) / [自省测试](../tests/test_reflection_skill.py) |
| 开发 AI 有哪些可用的外部 Skills？ | 本页「开发 Skills」 | 读取相应开发 Skill 的说明与所需资源 |
| 合并授权、协作及交付边界？ | [AGENTS.md](../AGENTS.md) | 实际 PR、规则与检查；不从历史整合记录恢复授权 |
| 新经验、决策、过期文档放在哪里？ | [知识维护约定](KNOWLEDGE_GOVERNANCE.md) | 优先更新已有权威来源；只在必要时新增 |

## 产品规则：按领域找修订

v1.1 是产品意图的基础，不是当前实现与验收的完整说明。以下是各领域已有的历史来源，其中可能包含仍有效的规则；按任务只读取相关段落，核对后续已合并变更与用户决定。表格不是重新批准这些版本中的全部候选方案。尤其不能把「待接入」「建议」「暂定」或旧测试通过记录变成现行规则。

| 领域 | 产品规则与决策来源 | 实现核对入口 |
|---|---|---|
| 行动、完成标准、远期计划、日程/认知写入确认 | [RC2 修订](RC2_首轮缺陷修订说明.md)；授权变化见 [RC6](RC6_AI权限与设置精简.md) | [业务](../modules/business.py)、[个性化](../modules/personalized.py)、[网关](../modules/gateway.py) |
| 历史日程与复盘、个人方法范围、规划事实 | [RC3 修订](RC3_历史复盘与个性化修订说明.md)；R1/R2 读边界见 [首批架构交接](ARCHITECTURE_WAVE1.md) | [复盘](../modules/review.py)、[周事实](../modules/week_reads.py)、[读快照](../modules/read_snapshot.py)、[网关](../modules/gateway.py) |
| 模型配置、连接诊断与换代 | [RC4 说明](RC4_模型连接诊断与配置恢复.md)；T2 以 [首批架构交接](ARCHITECTURE_WAVE1.md) 为后续依据 | [服务入口](../server.py)、[队列](../modules/chat_queue.py)、[网关](../modules/gateway.py) |
| 持续推进、等待反馈、计划调整与生长 | [RC5 修订](RC5_持续推进与生长结算.md) | [个性化](../modules/personalized.py)、[生长](../modules/growth.py)、[网关](../modules/gateway.py) |
| AI 写权限、产品反馈、版本检查、删除与替换 | [RC6 权限](RC6_AI权限与设置精简.md)、[RC7 反馈与更新](RC7_产品反馈与版本更新.md)、[RC8 业务交接](RC8_业务接口交接.md) | [网关](../modules/gateway.py)、[个性化](../modules/personalized.py)、[版本](../modules/release_info.py) |
| 界面与情境化待办 | [RC8 UI 交接](RC8_UI_交接.md)、[第二轮契约](RC8_UI_第二轮_生成与展示契约.md)、[第三轮契约](RC8_UI_第三轮_情境化待办契约.md)；第三轮覆盖冲突的旧展示口径，未接入建议须查实际实现 | [前端源模板](../frontend/index.html)、[页面组装](../modules/page_assets.py)、[情境待办测试](../tests/browser_adaptive_actions_rc8.py) |
| 消息队列、取消、重试、配置切换与读一致性 | [RC8 用户确认的消息机制](RC8_异步消息队列审议修订.md)；T1/T2/R1/R2 后续细节见 [首批架构交接](ARCHITECTURE_WAVE1.md) | [状态解释](../modules/chat_state.py)、[队列](../modules/chat_queue.py)、[服务](../modules/service.py)、[网关](../modules/gateway.py) |

规则冲突不能单靠版本号解决：先定位同一行为的用户决定及明确取代关系；再用源码和测试查当前事实。若发现实现偏离已确认意图，记录差异并在授权范围内修复；若意图本身未决，提交给用户，不能由代码现状或测试自动决定产品意图。

## 开发 Skills

此处为开发能力导航位置，由开发 Skills 接入专项维护实际清单链接、适用场景与宿主加载方式。当前基线尚未接入该专项，不把应用内部自省 Skill 当作开发工具，也不声明尚未验证的 Skills 可用。接入后在此链接其唯一清单；如宿主需要在 AGENTS.md 声明发现入口，链接同一来源，不复制 Skill 内容。Skills 增强开发能力，仓库约束、权限与 CI 仍由各自来源负责。

## 历史与固定证据

- [v1.0 历史基线](总体设计规范_v1.0_历史基线.md)、[v0.9 修订](现行修订说明_v0.9.md)、[R31 接口交接](weibu-r31-ai-interface-handoff.md) 是设计演进材料，不是完整现行契约。旧接口候选、演示和当时的待办不能直接复用。
- [RC8 整合清单](RC8_整合清单.md) 记录 #13 的授权和当时范围；[首批架构交接](ARCHITECTURE_WAVE1.md) 记录 #14 之后的固定提交、决定、证据与剩余风险。它们不是最新主线状态。
- [historical/](../historical/) 保存历史实现和报告；[tests/](../tests/) 的 rc*-report.txt 是旧版证据，不代表新 SHA 测试通过。旧文件继续原位保留以免破坏引用。未纳入主线的 PR 及其研究仅为候选或反例资料，不能自行引入已排除的改动。
