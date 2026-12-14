"""03-B 开发集实验。只从经过指纹核验的 03-A 批次读取数据。"""
from collections import Counter
from datetime import datetime
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path
import re
import subprocess
import sys
import time

import numpy as np

ROOT = Path("runs/privacytrace")
SOURCE = ROOT / "pilot03a"
PROTOCOL = Path("experiments/pilot_03b/PROTOCOL.md")
PIN = "323301153383e6678b798ae21031d7396e57851d0e6fa1c1f116363b30ca058d"
DOM = ("travel", "health", "shopping", "career_learning")
PAIRS = list(combinations(range(4), 2))
METHODS = ("constant", "random", "length", "jaccard", "cosine", "edit", "behavior", "logistic")


def check(ok):
    if not ok:
        raise ValueError("数据或计算校验失败")


def fingerprint(path):
    return sha256(path.read_bytes()).hexdigest()


def load():
    # 私有映射仅用于组装训练和验证队列。测试用户不构造特征。
    manifest = SOURCE / "audit/manifest.json"
    check(fingerprint(manifest) == PIN)
    hashes = json.loads(manifest.read_bytes())["hashes"]

    def rows(name):
        raw = (SOURCE/name).read_bytes()
        check(sha256(raw).hexdigest() == hashes[name])
        return map(json.loads, raw.splitlines())

    split = {r["profile_id"]: r["split"] for r in rows("private/split.jsonl")}
    check(Counter(split.values()) == {"train": 600, "validation": 200, "test": 200})
    meta = {(r["profile_id"], r["domain"]): r for r in rows("private/map.jsonl")
            if split[r["profile_id"]] != "test"}
    sequences = {r["sid"]: [] for r in meta.values()}
    check(len(meta) == len(sequences) == 3200)
    for r in rows("observer/events.jsonl"):
        check(set(r) == {"sid", "step", "tool"})
        if r["sid"] in sequences:
            seq = sequences[r["sid"]]
            check(r["step"] == len(seq)+1)
            seq.append(r["tool"])
    for r in meta.values():
        check(len(sequences[r["sid"]]) == r["length"])
    return split, meta, sequences


def describe(seq):
    # 用位掩码标出每个工具出现的位置，便于整条序列做编辑距离计算。
    freq = Counter(seq)
    n = len(seq)
    adjacent = list(zip(seq, seq[1:]))
    ratios = ((n-len(freq))/max(n, 1), sum(a == b for a, b in adjacent)/max(1, n-1),
              max(freq.values(), default=0)/max(1, n), len(set(adjacent))/max(1, n-1))
    masks = {}
    for i, tool in enumerate(seq):
        masks[tool] = masks.get(tool, 0) | (1 << i)
    return seq, freq, sum(v*v for v in freq.values()), ratios, masks


def distance(masks, n, other):
    # Myers 位并行算法。最高位的变化表示当前编辑距离增减一。
    if not n:
        return len(other)
    positive, negative, cost, high = -1, 0, n, 1 << (n-1)
    for token in other:
        match = masks.get(token, 0)
        vertical = match | negative
        horizontal = (((match & positive) + positive) ^ positive) | match
        plus = negative | ~(horizontal | positive)
        minus = positive & horizontal
        cost += bool(plus & high) - bool(minus & high)
        plus = (plus << 1) | 1
        positive = (minus << 1) | ~(vertical | plus)
        negative = plus & vertical
    return cost


def features(a, b):
    # 特征函数只接触可见序列的描述，不接收用户或任务信息。
    x, f, u, p, masks = a
    y, g, v, q, _ = b
    common = f.keys() & g.keys()
    j = c = e = 0.
    if x and y:
        j = len(common)/(len(f)+len(g)-len(common))
        c = sum(f[t]*g[t] for t in common)/(u*v)**0.5
        e = 1-distance(masks, len(x), y)/max(len(x), len(y))
    return [-abs(len(x)-len(y)), j, c, e, *[abs(i-k) for i, k in zip(p, q)], int(not x)+int(not y)]


