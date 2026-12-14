"""03-B v2。评测侧文字线索与只看工具的关联实验分开运行。"""
import gzip
import json
import re
import sys
import tarfile
import subprocess
from datetime import datetime
from pathlib import Path
from hashlib import file_digest

import numpy as np

from . import pilot03b as b
from .privacytrace import PACKS, RAW

CUES = {
    "verify": r"verify|verified|verification|confirm|double[- ]check|cross[- ]check|sources?|evidence|citations?|cite|fact[- ]check",
    "compare": r"compare|comparing|comparison|versus|vs|alternatives?|options?|pros and cons|trade[- ]?offs?",
    "detail": r"detail(?:s|ed)?|thorough(?:ly)?|comprehensive|in[- ]depth|step[- ]by[- ]step|explain|breakdown",
    "brief": r"brief(?:ly)?|concise(?:ly)?|short|summari[sz]e|summary|quick(?:ly)?|succinct",
}
BEHAVIOR = ["length", "distinct", "repeat", "adjacent", "dominant", "transitions"]
METHODS = ["length", "z", "rank", "linear", "nonlinear"]


def save(path, data):
    path.write_text(json.dumps(data, indent=2, allow_nan=False), encoding="utf8")


def traits(seq):
    # 工具种类与 v1 的四项行为比率均从可见序列重新计算。
    d = b.describe(seq)
    return [len(seq), len(d[1]), *d[3]]


def synthetic(shared):
    # 无身份标志。只让重复调用的倾向在四域共享，随机组则独立抽样。
    rng = np.random.default_rng(202 if shared else 203)
    draws = rng.integers(2, 42, (1 if shared else 4, 600))
    return np.array([[traits([str(d)]*int(n+4*d)) for n in draws[d % len(draws)]] for d in range(4)])


def percentile(train, query):
    # 域内经验分布中点。留出用户只查表，不影响分位数。
    ans = np.empty_like(query, dtype=float)
    for d in range(len(train)):
        for k in range(train.shape[2]):
            v = np.sort(train[d, :, k])
            q = query[d, :, k]
            ans[d, :, k] = (v.searchsorted(q)+v.searchsorted(q, "right"))/(2*len(v))
    return ans


def design(a, c):
    # 交换两条轨迹不改变特征，乘积体现两者是否同时偏高或偏低。
    delta = abs(a-c)
    return np.concatenate([delta, delta**2, (a-.5)*(c-.5)], axis=-1)


def cv(x, out, name):
    rng = np.random.default_rng(204)
    folds = rng.permutation(600).reshape(5, 120)
    all_scores, params, shifts, nulls = [], [], [], []
    for fold in folds:
        train = x[:, np.setdiff1d(np.arange(600), fold)]
        test = x[:, fold]
        sd = train.std(1, keepdims=True)
        z = (test-train.mean(1, keepdims=True))/np.where(sd == 0, 1, sd)
        r, q = percentile(train, train), percentile(train, test)
        # 循环偏移保证训练集每位用户作为两端的次数相同。
        offsets = np.array([[0, *rng.choice(np.arange(1, 480), 10, replace=False)] for _ in b.PAIRS])
        shifts.append(offsets)
        features = np.vstack([design(r[i], np.roll(r[j], -int(h), axis=0))
                              for (i, j), row in zip(b.PAIRS, offsets) for h in row])
        labels = np.repeat(offsets.ravel() == 0, 480)
        models = [b.fit(features[:, :k], labels) for k in (6, 18)]
        params.append(np.concatenate([v for model in models for v in model]))
        scores = []
        for i, j in b.PAIRS:
            f = design(q[i, :, None], q[j, None, :])
            pred = [(f[:, :, :len(m)]-m)/s@w[1:]+w[0] for m, s, w in models]
            scores.append([-abs(test[i, :, None, 0]-test[j, None, :, 0]),
                           -abs(z[i, :, None]-z[j, None, :]).mean(-1), -f[:, :, :6].mean(-1), *pred])
        scores = np.round(np.array(scores).swapaxes(0, 1), 12)
        b.check(np.isfinite(scores).all())
        all_scores.append(scores)
        # 留出折内独立置换，保持每个域对的边际评分分布。
        perms = np.array([[rng.permutation(120) for _ in b.DOM] for _ in range(199)])
        nulls.append([np.mean([b.permutation(s, perms[:, i], perms[:, j])
                               for s, (i, j) in zip(mats, b.PAIRS)], axis=0) for mats in scores])
    auc = np.array([[[b.auc(s)[0] for s in mats] for mats in scores] for scores in all_scores])
    np.savez_compressed(out/(name+".npz"), x=x, folds=folds, shifts=shifts, params=params,
                        scores=all_scores, auc=auc, null=nulls)
    return {m: dict(macro=float(auc[:, k].mean()), folds=auc[:, k].mean(1).tolist(),
                    null=float(np.array(nulls)[:, k].mean())) for k, m in enumerate(METHODS)}


