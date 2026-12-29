"""Ephemeral Pi workers. Tool access is a trust decision, not a sandbox."""

import json
import os
import re
import selectors
import subprocess
import sys
import time

from .core import HOME, ROOT, now

GPT = 'openai/gpt-6.3-astra'
GEMINI_MODELS = {name: f'google-ai-ultra/gemini-4-{name}' for name in ('neon', 'carbon')}
GEMINI = GEMINI_MODELS['neon']


# Only return these fixed labels. Raw provider errors can contain prompts, URLs and keys.
ERROR_RULES = (
    ('上下文超限', r'context[_ -](?:length|window|limit|overflow)|too many (?:input )?tokens|'
                  r'prompt (?:is )?too long|input token count.*exceed|上下文超限'),
    ('额度不足', r'insufficient[_ -]quota|quota exceeded|billing limit|余额不足'),
    ('请求限流', r'\b429\b|rate[_ -]?limit|too many requests|resource_exhausted|限流'),
    ('认证或权限错误', r'\b40[13]\b|unauthenticated|unauthorized|permission.denied|invalid.api.key|not logged in|forbidden'),
    ('服务端异常', r'\b50[0-9]\b|overloaded|service.unavailable|internal.server.error|server_error'),
    ('网络或请求超时', r'\b408\b|timed? ?out|econnreset|enotfound|fetch failed|socket hang up|connection reset'),
)


def classify(error):
    text = str(error)[:8192]
    return next((label for label, pattern in ERROR_RULES if re.search(pattern, text, re.I)), None)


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
        self.retries = 0
        self.problem = self.stderr_problem = None
        self.diagnostics = bytearray()

    def report(self, event, **details):
        stamp = time.monotonic()
        self.emit(dict(at=now(), pid=self.pid, event=event, stage=self.stage,
                       elapsed_s=int(stamp - self.started), idle_s=int(stamp - self.active),
                       tools=self.calls, text_chars=self.chars, retries=self.retries, **details))

    def stderr(self, data):
        # Handle fragmented PID and error lines without persisting any raw diagnostics.
        self.diagnostics.extend(data or b'\n')
        *lines, tail = self.diagnostics.split(b'\n')
        self.diagnostics = tail[-8192:]
        for line in lines:
            if self.pid is None and re.fullmatch(rb'AR_PI_PID=\d{1,10}', line):
                self.pid = int(line[10:])
                self.report('started')
            elif line:
                self.stderr_problem = classify(line.decode('utf-8', 'replace')) or self.stderr_problem

    def failure(self, error, fallback=None):
        self.answer = ''
        self.problem = classify(error) or self.problem or fallback
        self.report('diagnostic', reason=self.problem or '模型错误（原因未识别）')

    def consume(self, line):
        record = json.loads(line)
        kind = record['type']
        self.active = time.monotonic()
        if kind == 'turn_start':
            self.answer = ''
            self.stage = 'model'
            self.report(kind)
        elif kind == 'auto_retry_start':
            self.answer = ''
            self.stage = 'retry'
            self.retries += 1
            self.problem = classify(record.get('errorMessage')) or self.problem
            self.report(kind, reason=self.problem or '重试原因未识别')
        elif kind == 'auto_retry_end':
            if record.get('success'):
                self.problem = None
            else:
                self.failure(record.get('finalError'))
        elif kind == 'message_update':
            update = record.get('assistantMessageEvent', {})
            if update.get('type') == 'error':
                error = update.get('error')
                self.failure(error.get('errorMessage') if isinstance(error, dict) else error)
            elif update.get('type') == 'text_delta':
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
                if details['error']:
                    detail = ''.join(parts)[:8192]
                    if tool == 'edit' and re.search(r'oldText|exact text|could not find|not unique', detail, re.I):
                        details['reason'] = '编辑内容未匹配或不唯一'
                    else:
                        details['reason'] = classify(detail) or '工具执行失败'
                if self.log_tool_output:
                    details['preview'] = ''.join(parts)[:2000]
                self.report(kind, tool=tool, **details)
        elif kind == 'message_end' and record['message']['role'] == 'assistant':
            msg = record['message']
            self.answer = ''
            reason = msg.get('stopReason')
            if reason == 'stop':
                self.problem = None
                self.answer = ''.join(b['text'] for b in msg['content'] if b['type'] == 'text')
                self.report('answer', output_chars=len(self.answer))
            elif reason == 'error':
                self.failure(msg.get('errorMessage'))
            elif reason in ('length', 'aborted'):
                self.problem = None
                self.failure(msg.get('errorMessage'), '输出长度超限' if reason == 'length' else '请求被中止')
        elif kind == 'agent_end' and not self.problem:
            messages = record.get('messages', [])
            if messages and messages[-1].get('stopReason') == 'error':
                self.failure(messages[-1].get('errorMessage'))
        elif kind == 'agent_settled' and record.get('aborted'):
            self.failure(None, '请求被中止')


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
            idle = stamp - activity.active
            if stamp - activity.started >= timeout:
                activity.report('failure', reason='进程总超时')
                raise ValueError(f'进程总超时（{timeout} 秒）')
            if idle_timeout and idle >= idle_timeout:
                activity.report('failure', reason='Pi 无活动超时')
                raise ValueError(f'Pi 无活动超时（{idle_timeout} 秒）')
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
                if key.fileobj is proc.stderr:
                    activity.stderr(data)
                elif data:
                    lines = data.split(b'\n')
                    for chunk in lines[:-1]:
                        buffer.extend(chunk)
                        try:
                            activity.consume(buffer)
                        except (ValueError, KeyError, TypeError, AttributeError) as exc:
                            activity.report('failure', reason='Pi JSON 事件格式异常')
                            raise ValueError('Pi JSON 事件格式异常') from exc
                        buffer.clear()
                        warned = False
                    buffer.extend(lines[-1])
    if proc.returncode or buffer or not activity.answer.strip():
        problem = activity.problem or activity.stderr_problem or '未识别原因'
        outcome = f'Pi 退出码 {proc.returncode}' if proc.returncode else 'Pi 没有返回完整的最终回答'
        activity.report('failure', reason=problem, exit_code=proc.returncode)
        raise ValueError(f'{outcome}：{problem}；Pi 内部重试 {activity.retries} 次')
    return activity.answer.strip()


def invoke(model, prompt, tools, timeout, images=(), *, heartbeat=30, idle_timeout=None,
           emit=lambda event: None, cancelled=lambda: False, log_tool_output=False, tool_names=None):
    cmd = ['pi', '-p', '--mode', 'json', '--no-session', '--no-extensions', '--no-mcp',
           '--no-context-files', '--no-skills', '--no-prompt-templates', '--no-approve',
           '--model', model, '--thinking', 'high']
    cmd += ['--tools', tool_names or 'read,write,edit,bash'] if tools else ['--no-tools']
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
