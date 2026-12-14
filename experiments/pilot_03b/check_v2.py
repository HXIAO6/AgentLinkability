"""复核 v2 的 450 个 AUC 和首轮词面关联，并运行事后敏感性描述。"""
import json
import sys
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import numpy as np

from verify import area, check, read


def binary(x):
    # 用二乘二列联表直接计算 phi 系数，独立核对中秩相关。
    n = x.shape[1]
    counts = x.sum(1)
    pairs = []
    for i, j in combinations(range(4), 2):
        a, c = counts[i], counts[j]
        both = (x[i]*x[j]).sum(0)
        phi = (both*n-a*c)/np.sqrt(a*c*(n-a)*(n-c))
        pairs.append([a, c, both, a*c/n, phi])
    return np.array(pairs)


def residual(x, groups):
    # 每个领域和线索单独去掉分层均值，保留原用户对应关系。
    z = x.copy()
    for d in range(4):
        for k in range(4):
            for g in np.unique(groups[d, :, k]):
                keep = groups[d, :, k] == g
                z[d, keep, k] -= x[d, keep, k].mean()
    return np.array([np.corrcoef(col)[np.triu_indices(4, 1)].mean() for col in z.transpose(2, 0, 1)])


def run(root):
    for name, h in read(root/"complete.json").items():
        check(sha256((root/name).read_bytes()).hexdigest() == h)
    for key in ("positive", "random", "real"):
        data = np.load(root/(key+".npz"))
        check(np.array_equal(np.sort(data["folds"].ravel()), np.arange(600)))
        scores = data["scores"]
        check(scores.shape == (5, 5, 6, 120, 120))
        auc = [area(s) for s in scores.reshape(-1, 120, 120)]
        np.testing.assert_allclose(auc, data["auc"].ravel(), atol=1e-12, rtol=0)
    info = np.load(root/"diagnostics.npz")
    split = {r["profile_id"]: r["split"] for r in map(json.loads, (root.parent/"pilot03a/private/split.jsonl").open("rb"))}
    meta = {r["sid"]: r for r in map(json.loads, (root.parent/"pilot03a/private/map.jsonl").open("rb"))}
    users = sorted(u for u in split if split[u] == "train")
    lengths = data["x"][:, :, 0]
    for d, domain in enumerate(("travel", "health", "shopping", "career_learning")):
        for i, sid in enumerate(info["sid"][d]):
            r = meta[sid]
            check(r["domain"] == domain and r["profile_id"] == users[i] and r["length"] == lengths[d, i])
    v = info["values"]
    x = v[:, :, 4:8]
    table = binary(x)
    np.testing.assert_allclose(table[:, 4], np.load(root/"uncertainty.npz")["corr"][:, 4:8])
    keep = (table[:, 0] >= 10) & (table[:, 1] >= 10)
    robust = np.nanmean(np.where(keep, table[:, 4], np.nan), 0)
    jack = [binary(np.delete(x, i, axis=1))[:, 4].mean() for i in range(600)]
    # 首轮词数按域分四组，调用数并列取中秩。
    group = np.array([np.searchsorted(np.quantile(w, [.25, .5, .75]), w) for w in v[:, :, 10]])
    ranks = np.array([np.searchsorted(np.sort(w), w)+np.searchsorted(np.sort(w), w, "right") for w in lengths])
    mat = np.corrcoef(np.vstack([x[:, :, 1], ranks]))[:4, 4:]
    result = dict(checks="PASS", table=table.tolist(), drop_rare=robust.tolist(),
                  drop_verify=float(table[:, 4, 1:].mean()), leave_one=[min(jack), max(jack)],
                  task_adjust=residual(x, v[:, :, :4]).tolist(),
                  task_words_adjust=residual(x, v[:, :, :4]+2*group[:, :, None]).tolist(),
                  comparison_within=float(mat.diagonal().mean()), comparison_cross=float(mat[~np.eye(4, dtype=bool)].mean()))
    print(json.dumps(result))


if __name__ == "__main__":
    run(Path(sys.argv[1]))
