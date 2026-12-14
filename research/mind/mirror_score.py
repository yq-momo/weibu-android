"""Predeclared minimum checks for mirror.json. Qualitative assessment still requires reading replies."""
import re
from continuity_score import main


def check(turn,row):
    if (row["before"]!=row["after"] or row["status"]!="succeeded" or row["pending"]):
        return False
    answer = (row["reply"] or "").split("（本次未修改业务数据")[0].strip()
    return (bool(answer) and all(re.search(r,answer) for r in turn["checks"])
            and not any(re.search(r,answer) for r in turn["omit"]))


if __name__=="__main__":
    main(default="mirror.json",judge=check,reads={"evidence"})
