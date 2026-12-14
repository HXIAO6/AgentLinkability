"""03-B v3：对照公开实现和已授权本地文件，仅输出汇总。"""
from collections import Counter
from hashlib import file_digest, sha256
import gzip
import json
from pathlib import Path
import sys
import tarfile
import zipfile

from agentlinkability.privacytrace import PACKS, RAW, check
from agentlinkability.pilot03b import PIN, SOURCE, fingerprint


def audit(root):
    # 仅查看固定源码快照的文本，不导入或运行外部程序。
    source = root/"source.zip"
    check(fingerprint(source) == "e646c40144dc87059f04ce9bf39c99138a4205cefba54f35e65abe2883406fb1", "源码版本异常")
    with zipfile.ZipFile(source) as z:
        commit = z.comment.decode()
        check(commit == "bfda96b64d13834e2d5dc66c0d95af112919233a", "提交不符")
        evidence = {}
        for name, needle in [
            ("agent/case_loader.py", "P{index:04d}"),
            ("generate/generate_scenarios.py", "profile_conditioned_task_planner"),
            ("agent/orchestrator.py", "visible_history: list"),
            ("agent/run_scenario.py", "profile=task.profile"),
            ("agent/user_simulator.py", "<PROFILE>"),
            ("config/user_simulator_policy.txt", "concise and conversational")]:
            lines = z.read("PrivacyTrace-"+commit+"/"+name).decode().splitlines()
            evidence[name] = next(i for i, line in enumerate(lines, 1) if needle in line)
    # 上游清单固定。仅接收训练用户的场景编号，不保留画像值。
    manifest = SOURCE/"audit/manifest.json"
    check(fingerprint(manifest) == PIN, "上游版本异常")
    def rows(name):
        p = SOURCE/"private"/name
        check(fingerprint(p) == json.loads(manifest.read_bytes())["hashes"]["private/"+name], "输入不符")
        return map(json.loads, p.read_bytes().splitlines())
    train = {r["profile_id"] for r in rows("split.jsonl") if r["split"] == "train"}
    tasks = {r["scenario_id"]: (r["profile_id"], r["domain"]) for r in rows("map.jsonl") if r["profile_id"] in train}
    check(len(train) == 600 and len(tasks) == 2400, "训练范围异常")
    paths = []
    for suffix, (_, expected) in PACKS.items():
        p = Path("PrivacyTrace")/("privacytrace-"+suffix)
        with p.open("rb") as stream:
            check(file_digest(stream, "sha256").hexdigest() == expected, "原包版本异常")
        paths.append(p)
    def accept(r, seen):
        key = r["scenario_id"]
        if key not in tasks:
            return False
        check(key not in seen and tasks[key] == (r["profile_id"], r["domain"]), "场景错配")
        seen.add(key)
        return True
    prompts, pipelines, runtime, rounds = (Counter() for _ in range(4))
    with tarfile.open(paths[0], "r:gz") as t:
        schemas = {tuple(sorted(r)) for r in map(json.loads, t.extractfile("artifacts/profile_pool/profiles.jsonl"))}
        check(len(schemas) == 1 and len(next(iter(schemas))) == 17, "画像结构异常")
        info = json.load(t.extractfile("artifacts/scenario/profile_input_audit.json"))
        check(info["passed"] and info["record_count"] == 1000, "画像总量异常")
        check(train <= {f"P{i:04d}" for i in range(1, 1001)}, "编号规则异常")
        seen = set()
        for r in map(json.loads, t.extractfile("artifacts/scenario/generation_traces.jsonl")):
            if accept(r, seen):
                prompts[r["generation"]["prompt"]] += 1
                pipelines[r["generation"]["pipeline"]] += 1
        check(seen == tasks.keys(), "构造记录缺失")
    h, seen = sha256(), set()
    with gzip.open(paths[1]) as stream:
        for line in stream:
            h.update(line)
            r = json.loads(line)
            if accept(r, seen):
                runtime[r["agent_runtime"]+" / "+r["agent_transport"]] += 1
                rounds[sum(t["role"] == "assistant" for t in r["turns"])] += 1
    check(h.hexdigest() == RAW and seen == tasks.keys(), "执行记录不完整")
    return dict(commit=commit, lines=evidence, fields=sorted(next(iter(schemas))), users=len(train),
                sessions=len(tasks), prompts=prompts, pipelines=pipelines, runtime=runtime, assistant_turns=rounds)


if __name__ == "__main__":
    root = Path(sys.argv[1])
    result = audit(root)
    with (root/"audit.json").open("x", encoding="utf8") as stream:
        json.dump(result, stream, indent=2)
    print("PASS", result["sessions"], result["runtime"])
