#!/usr/bin/env python3
"""Offline Pi stand-in. Never import this file as a test module."""
import json
import os
from pathlib import Path
import subprocess
import sys

base = Path(os.environ['AR_HOME']) / 's'
text = sys.stdin.read()
model = sys.argv[sys.argv.index('--model') + 1]
tools = '--tools' in sys.argv
state = json.loads((base / 'commander/state.json').read_text())
entries = [e for e in state['history'] if e['status'] == 'running']
assert bool(entries)
if '你是 Gemini 写作总编' in text:
    assert tools and model.endswith('neon')
    (base / 'claims.md').write_text('PRIVATE_CLAIMS')
    (base / 'paper/writing.md').write_text('WRITING_CARD')
    (base / 'paper/sources.md').write_text('SOURCES')
    (base / 'report.md').write_text('DATA')
    print('DIRECTOR_ONLY')
elif '根据范文卡' in text:
    assert not tools and model.endswith('neon') and 'WRITING_CARD' in text
    print('STYLE')
elif '整理可复核的主张' in text:
    assert not tools and model.startswith('openai') and 'PRIVATE_CLAIMS' in text
    print('EVIDENCE')
elif '唯一主笔' in text:
    assert not tools and model.endswith('neon') and 'STYLE' in text and 'EVIDENCE' in text
    print('# Example\n## Abstract\nTest\n## Method\n' + 'abc ' * 2200
          + 'FULL_TEXT_END\n<!-- END-MANUSCRIPT -->')
elif '九项都要审' in text:
    assert not tools and 'FULL_TEXT_END' in text and 'PRIVATE_CLAIMS' not in text
    assert 'DIRECTOR_ONLY' not in text and 'RIVAL_OPINION' not in text
    assert ('跨模型反方' in text) == model.startswith('openai')
    assert 'Confusion Time' in text and '拒稿风险' in text
    count = 8 if model.startswith('openai') and os.getenv('SHORT') else 9
    for i in range(1, count + 1):
        print(f'## {i} 评审\nRIVAL_OPINION {model} {i}')
elif '独立核数' in text:
    assert not tools and model.startswith('openai') and 'FULL_TEXT_END' in text
    assert 'PRIVATE_CLAIMS' in text and 'DATA' in text
    print('## 数值核验\nNUMBERS\n## 未核实与冲突\n无')
elif '原稿主笔' in text:
    assert not tools and model.endswith('neon') and 'NUMBERS' in text
    assert text.count('RIVAL_OPINION') == 18
    print('# Revised\n## Abstract\nTest\n## Method\nFULL_TEXT_END\n---RESPONSE---\n'
          'Point by point\n<!-- END-RESPONSE -->')
elif '排版工程师' in text:
    assert tools and model.startswith('openai')
    edition = sorted((base / 'paper').glob('edition-*'))[-1]
    assert edition.name in text and 'Revised' in (edition / 'paper.md').read_text()
    (edition / 'main.tex').write_text(r'\documentclass{article}\begin{document}Example\end{document}')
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
