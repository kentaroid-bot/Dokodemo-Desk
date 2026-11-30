"""Build the desk's offline AI index from its prompt catalog."""
import json
from pathlib import Path


def render(catalog):
    lines = ['# ' + catalog['title'], '', catalog['lead'], '',
             '[4つのチーム構造図](flows.md) · [目録データ](catalog.json)', '',
             '## 総えもんが案内するとき', '', catalog['ai_guidance'], '']
    for group in catalog['groups']:
        lines.extend(['## ' + group['title'], '', group['description'], ''])
        for item in group['items']:
            lines.extend(['### ' + item['title'], ''])
            if item.get('flow_anchor'):
                lines.extend([f'[このチームの構造図](flows.md#{item["flow_anchor"]})', ''])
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
    (root / 'README.md').write_text(render(catalog), encoding='utf-8')
