"""Descriptive uncertainty for matched synthetic cases with repeated trials.

The sampling unit is a whole case (or a multi-turn story), never a response,
step, or provider call. Does not turn authored prompts into population data.
"""
from math import comb
import random


def compare(pairs, *, samples=20000, seed=126):
    """Each case is a pair of equal-length lists of binary outcomes."""
    left, right, delta = [], [], []
    for old,new in pairs:
        if not old or len(old)!=len(new) or not all(x in (0,1) for x in [*old,*new]):
            raise ValueError("expected paired binary trials")
        left.append(list(old))
        right.append(list(new))
        delta.append((sum(new)-sum(old))/len(old))
    if not delta:
        raise ValueError("empty sample")
    rng = random.Random(seed)
    n = len(delta)
    dist = sorted(sum(rng.choices(delta,k=n))/n for _ in range(samples))
    up,down = sum(x>0 for x in delta),sum(x<0 for x in delta)
    m = up+down
    sign = min(1, 2*sum(comb(m,x) for x in range(min(up,down)+1))/2**m)
    def arm(rows):
        return {"turns":sum(map(len,rows)),"passed":sum(map(sum,rows)),"allAttempts":sum(map(all,rows)),
                "unstable":sum(len(set(row))>1 for row in rows)}
    return {"cases":n,"left":arm(left),"right":arm(right),"up":up,"down":down,"equal":n-m,
            "meanDifference":round(sum(delta)/n,6),
            "caseBootstrap95":[round(dist[int(p*(samples-1))],6) for p in (0.025,0.975)],
            "descriptiveSignTwoSided":round(sign,6),"samples":samples,"seed":seed}
