import json
import os
import subprocess
import sys
import tempfile
import unittest
from argparse import Namespace
from pathlib import Path
from unittest.mock import patch

from lab import core, model, papers, probe

ROOT = core.ROOT
EX = ROOT / "examples"


class Flow(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.cli("init", "offline", "--runs", "2")
        self.cli("import", "examples/papers.jsonl")
        self.cli("card", "examples/card.json")

    def cli(self, *args, fail=False):
        r = subprocess.run(
            [sys.executable, "ar.py", "s", *args],
            cwd=ROOT,
            check=False,
            env=dict(os.environ, AR_HOME=str(self.home)),
            capture_output=True,
            text=True,
        )
        self.assertEqual(r.returncode != 0, fail, r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        return r.stderr if fail else json.loads(r.stdout)

    def test_story_note_is_optional_and_not_evidence(self):
        study = self.home / "s"
        note = study / "story.md"
        progress = study / "progress.md"
        before = self.cli("status")
        self.assertFalse(note.exists())
        self.assertIn("docs/story.md", progress.read_text())
        self.assertNotIn("](story.md)", progress.read_text())
        note.write_text("候选场景待验证")
        self.assertEqual(self.cli("status"), before)
        self.assertIn("](story.md)", progress.read_text())
        self.assertNotIn("候选场景待验证", progress.read_text())
        self.assertEqual(note.read_text(), "候选场景待验证")

    def test_resume_and_parent(self):
        self.assertEqual(self.cli("run", "examples/spikes.json")["gain"], 3.5)
        self.cli("decide", "补证", "构造反例", "重测", "--run", "spikes")
        self.assertEqual(self.cli("status")["last_decision"]["next"], "重测")
        self.assertEqual(self.cli("run", "examples/boundary.json")["gain"], -1)
        path = Path(self.cli("report"))
        self.assertIn("未达到预设增益", path.read_text())
        self.assertEqual(len(self.cli("tech", "中位数")), 1)
        self.cli("run", "examples/spikes.json", fail=True)
        self.assertEqual(self.cli("status")["remaining"]["runs"], 0)
        self.cli("budget", "延长复核", "--runs", "3")
        self.assertEqual(self.cli("status")["remaining"]["runs"], 1)

    def test_item_limit_audit_and_report(self):
        p = json.loads((EX / "spikes.json").read_text())
        p.update(script=str(EX / p["script"]), data=str(EX / p["data"]), max_item_cost=2)
        file = self.home / "limit.json"
        file.write_text(json.dumps(p))
        result = self.cli("run", file)
        self.assertEqual(result["verdict"], "候选逐项代价超限")
        self.cli("audit", "spikes")
        self.assertIn("超限 12 / 12", Path(self.cli("report")).read_text())

    def test_audit(self):
        self.cli("run", "examples/spikes.json")
        pair = self.home / "s/runs/spikes/pairs.jsonl"
        pair.write_text(pair.read_text() + "\n")
        self.assertIn("文件已改变", self.cli("report", fail=True))
        self.cli("decide", "继续", "x", "y", "--run", "spikes", fail=True)
        self.cli("run", "examples/boundary.json", fail=True)

    def test_failed_run_preserved(self):
        p = json.loads((EX / "spikes.json").read_text())
        (self.home / "bad.py").write_text("print('{}')")
        p.update(script="bad.py", data=str(EX / "spikes.jsonl"))
        file = self.home / "bad.json"
        file.write_text(json.dumps(p))
        self.cli("run", file, fail=True)
        self.assertEqual(self.cli("show", "spikes")["state"], "failed")
        self.assertEqual(self.cli("status")["remaining"]["runs"], 1)
        self.cli("audit", "spikes", fail=True)
        self.cli("run", file, fail=True)
        self.assertIn("暂无", Path(self.cli("report")).read_text())

    def test_duplicates(self):
        self.cli("import", "examples/papers.jsonl")
        self.assertEqual(len(self.cli("search", "稳健")), 1)
        self.cli("card", "examples/card.json", fail=True)
        path = self.home / "in.csv"
        out = self.home / "data.jsonl"
        path.write_text("id,x\n a ,1\na,1\n")
        self.assertEqual(self.cli("clean", path, out)["duplicates"], 1)
        path.write_text("id,x\na,1\na,0\n")
        self.cli("clean", path, self.home / "conflicts.jsonl", fail=True)
        self.assertFalse((self.home / "conflicts.jsonl").exists())

    def test_bad_card_and_budget(self):
        file = self.home / "bad.json"
        obj = json.loads((EX / "card.json").read_text())
        obj.update(id="new", paper="unknown")
        file.write_text(json.dumps(obj))
        self.cli("card", file, fail=True)
        self.cli("budget", "停", "--runs", "0")
        self.assertIn("预算", self.cli("run", "examples/spikes.json", fail=True))
        self.assertEqual(self.cli("status")["jobs"], [])
        self.assertIn(
            "额度",
            self.cli("api", "examples/api.jsonl", "--model", "mock", "--send", fail=True),
        )

    def test_timeout(self):
        p = json.loads((EX / "spikes.json").read_text())
        (self.home / "slow.py").write_text("import time; time.sleep(5)")
        p.update(script="slow.py", data=str(EX / "spikes.jsonl"))
        file = self.home / "slow.json"
        file.write_text(json.dumps(p))
        self.cli("budget", "测试超时", "--seconds", "1")
        self.cli("run", file, fail=True)
        self.assertIn("timed out", self.cli("show", "spikes")["data"]["error"])
        self.assertEqual(self.cli("status")["remaining"]["runs"], 1)

    def test_api_uncertain(self):
        self.cli("budget", "offline mock", "--calls", "2")
        with (
            patch.object(core, "HOME", self.home),
            patch.dict(os.environ, {"OPENAI_API_KEY": "mock-key"}),
        ):
            s = core.Study("s")
            self.addCleanup(s.db.close)
            args = Namespace(
                file=EX / "api.jsonl", model="mock", tokens=100, mode="review", send=True
            )
            with patch.object(model, "send", side_effect=TimeoutError()) as mocked:
                with self.assertRaises(TimeoutError):
                    model.batch(s, args)
                with self.assertRaises(ValueError):
                    model.batch(s, args)
                mocked.assert_called_once()
            self.assertEqual(s.status()["remaining"]["calls"], 1)

    def test_api_mock(self):
        self.assertTrue(self.cli("api", "examples/api.jsonl", "--model", "mock")["dry_run"])
        self.cli("budget", "offline mock", "--calls", "1")
        with (
            patch.object(core, "HOME", self.home),
            patch.dict(os.environ, {"OPENAI_API_KEY": "mock-secret"}),
        ):
            s = core.Study("s")
            self.addCleanup(s.db.close)
            args = Namespace(
                file=EX / "api.jsonl",
                model="mock",
                tokens=100,
                mode="review",
                send=True,
            )
            resp = {"choices": [{"message": {"content": "ok"}, "finish_reason": "stop"}]}
            with patch.object(model, "send", return_value=resp) as mocked:
                self.assertEqual(model.batch(s, args)["remaining"], 0)
                self.assertEqual(model.batch(s, args)["requests"], 0)
                mocked.assert_called_once()
                self.assertNotIn("mock-secret", s.job("api-example-review")["data"])
                args.tokens = 150
                with self.assertRaises(ValueError):
                    model.batch(s, args)


class Units(unittest.TestCase):
    def test_item_limit_independent_of_average(self):
        rows = [
            dict(id=str(i), base=2, candidate=1, cost_base=0.04, cost_candidate=c)
            for i, c in enumerate((0.08, 0))
        ]
        p = json.loads((EX / "spikes.json").read_text())
        self.assertNotIn("item_cost", probe.summarize(p, rows, rows))
        for value in (-1, True, float("nan"), None):
            with self.assertRaises(ValueError):
                probe.validate(dict(p, max_item_cost=value))
        p["max_item_cost"] = 0.05
        s = probe.summarize(p, rows, rows)
        self.assertEqual(s["item_cost"], dict(limit=0.05, maximum=0.08, violations=1))
        self.assertEqual(s["verdict"], "候选逐项代价超限")
        p["max_item_cost"] = 0.08
        self.assertEqual(probe.summarize(p, rows, rows)["verdict"], "值得独立复验")
        p["max_extra"] = -0.01
        self.assertEqual(probe.summarize(p, rows, rows)["verdict"], "超过代价上限")

    def test_parsers(self):
        feed = b'<feed xmlns="http://www.w3.org/2005/Atom"><entry><title>x</title><id>url</id></entry></feed>'
        self.assertEqual(papers.parse("arxiv", feed)[0]["title"], "x")
        data = b'{"message":{"items":[{"title":["A"],"DOI":"X","abstract":"<p>x</p>"}]}}'
        self.assertEqual(papers.parse("crossref", data)[0]["abstract"], "x")

    def test_invalid_or_missing(self):
        data = [dict(id=str(i)) for i in range(3)]
        out = [dict(**r, base=1, candidate=2, cost_base=1, cost_candidate=2) for r in data]
        p = dict(seed=1, direction="max", min_gain=0, max_extra=0)
        self.assertEqual(probe.summarize(p, data, out)["verdict"], "超过代价上限")
        for rows in (
            out[:-1],
            out + out[:1],
            [dict(r, base=float("nan")) for r in out],
        ):
            with self.assertRaises(ValueError):
                probe.summarize(p, data, rows)

    def test_path(self):
        for name in ["../x", "a/b", "..", ""]:
            with self.assertRaises(ValueError):
                core.slug(name)
