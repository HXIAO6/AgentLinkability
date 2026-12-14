"""独立读取归档，用排序查找复核 AUC，不依赖训练模块。"""
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np


def check(ok):
    if not ok:
        raise ValueError("验收失败")


def read(path):
    return json.loads(path.read_bytes())


def area(s):
    # 对每个正分查找严格小于和小于等于的负例数量，再取平均处理并列。
    pos = s.diagonal()
    neg = np.sort(s[~np.eye(len(s), dtype=bool)])
    return (np.searchsorted(neg, pos)+np.searchsorted(neg, pos, "right")).mean()/(2*len(neg))


def verify(root):
    # 以归档清单和 03-A 私有映射为依据，核实四域顺序和用户隔离。
    for name, expected in read(root/"complete.json").items():
        check(sha256((root/name).read_bytes()).hexdigest() == expected)
    source = root.parent/"pilot03a"
    hashes = read(root/"manifest.json")["hashes"]

    def rows(name):
        data = (source/name).read_bytes()
        check(sha256(data).hexdigest() == hashes[name])
        return map(json.loads, data.splitlines())

    split = {r["profile_id"]: r["split"] for r in rows("private/split.jsonl")}
    meta = {r["sid"]: r for r in rows("private/map.jsonl")}
    model = np.load(root/"model.npz")
    valid = np.load(root/"validation.npz")
    res = np.load(root/"resampling.npz")
    report = read(root/"results.json")
    domains = ["travel", "health", "shopping", "career_learning"]
    for group, ids in [("train", model["train_sid"]), ("validation", valid["sid"])]:
        users = sorted(u for u in split if split[u] == group)
        check(ids.shape == (4, len(users)))
        for d, row in zip(domains, ids):
            check(all(meta[s]["domain"] == d and meta[s]["profile_id"] == u for s, u in zip(row, users)))
    for offsets in model["offsets"]:
        check(len(set(offsets)) == 11 and offsets[0] == 0 and min(offsets) == 0 and max(offsets) < 600)
    # 每种方法额外核对第一次置换，直接用重排后的完整矩阵算分。
    perms = res["permutations"][0]
    for k, (name, mats) in enumerate(zip(valid["methods"], valid["scores"])):
        result = report["results"][name]
        values = [area(s) for s in mats]
        np.testing.assert_allclose(values, result["domains"], atol=1e-12, rtol=0)
        check(abs(np.mean(values)-result["macro"]) < 1e-12)
        null = [area(s[perms[domains.index(a)]][:, perms[domains.index(b)]])
                for s, (a, b) in zip(mats, report["pairs"])]
        check(abs(np.mean(null)-res["null"][k, 0]) < 1e-12)
        np.testing.assert_allclose(np.percentile(res["bootstrap"][k], [2.5, 97.5]), result["ci"])
    check(valid["scores"].shape == (8, 6, 200, 200))
    print("PASS: hashes, train/validation membership, domain alignment, offsets, 48 AUCs, first permutations, CI")


if __name__ == "__main__":
    verify(Path(sys.argv[1]))
