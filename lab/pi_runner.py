"""Ephemeral Pi workers. Tool access is a trust decision, not a sandbox."""

import json
import os
import selectors
import subprocess
import sys
import time

from .core import HOME, ROOT, check, now

GPT = 'openai/gpt-6.3-astra'
GEMINI_MODELS = {name: f'google-ai-ultra/gemini-4-{name}' for name in ('neon', 'carbon')}
GEMINI = GEMINI_MODELS['neon']


class Activity:
    """Reduce Pi JSONL to safe progress metadata and the final assistant text."""

    def __init__(self, emit, log_tool_output):
        self.emit = emit
        self.log_tool_output = log_tool_output
        self.started = self.active = time.monotonic()
        self.pid = None
        self.calls = self.chars = 0
        self.answer = ''
        self.stage = 'starting'

    def report(self, event, **details):
        stamp = time.monotonic()
        self.emit(dict(at=now(), pid=self.pid, event=event, stage=self.stage,
                       elapsed_s=int(stamp - self.started), idle_s=int(stamp - self.active),
                       tools=self.calls, text_chars=self.chars, **details))

    def consume(self, line):
        record = json.loads(line)
        kind = record['type']
        self.active = time.monotonic()
        if kind in ('turn_start', 'auto_retry_start'):
            self.answer = ''
            self.stage = 'model' if kind == 'turn_start' else 'retry'
            self.report(kind)
        elif kind == 'message_update':
            update = record.get('assistantMessageEvent', {})
            if update.get('type') == 'text_delta':
                self.chars += len(update['delta'])
        elif kind in ('tool_execution_start', 'tool_execution_end'):
            name = record.get('toolName')
            tool = name if name in ('read', 'write', 'edit', 'bash') else 'other'
            self.answer = ''
            if kind == 'tool_execution_start':
                self.calls += 1
                self.stage = tool
                self.report(kind, tool=tool)
            else:
                self.stage = 'model'
                blocks = record.get('result', {}).get('content', [])
                parts = [b['text'] for b in blocks if b.get('type') == 'text']
                details = dict(output_chars=sum(map(len, parts)), error=bool(record.get('isError')))
                if self.log_tool_output:
                    details['preview'] = ''.join(parts)[:2000]
                self.report(kind, tool=tool, **details)
        elif kind == 'message_end' and record['message']['role'] == 'assistant':
            msg = record['message']
            self.answer = ''
            if msg.get('stopReason') == 'stop':
                self.answer = ''.join(b['text'] for b in msg['content'] if b['type'] == 'text')
                self.report('answer', output_chars=len(self.answer))
        elif kind == 'agent_settled' and record.get('aborted'):
            self.answer = ''


def stream(proc, prompt, activity, timeout, heartbeat, idle_timeout, cancelled):
    pending = memoryview(prompt.encode('utf-8'))
    buffer = bytearray()
    tick = activity.started + heartbeat
    warned = False
    with selectors.DefaultSelector() as selector:
        for pipe in (proc.stdout, proc.stderr, proc.stdin):
            os.set_blocking(pipe.fileno(), False)
            selector.register(pipe, selectors.EVENT_WRITE if pipe is proc.stdin else selectors.EVENT_READ)
        while selector.get_map() or proc.poll() is None:
            stamp = time.monotonic()
            if cancelled():
                raise InterruptedError('调度中断')
            check(stamp - activity.started < timeout, f'进程总超时（{timeout} 秒）')
            idle = stamp - activity.active
            check(not idle_timeout or idle < idle_timeout, f'Pi 无活动超时（{idle_timeout} 秒）')
            if idle >= 300 and not warned:
                activity.report('idle_warning')
                warned = True
            if stamp >= tick:
                activity.report('heartbeat')
                tick = stamp + heartbeat
            for key, _ in selector.select(0.2):
                if key.fileobj is proc.stdin:
                    try:
                        pending = pending[os.write(key.fd, pending[:4096]):]
                    except BrokenPipeError:
                        pending = pending[:0]
                    if not pending:
                        selector.unregister(key.fd)
                        proc.stdin.close()
                    continue
                data = os.read(key.fd, 65536)
                if not data:
                    selector.unregister(key.fd)
                elif key.fileobj is proc.stderr:
                    # The guard writes a single atomic PID line here.
                    if data.strip().isdigit():
                        activity.pid = int(data)
                        activity.report('started')
                else:
                    lines = data.split(b'\n')
                    for chunk in lines[:-1]:
                        buffer.extend(chunk)
                        try:
                            activity.consume(buffer)
                        except (ValueError, KeyError, TypeError, AttributeError) as exc:
                            raise ValueError('Pi JSON 事件格式异常') from exc
                        buffer.clear()
                        warned = False
                    buffer.extend(lines[-1])
    check(proc.returncode == 0, f'Pi 退出码 {proc.returncode}；请检查登录、额度及模型可用性')
    check(not buffer and activity.answer.strip(), 'Pi 没有返回完整的最终回答')
    return activity.answer.strip()


def invoke(model, prompt, tools, timeout, images=(), *, heartbeat=30, idle_timeout=None,
           emit=lambda event: None, cancelled=lambda: False, log_tool_output=False):
    cmd = ['pi', '-p', '--mode', 'json', '--no-session', '--no-extensions', '--no-mcp',
           '--no-context-files', '--no-skills', '--no-prompt-templates', '--no-approve',
           '--model', model, '--thinking', 'high']
    cmd += ['--tools', 'read,write,edit,bash'] if tools else ['--no-tools']
    cmd.extend('@' + str(path) for path in images)
    env = {**os.environ, 'AR_HOME': str(HOME), 'AR_COMMANDER_CHILD': '1'}
    # The separate guard survives even SIGKILL of Commander. Research stays on stdin.
    guard = [sys.executable, '-I', '-S', str(ROOT / 'lab/pi_guard.py'), str(os.getpid())]
    activity = Activity(emit, log_tool_output)
    if cancelled():
        raise InterruptedError('调度中断')
    with subprocess.Popen(guard + cmd, cwd=ROOT, env=env, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          start_new_session=True) as proc:
        try:
            return stream(proc, prompt, activity, timeout, heartbeat, idle_timeout, cancelled)
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait()
