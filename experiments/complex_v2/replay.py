"""重放原始 G 检索，比较是否空结果，不推断后续模型选择。"""
import json
from pathlib import Path
from agentlinkability.complex_search import search_registry
from agentlinkability.privacytrace import check

root = Path("runs/controlled/v2pilot01/private")
a = search_registry("G", "basic")
b = search_registry("G", "catalog")
check(set(b.specs)-set(a.specs) == {"catalog_lookup"}, "工具差异有误")
observed = []
for r in json.loads((root/"plan.json").read_bytes()):
    if r["task"] == "G":
        for rec in map(json.loads, (root/(r["sid"]+".jsonl")).read_bytes().splitlines()):
            if rec.get("function", {}).get("name") == "paper_search":
                args = json.dumps(rec["function"]["arguments"])
                res = a.execute("paper_search", args)
                check(res == b.execute("paper_search", args), "检索差异")
                observed.append([len(rec["result"]["data"]), len(res["data"])])
print("search replay", observed)
# 遍历标签中全部可能的单空格插入点，并验证年份边界与无匹配。
for i in range(8):
    word = "智能体隐私泄露"
    args = json.dumps(dict(keyword=word[:i]+" "+word[i:], year_from=2024, year_to=2026))
    found = a.execute("paper_search", args)["data"]
    check({r["id"] for r in found} == set("R"+str(n) for n in (1,2,3,4,5,6,8)), "标签召回错误")
check(a.execute("paper_search", '{"keyword":"no_such_topic"}')["data"] == [], "无关词误匹配")
print("PASS")
