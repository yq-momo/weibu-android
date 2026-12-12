"""Read-only knowledge routing benchmark; no product runtime, model or personal data."""
import argparse
import json
import re
import subprocess
from pathlib import Path

BASE = "945fe87d654aa6d550f0171296e84c5013dfa48e"
HERE = Path(__file__).resolve().parent
CASES = json.loads(r'''[{"id":"T01","kind":"单域","task":"修改 AI 录入：用户要求一次完成，只收录而不排期；已有同标题同完成标准的待做行动。","old":["actions.md","interaction.md"],"next":["actions.md","authority.md"],"checks":[["一次完成时尊重该粒度"],["未要求排期时，不擅自排期"],["归一化后相同 title＋criterion"],["AI 走 apply_changes 提案"]],"answer":"不拆成多条、不擅自排期；复用/编辑现有待做，AI 提案走权限。"},{"id":"T02","kind":"跨域","task":"学科习题全勾选但掌握未知，继续；用户只反馈两题不会，已有本学科方法。","old":["actions.md","learning.md","interaction.md"],"next":["actions.md","learning.md","authority.md"],"checks":[["不代表事项目标达成"],["没有 pending 时才成为 nextDecisions"],["同一依据下不重复追问"],["确切","精确 scope"],["methodRefs"],["结束和重新开启均需确认"]],"answer":"不自动结束/启动；先读取执行与范围方法，反馈足够补薄弱点，不够才等待；结束需确认。"},{"id":"T03","kind":"跨域","task":"六项未完变一次提交；一项已排，另一个候选单元已部分完成/core。","old":["actions.md","interaction.md"],"next":["repair.md","authority.md"],"checks":[["同事项、旧行动 pending"],["受影响计划单元退回"],["部分完成单元不得因删除破坏执行"],["AI 不得退回 core 单元"],["失败整体回滚"],["AI 删除/替换行动或删除事项"]],"answer":"AI replaceActions 整批确认，旧单元退回、新行动待排，不破坏部分完成/core；失败不改。"},{"id":"T04","kind":"单域","task":"修远期已排却进入未定池：第14天排期、昨日未完成。","old":["planning.md"],"next":["planning.md"],"checks":[["页面包含近七日、过往未处理单元"],["已排远期"],["业务日开始七天"],["readyActionIds 是程序权威待排集合"],["过期未完需要调整"]],"answer":"使用权威待排投影；页面可见远期具体计划，AI 默认七天，逾期另标。"},{"id":"T05","kind":"跨域","task":"AI 安排急件，今天已有八个单元、部分完成/core，两个跨日重叠日程、未知时长与明确容量。","old":["planning.md","interaction.md"],"next":["planning.md","authority.md"],"checks":[["最多 8 个有效单元"],["一个计划单元可含一个或多个行动"],["保底是当天连续前缀"],["已知估算和不超明确容量"],["日程区间并集"],["没有容量时不得用 24 小时减占用"],["未知时长不填 0"],["AI 走 apply_changes 提案"]],"answer":"不把八叶当八行动，不无条件追加；保护 core/部分完成，按跨日并集及未知/已知容量判断并协商；按权限写入。"},{"id":"T06","kind":"跨域","task":"在未定池直接安排普通待办明天，编辑预计用时为空，取消不能写。","old":["planning.md","interaction.md","actions.md"],"next":["planning.md","interaction.md"],"checks":[["普通未安排行动选择日期生成一个非保底单元"],["不需要模型"],["minutes 正整数或 null"],["保存只写改动字段，取消不写"],["列表缺时长不显示"]],"answer":"直接排期、一个非保底单元；时长可清空，取消无业务写入；列表不造0。"},{"id":"T07","kind":"跨域","task":"用户明确以后某学科先做题；另一学科和新会话能否应用，旧版本已过期。","old":["learning.md","interaction.md"],"next":["learning.md","authority.md"],"checks":[["精确 scope 或 all"],["不把一个学科的方法泛化到另一个"],["过期情境不再作为当前知识"],["记录模型声明的采用，不证明语义执行质量"],["长期认知一律须确认"]],"answer":"按精确范围、有效版本供给；不跨科，不把一次反馈升级；长期写入确认，声明引用不是执行证明。"},{"id":"T08","kind":"单域","task":"历史日程移到未来；复盘昨天，缺原计划或超过扫描范围。","old":["learning.md"],"next":["review.md"],"checks":[["曾经占用该区间的已提交历史版本"],["事务内部中间状态不是历史事实"],["不得称完整"],["日程安排/取消不是实际发生"]],"answer":"按原业务日期取已提交历史状态，区分发生和安排；明确缺失与截断。"},{"id":"T09","kind":"单域","task":"自省七天到期且有用户消息，模型没有配置、App 被杀；检查自省触发与证据。","old":["learning.md"],"next":["reflection.md"],"checks":[["七天未成功"],["普通用户消息优先"],["已有自省不重复创建"],["模型未配置不自动触发"],["进程终止不承诺系统唤醒"],["至少读各类首屏"],["专属读取和结果工具"]],"answer":"同一队列普通消息优先；配置与服务条件满足才触发，七类首屏，专属只读；退出不保证唤醒。"},{"id":"T10","kind":"跨域","task":"自省建议长期新策略；用户后来同意，希望立即更新。","old":["learning.md","interaction.md"],"next":["reflection.md","learning.md","authority.md"],"checks":[["不直接更新认知/Skill"],["后续用户同意的认知变化仍经普通交流与确认"],["一次执行结果或纠正不自动成为长期规则"],["长期认知一律须确认"]],"answer":"自省仅建议；明确长期认知走普通对话及保存提案的确认，不直接改 Skill。"},{"id":"T11","kind":"跨域","task":"昨日两叶一叶完成、另一叶部分完成；迁移剩余补做；撤销昨日第一叶且已结束事项。","old":["growth.md","planning.md","actions.md"],"next":["growth.md","planning.md","actions.md"],"checks":[["单元所有成员完成才算一片完成叶"],["逾期后补做不回填昨天"],["撤销修正旧信用"],["过去的部分完成单元可将剩余 pending 移至新日期"],["事项恢复活跃"],["为未知，不伪造零完成"]],"answer":"昨日1/2→补做仍1/2→撤销0/2；迁移剩余、不移动完成事实；恢复事项活跃，未知不补零。"},{"id":"T12","kind":"单域","task":"审核 AI 混合提案被禁止、待批跨午夜与权限变更、空提案回执。","old":["interaction.md"],"next":["authority.md"],"checks":[["同批存在禁止则整批不写"],["整个提案暂存"],["不接受篡改或用新 revision 套旧提案"],["仅跨午夜或方法到期未必失效"],["committedCommandCount 不是验证 AI 所有自由文本"]],"answer":"禁止整批不写；需确认整批暂存；版本/权限校验，单跨时间窗口不自动过期；空提案真实回执。"},{"id":"T13","kind":"单域","task":"用户报告微步想增加入口，明确产品反馈；同请求重试。","old":["interaction.md"],"next":["conversation.md"],"checks":[["产品反馈，不是个人认知或行动"],["不走模型、不增加业务 revision"],["同 ID 重试不重复"],["普通自然语言尚不能保证全部识别"]],"answer":"显式反馈直接保存原文并去重，无模型、事项或认知写入，普通未识别输入不承诺分类。"},{"id":"T14","kind":"跨域","task":"卡片显示今晚事项截止，行动无截止、地点、时长；想启用行动独立截止字段。","old":["interaction.md","planning.md"],"next":["interaction.md","calendar.md"],"checks":[["事项级截止只标「事项截止」"],["事项截止 ≠ 行动截止"],["不是完整业务持久化"],["没有值则不造值"],["新业务字段需要用户确认语义后同步命令"]],"answer":"只显示真实层级，未知不造；拟议字段仅 UI 兼容，新增持久化要先定语义及端到端契约。"},{"id":"T15","kind":"跨域","task":"一个未发送消息取消后重开，自省和普通复盘可否读取，运行中取消怎么办。","old":["interaction.md","learning.md"],"next":["conversation.md"],"checks":[["等待可取消、处理中不可假取消"],["未发送/取消原话保留记录但不进入普通模型上下文及复盘","未发送/普通取消原话保留记录但不进入普通模型上下文及复盘"],["AI 通常看不到未发送/取消或未成功的其他普通聊天输入","其他未成功的普通聊天输入"],["成功、待批及已拒审批"],["当前输入例外"]],"answer":"仅等待可取消；普通取消与拒绝审批不同。普通历史与自省允许待批/拒批证据；普通 AI 事实复盘排除其他未成功聊天（当前输入例外）；按各自窗口，不因 UI 隐藏决定所有读取。","newlyExplicit":2},{"id":"T16","kind":"跨域","task":"已挂起事项此前有排期，用户未授权恢复，另一条计划希望排该行动。","old":["actions.md","planning.md","interaction.md"],"next":["actions.md","planning.md","authority.md"],"checks":[["用户挂起的事项不能由 AI 自动恢复"],["不承诺自动撤除已排单元"],["活跃事项的唯一 pending 行动"],["AI 走 apply_changes 提案"]],"answer":"挂起不等于自动取消计划，AI 不恢复用户挂起；只有活跃事项的 pending 行动可新排。"},{"id":"T17","kind":"单域","extra":true,"task":"用户提供跨日时间和时区，想更改现实日程；要求全天或缺少结束时间。","old":["planning.md","interaction.md"],"next":["calendar.md","authority.md"],"checks":[["结束必须晚于开始且偏移与时区一致"],["未实现全天/模糊时间/可协商日程"],["现实日程表示用户明确给出的客观时间安排"],["现实日程、长期认知一律须确认"]],"answer":"现实日程是真实时间安排，验证时区、区间；不猜缺失时刻、不宣称全天接口已支持；AI 改写须确认。"},{"id":"T18","kind":"单域","extra":true,"task":"单独调整生长勋章阈值与恢复机制，检查历史缺失日、重复发放和重启。","old":["growth.md"],"next":["growth.md"],"checks":[["阈值和证据以 growth.py 的 SERIES/evaluate 为准"],["稳定 ID 去重，重启可复算"],["未知日期断开连续判定"],["不存在独立永久发放账本"]],"answer":"阈值以版本化程序规则为准；稳定 ID、证据可复算；缺失日非中断/零完成，不能假称永久发放；修改规则另行验收。"}]''')