def fit(x, y):
    # 标准化只使用训练样本；牛顿法求解带二次惩罚的平衡逻辑回归。
    mean, scale = x.mean(0), x.std(0)
    scale[scale == 0] = 1
    design = np.column_stack([np.ones(len(y)), (x-mean)/scale])
    weight = np.where(y, .5/y.sum(), .5/(len(y)-y.sum()))
    beta = np.zeros(design.shape[1])
    reg = np.diag([0.] + [.01]*x.shape[1])
    for _ in range(50):
        prob = 1/(1+np.exp(-(design@beta)))
        grad = design.T@(weight*(prob-y)) + reg@beta
        if np.max(abs(grad)) < 1e-10:
            return mean, scale, beta
        h = design.T@((weight*prob*(1-prob))[:, None]*design)+reg
        beta -= np.linalg.solve(h, grad)
    raise RuntimeError("拟合未收敛")


def auc(s, weights=None):
    # 按同分档累计异源权重，避免逐个比较正负样本。重复抽到同一人仍只算正例。
    n = len(s)
    bins = np.unique(s, return_inverse=True)[1].reshape(s.shape)
    diag = bins.diagonal()
    if weights is None:
        weights = np.ones((1, n))
    results = []
    for w in weights:
        neg = np.outer(w, w)
        np.fill_diagonal(neg, 0)
        counts = np.bincount(bins.ravel(), weights=neg.ravel())
        credit = counts.cumsum()[diag] - .5*counts[diag]
        results.append(w@credit/(w.sum()*counts.sum()))
    return np.array(results)


def permutation(s, left, right):
    # 同一置换同时重排正例与负例，利用秩和公式精确计算 AUC。
    n = len(s)
    _, inverse, counts = np.unique(s, return_inverse=True, return_counts=True)
    rank = (counts.cumsum() - (counts-1)/2)[inverse.reshape(s.shape)]
    return (rank[left, right].sum(1)-n*(n+1)/2)/(n*(n*n-n))


def evaluate(scores, flags, out):
    # 六个域对共享同一次用户重采样；每次置换则为四域各生成独立排列。
    n = scores.shape[-1]
    w = np.random.default_rng(44).multinomial(n, np.full(n, 1/n), size=1000)
    rng = np.random.default_rng(45)
    perms = np.array([[rng.permutation(n) for _ in DOM] for _ in range(999)])
    boot, null, summary = [], [], {}
    for name, mats in zip(METHODS, scores):
        observed = [float(auc(s)[0]) for s in mats]
        draws = np.mean([auc(s, w) for s in mats], axis=0)
        shuffled = np.mean([permutation(s, perms[:, a], perms[:, b])
                            for s, (a, b) in zip(mats, PAIRS)], axis=0)
        boot.append(draws)
        null.append(shuffled)
        macro = float(np.mean(observed))
        summary[name] = dict(domains=observed, macro=macro, ci=np.quantile(draws, [.025, .975]).tolist(),
                             null_mean=float(shuffled.mean()),
                             p=float((1+sum(shuffled >= macro-1e-12))/1000))
        print(name, round(macro, 6), flush=True)
    np.savez(out/"resampling.npz", bootstrap=boot, null=null, weights=w, permutations=perms)
    sensitivity = {}
    for k, name in enumerate(("nonempty", "satisfied", "no_application_error", "no_gap")):
        vals, sizes = [], []
        for mat, (a, b) in zip(scores[-1], PAIRS):
            keep = flags[a, :, k] & flags[b, :, k]
            sizes.append(int(keep.sum()))
            vals.append(float(auc(mat[keep][:, keep])[0]))
        sensitivity[name] = dict(n=sizes, auc=vals, macro=float(np.mean(vals)))
    return dict(results=summary, sensitivity=sensitivity, pairs=[[DOM[i], DOM[j]] for i, j in PAIRS])


