import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE))
from create_workspace import create, identity


class IdentityTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='desk-identity-test-')
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.root = create(self.base / 'desk', '試験デスク', True)
        self.ws = self.root / 'workspace'

    def test_generated_ids_are_distinct_and_template_has_none(self):
        other = create(self.base / 'other', '練習デスク')
        self.assertNotEqual(identity.read(self.ws)['id'], identity.read(other / 'workspace')['id'])
        self.assertFalse((BASE / 'template/workspace/identity.json').exists())

    def test_init_is_idempotent_and_does_not_rename(self):
        before = (self.ws / 'identity.json').read_bytes()
        identity.init(self.ws, '別名')
        self.assertEqual((self.ws / 'identity.json').read_bytes(), before)

    def test_existing_workspace_can_receive_id_without_touching_other_files(self):
        folder = self.base / 'legacy' / 'workspace'
        folder.mkdir(parents=True)
        notes = folder / 'purpose.md'
        notes.write_text('既存の目的')
        identity.init(folder, '既存の仕事場')
        self.assertEqual(notes.read_text(), '既存の目的')
        self.assertEqual(identity.read(folder)['name'], '既存の仕事場')

    def test_rename_move_and_restore_preserve_id(self):
        before = identity.read(self.ws)
        renamed = identity.update(self.ws, before['id'], name='改名後')
        self.assertEqual(before['id'], renamed['id'])
        self.assertEqual(renamed['lineage'], [])
        moved = self.base / 'moved'
        self.root.rename(moved)
        manage = moved / 'workspace/recovery/manage.py'
        archive, restored = self.base / 'saved.zip', self.base / 'restored'
        subprocess.run([sys.executable, '-B', str(manage), 'backup', str(archive)], check=True, capture_output=True)
        subprocess.run([sys.executable, '-B', str(manage), 'restore', str(archive), '--to', str(restored)], check=True, capture_output=True)
        self.assertEqual(identity.read(restored / 'workspace'), renamed)

    def test_transfer_and_stale_retry(self):
        before = identity.read(self.ws)
        after = identity.update(self.ws, before['id'], relation='transfer', note='試験の移管')
        self.assertNotEqual(after['id'], before['id'])
        self.assertEqual(after['lineage'][0]['id'], before['id'])
        self.assertEqual(after['lineage'][0]['relation'], 'transfer')
        saved = (self.ws / 'identity.json').read_bytes()
        with self.assertRaises(ValueError):
            identity.update(self.ws, before['id'], relation='transfer', note='再送')
        self.assertEqual(saved, (self.ws / 'identity.json').read_bytes())

    def test_fork_changes_copy_only_and_preserves_chain(self):
        original = identity.read(self.ws)
        copied = self.base / 'copy'
        shutil.copytree(self.root, copied)
        child = identity.update(copied / 'workspace', original['id'], name='分岐先', relation='fork', note='独立した仕事場')
        final = identity.update(copied / 'workspace', child['id'], relation='transfer', note='移管先')
        self.assertEqual(identity.read(self.ws), original)
        self.assertEqual([x['id'] for x in final['lineage']], [original['id'], child['id']])

    def test_corrupt_identity_is_not_overwritten(self):
        target = self.ws / 'identity.json'
        for broken in ('not json', '{}', '{"schema_version": 99}'):
            target.write_text(broken)
            with self.assertRaises(ValueError):
                identity.init(self.ws, '再初期化')
            self.assertEqual(target.read_text(), broken)

    def test_lock_prevents_concurrent_mutations(self):
        before = (self.ws / 'identity.json').read_bytes()
        lock = self.ws / '.identity.lock'
        lock.mkdir()
        with self.assertRaises(ValueError):
            identity.init(self.ws, '並行')
        self.assertEqual((self.ws / 'identity.json').read_bytes(), before)
        self.assertTrue(lock.exists())

    def test_symlink_identity_and_workspace_are_rejected(self):
        target = self.ws / 'identity.json'
        stored = self.base / 'outside.json'
        target.rename(stored)
        target.symlink_to(stored)
        with self.assertRaises(ValueError):
            identity.init(self.ws, 'リンク')
        link = self.base / 'workspace-link'
        link.symlink_to(self.ws)
        with self.assertRaises(ValueError):
            identity.read(link)

    def test_cli_rejects_reissue_without_expected_id_and_note(self):
        result = subprocess.run([sys.executable, '-B', str(self.ws / 'identity/manage.py'), 'reissue', '--reason', 'transfer'], capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(identity.read(self.ws)['lineage'], [])


if __name__ == '__main__':
    unittest.main()
