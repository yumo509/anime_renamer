# -*- coding: utf-8 -*-
"""F4 Windows 句柄绑定改名与回退路径的合成测试（仅使用临时目录）。"""
import ctypes
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import anime_renamer as ar
import file_safety as fs


class _NoFileIdInfoProxy:
    """让 FileIdInfo 返回 87，用于验证 64 位 BHFI 回退路径。"""

    def __init__(self, real):
        self._real = real

    def GetFileInformationByHandleEx(self, *args):
        ctypes.set_last_error(87)
        return 0

    def __getattr__(self, name):
        return getattr(self._real, name)


class _NoHandleIdentityProxy:
    """让句柄身份查询全部失败，验证绝不回退到路径式改名。"""

    def __init__(self, real):
        self._real = real

    def GetFileInformationByHandle(self, *args):
        ctypes.set_last_error(87)
        return 0

    def GetFileInformationByHandleEx(self, *args):
        ctypes.set_last_error(87)
        return 0

    def __getattr__(self, name):
        return getattr(self._real, name)


@unittest.skipUnless(os.name == 'nt', 'Windows only handle-binding tests')
class HandleBindingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.src = self.root / 'source.mkv'
        self.dst = self.root / 'target.mkv'
        self.src.write_bytes(b'OWN-VIDEO')

    def recorder(self, name='journal.jsonl'):
        return ar.FileOpRecorder(False, journal_path=self.root / name)

    def test_direct_rename_uses_handle_binding_and_never_overwrites(self):
        fs.rename_noreplace(self.src, self.dst)
        self.assertFalse(self.src.exists())
        self.assertEqual(self.dst.read_bytes(), b'OWN-VIDEO')
        other = self.root / 'other.mkv'
        other.write_bytes(b'OTHER')
        with self.assertRaises(fs.NativeRenameRefused) as ctx:
            fs.rename_noreplace(self.dst, other)
        self.assertIn(getattr(ctx.exception, 'winerror', None), {80, 183}, ctx.exception)
        self.assertEqual(self.dst.read_bytes(), b'OWN-VIDEO')
        self.assertEqual(other.read_bytes(), b'OTHER')

    def test_direct_directory_rename(self):
        src = self.root / 'Old Series'
        dst = self.root / 'New Series'
        src.mkdir()
        (src / 'episode.mkv').write_bytes(b'EP')
        fs.rename_noreplace(src, dst)
        self.assertFalse(src.exists())
        self.assertEqual((dst / 'episode.mkv').read_bytes(), b'EP')

    def test_journal_records_native_identity_and_rollback_roundtrip(self):
        rec = self.recorder()
        self.assertTrue(rec.rename(self.src, self.dst, 'video'))
        loaded = ar.load_ops_file(rec.journal_path)
        self.assertEqual(len(loaded), 1)
        row = loaded[0]
        source_native = row.get('source_native_identity')
        dest_native = row.get('dest_native_identity')
        self.assertTrue(fs._valid_native_record(source_native))
        self.assertTrue(fs._same_native_record(source_native, dest_native))
        self.assertIn(source_native['backend'], {'file_id_128', 'bhfi64'})
        self.assertIn(row.get('native_rename_method'), {'FileRenameInfoEx', 'FileRenameInfo'})
        results = ar.rollback_from_ops(loaded, False)
        self.assertTrue(all(status == 'ok' for _, status, _ in results), results)
        self.assertTrue(self.src.exists())
        self.assertFalse(self.dst.exists())
        self.assertEqual(self.src.read_bytes(), b'OWN-VIDEO')

    def test_copy_journal_records_temp_and_dest_native_identity(self):
        rec = self.recorder()
        self.assertTrue(rec.copy(self.src, self.dst, 'video'))
        row = ar.load_ops_file(rec.journal_path)[0]
        temp_native = row.get('temp_native_identity')
        dest_native = row.get('dest_native_identity')
        self.assertTrue(fs._valid_native_record(temp_native))
        self.assertTrue(fs._same_native_record(temp_native, dest_native))
        self.assertIn(row.get('native_rename_method'), {'FileRenameInfoEx', 'FileRenameInfo'})
        results = ar.rollback_from_ops(ar.load_ops_file(rec.journal_path), False)
        self.assertTrue(all(status == 'ok' for _, status, _ in results), results)
        self.assertFalse(self.dst.exists())
        self.assertTrue(self.src.exists())

    def test_directory_rename_rollback_with_native_identity(self):
        src = self.root / 'Old Series'
        dst = self.root / 'New Series'
        src.mkdir()
        (src / 'episode.mkv').write_bytes(b'EP')
        rec = self.recorder()
        self.assertTrue(rec.rename(src, dst, 'folder'))
        row = ar.load_ops_file(rec.journal_path)[0]
        self.assertTrue(row['source_native_identity']['is_dir'])
        self.assertTrue(fs._same_native_record(row['source_native_identity'], row['dest_native_identity']))
        results = ar.rollback_from_ops(ar.load_ops_file(rec.journal_path), False)
        self.assertTrue(all(status == 'ok' for _, status, _ in results), results)
        self.assertTrue((src / 'episode.mkv').exists())
        self.assertFalse(dst.exists())

    def test_bhfi64_fallback_rename_copy_and_rollback(self):
        real = fs._win_kernel32()
        proxy = _NoFileIdInfoProxy(real)
        old = fs._WIN_KERNEL32
        fs._WIN_KERNEL32 = proxy
        try:
            rec = self.recorder()
            self.assertTrue(rec.rename(self.src, self.dst, 'video'))
            row = ar.load_ops_file(rec.journal_path)[0]
            self.assertEqual(row['source_native_identity']['backend'], 'bhfi64')
            self.assertEqual(row['dest_native_identity']['backend'], 'bhfi64')
            self.assertEqual(len(row['source_native_identity']['file_id']), 16)
            self.assertTrue(fs._same_native_record(row['source_native_identity'], row['dest_native_identity']))
            results = ar.rollback_from_ops(ar.load_ops_file(rec.journal_path), False)
            self.assertTrue(all(status == 'ok' for _, status, _ in results), results)
            self.assertTrue(self.src.exists())
            copy_dst = self.root / 'copy.mkv'
            rec2 = self.recorder('copy.jsonl')
            self.assertTrue(rec2.copy(self.src, copy_dst, 'video'))
            row2 = ar.load_ops_file(rec2.journal_path)[0]
            self.assertEqual(row2['temp_native_identity']['backend'], 'bhfi64')
            self.assertEqual(row2['dest_native_identity']['backend'], 'bhfi64')
            results2 = ar.rollback_from_ops(ar.load_ops_file(rec2.journal_path), False)
            self.assertTrue(all(status == 'ok' for _, status, _ in results2), results2)
            self.assertFalse(copy_dst.exists())
        finally:
            fs._WIN_KERNEL32 = old

    def test_handle_identity_unsupported_fails_closed_without_path_rename(self):
        old = fs._WIN_KERNEL32
        fs._WIN_KERNEL32 = _NoHandleIdentityProxy(fs._win_kernel32())
        try:
            rec = self.recorder()
            self.assertFalse(rec.rename(self.src, self.dst, 'video'))
            self.assertFalse(rec.halted)
            self.assertEqual(self.src.read_bytes(), b'OWN-VIDEO')
            self.assertFalse(self.dst.exists())
            with self.assertRaises(fs.NativeRenameRefused):
                fs.rename_noreplace(self.src, self.dst)
            self.assertEqual(self.src.read_bytes(), b'OWN-VIDEO')
            self.assertFalse(self.dst.exists())
            self.assertFalse(any(row.get('ok') for row in rec.ops))
        finally:
            fs._WIN_KERNEL32 = old

    def test_checkpoint_destination_parent_swap_refused(self):
        src = self.root / 'src2' / 'source.mkv'
        dst = self.root / 'dst2' / 'renamed.mkv'
        src.parent.mkdir()
        dst.parent.mkdir()
        src.write_bytes(b'EXPECTED')
        old_parent = self.root / 'dst2_old'
        rec = self.recorder('checkpoint.jsonl')

        def race(phase, operation):
            if phase == 'before_rename' and Path(operation.get('src')) == src:
                dst.parent.rename(old_parent)
                dst.parent.mkdir()

        rec.checkpoint = race
        self.assertFalse(rec.rename(src, dst, 'video'))
        self.assertFalse(rec.halted)
        self.assertEqual(src.read_bytes(), b'EXPECTED')
        self.assertFalse(dst.exists())
        self.assertEqual(list(dst.parent.iterdir()), [])
        self.assertTrue(old_parent.is_dir())

    def test_patched_rename_wrapper_source_swap_is_refused_and_halts(self):
        rec = self.recorder()
        native = fs.rename_noreplace
        preserved = self.root / 'preserved_source.mkv'

        def race(a, b):
            Path(a).rename(preserved)
            Path(a).write_bytes(b'FOREIGN')
            return native(a, b)

        with patch.object(fs, 'rename_noreplace', side_effect=race):
            with self.assertRaises(fs.JournalError):
                rec.rename(self.src, self.dst, 'video')
        self.assertTrue(rec.halted)
        self.assertFalse(self.dst.exists())
        self.assertEqual(self.src.read_bytes(), b'FOREIGN')
        self.assertEqual(preserved.read_bytes(), b'OWN-VIDEO')
        self.assertTrue(any(row.get('recovery_review') for row in ar.load_ops_file(rec.journal_path)))

    def test_patched_rename_wrapper_content_change_same_stamp_is_refused(self):
        rec = self.recorder()
        native = fs.rename_noreplace
        st = self.src.stat()

        def race(a, b):
            Path(a).write_bytes(b'BAD-VIDEO')
            os.utime(a, ns=(st.st_atime_ns, st.st_mtime_ns))
            return native(a, b)

        with patch.object(fs, 'rename_noreplace', side_effect=race):
            with self.assertRaises(fs.JournalError):
                rec.rename(self.src, self.dst, 'video')
        self.assertTrue(rec.halted)
        self.assertFalse(self.dst.exists())
        self.assertEqual(self.src.read_bytes(), b'BAD-VIDEO')

    def test_patched_rename_wrapper_destination_parent_swap_is_refused(self):
        src = self.root / 'src' / 'source.mkv'
        dst = self.root / 'dst' / 'renamed.mkv'
        src.parent.mkdir()
        dst.parent.mkdir()
        src.write_bytes(b'EXPECTED')
        old_parent = self.root / 'dst_old'
        rec = self.recorder()
        native = fs.rename_noreplace

        def race(a, b):
            if Path(a) == src:
                Path(b).parent.rename(old_parent)
                Path(b).parent.mkdir()
            return native(a, b)

        with patch.object(fs, 'rename_noreplace', side_effect=race):
            self.assertFalse(rec.rename(src, dst, 'video'))
        self.assertFalse(rec.halted)
        self.assertEqual(src.read_bytes(), b'EXPECTED')
        self.assertTrue(dst.parent.is_dir())
        self.assertFalse(dst.exists())
        self.assertEqual(list(dst.parent.iterdir()), [])
        self.assertTrue(old_parent.is_dir())

    def test_patched_rename_wrapper_destination_created_is_refused(self):
        rec = self.recorder()
        native = fs.rename_noreplace

        def race(a, b):
            if Path(a) == self.src:
                Path(b).write_bytes(b'CONCURRENT')
            return native(a, b)

        with patch.object(fs, 'rename_noreplace', side_effect=race):
            self.assertFalse(rec.rename(self.src, self.dst, 'video'))
        self.assertFalse(rec.halted)
        self.assertEqual(self.src.read_bytes(), b'OWN-VIDEO')
        self.assertEqual(self.dst.read_bytes(), b'CONCURRENT')

    def test_patched_publish_wrapper_temp_replaced_is_refused_and_halts(self):
        rec = self.recorder()
        native = fs.rename_noreplace
        preserved = self.root / 'preserved_temp'

        def race(a, b):
            p = Path(a)
            if p.name.startswith('.anime_renamer_partial_'):
                p.rename(preserved)
                p.write_bytes(b'OWN-VIDEO')
            return native(a, b)

        with patch.object(fs, 'rename_noreplace', side_effect=race):
            with self.assertRaises(fs.JournalError):
                rec.copy(self.src, self.dst, 'video')
        self.assertTrue(rec.halted)
        self.assertFalse(self.dst.exists())
        self.assertEqual(preserved.read_bytes(), b'OWN-VIDEO')
        self.assertEqual(self.src.read_bytes(), b'OWN-VIDEO')
        partials = list(self.root.glob('.anime_renamer_partial_*'))
        self.assertEqual(len(partials), 1)
        self.assertEqual(partials[0].read_bytes(), b'OWN-VIDEO')

    def test_patched_publish_wrapper_destination_created_is_refused(self):
        rec = self.recorder()
        native = fs.rename_noreplace

        def race(a, b):
            if Path(a).name.startswith('.anime_renamer_partial_'):
                Path(b).write_bytes(b'CONCURRENT')
            return native(a, b)

        with patch.object(fs, 'rename_noreplace', side_effect=race):
            self.assertFalse(rec.copy(self.src, self.dst, 'video'))
        self.assertFalse(rec.halted)
        self.assertEqual(self.src.read_bytes(), b'OWN-VIDEO')
        self.assertEqual(self.dst.read_bytes(), b'CONCURRENT')
        self.assertEqual(len(list(self.root.glob('.anime_renamer_partial_*'))), 1)

    def test_rollback_rejects_tampered_native_identity(self):
        rec = self.recorder()
        self.assertTrue(rec.rename(self.src, self.dst, 'video'))
        records = ar.load_ops_file(rec.journal_path)
        tampered = dict(records[0])
        native = dict(tampered['dest_native_identity'])
        other = 'ff' * (32 if native['backend'] == 'file_id_128' else 16)
        native['file_id'] = other
        tampered['dest_native_identity'] = native
        records[0] = tampered
        results = ar.rollback_from_ops(records, False)
        self.assertTrue(results)
        self.assertNotEqual(results[0][1], 'ok')
        self.assertTrue(self.dst.exists())
        self.assertEqual(self.dst.read_bytes(), b'OWN-VIDEO')
        self.assertFalse(self.src.exists())

    def test_rollback_rejects_malformed_native_identity_as_review(self):
        rec = self.recorder()
        self.assertTrue(rec.rename(self.src, self.dst, 'video'))
        records = ar.load_ops_file(rec.journal_path)
        records[0]['dest_native_identity'] = {'backend': 'broken'}
        results = ar.rollback_from_ops(records, False)
        self.assertEqual(results[0][1], 'review')
        self.assertEqual(self.dst.read_bytes(), b'OWN-VIDEO')
        self.assertFalse(self.src.exists())

    def test_legacy_rollback_without_native_identity_remains_supported(self):
        rec = self.recorder()
        self.assertTrue(rec.rename(self.src, self.dst, 'video'))
        records = ar.load_ops_file(rec.journal_path)
        records[0].pop('dest_native_identity', None)
        records[0].pop('source_native_identity', None)
        results = ar.rollback_from_ops(records, False)
        self.assertTrue(all(status == 'ok' for _, status, _ in results), results)
        self.assertTrue(self.src.exists())
        self.assertFalse(self.dst.exists())


if __name__ == '__main__':
    unittest.main()
