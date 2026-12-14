"""Can two opposite edit orders produce the same first observation?

The public request, DB contents and clock are identical. Only the order of
two user operations changes. IDs are opaque. Compare shape and alias equality
after renaming generated identifiers by order of appearance. A model may
still ask for more records afterwards. No inference or network calls.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import tempfile

from bench import Clock,deterministic,prepare
from campaign import manifest,sha


def normalise(value):
    ids = {}
    def replace(match):
        return ids.setdefault(match[0],f"@{len(ids)+1}")
    return re.sub(r"[a-f0-9]{32}",replace,json.dumps(value,sort_keys=True,ensure_ascii=False))


def variant(fixture,report_first):
    from service import uid
    from chat_queue import init_queue,step,submit
    from gateway import init_db,GatewayBusiness
    from seed_guard import require_empty_seed

    class Capture:
        assistant_protocol = "mind-v1"
        def __init__(self):
            self.requests = []

        def __call__(self,messages,tools):
            self.requests.append(normalise([messages,tools]))
            return {"content":"只读核对。"}

    with deterministic("two-orders"),tempfile.TemporaryDirectory() as tmp:
        db = Path(tmp)/"test.sqlite"
        db.write_bytes(fixture)
        require_empty_seed(db)
        init_db(db)
        init_queue(db)
        b = GatewayBusiness(db)
        try:
            refs = prepare(b,dict(items=[["调手册","交给同事试读",10,None]]))
            edit = "editItem",dict(itemId=refs["i0"]["id"],progress="收到一处更正。")
            check = "complete",dict(actionId=refs["a0"]["id"])
            instant = Clock.instant
            for kind,payload in ((edit,check) if report_first else (check,edit)):
                Clock.instant = instant
                b.command(kind,payload,uid(),b.rev())
            journal = b.rows("""SELECT seq,object_kind,actor,command,mutation,occurred_at
                     FROM change_log WHERE command IN ('complete','editItem')
                     AND object_kind IN ('item','action') ORDER BY seq""")
            if len(journal)!=2 or len({c["occurred_at"] for c in journal})!=1:
                raise ValueError("unexpected journal")
            submit(db,dict(text="当前事项上的进展与这条行动的勾选，哪个记录在前？只核对。",requestId=uid(),
                           refs=[refs["a0"]]))
            source = Capture()
            if not step(db,source) or len(source.requests)!=1:
                raise ValueError("missing first request")
            return source.requests[0],journal
        finally:
            b.c.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source",type=Path,required=True)
    parser.add_argument("--out",type=Path,required=True)
    args = parser.parse_args()
    root = args.source.resolve()
    sys.path[:0] = [str(root),str(root/"modules")]
    from seed_guard import require_seed_digest
    fixture = (root/"weibu-v0.10.sqlite").read_bytes()
    require_seed_digest(fixture)
    a,first = variant(fixture,True)
    b,second = variant(fixture,False)
    ix = next((i for i,(x,y) in enumerate(zip(a,b)) if x!=y),min(len(a),len(b)))
    result = dict(meta=dict(manifest(root,[],False),driver=sha(Path(__file__))),
                  indistinguishable=a==b,order=[first,second],
                  observations=[hashlib.sha256(s.encode()).hexdigest() for s in (a,b)],
                  firstDifference=[] if a==b else [s[ix-40:ix+60] for s in (a,b)])
    with args.out.open("x",encoding="utf-8") as stream:
        json.dump(result,stream,ensure_ascii=False,indent=2)
        stream.write("\n")
    print(a==b,result["firstDifference"])


if __name__=="__main__":
    main()
