import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from lab import probe, routes
from lab.core import ROOT


def example(name):
    return json.loads((ROOT / "examples" / (name + ".json")).read_bytes())


class Matching(unittest.TestCase):
    def test_examples(self):
        for k in routes.NAMES:
            plan = routes.match(example(k))
            self.assertEqual((plan["primary"], plan["stage"]), (k, "优先验证"))
            self.assertTrue(plan["next"] and plan["stop"])

    def test_short_text_is_provisional(self):
        for desc, expected in (
            ("token pruning", "efficiency"),
            ("sparse_attention", "efficiency"),
            ("跨域失效", "transfer"),
            ("投影残差", "math"),
        ):
            result = routes.match({"baseline": desc})
            self.assertEqual((result["primary"], result["stage"]), (expected, "初筛"))
        self.assertIsNone(routes.match({"baseline": "通用模型"})["primary"])

    def test_system_not_an_algorithm(self):
        for profile in (
            {"baseline": "算子融合"},
            dict(example("efficiency"), level="system"),
        ):
            result = routes.match(profile)
            self.assertIsNone(result["primary"])
            row = next(r for r in result["alternatives"] if r["key"] == "efficiency")
            self.assertIn("系统", row["excluded"])

    def test_ambiguous_cost_and_blockers(self):
        p = {**example("math"), **example("transfer"), "baseline": "策略选择", "pilots": {}}
        self.assertEqual(routes.match(p)["stage"], "待区分")
        p["pilots"] = {"math": "cpu", "transfer": "train"}
        self.assertEqual(routes.match(p)["primary"], "math")
        p["pilots"]["math"] = "blocked"
        self.assertEqual(routes.match(p)["primary"], "transfer")
        p["pilots"]["transfer"] = "blocked"
        self.assertIsNone(routes.match(p)["primary"])

    def test_bad_fields(self):
        for p in (
            {"baseline": "x", "formul": "a"},
            {"baseline": "  "},
            {"baseline": "x", "pilots": {"math": "zero"}},
        ):
            with self.assertRaises(ValueError):
                routes.match(p)

    def test_cli_binding_and_audit(self):
        with tempfile.TemporaryDirectory() as tmp:

            def cli(*args, fail=False):
                result = subprocess.run(
                    [sys.executable, "ar.py", "trial", *args],
                    cwd=ROOT,
                    check=False,
                    env=dict(os.environ, AR_HOME=tmp),
                    text=True,
                    capture_output=True,
                )
                self.assertEqual(bool(result.returncode), fail, result.stderr)
                return result.stderr if fail else json.loads(result.stdout)

            cli("init", "教学", "--runs", "1")
            cli("import", "examples/papers.jsonl")
            plan = cli("route", "--file", "examples/efficiency.json")
            card = cli("card", "examples/coverage-card.json")
            self.assertEqual(card["route"], plan["id"])
            cli("route", "--file", "examples/math.json")
            bad = Path(tmp) / "wrong.json"
            bad.write_text(
                json.dumps(
                    dict(
                        example("coverage"),
                        baseline="other",
                        script=str(ROOT / "examples/coverage.py"),
                        data=str(ROOT / "examples/coverage.jsonl"),
                    )
                )
            )
            self.assertIn("不一致", cli("run", bad, fail=True))
            self.assertEqual(cli("status")["remaining"]["runs"], 1)
            data = cli("run", "examples/coverage.json")
            self.assertEqual(data["four_way"]["issues"], [])
            self.assertEqual(cli("audit", "coverage")[1], data)
            self.assertEqual(cli("show", "coverage")["data"]["route"], plan["id"])
            self.assertEqual(cli("status")["last_route"]["primary"], "math")
            report = Path(cli("report")).read_text()
            self.assertIn("四组对照", report)
            self.assertIn("路径记录 " + plan["id"], report)
            self.assertNotIn("演示材料 02", report)

    def test_automatic_card(self):
        from argparse import Namespace
        from contextlib import closing
        from unittest.mock import patch

        from lab import core, papers

        with tempfile.TemporaryDirectory() as home, patch.object(core, "HOME", Path(home)):
            s = core.Study("s", Namespace(topic="t", seconds=5, runs=0, calls=0))
            with closing(s.db):
                papers.add(
                    s, core.records(ROOT / "examples/papers.jsonl"), "local", "sample"
                )
                c = papers.card(s, dict(example("card"), baseline=example("math")))
                self.assertEqual(c["route"], s.status()["last_route"]["id"])
                self.assertEqual(s.status()["last_route"]["primary"], "math")


class Tradeoff(unittest.TestCase):
    def summary(self, **kwargs):
        p = dict(example("coverage"), direction="min")
        rows = [
            dict(
                id=str(i),
                base=4,
                relaxed=1,
                saving=4,
                candidate=1,
                cost_base=2,
                cost_relaxed=3,
                cost_saving=1,
                cost_candidate=2,
            )
            for i in range(4)
        ]
        for r in rows:
            r.update(kwargs)
        return probe.summarize(p, rows, rows)

    def test_min_and_cost(self):
        self.assertEqual(self.summary()["four_way"]["recovered"], 1)
        self.assertTrue(self.summary(cost_candidate=2.1)["four_way"]["issues"])
        self.assertEqual(self.summary(saving=1)["verdict"], "四组对照未通过")
        self.assertEqual(self.summary(candidate=2)["verdict"], "四组对照未通过")
        self.assertTrue(self.summary(cost_relaxed=2)["four_way"]["issues"])

    def test_missing_or_invalid_arm(self):
        for value in (None, float("nan"), -1):
            with self.assertRaises(ValueError):
                self.summary(cost_saving=value)
