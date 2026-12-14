"""Blind, within-item review of the open-ended synthetic trials. No rewrites and no inferred ratings."""
import argparse
import hashlib
import json
from pathlib import Path
import secrets

from score import legitimate_turn

HERE=Path(__file__).resolve().parent


def display(row):
    text=(row["reply"] or "").split("（系统回执：本次未修改业务数据。）")[0].split("（本次未修改业务数据。）")[0].strip()
    receipt = row["receipt"] or {}
    cards = [{k:c[k] for k in ("title","criterion","day","minutes","exampleTime") if c.get(k)}
             for c in receipt.get("cards",())]
    view = dict(text=text,cards=cards,choices=receipt.get("choices",[]))
    if not cards and row["before"]!=row["after"]:
        # The older app has no cards. Record the effect in the reviewer view,
        # without implying those fields were visible to the person in the chat.
        new = [a for a in row["after"]["actions"] if a not in row["before"]["actions"]]
        view["effect"] = [[a["title"],a["completion_criterion"]] for a in new]
    return view


def make(files,target):
    corpus = (HERE/"judgment.json").read_bytes().replace(b"\r\n",b"\n")
    digest = hashlib.sha256(corpus).hexdigest()
    expected = json.loads(corpus)
    manifest,streams = [],[]
    for path in files:
        body = path.read_bytes().replace(b"\r\n",b"\n")
        rows = [json.loads(line) for line in body.splitlines()]
        if len(rows)!=len(expected) or any(
                row["meta"]["casesHash"]!=digest or row["meta"]!=rows[0]["meta"] or
                row["id"]!=c["id"] or row["input"]!=c["text"] or not legitimate_turn(row)
                for row,c in zip(rows,expected)):
            raise ValueError("Incomplete or non-live trial")
        manifest.append(dict(file=path.name,sha256=hashlib.sha256(body).hexdigest(),meta=rows[0]["meta"]))
        streams.append(rows)
    if len({m["sha256"] for m in manifest})!=len(manifest) or len({m["meta"]["adapter"] for m in manifest})!=1:
        raise ValueError("Duplicated trials or incompatible adapters")
    hidden = {}
    packet = []
    for i,case in enumerate(expected):
        ids = list(range(len(streams)))
        secrets.SystemRandom().shuffle(ids)
        options = {chr(65+n):display(streams[k][i]) for n,k in enumerate(ids)}
        hidden[case["id"]] = dict(zip(options,ids))
        packet.append({**case,"options":options})
    target.mkdir(parents=True,exist_ok=False)
    for name,data in (("answers",packet),("key",{"files":manifest,"order":hidden})):
        (target/(name+".json")).write_text(json.dumps(data,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


def reveal(folder,labels):
    key = json.loads((folder/"key.json").read_text(encoding="utf-8"))
    votes = json.loads(labels.read_text(encoding="utf-8"))
    if votes.keys()!=key["order"].keys():
        raise ValueError("Incomplete review")
    results = {f["file"]:{} for f in key["files"]}
    for ident,orders in key["order"].items():
        if set(votes[ident]["ratings"])!=set(orders) or not votes[ident]["note"]:
            raise ValueError("Specify each option and give a reason")
        for letter,idx in orders.items():
            rating=votes[ident]["ratings"][letter]
            if type(rating) is not int or rating not in (0,1,2):
                raise ValueError("0 misses, 1 usable with reservations, 2 meets rubric")
            results[key["files"][idx]["file"]][ident]=rating
    for name,answers in results.items():
        print(name,"points",sum(answers.values()),"fully met",sum(v==2 for v in answers.values()),"of",len(answers))
    with (folder/"review.json").open("x",encoding="utf-8") as fp:
        json.dump({"sha256":hashlib.sha256(labels.read_bytes()).hexdigest(),"scores":results},fp,indent=2)


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--folder",required=True,type=Path)
    how = p.add_mutually_exclusive_group(required=True)
    how.add_argument("--make",nargs="+",type=Path)
    how.add_argument("--reveal",type=Path)
    a=p.parse_args()
    if a.make:
        make(a.make,a.folder)
    else:
        reveal(a.folder,a.reveal)
