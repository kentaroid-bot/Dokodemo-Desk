"""Build the desk's offline AI index from its prompt catalog."""
import json
import re
from pathlib import Path


def render(catalog, flows):
    patterns = next(g['items'] for g in catalog['groups'] if g['id'] == 'team-patterns')
    names = {item['id']: item['pattern_name'] for item in patterns}
    diagrams = dict(re.findall(r'<a id="([\w-]+)"></a>.*?^(```mermaid\n.*?\n```)', flows, re.M | re.S))
    lines = ['# ' + catalog['title'], '', catalog['lead'], '',
             '[4つのチーム構造図](flows.md) · [目録データ](catalog.json)', '',
             '## 総えもんが案内するとき', '', catalog['ai_guidance'], '']
    for group in catalog['groups']:
        lines.extend(['## ' + group['title'], '', group['description'], ''])
        for item in group['items']:
            lines.extend(['### ' + item['title'], ''])
            if item.get('flow_anchor'):
                anchor = item['flow_anchor']
                lines.extend([f'<a id="case-{anchor}"></a>', '', f'**{names[item["id"]]}の構造図**', '',
                              diagrams[anchor], '', f'[受け渡しと再開の説明](flows.md#{anchor})', ''])
            if 'patterns' in item:
                links = [f'[{names[key]}](#case-{key})' for key in item['patterns']]
                lines.extend(['対応する型　' + ' ／ '.join(links), ''])
            if item.get('diagram'):
                lines.extend([item['diagram'], ''])
            for label, value in item['facts']:
                lines.append(f'- **{label}**　{value}')
            for prompt in item['prompts']:
                lines.append(f'- [{prompt["label"]}]({prompt["id"]}.txt)')
            lines.append('')
    return '\n'.join(lines)


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[1] / 'template' / 'prompts'
    catalog = json.loads((root / 'catalog.json').read_text(encoding='utf-8'))
    (root / 'README.md').write_text(render(catalog, (root / 'flows.md').read_text(encoding='utf-8')), encoding='utf-8')