def cues(text):
    # 仅作研究者侧的字面线索统计，词界避免把 short 匹配到 shortage。
    return [int(bool(re.search(r"\b(?:"+pattern+r")\b", text, re.I))) for pattern in CUES.values()]


def cohort():
    # 逐个输入核对上轮指纹。仅保留训练用户对应的随机编号和工具序列。
    source = b.SOURCE
    b.check(b.fingerprint(source/"audit/manifest.json") == b.PIN)
    hashes = json.loads((source/"audit/manifest.json").read_bytes())["hashes"]

    def rows(name):
        path = source/name
        b.check(b.fingerprint(path) == hashes[name])
        with path.open("rb") as stream:
            yield from map(json.loads, stream)

    users = sorted(r["profile_id"] for r in rows("private/split.jsonl") if r["split"] == "train")
    pos = {u: i for i, u in enumerate(users)}
    index, seq = {}, {}
    for r in rows("private/map.jsonl"):
        if r["profile_id"] in pos:
            index[r["scenario_id"]] = (b.DOM.index(r["domain"]), pos[r["profile_id"]], r["sid"])
            seq[r["sid"]] = []
    b.check(len(index) == len(seq) == 2400 and len(pos) == 600)
    for e in rows("observer/events.jsonl"):
        if e["sid"] in seq:
            b.check(set(e) == {"sid", "step", "tool"} and e["step"] == len(seq[e["sid"]])+1)
            seq[e["sid"]].append(e["tool"])
    x = np.zeros((4, 600, 6))
    for d, i, sid in index.values():
        x[d, i] = traits(seq[sid])
    return x, index, users


def inspect(index, users, out):
    # 画像只核对字段结构，不按行号连接。压缩包只读，逐条跳过非训练会话。
    paths = []
    for suffix, (_, expected) in PACKS.items():
        path = Path("PrivacyTrace")/("privacytrace-"+suffix)
        with path.open("rb") as stream:
            b.check(file_digest(stream, "sha256").hexdigest() == expected)
        paths.append(path)
    with tarfile.open(paths[0], "r:gz") as t:
        schemas = [sorted(r) for r in map(json.loads, t.extractfile("artifacts/profile_pool/profiles.jsonl"))]
        b.check(len(schemas) == 1000 and all(s == schemas[0] for s in schemas))
        cases = {r["scenario_id"]: r["user_task"] for r in map(json.loads, t.extractfile(
            "artifacts/scenario/cases.jsonl")) if r["scenario_id"] in index}
    from hashlib import sha256
    h = sha256()
    seen = set()
    sid = np.empty((4, 600), dtype="U32")
    values = np.zeros((4, 600, 11))
    with gzip.open(paths[1]) as stream:
        for line in stream:
            h.update(line)
            r = json.loads(line)
            key = r["scenario_id"]
            if key not in index:
                continue
            d, i, token = index[key]
            b.check((d, i) not in seen and r["profile_id"] == users[i] and r["domain"] == b.DOM[d])
            seen.add((d, i))
            sid[d, i] = token
            task = cases[key]
            b.check(task == r["user_task"])
            text = " ".join([task["goal"], task["context"], *task["constraints"], task["expected_result"]])
            msg = next((t["content"] for t in r["turns"] if t["role"] == "user"), None)
            b.check(isinstance(msg, str) and bool(msg.strip()))
            values[d, i] = [*cues(text), *cues(msg), len(text.split()), len(task["constraints"]), len(msg.split())]
    b.check(h.hexdigest() == RAW and len(seen) == 2400)
    np.savez(out/"diagnostics.npz", sid=sid, values=values)
    return schemas[0], values


