"""Tiny synthetic example. Never use the target to choose a prediction."""

import json
import statistics
import sys
from pathlib import Path

for line in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines():
    row = json.loads(line)
    x = row["readings"]
    baseline = statistics.mean(x)
    candidate = statistics.median(x)
    print(
        json.dumps(
            dict(
                id=row["id"],
                base=abs(baseline - row["target"]),
                candidate=abs(candidate - row["target"]),
                cost_base=len(x),
                cost_candidate=len(x),
            )
        )
    )
