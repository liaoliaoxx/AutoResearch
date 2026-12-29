import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest

from lab.commander import exclusive
from lab.core import ROOT


# Replace only Pi. All transitions and SQLite snapshots go through the real CLI.
WORKER = '''#!/usr/bin/env python3
import json, os, subprocess, sys, time
from pathlib import Path

args = sys.argv
assert os.environ['AR_COMMANDER_CHILD'] == '1'
assert args[args.index('--thinking') + 1] == 'high'
assert '--no-session' in args and '--no-mcp' in args
model = args[args.index('--model') + 1]
assert args[args.index('--mode') + 1] == 'json'

def send(kind, **kwargs):
    print(json.dumps(dict(type=kind, **kwargs), ensure_ascii=False), flush=True)

def answer(value, reason='stop'):
    send('message_end', message=dict(role='assistant', stopReason=reason,
         content=[dict(type='thinking', thinking='NOT_FOR_LOG'), dict(type='text', text=value)]))

text = sys.stdin.read()
assert '教学' not in args
base = Path(os.environ['AR_HOME']) / 'relay'
mode = os.environ.get('FAKE_MODE')
if mode in ('retry-error', 'retry-ok', 'stderr-error', 'length'):
    private = 'NOT_FOR_LOG Bearer secret-token https://private.invalid'
    if mode == 'stderr-error':
        print('503 service unavailable ' + private, file=sys.stderr)
        sys.exit(1)
    if mode == 'length':
        answer(private, 'length')
        sys.exit()
    send('tool_execution_end', toolName='edit', isError=True,
         result=dict(content=[dict(type='text', text='Could not find oldText ' + private)]))
    for _ in range(3):
        send('auto_retry_start', errorMessage='HTTP 429 ' + private)
        send('turn_start')
    if mode == 'retry-ok':
        answer('OK')
        send('auto_retry_end', success=True)
    else:
        send('message_end', message=dict(role='assistant', stopReason='error',
             errorMessage='context_length_exceeded ' + private))
        send('auto_retry_end', success=False, finalError=private)
    sys.exit()
if mode in ('timeout', 'events', 'abort', 'active'):
    send('session', id='NOT_FOR_LOG')
    send('turn_start')
    answer('NOT_FOR_LOG', 'toolUse')
    send('tool_execution_start', toolName='bash', args={'command':'NOT_FOR_LOG'})
    send('tool_execution_end', toolName='bash', result=dict(content=[dict(type='text', text='NOT_FOR_LOG')]))
    if mode == 'abort':
        answer('NOT_FOR_LOG', 'aborted')
        sys.exit()
    if mode == 'timeout':
        time.sleep(15)
    if mode == 'active':
        for _ in range(7):
            send('message_update', assistantMessageEvent=dict(type='text_delta',delta='NOT_FOR_LOG'))
            time.sleep(.25)
    answer('最终回答')
    sys.exit()
if mode == 'fail' and '查重' in text:
    sys.exit(3)
if mode == 'pause':
    (base / 'commander/pause').touch()
if '专项咨询角色' in text:
    assert '--no-tools' in args and '--tools' not in args
    assert 'PRIVATE_CONTEXT' not in text
    if 'paper-reviewer' in text:
        assert 'Confusion Time' in text and 'ONLY_THIS_DRAFT' in text
    if mode == 'fail-gpt' and model.startswith('openai'):
        sys.exit(3)
    answer('independent ' + model)
    sys.exit()
if '--no-tools' in args:
    gemini = 'google-ai-ultra/gemini-4-' + ('carbon' if mode == 'carbon' else 'neon')
    assert model == ('openai/gpt-6.3-astra' if 'GPT统筹' in text else gemini)
    answer('顾问建议')
    sys.exit()
assert '--tools' in args
if mode == 'noop':
    answer('声称完成，但没有交接')
    sys.exit()

def ar(*args):
    return json.loads(subprocess.check_output([sys.executable, 'ar.py', 'relay', *args]))

flow = ar('status')['workflow']
phase = flow['phase']
folder = base / flow['folder']
n = str(flow['round'])
assert model == ('openai/gpt-6.3-astra' if phase in ('ready','executing') else 'google-ai-ultra/gemini-4-neon')
if phase == 'planning':
    if mode == 'pref':
        assert 'PREFERENCE_NOTE' in text and '不是 Pi 主控' in text
    (folder / 'planner/task.md').write_text('教学：核对本地输入。')
    ar('collab', 'publish', n, '--pilot-reason', '教学测试')
elif phase in ('ready', 'executing'):
    if phase == 'ready':
        ar('collab', 'take', n)
        if mode == 'crash': sys.exit(2)
    for item in ('execution_report', 'reproduce'):
        (folder / f'executor/{item}.md').write_text('已完成教学核对，无正式实验。')
    ar('collab', 'deliver', n)
else:
    (folder / 'review/research_decision.md').write_text('仅为教学交接。')
    ar('decide', '收窄', '教学测试', '结束或补证')
    if mode == 'next' and n == '1':
        ar('collab', 'next', n)
    else:
        ar('collab', 'finish', n, '--result', 'stopped')
answer('完成')
'''


class CommanderTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.folder = root / 'relay/commander'
        self.env = dict(os.environ, AR_HOME=str(root), PATH=str(root) + os.pathsep + os.environ['PATH'])
        pi = root / 'pi'
        pi.write_text(WORKER)
        pi.chmod(0o700)

    def cli(self, action, *args, fail=False, mode=''):
        cmd = [sys.executable, 'commander.py', action, 'relay', *args]
        if action == 'start':
            cmd += ['--topic', '教学']
        p = subprocess.run(cmd, env=dict(self.env, FAKE_MODE=mode), cwd=ROOT,
                           text=True, capture_output=True, timeout=30)
        if fail:
            self.assertNotEqual(p.returncode, 0)
            return p.stderr
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout if action == 'brief' else json.loads(p.stdout)

    def resume(self, *args, **kwargs):
        return self.cli('resume', '--trust-tools', *args, **kwargs)

    def test_gemini_override_and_task_token(self):
        self.cli('start', '--advisors')
        self.resume('--gemini', 'carbon', '--steps', '1', mode='carbon')
        entries = self.cli('report')['history']
        self.assertEqual([e['model'].split('/')[-1] for e in entries],
                         ['gpt-6.3-astra', 'gemini-4-carbon', 'gemini-4-carbon'])
        self.assertTrue(self.resume('--steps', '1')['last']['model'].endswith('neon'))
        args = ('--role', 'editor', '--instruction', '核实')
        request = self.cli('task', *args, '--gemini', 'carbon')
        self.assertTrue(request['models'][0].endswith('carbon'))
        self.assertIn('变更', self.cli('task', *args, '--send', request['request'], fail=True))
        self.cli('task', *args, '--gemini', 'carbon', '--send', request['request'])

    def test_redacted_provider_diagnostics(self):
        self.cli('start')
        for mode, reason in [('retry-error', '上下文超限'), ('stderr-error', '服务端异常'),
                             ('length', '输出长度超限')]:
            stderr = self.resume('--steps', '1', mode=mode, fail=True)
            report = self.cli('report')
            last = report['last']
            self.assertIn(reason, last['error'])
            self.assertIn(reason, self.cli('brief'))
            log = (self.folder / last['events']).read_text()
            if mode == 'retry-error':
                self.assertIn('请求限流', log)
                self.assertIn('编辑内容未匹配或不唯一', log)
                self.assertEqual(report['diagnostics'][last['file']]['retries'], 3)
            for secret in ('NOT_FOR_LOG', 'secret-token', 'private.invalid'):
                self.assertNotIn(secret, log + stderr + json.dumps(report))
        ok = self.resume('--steps', '1', mode='retry-ok')
        self.assertFalse(ok['diagnostics'])
        self.assertEqual(ok['last']['status'], 'ok')
        self.assertEqual(ok['agents_left'], 8)

    def test_events_and_idle_timeout(self):
        self.cli('start')
        self.resume('--heartbeat', '1', '--idle-timeout', '1', mode='timeout', fail=True)
        last = self.cli('status')['last']
        self.assertIn('无活动超时', last['error'])
        self.assertEqual(last['status'], 'failed')
        self.resume(mode='abort', fail=True)
        self.assertFalse((self.folder / '0002-commander.md').exists())
        last = self.resume('--steps', '1', '--heartbeat', '1', '--idle-timeout', '1', mode='active')['last']
        self.assertEqual((self.folder / last['file']).read_text().strip(), '最终回答')
        log = self.folder / last['events']
        self.assertEqual(log.stat().st_mode & 0o777, 0o600)
        events = [json.loads(line) for line in log.read_text().splitlines()]
        self.assertIn('heartbeat', [e['event'] for e in events])
        end = next(e for e in events if e['event'] == 'tool_execution_end')
        self.assertEqual((end['tool'], end['output_chars']), ('bash', 11))
        self.assertNotIn('NOT_FOR_LOG', log.read_text() + (self.folder / 'state.json').read_text())

    def test_tool_preview_is_opt_in_and_log_only(self):
        self.cli('start')
        last = self.resume('--steps', '1', '--log-tool-output', mode='events')['last']
        log = (self.folder / last['events']).read_text()
        self.assertIn('"preview": "NOT_FOR_LOG"', log)
        self.assertEqual(log.count('NOT_FOR_LOG'), 1)
        self.assertNotIn('NOT_FOR_LOG', (self.folder / 'state.json').read_text())

    def stop_during_batch(self, force):
        cmd = [sys.executable, 'commander.py', 'resume', 'relay', '--trust-tools', '--heartbeat', '1']
        with subprocess.Popen(cmd, cwd=ROOT, env=dict(self.env, FAKE_MODE='timeout'),
                              stdout=subprocess.PIPE, stderr=subprocess.PIPE) as parent:
            try:
                for _ in range(100):
                    state = json.loads((self.folder / 'state.json').read_text())
                    if state['history'] and all(e.get('progress', {}).get('pid') and
                                                e['progress']['tools'] for e in state['history']):
                        break
                    time.sleep(.05)
                live = self.cli('status')['live']
                self.assertEqual(len(live), 3)
                self.assertIn('调用工具 1 次', self.cli('brief'))
                pids = [e['progress']['pid'] for e in live]
                self.assertTrue(all(pids))
            finally:
                parent.kill() if force else parent.terminate()
                parent.communicate(timeout=5)
        for pid in pids:
            for _ in range(50):
                try:
                    os.kill(pid, 0)
                except ProcessLookupError:
                    break
                time.sleep(.05)
            else:
                self.fail(f'Pi process still alive: {pid}')

    def test_cancel_parallel_batch(self):
        self.cli('start', '--advisors')
        self.stop_during_batch(False)
        state = self.cli('report')
        self.assertFalse(state['running'])
        self.assertEqual(state['agents_left'], 9)
        self.assertEqual([e['status'] for e in state['history']], ['interrupted'] * 3)

    def test_guard_survives_commander_kill(self):
        self.cli('start', '--advisors')
        self.stop_during_batch(True)
        self.assertEqual(len(self.cli('status')['running']), 3)
        self.assertFalse(self.cli('recover', '--checked')['running'])

    def test_private_consultation_does_not_resume_or_edit(self):
        self.cli('start', '--max-agents', '2')
        paused = self.cli('pause')
        root = self.folder.parent
        (root / 'brief.md').write_text('PRIVATE_CONTEXT')
        draft = root / 'paper.md'
        draft.write_text('ONLY_THIS_DRAFT')
        db = (root / 'study.sqlite').read_bytes()
        request = ('--role', 'paper-reviewer', '--model', 'both', '--instruction', '审稿', '--input', 'paper.md')
        preview = self.cli('task', *request)
        self.assertFalse(preview['dispatched'])
        self.assertFalse((root / 'tasks').exists())
        draft.write_text('changed')
        self.assertIn('变更', self.cli('task', *request, '--send', preview['request'], fail=True))
        draft.write_text('ONLY_THIS_DRAFT')
        result = self.cli('task', *request, '--send', preview['request'])
        self.assertEqual([Path(p).read_text().strip() for p in result['results']],
                         ['independent ' + m for m in preview['models']])
        self.assertEqual(result['agents_left'], 0)
        self.assertEqual((root / 'study.sqlite').read_bytes(), db)
        self.assertEqual(draft.read_text(), 'ONLY_THIS_DRAFT')
        current = self.cli('status')
        self.assertEqual(current['workflow'], paused['workflow'])
        self.assertTrue(current['paused'])
        self.assertIn('名额不足', self.cli('task', *request, '--send', preview['request'], fail=True))

    def test_task_scope_and_lock(self):
        self.cli('start')
        root = self.folder.parent
        (root / 'linked.md').symlink_to(root / 'brief.md')
        args = ('--role', 'technical-reviewer', '--instruction', '评估')
        for path in ['linked.md', '../other.md', '/etc/passwd', 'study.sqlite', '.hidden.md']:
            self.cli('task', *args, '--input', path, fail=True)
        request = self.cli('task', *args, '--copies', '3')
        self.assertEqual(len(request['models']), 3)
        with exclusive(self.folder):
            self.assertIn('运行', self.cli('task', *args, '--copies', '3', '--send', request['request'], fail=True))
        self.assertEqual(self.cli('status')['agents_left'], 12)

    def test_consultation_failure_is_preserved(self):
        self.cli('start')
        args = ('--role', 'failure-analyst', '--model', 'both', '--instruction', '分析负结果')
        preview = self.cli('task', *args)
        self.cli('task', *args, '--send', preview['request'], fail=True, mode='fail-gpt')
        state = self.cli('report')
        self.assertEqual(state['agents_left'], 10)
        self.assertEqual([x['status'] for x in state['history']], ['failed', 'ok'])
        self.assertEqual(state['next_agents'], ['commander'])
        self.assertIn('先核对', self.cli('brief'))

    def test_supervision_and_context(self):
        self.cli('start', '--max-agents', '20')
        self.assertIn('未登记', self.cli('brief'))
        self.assertFalse((self.folder / 'context.md').exists())
        self.cli('preferences', '--note', 'PREFERENCE_NOTE', '--mode', 'interactive')
        self.assertEqual(self.resume()['agents_left'], 19)
        self.assertEqual(self.resume(mode='pref')['workflow']['phase'], 'ready')
        result = self.resume('--mode', 'supervised', '--steps', '15', mode='next')
        self.assertEqual(result['workflow']['round'], 2)
        self.assertEqual(result['next_agents'], ['commander'])
        self.assertEqual(result['mode'], 'interactive')
        self.assertEqual(result['applied_mode'], 'supervised')
        brief = self.cli('brief', '--save')
        self.assertIn('PREFERENCE_NOTE', brief)
        self.assertIn('收窄', brief)
        self.assertIn('教学测试', (self.folder / 'milestones.md').read_text())
        self.assertTrue((self.folder / 'pending_questions.md').is_file())
        self.assertEqual(self.resume('--mode', 'autonomous')['workflow']['phase'], 'finished')

    def test_autonomous_runs_across_rounds_and_stops_at_budget(self):
        self.cli('start', '--mode', 'autonomous', '--max-agents', '6')
        result = self.resume('--steps', '20', mode='next')
        self.assertTrue(result['insufficient'])
        self.assertEqual(result['workflow']['round'], 2)
        self.assertEqual(result['next_agents'], ['planner'])

    def test_advice_only_never_launches_writers(self):
        state = self.cli('start', '--advisors', '--advice-only')
        self.assertEqual(state['next_agents'], ['planner'])
        self.assertEqual(state['agents_left'], 9)
        state = self.cli('resume', '--advice-only')
        self.assertEqual(state['agents_left'], 9)
        self.assertEqual(state['workflow']['phase'], 'planning')

    def test_loop(self):
        state = self.cli('start')
        self.assertEqual(state['agents_left'], 12)
        self.assertIsNone(self.cli('resume')['last'])
        self.assertEqual(self.resume(mode='next')['workflow']['round'], 2)
        self.assertEqual(self.resume()['workflow']['result'], 'stopped')
        self.assertEqual(self.resume()['agents_left'], 2)
        self.assertEqual(len(self.cli('report')['history']), 10)

    def test_parallel_retry_and_limit(self):
        self.cli('start', '--advisors', '--max-agents', '4')
        self.resume(mode='fail', fail=True)
        self.assertEqual(self.cli('status')['next_agents'], ['scout'])
        self.assertTrue(self.resume()['insufficient'])
        self.assertEqual(self.resume('--max-agents', '5')['workflow']['phase'], 'ready')

    def test_timeout_and_partial_execution(self):
        self.cli('start')
        self.resume('--timeout', '1', mode='timeout', fail=True)
        self.assertEqual(self.cli('status')['last']['status'], 'failed')
        self.resume(mode='crash', fail=True)
        self.assertEqual(self.cli('status')['workflow']['phase'], 'executing')
        self.assertEqual(self.resume()['workflow']['phase'], 'finished')

    def test_pause_lock_and_false_success(self):
        self.cli('start')
        with exclusive(self.folder):
            self.assertIn('正在运行', self.resume(fail=True))
            self.assertTrue(self.cli('pause')['paused'])
        self.assertTrue(self.resume(mode='pause')['paused'])
        self.assertEqual(self.cli('status')['agents_left'], 11)
        self.assertIn('未完成预期交接', self.resume(mode='noop', fail=True))

    def test_unsettled_job_blocks_before_changing_pause_or_budget(self):
        self.cli('start')
        self.cli('pause')
        db = sqlite3.connect(self.folder.parent / 'study.sqlite')
        self.addCleanup(db.close)
        with db:
            db.execute("INSERT INTO jobs VALUES ('pending01','runs','started','{}')")
        self.assertIn('pending01', self.cli('brief'))
        self.assertIn('未结算', self.resume('--max-agents', '20', fail=True))
        self.assertIn('未结算', self.cli('recover', '--checked', fail=True))
        status = self.cli('status')
        self.assertEqual(status['agents_left'], 12)
        self.assertTrue(status['paused'])

    def test_child_cannot_take_control(self):
        self.cli('start')
        self.env['AR_COMMANDER_CHILD'] = '1'
        self.assertIn('子进程', self.cli('pause', fail=True))
        self.assertIn('子进程', self.resume(fail=True))
        self.assertIn('子进程', self.cli('brief', '--save', fail=True))
        self.assertFalse(self.cli('status')['paused'])

    def test_legacy_read_only_and_local_recovery(self):
        self.cli('start')
        self.folder.rename(self.folder.parent / 'before')
        self.assertIn('未接入', self.cli('brief'))
        self.cli('brief', '--save', fail=True)
        self.assertFalse(self.folder.exists())
        (self.folder.parent / 'before').rename(self.folder)
        path = self.folder / 'state.json'
        state = json.loads(path.read_text())
        state['history'].append(dict(role='commander', seq=2, status='running'))
        path.write_text(json.dumps(state))
        self.cli('recover', fail=True)
        result = self.cli('recover', '--checked')
        self.assertEqual(result['last']['status'], 'interrupted')
        self.assertEqual(result['agents_left'], 11)
        self.assertEqual(result['next_agents'], ['commander'])

    def test_crash_recovery(self):
        self.cli('start')
        file = self.folder / 'state.json'
        state = json.loads(file.read_text())
        state['history'].append(dict(status='running', seq=2, role='commander'))
        file.write_text(json.dumps(state))
        self.assertIn('--recover', self.resume(fail=True))
        self.resume('--recover', '--steps', '1')
        self.assertEqual(self.cli('report')['history'][0]['status'], 'interrupted')
