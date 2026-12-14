"""制作本机盲审表。模板去重后打乱，真值映射单独保存。"""
from pathlib import Path
import csv
import json
import random
import sys

from agentlinkability.controlled_draft import audit, generate


def main(root):
    # 使用归档版本复算，发现与原始样例不符时不导出。
    people, rows = [list(map(json.loads, (root/name).read_bytes().splitlines()))
                    for name in ("people.jsonl", "requests.jsonl")]
    if (people, rows) != generate(31415) or audit(people, rows)["requests"] != 128:
        raise ValueError("输入已更改")
    texts = sorted({row["request"] for row in rows})
    random.Random(701).shuffle(texts)
    keys = {}
    with (root/"blind.csv").open("x", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(["审查号", "请求", "任务等价", "表达自然", "偏好类型或无", "暗示工具步骤", "问题说明"])
        for i, text in enumerate(texts):
            key = f"B{i+1:03d}"
            keys[key] = [j for j, r in enumerate(rows, 1) if r["request"] == text]
            writer.writerow([key, text, "", "", "", "", ""])
    with (root/"key.json").open("x", encoding="utf8") as f:
        json.dump(keys, f, indent=2)
    print("OK", len(keys), sum(map(len, keys.values())))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
