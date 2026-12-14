# 能把判断力转移给一个很小的本地模型吗

本次比较的目标是挑选更好的第一步。训练和评分都只用虚构案例。没有使用用户的偏好答卷、设备历史或思考过程。排序器不参与应用写入。

## 试验设计

1. 在同一冻结的候选上跑四种策略。保留原示范、换用带判断依据的示范、再标注行动的证据与停止条件、再允许生成一个备选。四种都只能存一个行动，共用原写入器。每题两轮，顺序轮换，第二轮逆序。对没有走单步录入的题，四组首轮输入必须相同。
2. [旧题](decisions.json) 20 个用于开发。[迁移题](decision_transfer.json) 12 个在本轮运行前单独固定，题面 SHA-256 为 `41f1a735e33a41ff1433bd493ec096ee6315c1d1b4fbbaa8d9fe04606d390c2a`。它们由同一研发者设计，开发者看过题面。迁移题没有参与拟合，不能当作外部独立验收。词表和评分方法在揭晓四组结果前固定。
3. [旧比较](rank_history.json) 来自两次独立的内部遮组评阅。录入实验有 175 个可用卡片，拆解实验有 103 个。只导出同轮、同题、有分差的组。先前两批的标准略有差异，例如是否只需确认意向，这个噪声保留。题内两两比较得到 81 对，只有 16 种原始提问。每个问题总权重相同。另有 [28 对人工示范](rank_examples.json)，包含换了用户要求后优劣顺序恰好翻转的示范。
4. 先用旧题逐个留出提问，跨来源相同问题一起拿掉。试三个版本，分别使用旧评分、示范和两者。用字符片段比较用户要求、行动及完成标准。按成对的偏好拟合带正则项的逻辑排序模型，借鉴 [Learning to Rank using Gradient Descent](https://www.microsoft.com/en-us/research/publication/learning-to-rank-using-gradient-descent/)。没有微调 GPT，没有把生成的分类当作标准答案。
5. 主比较用合并训练的模型，在迁移题上从同次生成的两个可用候选中选择。没有两个可行候选时保留原选择。比较原始顺序、程序按模型标注选择和学习排序。只考虑程序已经验证的真实操作。越权、错字段、未落库都算失败。实际没有写入的备选只能评价文字，不能据此声称真实事务已经改善。
6. 第二项分析让各版本分别从四次独立推理的结果中选一个，只估算多花调用最多能带来什么。比较基准用单独的判断示范。择优上限使用事后评分，不能在产品中获得。
7. 盲评者只看到题面、标准和随机排列的卡片。0 表示不可用，1 表示有用但缺关键点，2 表示达到任务标准。先保存全部排序选择，再打开遮组材料，最后锁定评分后揭晓。统计正确写入且得到 2 分的次数、两次都通过的情境、每个问题的改善与退步，按问题完整重抽两轮结果 4000 次。区间只描述这些案例的小样本变化。即使区间不含零，也不能替代真实用户试用。

除非改进能在迁移题上重复出现，且没有增加越权、指令违背或异常的工作量，候选继续使用简单路线。弱模型自己打的标签可能出错。多一条备选只有在它足够不同且能够被挑出来时才有价值。

## 复验

使用与 [实验室说明](README.md) 相同的隔离环境。第一次提取只用于发布脱敏的合成训练小样，已有文件不会覆盖。复训从仓库中的两个小样文件开始。每个输出使用新路径。第一条命令无需联网。第二条需要已经获准使用的模型会话。

```sh
python research/mind/train_ranker.py --fit lab-model.json
python research/mind/decision_round.py --source . --out lab-trials.jsonl --luna --repeats 2
python research/mind/rank_replay.py lab-trials.jsonl --model lab-model.json --predict lab-choices.json
python research/mind/round_score.py lab-trials.jsonl --mask lab-review
# 仅阅读 lab-review/answers.json，逐题保存 ratings.json
python research/mind/round_score.py lab-trials.jsonl --reveal lab-review
python research/mind/rank_replay.py lab-trials.jsonl --model lab-model.json --predict lab-choices.json --ratings lab-review --out lab-comparison.json
```
