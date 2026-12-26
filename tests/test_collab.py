import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from lab.core import ROOT


class Handoff(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.study = self.home / "s"
        self.folder = self.study / "rounds/round_006"
        self.assertEqual(self.cli("init", "offline")["workflow"]["mode"], "autonomous")

    def cli(self, *args, fail=False):
        r = subprocess.run(
            [sys.executable, "ar.py", "s", *args],
            check=False,
            cwd=ROOT,
            env=dict(os.environ, AR_HOME=str(self.home)),
            capture_output=True,
            text=True,
        )
        self.assertEqual(r.returncode != 0, fail, r.stderr)
        self.assertNotIn("Traceback", r.stderr)
        return r.stderr if fail else json.loads(r.stdout)

    def step(self, name, *extra, number=6, fail=False):
        return self.cli("collab", name, str(number), *extra, fail=fail)

    def fill(self, file, text="本轮内容"):
        (self.folder / file).write_text(text)

    def prepare(self):
        self.step("start")
        self.fill("planner/task.md", "仅执行预设的配对小试")
        self.step("publish")
        self.step("take")

    def test_handoff_and_next_round(self):
        self.cli("import", "examples/papers.jsonl")
        self.cli("card", "examples/card.json")
        self.cli("route", "三次取均值")
        self.prepare()
        self.cli("decide", "补证", "理由", "重测", fail=True)
        self.cli("route", "另一基线", fail=True)
        self.cli("scope")
        self.cli("run", "examples/spikes.json")
        self.step("deliver", fail=True)
        self.fill("executor/execution_report.md")
        self.fill("executor/reproduce.md")
        self.fill("executor/code/test.py")
        self.assertEqual(self.step("deliver")["owner"], "planner")
        self.assertIn("spikes · runs · ok", (self.study / "STATUS.md").read_text())
        self.step("deliver", fail=True)
        self.step("next", fail=True)
        self.fill("review/research_decision.md")
        self.step("next", fail=True)
        self.cli("decide", "补证", "理由", "重测", "--run", "spikes")
        self.fill("executor/code/test.py", "changed")
        self.step("next", fail=True)
        self.fill("executor/code/test.py")
        self.assertEqual(self.step("next")["round"], 7)
        self.assertTrue((self.folder / "executor/reproduce.md").is_file())
        self.assertTrue((self.folder.parent / "round_007/planner/task.md").is_file())
        self.step("publish", fail=True)
        self.assertEqual(self.cli("status")["remaining"]["runs"], 4)

    def test_wrong_phase_and_frozen_task(self):
        context = self.study / "research_context.md"
        context.write_text("旧研究")
        self.step("start", number=0, fail=True)
        self.step("start")
        self.assertEqual(context.read_text(), "旧研究")
        self.step("take", fail=True)
        self.step("publish", fail=True)
        self.fill("planner/task.md")
        self.step("publish", number=5, fail=True)
        self.step("publish")
        self.cli("run", "examples/spikes.json", fail=True)
        self.fill("planner/task.md", "另一任务")
        self.step("take", fail=True)
        self.fill("planner/task.md")
        self.step("take")
        self.step("take", fail=True)
        self.fill("planner/task.md", "另一任务")
        self.assertIn("已变化", self.cli("run", "examples/spikes.json", fail=True))
        self.assertEqual(self.cli("status")["remaining"]["runs"], 5)
        self.assertEqual(self.step("solo")["mode"], "autonomous")
        self.step("start", fail=True)
        self.step("start", number=7)

    def test_blocked_and_finish(self):
        self.prepare()
        self.fill("executor/execution_report.md", "缺少本地输入文件")
        self.fill("executor/reproduce.md", "未运行")
        self.assertEqual(self.step("deliver", "--outcome", "blocked")["outcome"], "blocked")
        self.cli("decide", "收窄", "缺数据", "归档")
        self.fill("review/research_decision.md")
        self.assertEqual(self.step("finish")["phase"], "finished")
        self.step("next", fail=True)
        self.assertEqual(self.cli("status")["jobs"], [])

    def test_no_overwrite_or_symlink(self):
        self.folder.mkdir(parents=True)
        self.step("start", fail=True)
        self.folder.rmdir()
        self.step("start")
        task = self.folder / "planner/task.md"
        task.unlink()
        task.symlink_to(self.study / "progress.md")
        self.step("publish", fail=True)
        self.assertEqual(self.cli("status")["workflow"]["phase"], "planning")

    def test_no_implicit_route_during_execution(self):
        self.cli("import", "examples/papers.jsonl")
        self.cli("card", "examples/card.json")
        self.prepare()
        self.assertIn("已登记", self.cli("run", "examples/spikes.json", fail=True))
        self.assertIsNone(self.cli("status")["last_route"])

    def test_interrupted_job_can_be_reported(self):
        from unittest.mock import patch

        from lab import core

        self.prepare()
        with patch.object(core, "HOME", self.home):
            study = core.Study("s")
            self.addCleanup(study.db.close)
            study.reserve("interrupted", "runs", {})
        self.fill("executor/execution_report.md", "中断，状态未知，未重试")
        self.fill("executor/reproduce.md", "仅登记")
        self.step("deliver", fail=True)
        self.step("deliver", "--outcome", "partial")
        self.assertIn(
            "interrupted · runs · started", (self.study / "STATUS.md").read_text()
        )
