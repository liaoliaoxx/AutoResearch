"""Local, deterministic index of the measurements used for a paper evidence check."""

from contextlib import closing

from . import benchmarks, figures, probe
from .core import Study, check, digest, encode, slug, write

# Never copy command lines, scripts, individual examples, model calls or job errors.
PROTOCOL = ('card', 'dataset', 'model', 'task', 'split', 'baseline', 'change', 'metric',
            'direction', 'min_gain', 'guard', 'max_extra', 'seed')


def build(base, expected, *, adopted=False):
    """Return the packet and matching Markdown in memory. No scripts or models run."""
    study = Study(base.name, readonly=True)
    with closing(study.db):
        study.db.execute('BEGIN')
        state = study.status()
        flow, ready = state['workflow'], state['readiness']
        check(study.dir == base and state == expected, '准备证据包时账本已变化，请重新核对')
        check(flow['phase'] == 'review' and ready['empirical'], '证据包需要有效的论文级实证和 review')
        check(not any(j['state'] == 'started' for j in state['jobs']), '仍有未结算任务')
        plan = benchmarks.active(study)
        seq, review = benchmarks.latest(study, 'readiness')
        report, audited = probe.report_material(study, state)

    check(len(report.encode()) <= 500_000, '自动报告超过论文材料上限，先核查，不派发')
    checks = {key: {k: item[k] for k in ('state', 'reason', 'runs', 'files') if k in item}
              for key, item in review['form']['checks'].items()}
    scope = state['scope']['form']
    cases = {key: dict(runs=sorted(ids), min_pairs=plan['form']['cases'][key]['min_pairs'])
             for key, ids in ready['cases'].items()}
    formal = {jid: key for key, case in cases.items() for jid in case['runs']}
    check(formal.keys() <= audited.keys(), '正式比较缺少已审计运行')
    runs = {}
    for job in sorted(state['jobs'], key=lambda j: j['id']):
        if job['kind'] != 'runs':
            continue
        jid = slug(job['id'])
        row = runs[jid] = dict(state=job['state'], path=f'runs/{jid}/')
        if job['state'] != 'ok':
            continue  # Preserve failures, without inventing measurements.
        protocol, summary, meta = audited[jid]
        row.update(stage=meta.get('stage'), current_case=formal.get(jid),
                   role=scope['runs'].get(jid, {}).get('role'), elapsed_seconds=meta.get('elapsed_seconds'),
                   protocol={k: protocol[k] for k in PROTOCOL if k in protocol},
                   summary=summary, snapshot=digest(encode(meta['hashes']).encode()))

    sources = {'report.md': digest(report.encode())}
    check(not (base / 'report.md').is_symlink(), '报告不能是链接')
    if (base / 'claims.md').exists() or (base / 'claims.md').is_symlink():
        sources['claims.md'] = digest(figures.read_bytes(base, 'claims.md', 500_000))
    if adopted:
        sources['paper/main.tex'] = digest(figures.read_bytes(base, 'paper/main.tex', 500_000))
    packet = dict(version=1, project=base.name, seq=flow['seq'], round=flow['round'],
                  evidence_folder=flow.get('evidence_folder', flow['folder']),
                  benchmark=plan['id'], claim=scope['claim'], limit=scope['limit'],
                  refuted=state['scope'].get('refuted', []), risk=ready['risk'], gaps=ready['gaps'],
                  readiness_seq=seq, checks=checks, cases=cases, runs=runs,
                  sources=sources,
                  guide=('仅 current_case 非空的运行属于当前正式比较，保留全部重复和反例。'
                         '其他成功运行仅作背景、机制或边界线索。非 ok 无有效测量。'
                         '按 path 定位 protocol.json、summary.json、pairs.jsonl、input.jsonl、probe.py。'
                         '成功运行已核对冻结摘要并从原始配对重算，未重跑脚本。n 是配对单位数，'
                         '不是每对内部样本数。gain 已按 direction 校正，正值更好；interval 是探索性'
                         '配对自助 95% 区间。extra 是候选减基线的保护量变化。elapsed_seconds 含启动和输入输出。'
                         'checks 是既有复评记录，不是独立验证；稿件附加实验不自动算作正式证据。'))
    return packet, report


def publish(base, entry, packet, report):
    """Only called after authorization, budget, audit and prompt size checks."""
    name = 'commander/' + entry['file'].split('-')[0] + '-evidence.json'
    path = base / name
    check(not path.exists() and not path.is_symlink(), '证据包已存在，先核查派发历史')
    data = encode(packet) + '\n'
    for source, expected in packet['sources'].items():
        content = report.encode() if source == 'report.md' else figures.read_bytes(base, source, 500_000)
        check(digest(content) == expected, f'派发前材料发生变化：{source}')
    check(('claims.md' in packet['sources']) == (base / 'claims.md').exists(), '派发前主张文件状态变化')
    write(base / 'report.md', report)
    write(path, data)
    entry['packet'] = dict(path=name, sha256=digest(data.encode()), sources=packet['sources'])
    entry['tool_names'] = 'read' if 'claims.md' in packet['sources'] else 'read,write'
