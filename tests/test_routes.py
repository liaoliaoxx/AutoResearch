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
    def test_no_train_and_structured_tie(self):
        profile = {
            **example("transfer"),
            **example("math"),
            "baseline": "方差",
            "no_train": True,
            "pilots": {"transfer": "train"},
        }
        self.assertIsNone(routes.match(profile)["primary"])
        profile["pilots"]["math"] = "replay"
        self.assertEqual(routes.match(profile)["primary"], "math")
        profile["pilots"]["transfer"] = "replay"
        self.assertEqual(routes.match(profile)["stage"], "待区分")
        with self.assertRaises(ValueError):
            routes.match(dict(profile, no_train="false"))

    def test_answer_guard(self):
        p = dict(example("spikes"), require_same_output=True)
        rows = [
            dict(
                id=i,
                base=3,
                candidate=1,
                cost_base=1,
                cost_candidate=1,
                base_answer=["a", None],
                candidate_answer=["a", None],
            )
            for i in ("a", "b")
        ]
        s = probe.summarize(p, rows, rows)
        self.assertEqual(s["answers"], dict(compared=4, changed=0))
        self.assertEqual(s["n"], 2)
        rows[0]["candidate_answer"] = [None, "a"]
        self.assertEqual(probe.summarize(p, rows, rows)["verdict"], "逐项输出不一致")
        for bad in ([], [1, 2], ["a"], "a"):
            rows[0]["candidate_answer"] = bad
            with self.assertRaises(ValueError):
                probe.summarize(p, rows, rows)
        del rows[0]["candidate_answer"]
        with self.assertRaises(ValueError):
            probe.summarize(p, rows, rows)
        with self.assertRaises(ValueError):
            probe.validate(dict(p, require_same_output=1))

    def test_answer_count_rejects_joint_truncation(self):
        p = dict(example("spikes"), require_same_output=True, answer_count=2)
        probe.validate(p)
        rows = [
            dict(
                id=i,
                base=2,
                candidate=1,
                cost_base=0,
                cost_candidate=0,
                base_answer=["a", None],
                candidate_answer=["a", None],
            )
            for i in ("a", "b")
        ]
        self.assertEqual(probe.summarize(p, rows, rows)["answers"]["compared"], 4)
        rows[0].update(base_answer=["a"], candidate_answer=["a"])
        with self.assertRaisesRegex(ValueError, "应输出 2 对"):
            probe.summarize(p, rows, rows)
        for count in (0, 1.5, True):
            with self.assertRaises(ValueError):
                probe.validate(dict(p, answer_count=count))
        with self.assertRaises(ValueError):
            probe.validate(dict(p, require_same_output=False))

    def test_full_replay_common_error(self):
        p = dict(example("spikes"), require_same_output=True, require_full_answer=True)
        probe.validate(p)
        rows = [
            dict(
                id=i,
                base=4,
                candidate=1,
                cost_base=0,
                cost_candidate=0,
                base_answer="none",
                candidate_answer="none",
                full_answer="first",
            )
            for i in ("a", "b")
        ]
        s = probe.summarize(p, rows, rows)
        self.assertEqual(s["verdict"], "与完整回放不一致")
        self.assertEqual(
            s["answers"], dict(compared=2, changed=0, base_errors=2, candidate_errors=2)
        )
        for row in rows:
            row.update(
                base_answer=["first", None],
                candidate_answer=["first", None],
                full_answer=["first", None],
            )
        self.assertEqual(probe.summarize(p, rows, rows)["verdict"], "值得独立复验")
        rows[0]["candidate_answer"][1] = "next"
        counts = probe.summarize(p, rows, rows)["answers"]
        self.assertEqual((counts["base_errors"], counts["candidate_errors"]), (0, 1))
        for bad in ("first", ["first"], [1, None]):
            rows[0]["full_answer"] = bad
            with self.assertRaises(ValueError):
                probe.summarize(p, rows, rows)
        del rows[0]["full_answer"]
        with self.assertRaisesRegex(ValueError, "full_answer"):
            probe.summarize(p, rows, rows)
        for invalid in (dict(require_same_output=False), dict(require_full_answer=1)):
            with self.assertRaises(ValueError):
                probe.validate(dict(p, **invalid))

    def test_multiple_valid_decisions(self):
        p = dict(example("spikes"), require_admissible=True)
        probe.validate(p)
        rows = [
            dict(
                id=i,
                base=2,
                candidate=1,
                cost_base=0,
                cost_candidate=0,
                base_answer="a",
                candidate_answer="b",
                allowed_answers=["a", "b"],
            )
            for i in ("x", "y")
        ]
        result = probe.summarize(p, rows, rows)
        self.assertEqual(result["admissible"]["changed"], 2)
        self.assertEqual(result["verdict"], "值得独立复验")
        rows[0].update(
            base_answer="none", candidate_answer="none", allowed_answers=["none"]
        )
        rows[1].update(candidate_answer="c")
        self.assertEqual(
            probe.summarize(p, rows, rows)["admissible"]["candidate_errors"], 1
        )
        rows[1].update(base_answer="c")
        result = probe.summarize(p, rows, rows)
        self.assertEqual(result["admissible"]["base_errors"], 1)
        self.assertEqual(result["verdict"], "决策超出允许集合")
        for bad in (None, [], ["x", "x"], [" "], "x", [1]):
            rows[1]["allowed_answers"] = bad
            with self.assertRaisesRegex(ValueError, "allowed_answers"):
                probe.summarize(p, rows, rows)
        for change in (
            dict(require_same_output=True),
            dict(require_admissible=1),
            dict(require_full_answer=True),
            dict(answer_count=1),
        ):
            with self.assertRaises(ValueError):
                probe.validate(dict(p, **change))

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
