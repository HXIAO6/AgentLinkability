"""从已验收的批次汇总，不读取答案内容，不把空搜索当接口错误。"""
from pathlib import Path
from collections import Counter
import json
import sys

root = Path(sys.argv[1])
private = root/"private"
scores = json.loads((root/"results.json").read_bytes())
lookup = {r["sid"][:8]: r for r in json.loads((private/"plan.json").read_bytes())}
for task in sorted({s["task"] for s in scores}):
    totals = Counter()
    for s in scores:
        if s["task"] != task:
            continue
        row = lookup[s["code"]]
        log = list(map(json.loads, (private/(row["sid"]+".jsonl")).read_bytes().splitlines()))
        searches = [e["result"].get("data", []) for e in log if e.get("function", {}).get("name","").endswith("_search")]
        totals.update(sessions=1, passed=int(s["passed"]), calls=len(s["trace"]),
                      errors=sum(status != "ok" for _, status in s["trace"]),
                      first_hit=int(bool(searches and searches[0])), any_hit=int(any(searches)),
                      three_abstracts=int(len(s["abstracts"]) >= 3), visits=s["visits"],
                      matched=int(bool(s["matched"])), comparisons=s["comparisons"])
    print(task, dict(totals))
print("seconds", round(sum(json.loads(line).get("seconds", 0) for line in (root/"run.log").read_bytes().splitlines()), 2))
