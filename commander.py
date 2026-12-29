"""CLI for an opt-in, foreground AutoResearch dispatcher."""

import argparse
import json
import os
import sqlite3
import subprocess
import sys

from lab import assignments, briefing, commander, pi_runner
from lab.core import HOME, check, slug


def positive(text):
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError('必须为正整数')
    return value


def main():
    parser = argparse.ArgumentParser(description='AutoResearch Commander · 前台调度')
    commands = parser.add_subparsers(dest='action', required=True)
    for action in ('start', 'adopt', 'resume', 'pause', 'status', 'report', 'select-figures',
                   'brief', 'evidence', 'task', 'preferences', 'recover'):
        p = commands.add_parser(action)
        p.add_argument('id')
        if action in ('start', 'resume', 'task'):
            p.add_argument('--gemini', choices=pi_runner.GEMINI_MODELS, default='neon',
                           help='本次 Gemini 角色使用的模型，默认 neon')
            p.add_argument('--heartbeat', type=positive, default=30, help='进度心跳间隔秒数，默认 30')
            p.add_argument('--idle-timeout', type=positive, help='连续无 Pi 事件多少秒后终止，默认仅提醒')
            p.add_argument('--log-tool-output', action='store_true',
                           help='额外在本地事件日志记录工具文本前 2000 字符，可能含敏感信息')
        if action in ('start', 'adopt', 'resume', 'preferences'):
            p.add_argument('--mode', choices=briefing.MODES,
                           default='supervised' if action in ('start', 'adopt') else None,
                           help='调度节奏，resume 只覆盖本次')
        if action == 'recover':
            p.add_argument('--checked', action='store_true', required=True,
                           help='已核实无残留进程；仅标记中断，不派发或重试')
        if action == 'brief':
            p.add_argument('--save', action='store_true', help='另存交接索引，默认只读')
        if action == 'preferences':
            p.add_argument('--note', help='覆盖课题偏好，不代表授权')
        if action == 'task':
            p.add_argument('--role', required=True, choices=assignments.ROLES)
            p.add_argument('--instruction', required=True, help='专项问题；- 从标准输入读取')
            p.add_argument('--model', choices=['gpt', 'gemini', 'both'])
            p.add_argument('--copies', type=int, choices=[1, 2, 3], default=1)
            p.add_argument('--input', action='append', default=[], help='指定课题相对路径，可重复')
            p.add_argument('--timeout', type=positive, default=900)
            p.add_argument('--send', help='授权外发，必须提供预览返回的 request 值')
        if action == 'adopt':
            p.add_argument('--target', required=True)
            p.add_argument('--goal', choices=['submission'], default='submission')
            p.add_argument('--max-agents', type=positive, default=13)
        if action == 'select-figures':
            p.add_argument('--gallery', required=True, help='当前选图页的图库编号')
            p.add_argument('numbers', nargs='+', type=positive, help='1–2 个图号，第一张为主')
        if action == 'start':
            p.add_argument('--topic', required=True)
            p.add_argument('--target', default='待选择')
            p.add_argument('--goal', choices=['pilot', 'mechanism', 'empirical', 'submission'],
                           default='submission')
            p.add_argument('--advisors', action='store_true', help='并行增加两位只读顾问')
        if action == 'resume':
            p.add_argument('--recover', action='store_true', help='确认已检查残留进程和实验')
        if action in ('start', 'resume'):
            p.add_argument('--max-agents', type=positive, default=12 if action == 'start' else None,
                           help='累计 Pi 启动上限，含失败')
            p.add_argument('--steps', type=positive, default=5, help='本次最多派发批次')
            p.add_argument('--timeout', type=positive, default=900, help='每个 Pi 进程秒数')
            access = p.add_mutually_exclusive_group()
            access.add_argument('--trust-tools', action='store_true',
                                help='授权向模型发送课题资料及本机非沙箱读写、命令执行')
            access.add_argument('--advice-only', action='store_true',
                                help='仅授权发送顾问摘要并启动无工具代理，遇写入阶段停止')
    args = parser.parse_args()
    if os.environ.get('AR_COMMANDER_CHILD') == '1':
        check(args.action in ('status', 'report') or (args.action == 'brief' and not args.save),
              '子进程不能代管 Commander 或嵌套派发')
    if args.action == 'start':
        commander.create(args)
    elif args.action == 'adopt':
        commander.adopt(args)
    base = HOME / slug(args.id)
    folder = base / 'commander'
    check(not base.is_symlink() and not folder.is_symlink(), '课题和 Commander 目录不能是链接')
    if args.action == 'brief':
        print(commander.brief(args.id, folder, args.save))
        return
    check(folder.is_dir(), '请指定由 Commander 建立或接管的课题')
    if args.action == 'evidence':
        print(json.dumps(commander.evidence_preview(args.id, folder), ensure_ascii=False,
                         sort_keys=True, allow_nan=False))
        return
    if args.action == 'task':
        print(json.dumps(commander.task(args, folder), ensure_ascii=False, indent=2))
        return
    applied = None
    if args.action == 'pause':
        (folder / 'pause').touch()
    elif args.action == 'select-figures':
        commander.select_figures(args, folder)
    elif args.action == 'preferences':
        commander.preferences(args, folder)
    elif args.action == 'recover':
        commander.recover(args, folder)
    elif getattr(args, 'trust_tools', False) or getattr(args, 'advice_only', False):
        applied = commander.run(args, folder)
    elif args.action in ('start', 'resume'):
        print('未授权派发，仅查看状态。确认后用 resume ID --trust-tools。', file=sys.stderr)
    result = commander.summary(args.id, folder, args.action == 'report')
    if applied:
        result['applied_mode'] = applied
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError, KeyError) as exc:
        sys.exit(f'Commander: {exc}')
