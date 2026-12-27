import json
import tempfile
import unittest
from argparse import Namespace
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch

import ar
from lab import benchmarks, core, papers, probe, readiness, routes, scope

EX = core.ROOT / "examples"


def example(name):
    return json.loads((EX / (name + ".json")).read_bytes())


class Quality(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.patch = patch.object(core, "HOME", self.home)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        self.s = core.Study("s", Namespace(topic="testing", calls=0, runs=5, seconds=15))
        self.addCleanup(self.s.db.close)
        papers.add(self.s, core.records(EX / "papers.jsonl"), "local", "test")
        routes.select(self.s, example("math"))
        papers.card(self.s, example("card"))
        self.s.db.commit()
        self.plan = example("benchmark")
        self.form = example("scope")
        self.form["target"] = "local"
        self.form["runs"].pop("boundary")
        self.plan["claim"] = self.form["claim"] = "测试单条件结论"
        for answer in self.form["checks"].values():
            answer.update(state="yes", reason="已核对")
        self.peer = next(iter(self.plan["peers"].values()))
        self.peer.update(depth="full", relation="direct")
        self.evaluation = example("readiness")
        self.evaluation.update(stage="paper")
        for key, answer in self.evaluation["checks"].items():
            if key != "model":
                answer.update(state="yes", runs=["spikes"], reason="已核对")
        self.case = self.plan["cases"]["outlier"]

    def register(self):
        plan = benchmarks.register(self.s, self.plan)
        self.s.db.commit()
        self.evaluation["benchmark"] = plan["id"]
        return plan

    def paper(self, **changes):
        spec = example("spikes")
        spec.update(
            stage="paper",
            case="outlier",
            data=str(EX / spec["data"]),
            script=str(EX / spec["script"]),
        )
        spec.update({k: self.case[k] for k in benchmarks.CASE_FIELDS.split()})
        spec.update(changes)
        file = self.home / "trial.json"
        file.write_text(json.dumps(spec))
        return probe.run(self.s, file)

    def complete(self):
        self.register()
        self.paper()
        scope.review(self.s, self.form)
        (self.s.dir / "review.md").write_text("模拟复核意见")
        self.evaluation.update(review_file="review.md", response="逐项回应")
        return readiness.review(self.s, self.evaluation)

    def decide(self):
        return ar.execute(
            self.s,
            Namespace(
                action="decide", decision="投稿准备", reason="已检查", next="整理", run=None
            ),
        )

    def test_old_project_and_read_only_portfolio(self):
        probe.run(self.s, EX / "spikes.json")
        self.assertEqual(readiness.status(self.s)["state"], "待对标")
        with self.assertRaisesRegex(ValueError, "gaps"):
            self.decide()
        with patch.object(ar, "HOME", self.home):
            before = (self.s.dir / "study.sqlite").read_bytes()
            self.assertFalse(ar.portfolio()[0]["ready"])
            self.assertEqual(before, (self.s.dir / "study.sqlite").read_bytes())
            self.assertFalse((self.s.dir / "progress.md").exists())
        self.register()
        scope.review(self.s, self.form)
        state = readiness.review(self.s, self.evaluation)
        self.assertFalse(state["empirical"])
        self.assertFalse(state["cases"]["outlier"])
        self.assertIn("缺少正式实验", Path(probe.report(self.s)).read_text())

    def test_protocol_guard_before_spending(self):
        with self.assertRaisesRegex(ValueError, "benchmark"):
            self.paper()
        self.plan["assets"]["readings"]["access"] = "candidate"
        self.register()
        self.assertTrue(readiness.status(self.s)["resource_alerts"])
        with self.assertRaisesRegex(ValueError, "资源"):
            self.paper()
        self.plan.update(revision="核实资源")
        self.plan["assets"]["readings"]["access"] = "verified"
        self.case.update(min_pairs=13)
        self.register()
        for key in benchmarks.CASE_FIELDS.split():
            with self.subTest(key=key), self.assertRaisesRegex(ValueError, key):
                self.paper(**{key: "另一个"})
        with self.assertRaisesRegex(ValueError, "配对数"):
            self.paper()
        for overrides in (dict(min_gain=0), dict(direction="max"), dict(max_extra=2)):
            with self.assertRaisesRegex(ValueError, "预登记"):
                self.paper(**overrides)
        self.assertEqual(self.s.count("runs"), 0)

    def test_inputs_and_reports(self):
        for name in ("peers", "standards", "assets", "cases"):
            with self.assertRaises(ValueError):
                benchmarks.register(self.s, dict(self.plan, **{name: {}}))
        for key in ("level", "sources"):
            broken = deepcopy(self.plan)
            broken["standards"]["task"][key] = "na"
            with self.assertRaises(ValueError):
                benchmarks.register(self.s, broken)
        with self.assertRaisesRegex(ValueError, "未登记"):
            benchmarks.register(self.s, dict(self.plan, peers={"unknown": self.peer}))
        self.register()
        self.assertTrue(benchmarks.discovery(self.s, "缓存")["assets"])
        self.assertTrue(benchmarks.discovery(self.s, "读数")["leads"])
        self.s.snapshot()
        for name in (
            "benchmark_profile.json",
            "resource_plan.md",
            "benchmark_review.md",
            "experiment_gap.md",
        ):
            self.assertTrue((self.s.dir / "quality" / name).is_file())
        self.plan.update(claim="新主张")
        with self.assertRaisesRegex(ValueError, "revision"):
            self.register()

    def test_readiness_evidence_and_staleness(self):
        state = self.complete()
        self.assertTrue(state["ready"], state)
        self.assertTrue(self.decide()["readiness"]["ready"])
        self.assertTrue(readiness.require(self.s, "submission")["empirical"])
        (self.s.dir / "review.md").write_text("另一份复核")
        self.assertEqual(readiness.status(self.s)["state"], "证据异常")
        with self.assertRaises(ValueError):
            self.decide()
        readiness.review(self.s, self.evaluation)
        scope.review(self.s, self.form)
        self.assertEqual(readiness.status(self.s)["state"], "待重新复评")
        readiness.review(self.s, self.evaluation)
        (self.s.dir / "runs/spikes/pairs.jsonl").write_text("")
        self.assertFalse(readiness.status(self.s)["ready"])
        self.s.snapshot()
        routes.select(self.s, "另一个基线")
        self.assertEqual(readiness.status(self.s)["state"], "待重新对标")

    def test_missing_review_and_revised_cases(self):
        self.register()
        self.paper()
        scope.review(self.s, self.form)
        check = self.evaluation["checks"]["cost"]
        check.update(state="unknown")
        state = readiness.review(self.s, self.evaluation)
        self.assertTrue(state["empirical"])
        self.assertTrue(state["recommendations"])
        self.assertFalse(state["ready"])
        with self.assertRaises(ValueError):
            self.decide()
        self.evaluation["checks"]["benchmark"].update(state="no")
        self.assertFalse(readiness.review(self.s, self.evaluation)["empirical"])
        self.plan["revision"] = "更大规模"
        self.case.update(min_pairs=24)
        self.register()
        self.assertEqual(readiness.status(self.s)["cases"]["outlier"], [])

    def test_evidence_safety_and_refutation(self):
        self.register()
        self.paper()
        screen = deepcopy(self.evaluation)
        screen["checks"]["task"]["runs"] = []
        with self.assertRaisesRegex(ValueError, "缺少"):
            readiness.review(self.s, screen)
        (self.s.dir / "link").symlink_to(EX / "math.json")
        for path in ("../trial.json", "link", "missing", str(EX / "math.json")):
            with self.assertRaises(ValueError):
                readiness.review(
                    self.s, dict(self.evaluation, review_file=path, response="已核对")
                )
        probe.run(self.s, EX / "boundary.json")
        self.form["runs"]["boundary"] = example("scope")["runs"]["boundary"]
        self.assertEqual(scope.review(self.s, self.form)["state"], "重审")
        self.assertFalse(readiness.review(self.s, self.evaluation)["empirical"])

    def test_complete_cost_ranking(self):
        profile = {**example("transfer"), **example("math")}
        profile.update(
            pilots={"math": "cpu", "transfer": "replay"},
            full_costs={
                "transfer": dict(status="feasible", estimate="公开缓存", fallback="复算")
            },
        )
        self.assertEqual(routes.match(profile)["primary"], "transfer")
        profile["full_costs"]["transfer"]["status"] = "blocked"
        self.assertEqual(routes.match(profile)["primary"], "math")

    def test_no_selective_reporting_of_formal_repeats(self):
        self.complete()
        self.paper(id="repeat", seed=29)
        self.assertEqual(readiness.status(self.s)["state"], "待重新复评")
        self.form["runs"]["repeat"] = dict(role="context", family="测量", reason="重复")
        scope.review(self.s, self.form)
        self.evaluation["checks"]["claims"]["runs"].append("repeat")
        self.assertFalse(readiness.review(self.s, self.evaluation)["ready"])
        self.form["runs"]["repeat"]["role"] = "main"
        scope.review(self.s, self.form)
        self.evaluation["checks"]["claims"]["runs"].pop()
        self.assertFalse(readiness.review(self.s, self.evaluation)["ready"])
        self.evaluation["checks"]["claims"]["runs"].append("repeat")
        self.assertTrue(readiness.review(self.s, self.evaluation)["ready"])

    def test_full_text_and_new_peer_require_review(self):
        self.peer["depth"] = "abstract"
        self.assertFalse(self.complete()["ready"])
        self.peer["depth"] = "full"
        self.plan["revision"] = "已核对原文配置"
        self.register()
        self.assertTrue(readiness.review(self.s, self.evaluation)["ready"])
        papers.add(
            self.s, [dict(title="其他教学资料", url="example://new")], "local", "test"
        )
        self.assertEqual(readiness.status(self.s)["state"], "待重新复评")
