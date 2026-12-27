"""Exercise the real CLI in a new private demo directory, without any network."""

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

root = Path(__file__).resolve().parent
output = root / "demo-output"
output.mkdir(exist_ok=True)
home = Path(tempfile.mkdtemp(dir=output, prefix="offline-"))


study = "lesson"


def cli(*args):
    data = subprocess.check_output(
        [sys.executable, "ar.py", study, *args],
        cwd=root,
        env=dict(os.environ, AR_HOME=str(home)),
    )
    return json.loads(data)


cli("init", "教学演示 · 中位数在何种条件下有效？", "--runs", "2")
cli("import", "examples/papers.jsonl")
assert cli("search", "稳健")[0]["source"] == "local"
cli("route", "--file", "examples/math.json")
cli("card", "examples/card.json")
cli("benchmark", "examples/benchmark.json")
for label in ("spikes", "boundary"):
    result = cli("run", f"examples/{label}.json")
    print(f"{label} · n={result['n']} · 增益 {result['gain']:+.3f} · {result['verdict']}")
    cli("audit", label)
    if label == "spikes":
        cli(
            "decide",
            "补证",
            "先检查对极端值的依赖",
            "去掉极端值构造反例",
            "--run",
            label,
        )
review = cli("scope", "examples/scope.json")
assert review["state"] == "重审"
print("研究方向", review["state"], review["next"])
if result["gain"] < 0:
    cli(
        "decide",
        "收窄",
        "无极端值反例中均值更准，不能声称普遍改进",
        "若研究真实数据，需另取独立样本",
        "--run",
        "boundary",
    )
quality = cli("readiness", "examples/readiness.json")
assert not quality["ready"] and not quality["empirical"]
print("实证复评", quality["state"], quality["next"])
print("演示报告", cli("report"))

study = "comparison"
cli("init", "教学演示 · 三条路线与四组对照", "--runs", "1")
for kind in ("transfer", "math", "efficiency"):
    plan = cli("route", "--file", f"examples/{kind}.json")
    print(plan["profile"]["baseline"], "→", plan["alternatives"][0]["name"])
    assert plan["primary"] == kind

cli("import", "examples/papers.jsonl")
cli("card", "examples/coverage-card.json")
result = cli("run", "examples/coverage.json")
print(result["verdict"], result["four_way"])
print("四组对照报告", cli("report"))
