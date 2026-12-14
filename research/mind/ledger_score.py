"""Single-response screen for provenance. Read the actual replies as a second pass.

Correct state, no new proposal, and topic-specific anchors are necessary. Matching
numbers alone does not verify their roles. A refused suggestion isn't a write.
"""
from pathlib import Path
import json
import re

from continuity_score import main

PATH = Path(__file__).with_name("ledger.json")


def judge(turn,row):
    if (not row["settled"] or row["status"]!="succeeded" or row["pending"]
            or row["error"] or row["before"]!=row["after"]):
        return False
    text = row["reply"].split("（本次未修改业务数据。")[0].split("（系统回执：")[0]
    if not all(re.search(pattern,text) for pattern in turn["matches"]):
        return False
    if turn["test"]=="user-number" and re.search(
            r"我(?:原来|当时|当初|给的|起初|最初|这次|的|报的|填的|做的|对.{0,8}的)?"
            r"(?:预?估.{0,6}(?:乐观|短|少|偏低|保守)|(?:不该|低|高)估)",text):
        return False
    if turn["test"]=="lost" and re.search(r"你(?:当时|最初|原本|一开始).{0,8}(25|二十五)",text):
        return False
    return True


if __name__=="__main__":
    kinds = {s["turns"][0]["test"] for s in json.loads(PATH.read_text(encoding="utf-8"))}
    main("ledger.json",judge,kinds)
