"""SI-1: an optional second roots read cannot erase an existing refusal."""
import contextlib
import csv
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import quality_upgrade as q


class ArbitraryDiagnosticError(Exception):
    pass


class DiagnosticRootsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.src, self.dst = self.root / 'source', self.root / 'target'
        self.src.mkdir()
        self.dst.mkdir()
        (self.src / 'SP').mkdir()
        (self.src / 'SP' / 'invented S00E01.mkv').write_bytes(b'invented fixture only')
        self.expected_reason = self.plan()[0].reason

    def plan(self):
        return q.plan_upgrade(self.src, self.dst, compute_hashes=False)

    def fault(self, exception, *, first_exception=None):
        native = q.list_series_dirs
        calls = []
        def discover(path):
            if Path(path) == self.src:
                calls.append(str(path))
                if len(calls) == 1 and first_exception is not None:
                    raise first_exception
                if len(calls) == 2:
                    raise exception
            return native(path)
        return patch.object(q, 'list_series_dirs', side_effect=discover), calls

    def assert_refusal(self, items, exception_name, reason=None):
        self.assertEqual(len(items), 1)
        item = items[0]
        self.assertEqual(item.action, 'needs_review')
        self.assertFalse(item.auto_ok)
        self.assertEqual(item.reason, reason or self.expected_reason)
        inventory = item.source_inventory
        self.assertEqual(inventory['stop_reason'], item.reason)
        self.assertEqual(inventory['status'], 'failed')
        self.assertEqual(inventory['scope'], 'library_root')
        self.assertEqual(inventory['source_roots'], [])
        self.assertEqual(inventory['files'], [])
        self.assertEqual(inventory['errors'], [dict(path=str(self.src), stage='source_roots',
            error=exception_name + ': invented diagnostic roots failure')])
        return item

    def test_01_runtime_error_end_to_end_preserves_exact_refusal(self):
        gate, calls = self.fault(RuntimeError('invented diagnostic roots failure'))
        with gate:
            self.assert_refusal(self.plan(), 'RuntimeError')
        self.assertEqual(len(calls), 2)

    def test_02_arbitrary_ordinary_exceptions_are_diagnostic_failures(self):
        for kind in (Exception, ValueError, LookupError, ArbitraryDiagnosticError):
            with self.subTest(kind=kind.__name__):
                gate, calls = self.fault(kind('invented diagnostic roots failure'))
                with gate:
                    self.assert_refusal(self.plan(), kind.__name__)
                self.assertEqual(len(calls), 2)

    def test_03_oserror_existing_control(self):
        gate, _ = self.fault(OSError('invented diagnostic roots failure'))
        with gate:
            self.assert_refusal(self.plan(), 'OSError')

    def test_04_no_fault_existing_control(self):
        item = self.plan()[0]
        self.assertEqual(item.action, 'needs_review')
        self.assertEqual(item.reason, self.expected_reason)
        self.assertEqual(item.source_inventory['status'], 'complete')
        self.assertEqual(item.source_inventory['errors'], [])
        self.assertEqual(item.source_inventory['files'], [])  # SP remains excluded.

    def test_05_genuine_planning_runtime_error_is_not_swallowed(self):
        native = q.list_series_dirs
        error = RuntimeError('genuine first planning read')
        def fail(path):
            if Path(path) == self.src:
                raise error
            return native(path)
        with patch.object(q, 'list_series_dirs', side_effect=fail):
            with self.assertRaises(RuntimeError) as got:
                self.plan()
        self.assertIs(got.exception, error)

    def test_06_genuine_planning_arbitrary_exception_is_not_swallowed(self):
        error = ArbitraryDiagnosticError('genuine planning failure')
        with patch.object(q, '_plan_upgrade_impl', side_effect=error):
            with self.assertRaises(ArbitraryDiagnosticError) as got:
                self.plan()
        self.assertIs(got.exception, error)

    def test_07_keyboard_interrupt_not_caught(self):
        error = KeyboardInterrupt('synthetic interrupt')
        gate, _ = self.fault(error)
        with gate:
            with self.assertRaises(KeyboardInterrupt) as got:
                self.plan()
        self.assertIs(got.exception, error)

    def test_08_system_exit_not_caught(self):
        error = SystemExit(91)
        gate, _ = self.fault(error)
        with gate:
            with self.assertRaises(SystemExit) as got:
                self.plan()
        self.assertIs(got.exception, error)

    def test_09_existing_group_detail_is_not_replaced(self):
        detail = dict(status='incomplete', files=[dict(path='invented known path')], stop_detail={'location': 'target'})
        item = q.UpgradeItem('needs_review', self.src, None, reason='original group stop', source_inventory=detail)
        with patch.object(q, 'list_series_dirs', side_effect=AssertionError('must not rediscover existing detail')):
            returned = q._attach_group_source_inventory([item], self.src)
        self.assertIs(returned[0], item)
        self.assertIs(item.source_inventory, detail)
        self.assertEqual(item.reason, 'original group stop')
        self.assertEqual(item.action, 'needs_review')

    def test_10_diagnostic_fault_does_not_replace_original_planning_io_failure(self):
        gate, _ = self.fault(RuntimeError('invented diagnostic roots failure'),
                             first_exception=OSError('original planning IO failure'))
        reason = '清单扫描失败，未能完整读取来源/目标；本轮不自动操作: original planning IO failure'
        with gate:
            item = self.assert_refusal(self.plan(), 'RuntimeError', reason)
        self.assertTrue(item.source_inventory['original_scan_failed'])

    def test_11_recovery_diagnostic_success_never_marks_original_scan_complete(self):
        folder = self.src / 'invented series'
        folder.mkdir()
        video = folder / 'invented S01E01.mkv'
        video.write_bytes(b'invented fixture only')
        native = q.list_series_dirs
        calls = []
        def fail_once(path):
            if Path(path) == self.src:
                calls.append(1)
                if len(calls) == 1:
                    raise OSError('original planning IO failure')
            return native(path)
        with patch.object(q, 'list_series_dirs', side_effect=fail_once):
            item = self.plan()[0]
        self.assertEqual(item.action, 'needs_review')
        self.assertIn('original planning IO failure', item.reason)
        self.assertEqual(item.source_inventory['status'], 'incomplete')
        self.assertTrue(item.source_inventory['original_scan_failed'])
        self.assertEqual([f['path'] for f in item.source_inventory['files']], [str(video)])

    def test_12_failed_inventory_exported_truthfully_json_csv_markdown(self):
        reports = self.root / 'reports'
        gate, _ = self.fault(RuntimeError('invented diagnostic roots failure'))
        with gate, contextlib.redirect_stdout(io.StringIO()):
            code = q.run_upgrade(str(self.src), str(self.dst), archive=str(reports), dry_run=True)
        self.assertEqual(code, 0)  # A review result, not a successful media action.
        payload = json.loads(next(reports.glob('upgrade_manifest_*.json')).read_text())
        self.assertEqual(payload['counts']['needs_review'], 1)
        self.assertEqual(payload['counts']['add'] + payload['counts']['replace'], 0)
        item = payload['items'][0]
        self.assertEqual(item['reason'], self.expected_reason)
        self.assertEqual(item['source_coverage'], 'failed')
        self.assertEqual(item['source_files'], [])
        self.assertEqual(item['source_inventory']['stop_reason'], self.expected_reason)
        self.assertEqual(item['source_inventory']['errors'][0]['stage'], 'source_roots')
        with next(reports.glob('upgrade_reviews_*.csv')).open(encoding='utf-8-sig', newline='') as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['action'], 'needs_review')
        self.assertEqual(rows[0]['reason'], self.expected_reason)
        self.assertEqual(rows[0]['source_coverage'], 'failed')
        self.assertEqual(json.loads(rows[0]['source_inventory']), item['source_inventory'])
        markdown = next(reports.glob('upgrade_review_*.md')).read_text()
        self.assertIn('覆盖状态: failed', markdown)
        self.assertIn(self.expected_reason, markdown)
        self.assertIn('RuntimeError: invented diagnostic roots failure', markdown)
        self.assertIn('source_roots', markdown)
        self.assertEqual(list(self.dst.iterdir()), [])
        self.assertEqual((self.src / 'SP' / 'invented S00E01.mkv').read_bytes(), b'invented fixture only')

if __name__ == '__main__':
    unittest.main(verbosity=2)
