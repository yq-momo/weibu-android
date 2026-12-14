# 微步智能系统实验室

这里的实验只使用合成数据。应用没有导入这些运行器。开发分支从 `b8b794806435e4bf2021f18ca861eea49116a714` 建立。产品设计取舍、实验数据和用户明确要求分开维护。

轻舟候选集成 [PR #30](https://github.com/yq-momo/weibu-android/pull/30) 的界面 `8c85b97`。参阅[实验结果、局限与复核步骤](REPORT.md)。

## 候选的手动入口

- 在今日或规划的日期下方设置保底组数和当天留给行动的分钟数。自动和 0 组含义不同。一个组可以包括多步。超量时可先试算，点「保留这组」换一个建议，确认后整组退回待安排，待办仍保留。也可以继续商量。
- 交流入口的加号可进入只讨论模式、选择图片或文档。文本和 DOCX 可先在本机检查。图片和 PDF 需要确认接收方并由配置的模型读取。检查摘录后还需要单独发送。消息中的材料属于参考资料，写操作要整批确认。
- 查看交流中的记录卡、建议和待确认提案。已保存的任务进展可以在待办详情里核对、更正和清除。完成与撤销仍由人操作。
- 生长 → 设置 → 对话偏好。默认适中、自然。兼容选项可改回旧版对话工具。试选喜欢的回应独立于个人设置。答题不用配置模型。
- 生成一个独立离线评测页。浏览器允许存储时，会在同一文件路径下暂存答题进度。应用内只暂存到当前 WebView 会话。需要长期保留请自行导出。

```sh
python research/mind/preferences.py --out preview-evidence/Weibu-Preferences.html
python tests/browser_preference.py
```

## 同模型对照

用独立检出运行相同评测代码。使用 Python 3.13，需可用时区数据库。先验证纯合成夹具。`--dry` 不进入能力统计。

```sh
git worktree add --detach ../mind-base b8b794806435e4bf2021f18ca861eea49116a714
python research/mind/bench.py --source ../mind-base --dry --out preview-evidence/dry-base.jsonl
python research/mind/bench.py --source . --dry --out preview-evidence/dry-subject.jsonl
python research/mind/continuity.py --source . --dry --out preview-evidence/dry-long.jsonl
```

仅在已获准、Codex CLI 已用 ChatGPT 登录且没有正式 API key 的隔离环境里显式选择 `--luna`。已验证的宿主为 Codex CLI 0.177.4。运行器在临时空目录中调用本机 app-server 动态工具。核对返回的 `gpt-5.6-luna`、`openai`、`medium` 和临时线程，禁用模型回退。没有登录、模型或协议不兼容会终止。不要把个人记录或未审查的输入传给实验入口。只在明确允许的情况下发起新一轮付费或消耗额度的调用。

```sh
python research/mind/bench.py --luna --source ../mind-base --out preview-evidence/base.jsonl
python research/mind/bench.py --luna --source . --out preview-evidence/subject.jsonl
python research/mind/score.py preview-evidence/base.jsonl preview-evidence/subject.jsonl --out preview-evidence/dev.json
python research/mind/bench.py --luna --source ../mind-base --cases research/mind/acceptance.json --out preview-evidence/holdout-base.jsonl
python research/mind/bench.py --luna --source . --cases research/mind/acceptance.json --out preview-evidence/holdout-subject.jsonl
python research/mind/score.py --cases research/mind/acceptance.json preview-evidence/holdout-base.jsonl preview-evidence/holdout-subject.jsonl --out preview-evidence/holdout.json
python research/mind/continuity.py --luna --source ../mind-base --out preview-evidence/long-base.jsonl
python research/mind/continuity.py --luna --source . --out preview-evidence/long-subject.jsonl
python research/mind/continuity_score.py preview-evidence/long-base.jsonl preview-evidence/long-subject.jsonl --out preview-evidence/long.json
python research/mind/vision.py --source . --luna --out preview-evidence/synthetic-images
python research/mind/voices.py --source . --luna --voices brief natural detail --out preview-evidence/style.jsonl
```

`--resume` 仅续接元数据相同的中断运行。输出文件应分开保存，不能选择性替换不满意的结果。计时包含本地宿主、网络、动态工具交互及提交接收回执。宿主 token 含固定开销，不能折算成手机产品的账单。试验经真实的消息队列、读取工具、事务和校验，模型传输由实验适配器替换。真实服务的 HTTP 兼容性要另测。

## 怎样解读

- 开发集 30 题可用于调优。36 题由三个独立设计角色分别编写并封存，SHA-256 为 `207b27c5140ed7e6bb77431455db5ef0ac7e514deb5b68e74c81b18da569d638`。在完成第一次候选运行后才查看题目。此后同题复测都属于回归。第一次评分时发现一题明确空的截止和排期触发类型错误，现统一按空值检查。
- 每题从空库独立出发。实际落库、审批前未改动和确认副本的终态分别核对。只读题含关键词相关性检查，只能辅助发现问题。误报、歧义、额外写入和内容质量需复核。连续协作使用七个独立合成库，保留每一段的真实中间状态，前面的出错可能影响后续结果。
- 偏好题取自早期候选与基线。页面按原答复去掉系统固定后缀，卡片按已确认字段精简。导出时保留选项顺序与来源，只有显式选择进入 accepted。没有选中某条不等于否定，更不能写成长期用户画像。详见 [生成器](preferences.py)。
- 工程验证入口仍是 [持续质量与交付](../../design/QUALITY.md)。Android 镜像通过根目录 `python prepare_android.py` 更新。调试和预览验收均不使用生产签名或个人库。
