"""Rebuild the Pi handoff from current evidence, not previous conversations."""

from contextlib import closing

from .core import Study, check, now, write

MODES = ('interactive', 'supervised', 'autonomous')


def preferences(folder):
    path = folder / 'user_preferences.md'
    check(not path.is_symlink(), '偏好文件不能是链接')
    if not path.is_file():
        return ''
    check(path.stat().st_size <= 6000, '用户偏好超过 6000 字节')
    return path.read_text(encoding='utf-8').strip()


def unsettled(status):
    return [j['id'] for j in status['jobs'] if j['state'] == 'started']


def questions(status, info):
    items = []
    if unsettled(status):
        items.append('核实未结算任务，禁止重发：' + ', '.join(unsettled(status)))
    if info.get('blocked'):
        items.append('交接核验未通过：' + info['blocked'])
    if info.get('running'):
        items.append('代理仍在运行或异常退出；核对进程及产物，勿重复派发。')
        for worker in info.get('live', []):
            p = worker.get('progress')
            if p:
                items.append(f"{worker['role']}（{worker['model']}，PID {p['pid']}）最近记录 {p['at']}："
                             f"{p['stage']}，已用 {p['elapsed_s']} 秒，连续 {p['idle_s']} 秒无事件，"
                             f"调用工具 {p['tools']} 次。日志：commander/{worker['events']}")
    if info.get('paused'):
        items.append('已请求暂停，等待明确恢复。')
    if info.get('figures', {}).get('waiting'):
        items.append('等待用户选择 1–2 张图：' + info['figures']['page'])
    if info.get('insufficient'):
        items.append('下一批名额不足，需另行确认累计上限。')
    failed = info.get('failed_batch', [])
    if failed:
        items.append('先核对最近一批的失败或未交接记录：' + '、'.join(failed))
        for role, detail in info.get('diagnostics', {}).items():
            items.append(f"{role}：{detail['reason']}，Pi 内部重试 {detail['retries']} 次。")
    if status['workflow'].get('phase') == 'finished':
        items.append('课题已结束，不自动重启。')
    return items


def render(name, folder, info, persist=False, *, status=None):
    study = Study(name, readonly=True)
    with closing(study.db):
        if status is None:
            status = study.status()
        decisions = study.events('decision') if persist else []
    flow = status['workflow']
    scope = status['scope']
    ready = status['readiness']
    last = status['last_decision']
    managed = 'agents_left' in info
    stage = flow.get('phase', 'autonomous')
    lines = [f'# {name} · 第 {flow.get("round", 0)} 轮 · {stage}', '', status['topic'],
             f"方向：{scope['state']} · 实证：{ready['state']} · 结题：{flow.get('result') or '未结题'}"]
    if managed:
        lines += [f"目标：{info['target']} / {info['goal']} · 调度：{info['mode']} · 剩余启动名额：{info['agents_left']}",
                  '用户偏好（不含授权）：' + (preferences(folder) or '未设置')]
    elif not info.get('blocked'):
        lines.append('未接入 Commander，仅查看，不自动接管。')
    lines += [f"剩余实验：{status['remaining']['runs']} · 实验 API 额度：{status['remaining']['calls']}",
              '', '## 研究进展', last['choice'] + '：' + last['reason'] if last else '尚无已登记判断。',
              '证据边界：' + scope.get('form', {}).get('limit', '尚未登记'),
              '主要风险：' + (ready.get('risk') or '未登记，不推断投稿质量。')]
    lines.extend('- 反证：' + item for item in scope.get('refuted', [])[:3])
    lines.extend('- 缺口：' + gap for gap in ready['gaps'][:5])
    lines.append('下一项研究建议：' + (last['next'] if last else ready['next']))
    lines += ['', '## 证据位置（课题相对路径）']
    paths = ['brief.md', 'handoff.md', 'story.md', 'claims.md', 'report.md']
    for key in ('folder', 'evidence_folder'):
        if flow.get(key):
            paths.append(flow[key])
    paths.extend('commander/' + name for name in info.get('director_checkpoints', {}).values())
    if info.get('edition'):
        paths.append(info['edition'])
    paths.extend('runs/' + j['id'] for j in status['jobs'][-5:] if j['kind'] == 'runs')
    lines.extend('- ' + item for item in paths if (study.dir / item).exists())
    lines += ['- study.sqlite（决策与运行状态以实时账本为准）']
    if info.get('last_task'):
        lines.append('- tasks/' + info['last_task'] + '（专项意见，不是实验证据）')
    todo = questions(status, info)
    pending = ['## 待处理事项'] + ['- ' + item for item in (todo or ['暂无系统阻塞，派发仍需本次授权。'])]
    if info.get('next_agents'):
        pending.append('下一批：' + '、'.join(info['next_agents']))
    lines += ['', *pending]
    if persist:
        stamp = f'\n\n快照时间：{now()}，仅作索引。\n'
        milestones = ['# 已登记决策（按账本顺序）']
        for i, d in enumerate(decisions, 1):
            milestones.append(f"{i}. {d['choice']} · {d['reason']} → {d['next']} · 运行 {d.get('run') or '—'}")
        for key, content in [('context', lines), ('milestones', milestones), ('pending_questions', pending)]:
            write(folder / (key + '.md'), '\n'.join(content) + stamp)
    return '\n'.join(lines)
