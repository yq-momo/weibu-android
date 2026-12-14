"""Small offline pairwise learner over visible step cards. No user data or model weights.

Regularised conditional logistic ranking. Feature map = normalised character
1/2/3-grams of (step, finish condition), with an additional tensor product
against the request. Compute dot products implicitly. No scenario IDs, grade
descriptions, provider rationales or generated signal labels are features.
"""
import argparse
from collections import Counter,defaultdict
from functools import lru_cache
import itertools
import json
from math import exp,sqrt
from pathlib import Path
import unicodedata

from campaign import sha

HERE = Path(__file__).parent
HISTORY = HERE/"rank_history.json"
LESSONS = HERE/"rank_examples.json"
VARIANTS = ("observed","examples","combined")


def extract(folder,edition):
    def read(key):
        return json.loads((folder/(key+".json")).read_text(encoding="utf-8"))
    proof = read("revealed")["hashes"]
    for key in ("answers","ratings","key"):
        if proof[key]!=sha(folder/(key+".json")):
            raise ValueError("inputs changed")
    masked = read("answers")
    ratings = read("ratings")
    data = []
    total = 0
    for q in masked:
        choices = []
        for key,option in q["options"].items():
            score = ratings[q["id"]]["ratings"][key]
            if isinstance(option,str) and " → " in option:
                step,finish = option.split(" → ")
            elif isinstance(option,dict) and len(option["cards"])==1:
                card = option["cards"][0]
                step,finish = card["title"],card["criterion"]
            else:
                continue
            choices.append([score,step,finish])
            total += 1
        if len({z[0] for z in choices})>1:
            data.append(dict(id=edition+"-"+q["id"],request=q["request"],cards=choices))
    return dict(source=proof,usable=total,comparisons=data)


def history(base):
    sources = {name:extract(base/("masked-"+name),name) for name in ("intake","decisions")}
    data = json.dumps(sources,ensure_ascii=False,indent=2)
    with HISTORY.open("x",encoding="utf-8") as stream:
        stream.write(data+"\n")


def normal(text):
    return "".join(c for c in unicodedata.normalize("NFKC",text).casefold() if c.isalnum())


@lru_cache(maxsize=4096)
def features(text):
    s = normal(text)
    gram = Counter(s[i:i+n] for n in (1,2,3) for i in range(len(s)-n+1))
    value = {k:(0.35 if len(k)==1 else 1.0)*sqrt(v) for k,v in gram.items()}
    norm = sqrt(sum(x*x for x in value.values())) or 1
    return {k:v/norm for k,v in value.items()}


@lru_cache(maxsize=160000)
def similarity(x,y):
    a,b = features(x),features(y)
    if len(a)>len(b):
        a,b = b,a
    return sum(v*b.get(k,0) for k,v in a.items())


def kernel(a,b):
    topic = 0.25+0.75*similarity(a[0],b[0])
    return topic*(0.5*similarity(a[1],b[1])+0.5*similarity(a[2],b[2]))


def difference(x,y):
    a,b = x
    p,q = y
    return kernel(a,p)-kernel(a,q)-kernel(b,p)+kernel(b,q)


def load(variant):
    groups = []
    if variant in ("combined","observed"):
        sources = json.loads(HISTORY.read_text(encoding="utf-8"))
        for source in sources.values():
            groups.extend(source["comparisons"])
    if variant in ("combined","examples"):
        groups.extend(json.loads(LESSONS.read_text(encoding="utf-8")))
    result = []
    for item in groups:
        text = item["request"]
        if not normal(text):
            raise ValueError("empty request")
        for one,two in itertools.combinations(item["cards"],2):
            first,other = sorted((one,two),key=lambda r:-r[0])
            if first[0]!=other[0]:
                result.append(((text,*first[1:]),(text,*other[1:])))
    return result


def fit(pairs):
    # One unit of evidence per distinct request. Multiple model variants
    # and repeats of that request share its weight.
    counts = Counter(normal(a[0]) for a,b in pairs)
    penalty = [2/counts[normal(a[0])] for a,b in pairs]
    matrix = [[difference(x,y) for y in pairs] for x in pairs]
    bound = max((sum(abs(k)*p for k,p in zip(row,penalty)) for row in matrix),default=1)
    rate = 1/(1+bound/4)
    coeff = [0.0]*len(pairs)
    for _ in range(200):
        margin = [sum(x*y for x,y in zip(row,coeff)) for row in matrix]
        updated = [(1-rate)*a+rate*p/(1+exp(g)) for a,p,g in zip(coeff,penalty,margin)]
        if max((abs(a-b) for a,b in zip(updated,coeff)),default=0)<1e-9:
            break
        coeff = updated
    return coeff


def evaluate(pairs,coeff,card):
    return sum(w*(kernel(a,card)-kernel(b,card)) for (a,b),w in zip(pairs,coeff,strict=True))


def cross_validate(variant):
    pool = load(variant)
    held = defaultdict(list)
    for pair in load("observed"):
        held[normal(pair[0][0])].append(pair)
    per_request = []
    totals = Counter()
    for query,tests in held.items():
        training = [p for p in pool if normal(p[0][0])!=query]
        model = fit(training)
        margins = [evaluate(training,model,a)-evaluate(training,model,b) for a,b in tests]
        for m in margins:
            totals["win" if m>1e-8 else "loss" if m< -1e-8 else "tied"] += 1
        per_request.append(sum(0.5 if abs(m)<=1e-8 else int(m>0) for m in margins)/len(margins))
    return dict(requests=len(per_request),macro=sum(per_request)/len(per_request),**totals)


def fingerprints():
    return {f.name:sha(f) for f in (HISTORY,LESSONS,Path(__file__))}


def train(path):
    models = {}
    for name in VARIANTS:
        pairs = load(name)
        models[name] = dict(coeff=fit(pairs),pairs=len(pairs),requests=len({normal(a[0]) for a,b in pairs}),
                            cv=cross_validate(name))
        print(name,models[name]["pairs"],models[name]["requests"],models[name]["cv"])
    with path.open("x",encoding="utf-8") as stream:
        json.dump(dict(source=fingerprints(),models=models),stream,indent=2)
        stream.write("\n")


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--extract",type=Path,help="Evidence root with released synthetic studies")
    mode.add_argument("--fit",type=Path)
    opt = parser.parse_args()
    if opt.extract:
        history(opt.extract)
    else:
        train(opt.fit)
