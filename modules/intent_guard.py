"""Conservative, deterministic guard for explicit turn-local constraints.
Not a general language interpreter. Only high-confidence literal clauses trigger
hard restrictions. Ambiguous semantic intent remains a model responsibility.
"""
import re

_SPLIT = r'(?:也|先)?(?:别|不要|不用|不需要|无需|不必)(?:再|进行|把它)?(?:拆解|拆分|拆成|拆)(?:任何步骤|多个步骤|多步|步骤|了)?'
_PLAN = r'(?:也|先)?(?:别|不要|不用|不需要|无需|不必)(?:再|给我)?(?:排期|排计划|规划|安排)(?:任何任务|任务|了)?'
_PLAN_TODAY = r'(?:也|先)?(?:别|不要|不用|不需要|无需|不必)(?:再|给我)?(?:安排|排)(?:到)?(?:今天|今日)|(?:今天|今日)(?:别|不要|不用|无需)(?:安排|排期)'
_READ_ONLY = r'(?:先|只|就)?(?:聊聊|讨论一下|讨论|问问|交流一下)(?:而已|就好|即可)?|(?:别|不要|不必)(?:修改|写入|更改)(?:任何)?(?:业务)?(?:数据|记录|任务)?'
_TEMP = r'今天[^。！？；\n]{0,80}(?:明天|以后)(?:就|再)?(?:恢复|正常|照常|按原来)'
_EXTERNAL = re.compile(r'(?:已经|已)(?:成功)?(?:替你|帮你|为你)(?:[^。！？\n]{0,25})(?:买好了|付款成功|支付成功|下单成功|订好了|购买成功)')


def turn_limits(text):
    # Exact clauses only: do not infer a command from quotations or arbitrary substrings.
    unquoted = re.sub(r'“[^”]*”|「[^」]*」|『[^』]*』|"[^"]*"', '', text)
    clauses = [s.strip() for s in re.split(r'[，。！？；、,!?;\n]+', unquoted.strip()) if s.strip()]
    return {
        'no_split': any(re.fullmatch(_SPLIT, s) for s in clauses),
        'no_plan': any(re.fullmatch(_PLAN, s) for s in clauses),
        'no_plan_today': any(re.fullmatch(_PLAN_TODAY, s) for s in clauses),
        'read_only': any(re.fullmatch(_READ_ONLY, s) for s in clauses),
        'temporary_only': bool(re.search(_TEMP, text)),
    }


def violations(text, commands, planning_commands, reference_day):
    limits = turn_limits(text)
    if not commands:
        return []
    if limits['read_only']:
        return ['本轮仅交流或明确禁止修改']
    reasons = []
    if limits['no_plan'] and any(c['type'] in planning_commands for c in commands):
        reasons.append('本轮明确不要安排计划')
    if limits['no_plan_today'] and any(c['type'] in ('schedule', 'moveUnit', 'setDirection') and c['payload'].get('day') == reference_day for c in commands):
        reasons.append('本轮明确不要安排到今天')
    if limits['no_split']:
        counts = {}
        for c in commands:
            if c['type'] not in ('decompose', 'replaceActions'):
                continue
            p = c['payload']; actions = p.get('actions'); item = p.get('itemId')
            if isinstance(actions, list) and isinstance(item, str):
                counts[item] = counts.get(item, 0) + len(actions)
        if any(n > 1 for n in counts.values()):
            reasons.append('本轮明确不要拆成多个行动')
    if limits['temporary_only'] and any(c['type'] == 'setMethod' or (c['type'] == 'setKnowledge' and not c['payload'].get('validUntil')) for c in commands):
        reasons.append('本轮是临时状态，不应写为无期限的长期认知')
    return reasons


def truthful_reply(reply):
    # Targeted protection against explicit external execution claims; not a general fact checker.
    if _EXTERNAL.search(reply):
        return '微步只能管理应用内的数据，无法替你购买、付款、发送或执行其他现实事务。请以你的实际执行结果为准。'
    return reply
