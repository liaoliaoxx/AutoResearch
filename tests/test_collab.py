import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from lab import figures, paper_team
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
        self.step("publish", "--pilot-reason", "先验证可行性")
        self.step("take")

    def test_story_guidance_follows_research_owner(self):
        note = self.study / "story.md"
        status = self.study / "STATUS.md"
        note.write_text("历史选择")
        self.step("start")
        self.assertIn("](story.md)", status.read_text())
        self.assertIn("主线", (self.folder / "planner/research_analysis.md").read_text())
        self.fill("planner/task.md", "仅执行已选的比较")
        self.step("publish", "--pilot-reason", "先核实假设")
        self.assertNotIn("story.md", status.read_text())
        self.step("take")
        self.assertNotIn("story.md", status.read_text())
        self.fill("executor/execution_report.md")
        self.fill("executor/reproduce.md")
        self.step("deliver")
        self.assertIn("](story.md)", status.read_text())
        self.assertEqual(note.read_text(), "历史选择")
        self.fill("review/research_decision.md")
        self.cli("decide", "收窄", "缺数据", "归档")
        self.step("finish", "--result", "resource")
        self.assertNotIn("story.md", status.read_text())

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
        self.step("publish", "--pilot-reason", "先验证可行性")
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
        self.assertEqual(self.step("finish", "--result", "resource")["phase"], "finished")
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

    def test_benchmark_round_and_gates(self):
        self.cli("import", "examples/papers.jsonl")
        self.cli("route", "--file", "examples/math.json")
        self.cli("card", "examples/card.json")
        self.step("start")
        self.fill("planner/task.md")
        self.step("publish", "--stage", "paper", fail=True)
        self.step("publish", "--stage", "mechanism", "--pilot-reason", "绕开", fail=True)
        plan = self.cli("benchmark", "examples/benchmark.json")
        state = self.step("publish", "--stage", "mechanism")
        self.assertEqual(state["benchmark"], plan["id"])
        self.assertTrue(self.cli("assets", "读数")["assets"])
        self.step("take")
        self.cli("benchmark", "examples/benchmark.json", fail=True)
        self.cli("readiness", "examples/readiness.json", fail=True)
        self.assertFalse(self.cli("gaps")["ready"])
        self.cli("run", "examples/spikes.json")
        self.cli("run", "examples/boundary.json")
        self.fill("executor/execution_report.md")
        self.fill("executor/reproduce.md")
        self.step("deliver")
        self.fill("review/research_decision.md")
        self.cli("scope", "examples/scope.json")
        self.cli("decide", "重审", "反例", "停止外推")
        self.step("next", fail=True)
        self.cli("readiness", "examples/readiness.json")
        self.step("next", fail=True)
        self.cli("decide", "重审", "反例", "停止外推")
        self.step("finish", fail=True)
        self.step("finish", "--result", "submission", fail=True)
        self.step("finish", "--result", "empirical", fail=True)
        self.assertEqual(
            self.step("finish", "--result", "mechanism")["result"], "mechanism"
        )
        self.assertIn("机制验证", (self.study / "STATUS.md").read_text())

    def prepare_paper(self, *, repeat=False):
        def sample(name):
            return json.loads((ROOT / "examples" / (name + ".json")).read_bytes())

        def store(name, form):
            file = self.home / (name + ".json")
            file.write_text(json.dumps(form))
            return str(file)

        self.step("start")
        self.cli("import", "examples/papers.jsonl")
        self.cli("route", "--file", "examples/math.json")
        self.cli("card", "examples/card.json")
        plan = sample("benchmark")
        form = sample("scope")
        form["target"] = "local"
        form["runs"].pop("boundary")
        plan["claim"] = form["claim"] = "测试单组"
        for answer in form["checks"].values():
            answer.update(state="yes", reason="测试")
        next(iter(plan["peers"].values())).update(depth="full", relation="direct")
        record = self.cli("benchmark", store("plan", plan))
        self.fill("planner/task.md", "按登记协议执行异常组")
        self.step("publish", "--stage", "paper", "--case", "unknown", fail=True)
        state = self.step("publish", "--stage", "paper", "--case", "outlier")
        self.assertEqual(state["cases"], ["outlier"])
        self.assertEqual(self.step("take")["stage"], "paper")
        self.fill("executor/execution_report.md")
        self.fill("executor/reproduce.md")
        self.assertIn("缺少正式运行", self.step("deliver", fail=True))
        p = sample("spikes")
        p.update(plan["cases"]["outlier"])
        p.update(
            stage="paper",
            case="outlier",
            script=str(ROOT / "examples" / p["script"]),
            data=str(ROOT / "examples" / p["data"]),
        )
        self.cli("run", store("probe", p))
        if repeat:
            self.cli('run', store('repeat', dict(p, id='second', seed=p['seed'] + 1)))
            form['runs']['second'] = form['runs']['spikes']
        self.fill("executor/execution_report.md")
        self.fill("executor/reproduce.md")
        self.step("deliver")
        self.cli("scope", store("form", form))
        self.fill("review/research_decision.md")
        review = sample("readiness")
        review.update(
            stage="paper",
            benchmark=record["id"],
            review_file="review.md",
            response="复查异常条件",
        )
        (self.study / "review.md").write_text("已检查")
        for key, answer in review["checks"].items():
            if key != "model":
                answer.update(state="yes", runs=list(form['runs']), reason="测试")
        return review, store

    def commander_cli(self):
        worker = self.home / 'pi'
        worker.write_bytes((ROOT / 'tests/paper_worker.py').read_bytes())
        worker.chmod(0o700)

        def invoke(*args, short=False, fail=False, action='resume'):
            env = dict(os.environ, AR_HOME=str(self.home), SHORT='1' if short else '',
                       PATH=str(self.home) + os.pathsep + os.environ['PATH'])
            p = subprocess.run([sys.executable, 'commander.py', action, 's', *args],
                               cwd=ROOT, text=True, capture_output=True, env=env, timeout=30)
            self.assertEqual(p.returncode != 0, fail, p.stderr)
            return p.stderr if fail else json.loads(p.stdout)

        return invoke

    def test_adopt_empirical_manuscript(self):
        invoke = self.commander_cli()

        def adopt(fail=False):
            return invoke('--target', 'test', '--max-agents', '6', action='adopt', fail=fail)

        self.assertIn('empirical', adopt(fail=True))
        review, store = self.prepare_paper()
        review.pop('review_file')
        review.pop('response')
        self.cli('readiness', store('review', review))
        self.cli('decide', '继续', '完成', '待修稿')
        self.assertIn('empirical', adopt(fail=True))
        before = self.step('finish', '--result', 'empirical')
        self.assertIn('main.tex', adopt(fail=True))
        manuscript = self.study / 'paper/main.tex'
        manuscript.write_text('LEGACY_MANUSCRIPT')
        source = self.folder / 'review/research_decision.md'
        original = source.read_bytes()
        source.write_text('changed')
        self.assertIn('已变化', adopt(fail=True))
        source.write_bytes(original)
        dest = self.folder.parent / 'round_007'
        folder = self.study / 'commander'
        (self.study / 'paper/main.pdf').symlink_to(manuscript)
        self.assertIn('链接', adopt(fail=True))
        self.assertFalse(dest.exists() or folder.exists())
        (self.study / 'paper/main.pdf').unlink()
        status = self.cli('status')
        self.assertEqual(status['workflow'], before)
        result = adopt()
        self.assertEqual(result['adopted_from'], before)
        self.assertEqual(result['workflow']['round'], 7)
        self.assertEqual(result['workflow']['phase'], 'review')
        self.assertEqual(result['next_agents'], ['director_check'])
        self.assertIsNone(result['last'])
        self.assertFalse((dest / 'executor').exists())
        self.assertEqual((folder / 'original/main.tex').read_bytes(), manuscript.read_bytes())
        self.assertIn('已有 Commander', adopt(fail=True))
        self.assertIsNone(invoke('--advice-only')['last'])
        waiting = invoke('--trust-tools', '--steps', '4')
        self.assertTrue(waiting['figures']['waiting'])
        self.assertEqual(waiting['agents_left'], 0)
        self.assertEqual(self.cli('status')['jobs'], status['jobs'])
        self.assertEqual(source.read_bytes(), original)
        manuscript.write_text('new text')
        self.assertIn('原稿已变化', invoke(fail=True))
        manuscript.write_text('LEGACY_MANUSCRIPT')
        (dest / 'review/research_decision.md').write_text('停止')
        self.cli('decide', '收窄', '停止', '留存')
        source.write_text('changed')
        self.assertIn('已变化', self.step('finish', '--result', 'stopped', number=7, fail=True))
        source.write_bytes(original)
        self.assertEqual(self.step('finish', '--result', 'stopped', number=7)['phase'], 'finished')

    def test_evidence_packet_is_local_complete_and_bound_to_checkpoint(self):
        review, store = self.prepare_paper(repeat=True)
        self.assertTrue(self.cli('readiness', store('review', review))['empirical'])
        folder = self.study / 'commander'
        folder.mkdir()
        state = folder / 'state.json'
        state.write_text(json.dumps(dict(goal='submission', target='test', advisors=False,
                                         limit=2, history=[], paper_team=True)))
        invoke = self.commander_cli()
        db = sqlite3.connect(self.study / 'study.sqlite')
        self.addCleanup(db.close)
        with db:
            db.execute("INSERT INTO jobs VALUES('bad', 'runs', 'failed', ?)",
                       (json.dumps({'error': 'PRIVATE_ERROR'}),))
            db.execute("INSERT INTO jobs VALUES('unrelated', 'calls', 'ok', '{}')")
        report = self.study / 'report.md'
        report.write_text('OLD REPORT')
        claims = self.study / 'claims.md'
        claims.write_text('PRIVATE_CLAIMS')
        before = state.read_bytes()
        packet = invoke(action='evidence')
        self.assertEqual(packet, invoke(action='evidence'))
        self.assertEqual(packet['cases']['outlier']['runs'], ['second', 'spikes'])
        self.assertEqual(packet['runs']['bad'], {'state': 'failed', 'path': 'runs/bad/'})
        self.assertNotIn('unrelated', packet['runs'])
        self.assertNotIn('PRIVATE_ERROR', str(packet))
        self.assertNotIn('PRIVATE_CLAIMS', str(packet))
        self.assertNotIn('script', packet['runs']['second']['protocol'])
        self.assertEqual(packet['runs']['second']['current_case'], 'outlier')
        self.assertEqual(packet['runs']['second']['summary'],
                         json.loads((self.study / 'runs/second/summary.json').read_text()))
        self.assertEqual(before, state.read_bytes())
        self.assertEqual(report.read_text(), 'OLD REPORT')
        self.assertFalse(list(folder.glob('*-evidence.json')))
        self.assertIsNone(invoke('--advice-only')['last'])
        pairs = self.study / 'runs/second/pairs.jsonl'
        backup = self.home / 'outside.jsonl'
        pairs.rename(backup)
        pairs.symlink_to(backup)
        invoke(action='evidence', fail=True)
        pairs.unlink()
        backup.rename(pairs)
        claims.write_text('x' * 180_000)
        self.assertIn('180000', invoke('--trust-tools', fail=True))
        self.assertFalse(invoke()['last'])
        self.assertEqual(report.read_text(), 'OLD REPORT')
        claims.write_text('PRIVATE_CLAIMS')
        result = invoke('--trust-tools', '--steps', '1')
        self.assertEqual(result['last']['tool_names'], 'read')
        self.assertEqual(result['evidence_packet'], result['last']['packet']['path'])
        path = self.study / result['evidence_packet']
        self.assertEqual(json.loads(path.read_text()), packet)
        self.assertEqual(result['agents_left'], 1)
        path.write_text('changed')
        self.assertIn('已交付文件变化', invoke(fail=True))

    def test_director_checkpoint_resume_and_legacy(self):
        review, store = self.prepare_paper()
        review.pop('review_file')
        review.pop('response')
        self.assertTrue(self.cli('readiness', store('review', review))['empirical'])
        folder = self.study / 'commander'
        folder.mkdir()
        path = folder / 'state.json'
        state = dict(goal='submission', target='test', advisors=False, limit=5,
                     history=[], paper_team=True)
        path.write_text(json.dumps(state))
        invoke = self.commander_cli()
        first = invoke('--trust-tools', '--steps', '1')
        self.assertEqual(first['next_agents'], ['director_plan'])
        model_file = folder / first['director_checkpoints']['director_check']
        saved = model_file.read_bytes()
        invoke('--trust-tools', short=True, fail=True)
        (self.study / 'paper/writing.md').write_text('')  # incomplete output from the failed step
        self.assertEqual(invoke()['director_checkpoints'], first['director_checkpoints'])
        self.assertEqual(invoke()['next_agents'], ['director_plan'])
        second = invoke('--trust-tools', '--steps', '1')
        self.assertEqual(second['next_agents'], ['director'])
        self.assertEqual(invoke('--advice-only')['last'], second['last'])
        invoke('--trust-tools', short=True, fail=True)
        self.assertEqual(invoke()['director_checkpoints'], second['director_checkpoints'])
        model_file.write_text('tampered')
        self.assertIn('已交付文件变化', invoke(fail=True))
        model_file.write_bytes(saved)
        final = invoke('--trust-tools')
        self.assertEqual(final['agents_left'], 0)
        self.assertTrue(final['insufficient'])
        self.assertEqual(list(final['director_checkpoints']), list(paper_team.DIRECTORS))
        self.assertEqual(final['next_agents'], ['style', 'evidence', 'figure_scout'])
        writing = self.study / 'paper/writing.md'
        writing.write_text('revised')
        self.assertEqual(invoke()['next_agents'], ['director_plan'])
        self.assertEqual(invoke()['director_checkpoints'], first['director_checkpoints'])
        writing.write_text('WRITING_CARD')
        # A valid single-stage director produced before the upgrade still counts.
        old = final['last']
        old['input'] = paper_team.input_key(paper_team.source_id(self.study.resolve()), {})
        state['history'] = [old]
        path.write_text(json.dumps(state))
        self.assertEqual(invoke()['next_agents'], final['next_agents'])
        self.assertEqual(model_file.read_bytes(), saved)

    def test_paper_team(self):
        review, store = self.prepare_paper()
        folder = self.study / 'commander'
        folder.mkdir()
        state = dict(goal='submission', target='test', advisors=False, limit=20,
                     history=[], paper_team=True)
        (folder / 'state.json').write_text(json.dumps(state))
        invoke = self.commander_cli()
        self.cli('readiness', store('review', review))
        self.cli('decide', '投稿准备', '尝试跳过', '留存')
        self.assertIn('独立全文评审', self.step('finish', '--result', 'submission', fail=True))
        review.pop('review_file')
        review.pop('response')
        self.assertTrue(self.cli('readiness', store('review', review))['empirical'])
        self.assertEqual(invoke('--advice-only')['next_agents'], ['director_check'])
        waiting = invoke('--trust-tools')
        gallery = waiting['figures']['gallery']
        self.assertTrue(waiting['figures']['waiting'])
        self.assertEqual(waiting['workflow']['owner'], 'user')
        page = Path(waiting['figures']['page']).read_text()
        self.assertEqual(page.count('<article '), 10)
        self.assertNotIn('<script>oops', page)
        refs = Path(waiting['figures']['page']).parent
        root = self.study.resolve()
        entry = {'dir': str(refs.relative_to(root))}
        catalog = refs / 'catalog.json'
        raw = catalog.read_bytes()
        catalog.write_text(json.dumps(json.loads(raw)[:-1]))
        with self.assertRaisesRegex(ValueError, '10 张'):
            figures.collect(root, entry)
        catalog.write_bytes(raw)
        original_png = (refs / '01.png').read_bytes()
        (refs / '01.png').write_bytes((refs / '02.png').read_bytes())
        with self.assertRaisesRegex(ValueError, '重复'):
            figures.collect(root, entry)
        self.assertIn('已交付文件变化', invoke(fail=True))
        (refs / '01.png').write_bytes(original_png)
        self.assertEqual(invoke('--trust-tools')['agents_left'], 14)
        for code, ids in [('old', ['2']), (gallery, ['2', '2']), (gallery, ['11']),
                          (gallery, ['1', '2', '3'])]:
            invoke('--gallery', code, *ids, fail=True, action='select-figures')
        invoke('--gallery', gallery, '7', action='select-figures')
        selected = invoke('--gallery', gallery, '7', '2', action='select-figures')
        self.assertEqual(selected['next_agents'], ['figure_brief'])
        self.assertEqual(selected['agents_left'], 14)
        self.assertEqual(invoke('--trust-tools', '--steps', '1')['next_agents'], ['figure_artist'])
        self.assertEqual(invoke('--gallery', gallery, '2', action='select-figures')['next_agents'],
                         ['figure_brief'])
        invoke('--gallery', gallery, '7', '2', action='select-figures')
        invoke('--trust-tools', short=True, fail=True)
        self.assertEqual(invoke()['next_agents'], ['cross_review'])
        self.assertEqual(invoke('--advice-only')['agents_left'], 8)
        result = invoke('--trust-tools', '--steps', '3')
        self.assertEqual(result['next_agents'], ['finalizer'])
        edition = self.study / result['edition']
        self.assertIn('Point by point', (edition / 'response.md').read_text())
        self.assertEqual((edition / 'review.md').read_text().count('RIVAL_OPINION'), 18)
        original = (edition / 'paper.md').read_bytes()
        (edition / 'paper.md').write_text('unreviewed')
        self.assertIn('已交付文件变化', invoke(fail=True))
        (edition / 'paper.md').write_bytes(original)
        (self.study / 'claims.md').write_text('changed')
        self.assertEqual(invoke()['next_agents'], ['director_check'])
        (self.study / 'claims.md').write_text('PRIVATE_CLAIMS')
        final = invoke('--trust-tools')
        self.assertEqual(final['workflow']['result'], 'submission')
        self.assertEqual(final['edition'], result['edition'])
        self.assertTrue(self.cli('status')['readiness']['ready'])
        self.assertIn('BRIEF', (edition / 'figure-brief.md').read_text())
        (edition / 'method.svg').write_text('changed after finish')
        self.assertFalse(self.cli('status')['readiness']['ready'])

    def test_paper_handoff_and_retraction(self):
        review, store = self.prepare_paper()
        self.assertTrue(self.cli("readiness", store("review", review))["ready"])
        self.cli("decide", "投稿准备", "完成核对", "整理")
        self.assertEqual(
            self.step("finish", "--result", "submission")["result"], "submission"
        )
        (self.study / "review.md").write_text("更改后")
        state = self.cli("status")
        self.assertEqual(state["workflow"]["result"], "submission")
        self.assertFalse(state["readiness"]["ready"])
