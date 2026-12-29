#!/usr/bin/env python3
"""Offline Pi stand-in. Never import this file as a test module."""
import io
import json
import os
from pathlib import Path
import subprocess
import struct
import sys
import zlib


def png(color):
    def chunk(tag, data):
        return struct.pack('>I', len(data)) + tag + data + struct.pack('>I', zlib.crc32(tag + data))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1600, 200, 8, 0, 0, 0, 0))
            + chunk(b'IDAT', zlib.compress((b'\0' + bytes([color]) * 1600) * 200))
            + chunk(b'IEND', b''))

assert sys.argv[sys.argv.index('--mode') + 1] == 'json'
sys.stdout = io.StringIO()
base = Path(os.environ['AR_HOME']) / 's'
text = sys.stdin.read()
model = sys.argv[sys.argv.index('--model') + 1]
tools = '--tools' in sys.argv
state = json.loads((base / 'commander/state.json').read_text())
entries = [e for e in state['history'] if e['status'] == 'running']
assert bool(entries)
images = [Path(a[1:]).name for a in sys.argv if a.startswith('@')]
if 'adopted' in state and not tools:
    assert 'LEGACY_MANUSCRIPT' in text
if 'Gemini 图例调研员' in text:
    assert tools and model.endswith('neon')
    directory = base / next(e['dir'] for e in entries if e['role'] == 'figure_scout')
    rows = []
    for i in range(1, 11):
        (directory / f'{i:02}.png').write_bytes(png(i))
        rows.append(dict(venue='test', year=2024, figure=f'Fig {i}', page=i,
                         url=f'https://example.org/{i}', match='<script>oops</script>', borrow='layout'))
    (directory / 'catalog.json').write_text(json.dumps(rows))
    print('Gallery')
elif '图示内容负责人' in text:
    assert not tools and model.endswith('neon') and images == ['07.png', '02.png']
    assert 'SOURCES' in text and 'PRIVATE_CLAIMS' in text
    for label in ('内容与依据', '模块与标注', '连线与图例', '布局与参考', '图注与核验'):
        print(f'## {label}\nBRIEF')
elif '方法图绘制员' in text:
    assert tools and model.startswith('openai') and images == ['07.png', '02.png'] and 'BRIEF' in text
    directory = base / entries[0]['dir']
    (directory / 'method.svg').write_text('<svg xmlns="http://www.w3.org/2000/svg"><text>Test</text></svg>')
    (directory / 'method.png').write_bytes(png(20))
    print('Drawn')
elif '你是 Gemini 写作总编' in text:
    assert model.endswith('neon')
    if '第一步：只做证据核验' in text:
        assert tools and 'ar.py' not in text.split('材料：\n')[0]
        payload = json.loads(text.split('材料：\n', 1)[1].split('\n用户偏好', 1)[0])
        packet = payload['packet']
        assert packet == json.loads((base / entries[0]['packet']['path']).read_text())
        assert 'spikes' in packet['cases']['outlier']['runs']
        assert packet['runs']['spikes']['summary'] == json.loads((base / 'runs/spikes/summary.json').read_text())
        assert '自动生成的证据清单' in (base / 'report.md').read_text()
        permissions = sys.argv[sys.argv.index('--tools') + 1]
        if 'claims' in payload:
            assert permissions == 'read' and payload['claims'] == (base / 'claims.md').read_text()
        else:
            assert permissions == 'read,write'
            (base / 'claims.md').write_text('PRIVATE_CLAIMS')
        if 'adopted' in state:
            assert payload['original_tex'] == 'LEGACY_MANUSCRIPT'
        print('## 证据核验\nCHECKED spikes\n## 反例与缺口\nLIMITS')
    elif '第二步：只做写作规划' in text:
        assert tools
        check_file = next(e['file'] for e in state['history'] if e['role'] == 'director_check')
        assert check_file in text
        (base / 'paper/writing.md').write_text('WRITING_CARD')
        (base / 'paper/sources.md').write_text('SOURCES')
        print('## 写作规划\nOUTLINE\n## 来源与限制\nNOTES')
    else:
        assert not tools and '第三步：只汇总修改清单' in text
        assert all(label in text for label in ('CHECKED', 'OUTLINE', 'WRITING_CARD'))
        print('## 逐节修改清单\nDIRECTOR_ONLY\n## 验收条件与未决问题\nVERIFY')
    if not os.getenv('SHORT'):
        print('<!-- END-DIRECTOR -->')
elif '根据范文卡' in text:
    assert not tools and model.endswith('neon') and 'WRITING_CARD' in text
    print('STYLE')
elif '整理可复核的主张' in text:
    assert not tools and model.startswith('openai') and 'PRIVATE_CLAIMS' in text
    print('EVIDENCE')
elif '唯一主笔' in text:
    assert not tools and model.endswith('neon') and 'STYLE' in text and 'EVIDENCE' in text
    assert images == ['method.png'] and 'BRIEF' in text
    print('# Example\n## Abstract\nTest\n## Method\n![Diagram](method.png)\n' + 'abc ' * 2200
          + 'FULL_TEXT_END\n<!-- END-MANUSCRIPT -->')
elif '九项都要审' in text:
    assert not tools and 'FULL_TEXT_END' in text and 'PRIVATE_CLAIMS' not in text
    assert 'DIRECTOR_ONLY' not in text and 'RIVAL_OPINION' not in text
    assert ('跨模型反方' in text) == model.startswith('openai')
    assert 'Confusion Time' in text and '拒稿风险' in text and images == ['method.png']
    count = 8 if model.startswith('openai') and os.getenv('SHORT') else 9
    for i in range(1, count + 1):
        print(f'## {i} 评审\nRIVAL_OPINION {model} {i}')
elif '独立核数' in text:
    assert not tools and model.startswith('openai') and 'FULL_TEXT_END' in text
    assert 'PRIVATE_CLAIMS' in text and '自动生成的证据清单' in text
    print('## 数值核验\nNUMBERS\n## 未核实与冲突\n无')
elif '原稿主笔' in text:
    assert not tools and model.endswith('neon') and 'NUMBERS' in text
    assert text.count('RIVAL_OPINION') == 18
    print('# Revised\n## Abstract\nTest\n## Method\n![Diagram](method.png)\nFULL_TEXT_END\n---RESPONSE---\n'
          'Point by point\n<!-- END-RESPONSE -->')
elif '排版工程师' in text:
    assert tools and model.startswith('openai')
    edition = sorted((base / 'paper').glob('edition-*'))[-1]
    assert edition.name in text and 'Revised' in (edition / 'paper.md').read_text()
    (edition / 'main.tex').write_text(r'\begin{document}\includegraphics{method.png}\end{document}')
    print('Not compiled')
else:
    assert tools and model.endswith('neon') and '研究负责人' in text
    edition = sorted((base / 'paper').glob('edition-*'))[-1]
    form = json.loads((base.parent / 'review.json').read_text())
    form.update(review_file=f'paper/{edition.name}/review.md', response='逐项回应')
    (base.parent / 'final.json').write_text(json.dumps(form))
    for args in [('readiness', str(base.parent / 'final.json')), ('decide', '投稿准备', '已核对', '留存'),
                 ('collab', 'finish', '6', '--result', 'submission')]:
        subprocess.run([sys.executable, 'ar.py', 's', *args], check=True, stdout=subprocess.DEVNULL)
    print('Finalized')

answer = sys.stdout.getvalue()
sys.stdout = sys.__stdout__
print(json.dumps(dict(type='message_end', message=dict(role='assistant', stopReason='stop',
                                                      content=[dict(type='text', text=answer)]))))
