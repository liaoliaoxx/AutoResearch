import json
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

import ar
from lab import core, papers, probe, routes, scope

EX = core.ROOT / "examples"


class ScopeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        init = Namespace(topic="demo", calls=0, runs=3, seconds=10)
        with patch.object(core, "HOME", Path(tmp.name)):
            self.s = core.Study("demo", init)
        self.addCleanup(self.s.db.close)
        papers.add(self.s, core.records(EX / "papers.jsonl"), "local", "demo")
        self.plan = routes.select(self.s, json.loads((EX / "math.json").read_text()))
        papers.card(self.s, json.loads((EX / "card.json").read_text()))
        self.form = json.loads((EX / "scope.json").read_text())
        self.assertEqual(self.plan["id"], self.form["route"])

    def approve_local(self):
        probe.run(self.s, EX / "spikes.json")
        self.form.update(target="local", claim="局限于一个极端值的合成组")
        self.form["runs"].pop("boundary")
        for key, item in self.form["checks"].items():
            if key not in ("recurrence", "transfer"):
                item.update(state="yes", reason="模拟已核对")
        return scope.review(self.s, self.form)

    def decide(self, decision):
        return ar.execute(
            self.s,
            Namespace(
                action="decide", decision=decision, reason="检查", next="复验", run=None
            ),
        )

    def test_pending_and_stale(self):
        self.assertEqual(self.s.status()["scope"]["state"], "待首评")
        with self.assertRaisesRegex(ValueError, "待首评"):
            self.decide("继续")
        self.decide("补证")
        review = self.approve_local()
        self.assertEqual(review["state"], "可复验")
        self.assertEqual(len(review["limits"]), 2)
        self.decide("继续")
        self.assertEqual(self.s.status()["scope"], review)
        probe.run(self.s, EX / "boundary.json")
        with self.assertRaisesRegex(ValueError, "待复评"):
            self.decide("继续")
        with self.assertRaisesRegex(ValueError, "boundary"):
            scope.review(self.s, self.form)
        self.assertEqual(len(self.s.events("scope")), 1)
        self.assertIn("待复评", Path(probe.report(self.s)).read_text())
        self.decide("重审")

    def test_negative_result_overrides_claim(self):
        probe.run(self.s, EX / "spikes.json")
        probe.run(self.s, EX / "boundary.json")
        for answer in self.form["checks"].values():
            answer["state"] = "yes"
        result = scope.review(self.s, self.form)
        self.assertEqual(result["state"], "重审")
        self.assertIn("boundary", result["refuted"][0])
        self.assertIn("研究方向复评 · 重审", Path(probe.report(self.s)).read_text())
        self.s.snapshot()
        self.assertIn(self.form["question"], (self.s.dir / "progress.md").read_text())
        self.assertEqual(self.s.status()["remaining"]["runs"], 1)

    def test_general_and_changed_goal(self):
        self.approve_local()
        self.form["target"] = "general"
        for item in self.form["checks"].values():
            item["state"] = "yes"
        with self.assertRaisesRegex(ValueError, "revision"):
            scope.review(self.s, self.form)
        self.form["revision"] = "改查通用性"
        result = scope.review(self.s, self.form)
        self.assertEqual(result["previous"]["target"], "local")
        self.assertEqual(result["state"], "补证")
        self.assertIn("第二类", result["missing"][0])
        self.assertIn("改查通用性", Path(probe.report(self.s)).read_text())

    def test_control_and_integrity(self):
        self.approve_local()
        self.form["runs"]["spikes"]["role"] = "main"
        self.assertEqual(scope.review(self.s, self.form)["state"], "补证")
        self.form["runs"]["spikes"]["role"] = "control"
        scope.review(self.s, self.form)
        (self.s.dir / "runs/spikes/pairs.jsonl").write_text("")
        with self.assertRaisesRegex(ValueError, "文件已改变"):
            self.decide("继续")
        with self.assertRaisesRegex(ValueError, "文件已改变"):
            scope.review(self.s, self.form)

    def test_cross_structure_evidence(self):
        self.approve_local()
        routes.select(self.s, json.loads((EX / "efficiency.json").read_text()))
        card = papers.card(self.s, json.loads((EX / "coverage-card.json").read_text()))
        probe.run(self.s, EX / "coverage.json")
        self.form.update(route=card["route"], target="general", revision="模拟跨结构判定")
        for item in self.form["checks"].values():
            item["state"] = "yes"
        self.form["runs"]["coverage"] = dict(
            role="control", family="三次测量", reason="同结构"
        )
        self.assertEqual(scope.review(self.s, self.form)["state"], "补证")
        self.form["runs"]["coverage"].update(family="覆盖", reason="另一结构")
        self.assertEqual(scope.review(self.s, self.form)["state"], "可复验")
        self.decide("继续")

    def test_withdrawn_decision(self):
        self.approve_local()
        self.decide("放弃")
        with self.assertRaisesRegex(ValueError, "待复评"):
            self.decide("继续")

    def test_invalid_and_outdated_route(self):
        self.form["runs"] = {}
        self.form["peers"]["unknown"] = "未登记"
        with self.assertRaisesRegex(ValueError, "未登记"):
            scope.review(self.s, self.form)
        self.form["peers"] = {}
        self.form["checks"]["value"]["state"] = True
        with self.assertRaisesRegex(ValueError, "value"):
            scope.review(self.s, self.form)
        self.form["checks"]["value"]["state"] = "unknown"
        scope.review(self.s, self.form)
        routes.select(self.s, "other")
        self.assertEqual(scope.status(self.s)["state"], "待复评")
        with self.assertRaisesRegex(ValueError, "route"):
            scope.review(self.s, self.form)
