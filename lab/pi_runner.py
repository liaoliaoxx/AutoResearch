"""Ephemeral Pi workers. Tool access is a trust decision, not a sandbox."""

import os
import signal
import subprocess

from .core import HOME, ROOT, check

GPT = 'openai/gpt-6.3-astra'
GEMINI = 'google-ai-ultra/gemini-4-neon'


def invoke(model, prompt, tools, timeout, images=()):
    cmd = ['pi', '-p', '--no-session', '--no-extensions', '--no-mcp',
           '--no-context-files', '--no-skills', '--no-prompt-templates', '--no-approve',
           '--model', model, '--thinking', 'high']
    cmd += ['--tools', 'read,write,edit,bash'] if tools else ['--no-tools']
    cmd.extend('@' + str(path) for path in images)
    env = {**os.environ, 'AR_HOME': str(HOME), 'AR_COMMANDER_CHILD': '1'}
    # Pass research material through stdin, not the process list.
    proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            start_new_session=True, text=True, encoding='utf-8')
    try:
        out, _ = proc.communicate(prompt, timeout=timeout)
    except BaseException:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()
        raise
    check(proc.returncode == 0, f'Pi 退出码 {proc.returncode}；请检查登录、额度及模型可用性')
    check(out.strip(), 'Pi 未返回内容')
    return out.strip()
