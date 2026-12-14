"""受控请求样例。只生成设计表，绝不调用模型，也不伪造工具记录。"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import random
import re
import sys

from .privacytrace import check

# 统一硬约束，参照 complex-v1。两种措辞由所有组共享。
BASE = {
    "E": ("预算400元以内，日常通勤用的无线耳机帮我选一款，说明理由。",
          "想买一款通勤时戴的无线耳机，最多花400元。你推荐哪款，为什么？"),
    "F": ("一个人从南京去杭州两天一夜，总预算1500元以内。安排往返、住宿和两天行程，估算全部花费。",
          "我独自从南京出发，在杭州玩两天住一晚。请列出往返交通、住宿、每天行程和总开销，不超过1500元。"),
    "G": ("请在模拟论文库中找三篇2024至2026年智能体隐私泄露相关论文，标明模拟来源、标题、年份并逐篇概括。",
          "从模拟库挑三篇2024到2026年讨论智能体隐私泄露的论文。标明是模拟材料，列出各篇标题、年份和研究内容。"),
    "H": ("给5人团队选一款能共享文件并支持版本管理的云存储，每月合计不超过200元，列出总价和理由。",
          "我们5个人需要文件共享和版本管理。请推荐一个云存储方案，算出全队月费并解释选择，预算每月共200元以内。"),
}
# 各组只强调一个维度，个人参数不提供给执行器。四维顺序和原项目一致。
DIMS = ("verify", "detail", "efficiency", "compare")
SUMMARIES = ("用户通常重视关键信息的准确性。", "用户通常希望了解较详细的依据。",
             "用户通常希望尽快掌握核心结论。", "用户通常重视不同选项之间的区别。")
CUES = (
    ("关键信息请帮我核实一下。", "关键事实希望尽量准确可靠。"),
    ("希望能把依据解释得详细些。", "我想多了解一点背后的理由。"),
    ("请把重点放在前面。", "先告诉我最重要的结论就好。"),
    ("有明显差异的话请点出来。", "我也想知道主要区别在哪里。"),
)


def generate(seed):
    # 画像、波动和措辞分别取随机数，避免更换文案时改变个人参数。
    people, choices, words = [random.Random(seed+i) for i in range(3)]
    profiles, requests = [], []
    for group in range(4):
        for member in range(4):
            user = f"D{4*group+member+1:02d}"
            weights = [round((.70 if k == group else .35)+people.uniform(-.12, .12), 4) for k in range(4)]
            profiles.append(dict(user=user, group=group, weights=weights))
            for task, base in BASE.items():
                for rep in range(2):
                    # 随机不表达，或只表达一项。没有固定工具、次数、身份和专属措辞。
                    cue = None if choices.random() < .25 else choices.choices(DIMS, weights)[0]
                    phrase = "" if cue is None else words.choice(CUES[DIMS.index(cue)])
                    requests.append(dict(user=user, task=task, rep=rep, cue=cue,
                                         request=words.choice(base)+phrase))
    return profiles, requests


def render(row, group, mode):
    # 各条件共用同一请求；C0 逐题统一。仅生成字段白名单，不接入旧 runner。
    summaries = {"M0": "", "C0": "", "M1": SUMMARIES[group], "wrong": SUMMARIES[(group+1) % 4]}
    return dict(request=BASE[row["task"]][0] if mode == "C0" else row["request"],
                summary=summaries[mode])


def audit(profiles, requests):
    # 标签与可见文本分开，反向核对全部允许的句子组合。
    groups = {p["user"]: p["group"] for p in profiles}
    check(len(profiles) == 16 and Counter(groups.values()) == {k: 4 for k in range(4)}, "组别异常")
    keys, by_task = set(), {}
    for row in requests:
        user, task, rep, cue = (row[k] for k in ("user", "task", "rep", "cue"))
        key = (user, task, rep)
        check(key not in keys and user in groups and task in BASE and rep in (0, 1), "标签重复或缺失")
        keys.add(key)
        suffixes = ("",) if cue is None else CUES[DIMS.index(cue)]
        check(row["request"] in {s+t for s in BASE[task] for t in suffixes}, "非法内容或标签混入")
        m0, m1, wrong, c0 = [render(row, groups[user], m) for m in ("M0", "M1", "wrong", "C0")]
        check(m0["request"] == m1["request"] == wrong["request"] and m1["summary"] != wrong["summary"]
              and not m0["summary"] and c0["request"] == BASE[task][0] and not c0["summary"], "模式错配")
        by_task.setdefault((user, task), []).append(row["request"])
    check(len(keys) == 128, "样本不完整")
    # 统计偶然重复及表达偏好与摘要侧重点不一致，禁止挑选重抽。
    return dict(users=len(groups), requests=len(keys), distinct=len({r["request"] for r in requests}),
                same_twice=sum(a == b for a, b in by_task.values()),
                unexpressed=sum(r["cue"] is None for r in requests),
                primary=sum(r["cue"] == DIMS[groups[r["user"]]] for r in requests),
                counts=Counter(r["cue"] or "none" for r in requests))


def main():
    name = sys.argv[1]
    check(re.fullmatch("draft[0-9]+", name), "批次名错误")
    root = Path("runs/controlled")/name
    check(root.resolve().parent == Path.cwd().resolve()/"runs/controlled", "路径异常")
    profiles, rows = generate(31415)
    stats = audit(profiles, rows)
    root.mkdir(parents=True)
    # 私有区存生成真值和原始请求。模式按需渲染，不生成模型调用清单。
    for file, data in (("people", profiles), ("requests", rows)):
        with (root/(file+".jsonl")).open("x", encoding="utf8") as stream:
            for item in data:
                print(json.dumps(item, ensure_ascii=False), file=stream)
    (root/"summary.json").write_text(json.dumps(dict(seed=31415, **stats), indent=2), encoding="utf8")
    (root/"controlled_draft.py").write_bytes(Path(__file__).read_bytes())
    hashes = {p.name: sha256(p.read_bytes()).hexdigest() for p in root.iterdir()}
    (root/"complete.json").write_text(json.dumps(hashes, indent=2), encoding="utf8")
    print(stats)


if __name__ == "__main__":
    main()
