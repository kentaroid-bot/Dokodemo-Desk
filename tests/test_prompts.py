import hashlib
import json
import re
import tempfile
import unittest
from pathlib import Path

from create_workspace import create


class PromptCatalogTests(unittest.TestCase):
    source = Path(__file__).resolve().parents[1] / 'template' / 'prompts'

    def test_catalog_and_published_texts(self):
        groups = json.loads((self.source / 'catalog.json').read_text())['groups']
        self.assertEqual([len(group['items']) for group in groups], [4, 10, 3, 1])
        expected = [prompt['id'] for group in groups for item in group['items']
                    for prompt in item['prompts']]
        self.assertEqual(len(expected), len(set(expected)))
        self.assertCountEqual(expected, [p.stem for p in self.source.glob('*.txt')])
        for key, digest in {
            'open-desk': '9abf4a5d7be71cc4c8a550470b111f6dbd21d1a89cd61df3ac14fddd1ac86a18',
            'team-dispatch': '60856c6e0ca2ed1c8c5f00715640a780bea96b273196b20312eff4a69e8a2122',
        }.items():
            self.assertEqual(hashlib.sha256((self.source / (key + '.txt')).read_bytes()).hexdigest(), digest)
        self.assertEqual((self.source / 'flows.md').read_text().count('```mermaid'), 4)
        links = re.findall(r'\]\(([^)]+\.txt)\)', (self.source / 'README.md').read_text())
        self.assertCountEqual(links, [key + '.txt' for key in expected])

    def test_industries_link_to_the_ordered_team_diagrams(self):
        catalog = json.loads((self.source / 'catalog.json').read_text())
        teams, industries, _, _ = catalog['groups']
        names = {item['id']: item['pattern_name'] for item in teams['items']}
        readme = (self.source / 'README.md').read_text()
        for key, label in names.items():
            self.assertRegex(readme, f'<a id="case-{key}"></a>\n\n\*\*{re.escape(label)}の構造図\*\*\n\n```mermaid')
        links = 0
        for item in industries['items']:
            section = readme.split('### ' + item['title'] + '\n', 1)[1].split('\n### ', 1)[0]
            expected = [(names[key], key) for key in item['patterns']]
            self.assertEqual(re.findall(r'\[([^\]]+)\]\(#case-([\w-]+)\)', section), expected)
            self.assertEqual(len(set(expected)), len(expected))
            links += len(expected)
        self.assertEqual(links, 16)

    def test_blank_and_practice_desks_include_canonical_files(self):
        with tempfile.TemporaryDirectory() as parent:
            for blank in (True, False):
                desk = create(Path(parent) / str(blank), '試用', blank)
                for path in self.source.iterdir():
                    self.assertEqual(path.read_bytes(), (desk / 'prompts' / path.name).read_bytes())
                for path in (desk / 'START.md', desk / 'workspace/agents/workflows/onboarding.md'):
                    target, = re.findall(r'\]\(([^)]+prompts/README.md|prompts/README.md)\)', path.read_text())
                    self.assertEqual((path.parent / target).resolve(), (desk / 'prompts/README.md').resolve())