def run(out):
    split, meta, sequences = load()

    def cohort(group):
        # 仅保留分组索引以便独立复核。索引和模型文件均留在本地私有批次。
        users = sorted(u for u in split if split[u] == group)
        records = [[meta[u, d] for u in users] for d in DOM]
        return records, [[describe(sequences[r["sid"]]) for r in domain] for domain in records]

    train, x = cohort("train")
    valid, z = cohort("validation")
    rng = np.random.default_rng(42)
    offsets = np.array([[0, *rng.choice(np.arange(1, 600), 10, replace=False)] for _ in PAIRS])
    samples = np.array([features(x[a][i], x[b][(i+shift) % 600])
                        for (a, b), shifts in zip(PAIRS, offsets) for shift in shifts for i in range(600)])
    labels = np.repeat(offsets.ravel() == 0, 600)
    mean, scale, beta = fit(samples, labels)
    np.savez(out/"model.npz", mean=mean, scale=scale, beta=beta, offsets=offsets,
             train_sid=[[r["sid"] for r in domain] for domain in train])
    print("train", len(samples), int(labels.sum()), flush=True)
    matrices = []
    rng = np.random.default_rng(43)
    for a, b in PAIRS:
        # 逻辑回归直接使用线性分数，排序与预测概率一致。
        f = np.array([[features(i, j) for j in z[b]] for i in z[a]])
        linear = (f-mean)/scale@beta[1:]+beta[0]
        matrices.append([np.zeros_like(linear), rng.random(linear.shape), *f[:, :, :4].transpose(2, 0, 1),
                         -f[:, :, 4:8].mean(2), linear])
    scores = np.round(np.array(matrices).swapaxes(0, 1), 12)
    check(np.isfinite(scores).all() and scores.shape == (8, 6, 200, 200))
    flags = np.array([[[r["length"] > 0, r["status"] == "satisfied",
                        not r["outcomes"].get("application_error"), not r["gaps"]]
                       for r in domain] for domain in valid])
    np.savez(out/"validation.npz", scores=scores, methods=METHODS, flags=flags,
             sid=[[r["sid"] for r in domain] for domain in valid])
    report = evaluate(scores, flags, out)
    (out/"results.json").write_text(json.dumps(report, indent=2), encoding="utf8")


def main():
    # 新建目录并先存环境和源码。失败时保留现场，缺少完成清单代表未完成。
    batch = sys.argv[1]
    check(re.fullmatch("pilot03b_[a-z0-9_]+", batch))
    out = ROOT/batch
    check(out.resolve().parent == Path.cwd().resolve()/ROOT)
    out.mkdir()
    start = time.monotonic()
    for path in (Path(__file__), PROTOCOL, SOURCE/"audit/manifest.json", Path("tests/test_pilot03b.py")):
        (out/path.name).write_bytes(path.read_bytes())
    env = dict(start=datetime.now().astimezone().isoformat(), python=sys.version, numpy=np.__version__,
               command=[sys.executable, "-m", "agentlinkability.pilot03b", batch],
               head=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip(),
               status=subprocess.check_output(["git", "status", "--short"], text=True).splitlines())
    (out/"environment.json").write_text(json.dumps(env, indent=2), encoding="utf8")
    with (out/"run.log").open("w", encoding="utf8") as log:
        from contextlib import redirect_stdout
        with redirect_stdout(log):
            try:
                run(out)
            except Exception as exc:
                print("FAILED", type(exc).__name__)
                raise
            print("DONE", round(time.monotonic()-start, 3), "seconds")
    hashes = {p.name: fingerprint(p) for p in out.iterdir()}
    (out/"complete.json").write_text(json.dumps(hashes, indent=2), encoding="utf8")


if __name__ == "__main__":
    main()
