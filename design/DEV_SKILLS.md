# 微步 · 开发 Harness Skills

本仓库提供四项可选工程能力，不改变产品运行时 Skill、业务逻辑、现有验收及授权机制。AGENTS.md 和 design/DEV_PREVIEW.md 仍是工程规则权威。这里仅展示能力并说明何时值得调用。

| 可用 Skill（目录名） | 使用倾向较高的情境 | 不必使用 |
|---|---|---|
| [weibu-systematic-debugging](../.agents/skills/weibu-systematic-debugging/SKILL.md) | bug、异常状态、失败测试、竞态、反复修复无效 | 简单问答、正常功能实现 |
| [weibu-codebase-design](../.agents/skills/weibu-codebase-design/SKILL.md) | 模块/接口设计、结构性重复、架构审评、可测试性 | 局部样式或无结构变化的修改 |
| [weibu-iterate-pr](../.agents/skills/weibu-iterate-pr/SKILL.md) | PR 失败检查、明确评审反馈、已授权修复与复验 | 纯产品讨论、无 PR 的一般研究、仅合并授权 |
| [weibu-knowledge-architecture](../.agents/skills/weibu-knowledge-architecture/SKILL.md) | 新建/重组 AI 知识体系；反复跨文档检索、知识冲突/过期、任务上下文成本偏高 | 普通文字润色、单份文档精简、一次性事实查询 |

可按需要组合：知识架构重组时用 knowledge-architecture 设计任务路由与知识边界；单份知识单元成稿时再用当前宿主可用的内容提炼方法（如 refine-engineering-knowledge）。前者决定读什么、如何组织，后者处理单元内容，不重复加载。CI 修复时用 iterate-pr 定位 run，再仅在根因复杂时调用 systematic-debugging。无需所有任务走一遍 Skills；AI 自主选择，高度相关时提高使用倾向。程序门禁与用户授权独立于 Skill 选择。

## 使用路径

- **Codex CLI / IDE / 桌面代码环境**：在候选仓库或其子目录运行 Codex，官方支持发现根目录 `.agents/skills/*/SKILL.md`，隐式按描述匹配、显式用 `$weibu-...`。先用 `/skills` 查看真实列表（必要时重启）；不要重复安装同名用户级 Skill。仅目录放置和结构验证不等于已实测宿主触发。
- **普通 Chat / Work（通过 GitHub）**：每个新开发会话先读最新 AGENTS.md 和本页的短目录；选择时读对应 SKILL.md，再读其引用的原文和必要资料。使用现有 GitHub 连接器，或在有本地 checkout、gh 和 shell 的宿主执行原脚本；权限与工具能力必须实际核验。仓库内文件不会自动注册为 Chat/Work 的 @ 插件。Work 不必为了读取 Skill 打开云浏览器。
- **未来插件分发**：若确有跨项目自动发现需求，用官方 Agent Skills/插件分发机制，将已验证的仓库目录打包，避免维护第二套内容。暂不安装账号级插件，不预建自研 Skill registry、调度器或下载器。

建议由项目指令或 AGENTS 维护者在相关 PR 获批后补一句（只需一处）：`开始任务时同时阅读 design/DEV_SKILLS.md 的可用能力索引，按情境自主选择 Skill。` 本 PR 不改 AGENTS.md；并行 PR #16 继续负责两阶段授权，不重复建设。

## 来源与采用取舍

Windows 检出时，Git 自动转换 CRLF 会改变上游文件的字节并导致来源校验失败。`.gitattributes` 对技能目录指定 LF。已有工作树若仍失败，用 `git ls-files --eol .agents/skills` 区分索引与工作文件，再用全新检出复验。保留本地修改和原始来源锁，勿将转换后的哈希写回清单。

`.agents/skills/sources.json` 记录固定 commit、原始路径、Git blob SHA 及许可证。三个 Skill 是固定上游的薄适配入口；UPSTREAM.md、GH-FIX-CI.md、参考资料及脚本均为上游原始字节（21 个 blob）。第四项 `weibu-knowledge-architecture` 是本仓库原创 Skill，不在上游来源锁中；其方法参考见该 Skill 的 `references/architecture-method.md`。保留各上游许可证；无 hooks、远程安装动作、自动合并或产品加载路径。

- [Superpowers](https://github.com/obra/superpowers/tree/22f0b463e7a5e579904dd6211a520321035526f7/skills/systematic-debugging)（MIT）：排障最普遍，复用其四阶段和时序参考；npm/TypeScript 示例不执行。暂不引入整套规划/TDD/完成指令，已有验收规范。
- [Matt Pocock codebase-design](https://github.com/mattpocock/skills/tree/26fa27ad68141638ee4bc87a99b37dbca79a13da/skills/engineering/codebase-design)（MIT）：深模块和删除测试；适配只读、术语与子 Agent 能力，不批量安装需要其它流程的完整架构扫描。
- [Sentry iterate-pr](https://github.com/getsentry/skills/tree/a582c51ee29d0f35e6ac321340796f77d43da733/skills/iterate-pr)（Apache-2.0）：迭代方法和检查/评论助手。
- [OpenAI gh-fix-ci](https://github.com/openai/skills/tree/49f948faa9258a0c61caceaf225e179651397431/skills/.curated/gh-fix-ci)（随附原许可证）：并入上一项的诊断参考及 inspector，不重复注册。精确 run/job 比猜测历史失败 run 更好；仍不充当验收门禁。

现有验收已有 Playwright 和虚构夹具，待出现视觉审阅任务可引入 Sentry pr-screenshots；待出现需要生成状态序列的真实案例再试 Trail of Bits property-based-testing + Hypothesis。暂缓额外工作流、全量 Skill 集、Promptfoo 与跨模型自动评测：先观察首批效果。

## 最小验证与反馈

- 运行 `python -m unittest discover -s tests -p test_development_skills.py -v`。它核对本批固定来源、实际发现入口、脚本编译及已有 upstream 脚本的隔离反例；不是通用 Skill 校验器，也不是新增合并或权限门禁。具备 [skills-ref](https://github.com/agentskills/agentskills/tree/main/skills-ref) 的宿主可用其 `skills-ref validate PATH` 校验标准；当前不为它新增项目依赖。
- 具体试点及边界见 [DEV_SKILLS_EVIDENCE.md](DEV_SKILLS_EVIDENCE.md)。发现误选、漏选、失效依赖、无用步骤或重复询问时，在相关 PR/Issue 留下一条：任务和真实基线、使用的 Skill/版本或未用原因、证据、影响、建议和是否改变结果。没有显著变化不强制填写。
- 有重复或高风险问题时，参考 [Sentry skill-writer](https://github.com/getsentry/skills/tree/a582c51ee29d0f35e6ac321340796f77d43da733/skills/skill-writer) 和宿主现成 skill-creator。只改失败层，先用未参与优化的案例复测；保留真实失败/未测项。更新固定来源时审查脚本、许可证、宿主依赖及变更 diff，重新校验锁。不要从运行反馈自动覆盖 Skill。
- 小规模比较：同一基线、等价任务、同模型预算，随机交换有/无 Skill 的任务顺序，记录实际选择、加载文件数、正确性、返工、用户打扰及工具/上下文成本（缺测标缺测）；优先使用现成 Skill Creator 或报告聚合器，不先写平台。三项试点结果用于初步可用性，不能推出普遍节省比例。

参考：[Agent Skills 标准](https://agentskills.io/specification)；[OpenAI Build skills（发现、隐式调用、插件）](https://learn.chatgpt.com/docs/build-skills)。
