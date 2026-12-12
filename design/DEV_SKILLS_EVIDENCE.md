# 开发 Skills · 首批试点证据

基线：35b8d4908abf94aa406648639d93a82654a3c17f（2026-12-11，含首批架构及交接 #15）。#16 仅负责 AGENTS.md/授权，未改其文件。原始基线 [push CI](https://github.com/yq-momo/weibu-android/actions/runs/48793678881) 通过；本分支结果另验，不移用旧绿灯。

## 真实任务试点（当前普通 Chat，单模型，非盲评）

| 任务/为什么调用 | 实际动作与结果 | 增量及边界 |
|---|---|---|
| T-A 排障：历史藤蔓尺寸回归，选择 systematic-debugging，不先改 timeout | 读真实失败 [run 48574501009 / job 149251249417](https://github.com/yq-momo/weibu-android/actions/runs/48574501009/job/149251249417)，错误发生在 browser_adaptive_actions_rc8.py 的等待条件；对照 [旧测试 50 行](https://github.com/yq-momo/weibu-android/blob/b11d68175df5b8bab14bddd7f1c71dd929706b9e/tests/browser_adaptive_actions_rc8.py#L50) 和 [d512bc4 修复](https://github.com/yq-momo/weibu-android/commit/d512bc4df7ce188da926000b14dcee0174f8f525)。旧 toggle 监听仅在 selection 下刷新选择；新代码在今日详情 toggle 后 requestAnimationFrame(drawVine)，原几何断言未放宽。对应 [#13 PR CI](https://github.com/yq-momo/weibu-android/actions/runs/48737564921) 有成功证据 | 排除“只是 CI 慢、加大 6500ms timeout”的表面修复；这是对真实历史故障的根因追踪和历史证据复核，不宣称本环境重新运行 Chromium，也未改产品 |
| T-B 架构：F1 是否为浅转发？选 codebase-design，读原文及 DEEPENING，不需三套新设计 | 读 [page_assets.py](https://github.com/yq-momo/weibu-android/blob/35b8d4908abf94aa406648639d93a82654a3c17f/modules/page_assets.py)、[tests/test_page_assets.py](https://github.com/yq-momo/weibu-android/blob/35b8d4908abf94aa406648639d93a82654a3c17f/tests/test_page_assets.py) 与 README、架构交接。若删除 assemble_page，Web 与 Android 准备器需重复唯一 body/队列注入检查；render_page 把模板与脚本配对，render_source 则保留旧无队列桥接消费者。建议保留，而不是增加层。通过 GitHub 接口 base64 获取原 page_assets.py，临时文件 git hash-object = e6259a89ada5f466521f8887905fc795fc58d2bd 与远端 blob 一致。实际执行 6 个合成夹具：正常、缺 body、重复 body、空队列、已注入、缺队列资产，均满足预期 | 原函数有真实运行证据；候选只读、未测试浏览器/Android。删除测试发现现有小模块提供独立一致性价值，不产生不必要重构。无虚构时间/token 节省 |
| T-C PR 诊断：选 iterate-pr，读取 Sentry 流程及 OpenAI inspector | 普通 Chat 通过 GitHub 连接器核实 #10 历史 CI 失败及 #13 对应修复 CI，而非依赖过时 PR 状态；查明当前 main 已包含后续 PR #14/#15。历史失败 run 48574501009、job 149251249417；#13 通过 run 48737564921，当前基线 48793678881；均不能作为本分支通过证据。当前 #16 属其他 AI，只读取，不代其修复或合并。检查脚本复用的隔离回放见 test_development_skills.py | 同一任务识别实际 run 而非同名历史日志、区分技术阻塞和授权，防止重复处理已经合入的老 PR。CLI 未安装、git 网络不可达，使用现有连接器而不假造原脚本的 live gh 执行。未向用户重复询问已批准的实施范围 |

## 知识架构 Skill（本地原创，首版）

- **触发情境**：新项目知识体系建设、反复跨文档重建同一规则、知识冲突/过期、任务无关上下文偏多或新领域改变共读关系。普通润色和单文件事实更新不触发。
- **方法来源**：微步 #19 技术知识共读分析、#20 产品知识 18 任务对照、#21 产品/技术/跨域三种入口整合经验；把任务作为优化单位，以任务—知识依赖网络而非固定文档树思考。
- **首版方法**：抽样真实任务；区分意图/实现/决策/证据/Skills；识别主读、共读、条件依赖与证据；按语义完整性、共同读取、权威和维护周期划分单元；选最简单可用的路由；比较总上下文成本与正确性。
- **重要边界**：L0–L3 是可选的职责描述，不是固定架构或阅读顺序；产品和技术可以分开维护并用跨域路由连接；路由不复制知识；不因一次改动重做全库；小规模优先静态索引，不预设 RAG/知识图谱。
- **验证状态**：首版由实际项目案例归纳并按 Agent Skills 规范写成；本次仅检查 frontmatter、发现索引、引用文件与仓库测试。尚未进行独立宿主触发 A/B 或跨项目效果验证，不宣称能普遍降低 Token 或提升准确率。

## 触发与负例

本轮从真实职责选择三个入口，T-A/T-B/T-C 是当前 Chat 的实际调用意图与使用，不是跨模型自动触发实验。例：简单 GitHub 地址问答不选；只讨论新的卡片视觉设计且没有架构问题不选；仅用户要求合并不是 iterate-pr 的许可。T-C 如果仅需查看 CI，止于只读诊断。不要根据任务包含“架构”“PR”等单个关键词强行触发。

可在新 Chat/Work/Codex 会话中给同一固定候选三个正例和三个近邻负例，先只展示短目录；记录实际所选 Skill 及是否读取原文、是否加载不必要文件。未进行这种独立会话或真实 Codex /skills 验证；本地无 Codex/gh，插件未部署。未实际消耗供应商模型 API。不得把结构校验和单模型使用等同于真实宿主发现/选择准确率或 A/B 效果。

## 脚本与来源检查

候选导入阶段通过 GitHub base64 fetch_file → create_blob 核验 21 个目标 Git blob SHA 全部等于固定上游 SHA。原始脚本不改写；本地适配仅三份 SKILL.md。CI unittest 新增源锁、入口命名和 Python 脚本语法校验、OpenAI inspector 真实历史失败摘录的隔离回放、Sentry monitor 人审/失败/无检查/取消等情形。实际测试状态须读本 PR 的 run。Sentry monitor 的 ALL_CHECKS_PASSED/退出 0 不等于 required checks 成功；OpenAI inspector 返回无失败也不是全部通过。监控脚本中等待无法获取检查的循环可能无界，使用当前宿主执行预算或分次检查。被导入的回复评论脚本具写入能力，未经授权不运行；npm 辅助脚本仅参考。没有启用外部 hooks、账号 Skill 安装或治理写入。

下一批：若可实际开新宿主，先用同一固定候选做三正三负路由试验；然后用一项真实高风险故障/重构，使用有无 Skill 成对验收。将可复现发现写回对应 PR/Issue，避免新建复杂评测平台。
