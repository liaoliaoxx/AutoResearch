"""Synthetic coverage only. No attention kernel or model is timed."""

import json
import sys
from pathlib import Path

for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
    task = json.loads(line)
    row = {"id": task["id"]}
    for name, k, unique in [
        ("base", 2, False),
        ("relaxed", 3, False),
        ("saving", 2, True),
        ("candidate", 3, True),
    ]:
        selected = task["ranked"][:k]
        if unique:
            selected = list(dict.fromkeys(selected))
        row["cost_" + name] = len(selected)
        row[name] = int(set(task["needed"]).issubset(selected))
    print(json.dumps(row))