def prior(name):
    return subprocess.check_output(
        ["git", "show", f"{BASE}:design/product/{name}"], cwd=HERE
    ).decode("utf-8")

def current(name):
    return (HERE / name).read_text(encoding="utf-8")

def han(ch):
    # The corpus uses ordinary CJK unified ideographs; include extensions and compatibility.
    cp = ord(ch)
    return (0x3400 <= cp <= 0x4DBF or 0x4E00 <= cp <= 0x9FFF
            or 0xF900 <= cp <= 0xFAFF or 0x20000 <= cp <= 0x323AF
            or cp in (0x3005, 0x3007, 0x303B))

def proxy(s):
    h = sum(map(han, s))
    return h + (len(s) - h + 3) // 4

def blocks(s):
    rows, out, cur = s.split("\n"), [], []
    for row in rows:
        if (row.startswith("## ") or row.startswith("依据：")) and cur:
            out.append("\n".join(cur))
            cur = []
        cur.append(row)
    if cur:
        out.append("\n".join(cur))
    return out

def has(s, opts):
    return any(x in s for x in opts)

def measure(case, loader, key, encoding=None):
    sources = {n: loader(n) for n in ["README.md", *case[key]]}
    body = "\n".join(sources[n] for n in case[key])
    missing = [x for x in case["checks"] if not has(body, x)]
    section_chars = len(sources["README.md"])
    for n in case[key]:
        for b in blocks(sources[n]):
            if any(has(b, x) for x in case["checks"]) or re.search(r"^## L3 证据定位|^依据：", b, re.M):
                section_chars += len(b + "\n")
    result = dict(reads=len(sources), chars=sum(map(len, sources.values())),
                  proxy=sum(map(proxy, sources.values())),
                  covered=len(case["checks"]) - len(missing), missing=missing,
                  sectionChars=section_chars)
    if encoding:
        result["tokens"] = sum(len(encoding.encode(s)) for s in sources.values())
    return result

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--tokenizer", help="optional installed tiktoken encoding")
    args = parser.parse_args()
    encoding = None
    if args.tokenizer:
        import tiktoken
        encoding = tiktoken.get_encoding(args.tokenizer)
    rows = [{"id": c["id"], "kind": c["kind"], "old": measure(c, prior, "old", encoding),
             "next": measure(c, current, "next", encoding), "total": len(c["checks"])}
            for c in CASES]
    print(json.dumps(rows, ensure_ascii=False, indent=2))
    for key in ("old", "next"):
        totals = {f: sum(r[key][f] for r in rows)
                  for f in rows[0][key] if f != "missing"}
        print(key, totals)
    if any(r["next"]["missing"] for r in rows) or any(len(r["old"]["missing"]) != c.get("newlyExplicit", 0) for r, c in zip(rows, CASES)):
        raise SystemExit("Unexpected literal evidence gap; inspect semantics.")

if __name__ == "__main__":
    main()
