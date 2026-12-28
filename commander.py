"""CLI for an opt-in, foreground AutoResearch dispatcher."""

import argparse
import json
import sqlite3
import subprocess
import sys

from lab import commander
from lab.core import HOME, check, slug


def positive(text):
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError('必须为正整数')
    return value


def main():
    parser = argparse.ArgumentParser(description='AutoResearch Commander · 前台调度')
    commands = parser.add_subparsers(dest='action', required=True)
    for action in ('start', 'adopt', 'resume', 'pause', 'status', 'report', 'select-figures'):
        p = commands.add_parser(action)
        p.add_argument('id')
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
    if args.action == 'start':
        commander.create(args)
    elif args.action == 'adopt':
        commander.adopt(args)
    base = HOME / slug(args.id)
    folder = base / 'commander'
    check(not base.is_symlink() and not folder.is_symlink() and folder.is_dir(),
          '请指定由 Commander 建立或接管的课题')
    if args.action == 'pause':
        (folder / 'pause').touch()
    elif args.action == 'select-figures':
        commander.select_figures(args, folder)
    elif getattr(args, 'trust_tools', False) or getattr(args, 'advice_only', False):
        commander.run(args, folder)
    elif args.action in ('start', 'resume'):
        print('未授权派发，仅查看状态。确认后用 resume ID --trust-tools。', file=sys.stderr)
    print(json.dumps(commander.summary(args.id, folder, args.action == 'report'),
                     ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, sqlite3.Error, subprocess.SubprocessError, KeyError) as exc:
        sys.exit(f'Commander: {exc}')
