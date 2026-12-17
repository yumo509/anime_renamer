"""F4/F5 follow-up regressions for the user-uploaded candidate; fixtures only."""
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
import anime_renamer as ar
import file_safety as fs


class FollowupSafetyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.src = self.root / '来源 video.mkv'
        self.dst = self.root / '目标 video.mkv'
        self.src.write_bytes(b'OWN')

    def recorder(self, name='journal.jsonl'):
        return ar.FileOpRecorder(False, journal_path=self.root / name)

    def test_source_replaced_at_last_rename_checkpoint_is_not_adopted(self):
        rec = self.recorder()
        def race(phase, op):
            if phase == 'before_rename':
                self.src.rename(self.root / 'preserved_source')
                self.src.write_bytes(b'FOREIGN')
        rec.checkpoint = race
        self.assertFalse(rec.rename(self.src, self.dst, 'video'))
        self.assertFalse(self.dst.exists())
        self.assertEqual(self.src.read_bytes(), b'FOREIGN')

    def test_private_temp_replaced_with_identical_bytes_is_not_published(self):
        rec = self.recorder()
        def race(phase, op):
            if phase == 'before_publish':
                p = Path(op['private_temp'])
                p.rename(self.root / 'preserved_temp')
                p.write_bytes(b'OWN')
        rec.checkpoint = race
        self.assertFalse(rec.copy(self.src, self.dst, 'video'))
        self.assertFalse(self.dst.exists())
        self.assertEqual(next(self.root.glob('.anime_renamer_partial_*')).read_bytes(), b'OWN')

    def test_rollback_does_not_adopt_replacement_between_check_and_reverse(self):
        rec = self.recorder()
        self.assertTrue(rec.copy(self.src, self.dst, 'video'))
        original = fs.SafeRecorder.rename
        def race(reverse, src, dst, kind, **kwargs):
            if kind.startswith('rollback_'):
                self.dst.rename(self.root / 'preserved_owned_copy')
                self.dst.write_bytes(b'OWN')
            return original(reverse, src, dst, kind, **kwargs)
        with patch.object(fs.SafeRecorder, 'rename', race):
            result = ar.rollback_from_ops(rec.ops, False)
        self.assertNotEqual(result[0][1], 'ok')
        self.assertEqual(self.dst.read_bytes(), b'OWN')

    def test_symlink_ancestor_rejected_before_creating_nested_directories(self):
        real = self.root / 'unrelated'
        real.mkdir()
        link = self.root / 'link'
        try:
            link.symlink_to(real, target_is_directory=True)
        except (OSError, NotImplementedError):
            self.skipTest('symlink creation unsupported')
        self.assertFalse(self.recorder().copy(self.src, link / 'nested' / 'file', 'video'))
        self.assertFalse((real / 'nested').exists())

    def test_result_flush_failure_preserves_pending_intent_and_halts(self):
        rec = self.recorder()
        rec.ensure_journal()
        append = rec.journal.append
        def fail_result(event):
            if event.get('event') == 'result':
                raise OSError('simulated result fsync failure')
            append(event)
        with patch.object(rec.journal, 'append', side_effect=fail_result):
            with self.assertRaises(fs.JournalError):
                rec.copy(self.src, self.dst, 'video')
        self.assertEqual(self.dst.read_bytes(), b'OWN')
        self.assertTrue(rec.halted)
        loaded = ar.load_ops_file(rec.journal_path)
        self.assertTrue(any(r.get('recovery_review') for r in loaded))
        self.assertTrue(all(status == 'review' for _, status, _ in ar.rollback_from_ops(loaded, False)))
        with self.assertRaises(fs.JournalError):
            rec.rename(self.src, self.root / 'next', 'video')
        self.assertTrue(self.src.exists())

    def test_frozen_preferred_journal_never_uses_extraction_directory(self):
        extract = self.root / 'extract'
        extract.mkdir()
        state = self.root / 'state'
        with patch.object(sys, 'frozen', True, create=True), patch.object(sys, '_MEIPASS', str(extract), create=True), patch.dict(os.environ, {'XDG_STATE_HOME': str(state), 'LOCALAPPDATA': str(state)}):
            rec = ar.FileOpRecorder(False, journal_path=extract / 'ops.jsonl')
            self.assertTrue(rec.copy(self.src, self.dst, 'video'))
            self.assertTrue(rec.journal_path.is_relative_to(state))
        self.assertEqual(list(extract.iterdir()), [])
        self.assertTrue(rec.journal_path.exists())

    def test_two_concurrent_publishers_have_exactly_one_winner(self):
        other = self.root / 'second_source'
        other.write_bytes(b'SECOND')
        barrier = threading.Barrier(2)
        def run(index, source):
            rec = self.recorder('thread_%s.jsonl' % index)
            rec.checkpoint = lambda phase, op: barrier.wait(timeout=10) if phase == 'before_publish' else None
            return rec.copy(source, self.dst, 'video')
        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(run, 0, self.src), pool.submit(run, 1, other)]
            self.assertEqual(sorted(f.result(timeout=15) for f in futures), [False, True])
        self.assertIn(self.dst.read_bytes(), [b'OWN', b'SECOND'])
        self.assertEqual(self.src.read_bytes(), b'OWN')
        self.assertEqual(other.read_bytes(), b'SECOND')


    def test_unusable_preferred_parent_uses_persistent_fallback(self):
        blocker = self.root / 'not_a_directory'
        blocker.write_bytes(b'UNRELATED')
        state = self.root / 'state'
        with patch.dict(os.environ, {'XDG_STATE_HOME': str(state), 'LOCALAPPDATA': str(state)}):
            rec = ar.FileOpRecorder(False, journal_path=blocker / 'ops.jsonl')
            self.assertTrue(rec.copy(self.src, self.dst, 'video'))
        self.assertEqual(blocker.read_bytes(), b'UNRELATED')
        self.assertTrue(str(rec.journal_path).startswith(str(state)))
        self.assertTrue(rec.journal_path.exists())

    def test_move_completed_but_native_error_is_unknown_and_halts(self):
        for mode in ('copy', 'rename'):
            with self.subTest(mode=mode):
                src = self.root / (mode + '_source')
                dst = self.root / (mode + '_destination')
                src.write_bytes(b'OWN')
                rec = self.recorder(mode + '_journal.jsonl')
                native = fs.rename_noreplace
                def move_then_error(a, b):
                    native(a, b)
                    raise OSError(5, 'simulated uncertain filesystem response')
                with patch.object(fs, 'rename_noreplace', side_effect=move_then_error):
                    with self.assertRaises(fs.JournalError):
                        getattr(rec, mode)(src, dst, 'video')
                self.assertTrue(rec.halted)
                self.assertEqual(dst.read_bytes(), b'OWN')
                records = ar.load_ops_file(rec.journal_path)
                self.assertTrue(any(r.get('recovery_review') for r in records))
                self.assertTrue(all(status == 'review' for _, status, _ in ar.rollback_from_ops(records, False)))

    def test_rmdir_does_not_remove_directory_replaced_during_intent(self):
        directory = self.root / 'empty'
        directory.mkdir()
        rec = self.recorder()
        def swap(phase, operation):
            if phase == 'intent' and operation.get('op') == 'rmdir':
                directory.rename(self.root / 'preserved_directory')
                directory.mkdir()
        rec.checkpoint = swap
        self.assertFalse(rec.rmdir_empty(directory))
        self.assertTrue(directory.exists())
        self.assertTrue((self.root / 'preserved_directory').exists())

    def test_truncated_utf8_journal_is_review_not_partial_replay(self):
        rec = self.recorder()
        self.assertTrue(rec.copy(self.src, self.dst, 'video'))
        with rec.journal_path.open('ab') as stream:
            stream.write(b'{"event":"intent","reason":"\xe4\xb8')
        records = ar.load_ops_file(rec.journal_path)
        before = self.dst.read_bytes()
        self.assertTrue(any(r.get('recovery_review') for r in records))
        self.assertTrue(all(status == 'review' for _, status, _ in ar.rollback_from_ops(records, False)))
        self.assertEqual(self.dst.read_bytes(), before)

    def test_real_upgrade_video_sidecar_crashes_preserve_evidence(self):
        import subprocess
        code = r'''import os,sys
from pathlib import Path
sys.path.insert(0,sys.argv[1]);sys.path.insert(0,str(Path(sys.argv[1])/'tests'))
from test_upgrade_live_safety import LiveSafetyTests
from anime_renamer import FileOpRecorder
import quality_upgrade as q
p=Path(sys.argv[2]);kind,phase=sys.argv[3:5]
t=LiveSafetyTests();t.base=p;t.src=p/'src';t.dst=p/'dst';t.arc=p/'arc';t.src.mkdir();t.dst.mkdir()
s,d=t.pair();t.put(s.with_suffix('.chs.ass'),b'NEW-SUB');t.put(d.with_suffix('.ass'),b'OLD-SUB')
items=t.plan();assert [i.action for i in items]==['replace']
r=FileOpRecorder(False,journal_path=p/'run.jsonl')
def stop(where,op):
 if op.get('kind')==kind and where==phase:os._exit(79)
r.checkpoint=stop
q.execute_plan(items,t.dst,t.arc,r)
raise AssertionError('crash hook never reached')
'''
        cases = [('replaced_video', 'renamed_before_result'),
                 ('replaced_subtitle', 'renamed_before_result'),
                 ('upgrade_video', 'published_before_result'),
                 ('upgrade_subtitle', 'published_before_result')]
        for index, (kind, phase) in enumerate(cases):
            with self.subTest(kind=kind):
                root = self.root / str(index)
                root.mkdir()
                child = subprocess.run([sys.executable, '-c', code, str(Path(ar.__file__).parent), str(root), kind, phase], capture_output=True, timeout=30)
                self.assertEqual(child.returncode, 79, child.stderr)
                records = ar.load_ops_file(root / 'run.jsonl')
                self.assertTrue(any(r.get('recovery_review') for r in records))
                all_bytes = [f.read_bytes() for f in root.rglob('*') if f.is_file()]
                for content in (b'new_video_bytes_123456', b'old_video_bytes_654321', b'NEW-SUB', b'OLD-SUB'):
                    self.assertIn(content, all_bytes)
                before = {str(f.relative_to(root)): f.read_bytes() for f in root.rglob('*') if f.is_file()}
                self.assertTrue(all(status == 'review' for _, status, _ in ar.rollback_from_ops(records, False)))
                after = {str(f.relative_to(root)): f.read_bytes() for f in root.rglob('*') if f.is_file()}
                self.assertEqual(before, after)


if __name__ == '__main__':
    unittest.main()