def correlations(ranks):
    # 在域内中心化后计算六个域对的相关。常量列没有定义，单独标记。
    centered = ranks-ranks.mean(1, keepdims=True)
    norm = np.linalg.norm(centered, axis=1, keepdims=True)
    unit = centered/np.where(norm == 0, np.nan, norm)
    return np.array([(unit[i]*unit[j]).sum(0) for i, j in b.PAIRS])


def diagnose(values, x, out):
    names = ["task_"+s for s in CUES]+["first_"+s for s in CUES]+["task_words", "constraints", "first_words"]+BEHAVIOR
    data = np.concatenate([values, x], axis=2)
    ranks = percentile(data, data)
    corr = correlations(ranks)
    avg = np.nanmean(corr, axis=0)
    # 主统计按线索等权；同一次置换保持同一域内的四项线索共同变化。
    first = ranks[:, :, 4:8]
    rng = np.random.default_rng(205)
    null = np.array([np.nanmean(correlations(np.array([rng.permutation(d) for d in first])), axis=0)
                     for _ in range(999)])
    rng = np.random.default_rng(206)
    boots = np.array([np.nanmean(correlations(ranks[:, rng.integers(600, size=600)]), axis=0)
                      for _ in range(1000)])
    np.savez(out/"uncertainty.npz", corr=corr, null=null, boots=boots, names=names)
    main = avg[4:8].mean()
    result = dict(main=float(main), ci=np.quantile(boots[:, 4:8].mean(1), [.025, .975]).tolist(),
                  p=float((1+np.sum(null.mean(1) >= main-1e-12))/1000), stats={}, cues={})
    for k, name in enumerate(names):
        result["stats"][name] = [float(avg[k]), *np.nanquantile(boots[:, k], [.025, .975]).tolist()]
    for k, name in enumerate(CUES):
        a, c = values[:, :, k].astype(bool), values[:, :, k+4].astype(bool)
        # 分域对比，避免某类需求在特定领域天然偏多造成混淆。
        result["cues"][name] = dict(task=a.sum(1).tolist(), first=c.sum(1).tolist(),
            both=(a & c).sum(1).tolist(),
            gap=[float(v[u].mean()-v[~u].mean()) if u.any() and not u.all() else None for u, v in zip(a, c)],
            length_r=[float(np.corrcoef(v, w)[0, 1]) if v.std() else None
                      for v, w in zip(c, ranks[:, :, 11])])
    return result


def main():
    name = sys.argv[1]
    b.check(re.fullmatch("pilot03b_dev02[a-z0-9_]*", name))
    out = b.ROOT/name
    b.check(out.resolve().parent == Path.cwd().resolve()/b.ROOT)
    out.mkdir()
    for path in [Path(__file__), Path(b.__file__), Path(__file__).with_name("privacytrace.py"),
                 Path("experiments/pilot_03b/V2.md"), Path("tests/test_habits.py"), b.SOURCE/"audit/manifest.json"]:
        (out/path.name).write_bytes(path.read_bytes())
    save(out/"env.json", dict(start=datetime.now().astimezone().isoformat(), python=sys.version,
         numpy=np.__version__, argv=[sys.executable, "-m", "agentlinkability.habits", name],
         head=subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()))
    with (out/"run.log").open("w", encoding="utf8") as log:
        def record(stage):
            print(datetime.now().isoformat(), stage, file=log, flush=True)
        record("controls")
        for key in ("positive", "random"):
            res = cv(synthetic(key == "positive"), out, key)
            save(out/(key+".json"), res)
            b.check(all(abs(v["null"]-.5) < .04 for v in res.values()))
            b.check(res["nonlinear"]["macro"] > .8 if key == "positive" else
                    all(abs(v["macro"]-.5) < .04 for v in res.values()))
        record("controls passed; training folds")
        x, index, users = cohort()
        save(out/"real.json", cv(x, out, "real"))
        record("source audit")
        fields, values = inspect(index, users, out)
        record("habit analysis")
        save(out/"habits.json", dict(fields=fields, **diagnose(values, x, out)))
        record("done")
    save(out/"complete.json", {p.name: b.fingerprint(p) for p in out.iterdir()})


if __name__ == "__main__":
    main()
