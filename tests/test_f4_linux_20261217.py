# -*- coding: utf-8 -*-
"""Linux F4 fd 绑定改名/复制/回滚/rmdir 的合成测试（仅使用临时目录）。"""
import errno
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import anime_renamer as ar
import file_safety as fs


@unittest.skipUnless(sys.platform.startswith('linux'), 'Linux fd-binding tests')
class LinuxFdBindingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.src = self.root / 'source.mkv'
        self.dst = self.root / 'target.mkv'
        self.src.write_bytes(b'OWN-VIDEO')

    def recorder(self, name='journal.jsonl'):
        return ar.FileOpRecorder(False, journal_path=self.root / name)

    def test_file_rename_records_method_and_rollback(self):
        rec = self.recorder()
        self.assertTrue(rec.rename(self.src, self.dst, 'video'))
        rows = ar.load_ops_file(rec.journal_path)
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(row.get('native_rename_method'), 'renameat2_noreplace')
        self.assertNotIn('source_native_identity', row)
        self.assertNotIn('dest_native_identity', row)
        self.assertFalse(self.src.exists())
        self.assertEqual(self.dst.read_bytes(), b'OWN-VIDEO')
        results = ar.rollback_from_ops(ar.load_ops_file(rec.journal_path), False)
        self.assertTrue(all(status == 'ok' for _, status, _ in results), results)
        self.assertTrue(self.src.exists())
        self.assertFalse(self.dst.exists())
        self.assertEqual(self.src.read_bytes(), b'OWN-VIDEO')

    def test_directory_rename_and_rollback(self):
        src = self.root / 'Old Series'
        dst = self.root / 'New Series'
        src.mkdir()
        (src / 'episode.mkv').write_bytes(b'EP')
        rec = self.recorder()
        self.assertTrue(rec.rename(src, dst, 'folder'))
        row = ar.load_ops_file(rec.journal_path)[0]
        self.assertEqual(row.get('native_rename_method'), 'renameat2_noreplace')
        self.assertEqual(row['source_identity']['type'], 'dir')
        self.assertFalse(src.exists())
        self.assertEqual((dst / 'episode.mkv').read_bytes(), b'EP')
        results = ar.rollback_from_ops(ar.load_ops_file(rec.journal_path), False)
        self.assertTrue(all(status == 'ok' for _, status, _ in results), results)
        self.assertTrue((src / 'episode.mkv').exists())
        self.assertFalse(dst.exists())

    def test_existing_destination_refused_no_overwrite(self):
        other = self.root / 'other.mkv'
        other.write_bytes(b'OTHER')
        rec = self.recorder()
        self.assertFalse(rec.rename(self.src, other, 'video'))
        self.assertFalse(rec.halted)
        self.assertEqual(self.src.read_bytes(), b'OWN-VIDEO')
        self.assertEqual(other.read_bytes(), b'OTHER')
        with self.assertRaises(fs.NativeRenameRefused):
            fs.rename_noreplace(self.src, other)
        self.assertEqual(self.src.read_bytes(), b'OWN-VIDEO')
        self.assertEqual(other.read_bytes(), b'OTHER')

    def test_unsupported_flags_refused_without_fallback(self):
        for code in (errno.EINVAL, errno.ENOSYS, errno.ENOTSUP):
            with self.subTest(errno=code):
                src = self.root / ('source_%s.mkv' % code)
                dst = self.root / ('target_%s.mkv' % code)
                src.write_bytes(b'OWN-VIDEO')
                rec = ar.FileOpRecorder(False, journal_path=self.root / ('journal_%s.jsonl' % code))
                with patch.object(fs, '_linux_call_renameat2', return_value=(-1, code)):
                    self.assertFalse(rec.rename(src, dst, 'video'))
                    self.assertFalse(rec.halted)
                    self.assertEqual(src.read_bytes(), b'OWN-VIDEO')
                    self.assertFalse(dst.exists())
                    with self.assertRaises(fs.NativeRenameRefused):
                        fs.rename_noreplace(src, dst)
                self.assertEqual(src.read_bytes(), b'OWN-VIDEO')
                self.assertFalse(dst.exists())

    def test_symlink_source_and_parent_refused(self):
        real = self.root / 'real.mkv'
        real.write_bytes(b'REAL')
        link = self.root / 'link.mkv'
        os.symlink(real, link)
        rec = self.recorder('link_src.jsonl')
        self.assertFalse(rec.rename(link, self.dst, 'video'))
        self.assertFalse(rec.halted)
        self.assertTrue(link.is_symlink())
        self.assertEqual(real.read_bytes(), b'REAL')
        self.assertFalse(self.dst.exists())

        real_dir = self.root / 'real_dir'
        real_dir.mkdir()
        (real_dir / 'video.mkv').write_bytes(b'PARENT')
        link_dir = self.root / 'link_dir'
        os.symlink(real_dir, link_dir)
        rec2 = self.recorder('link_parent.jsonl')
        self.assertFalse(rec2.rename(link_dir / 'video.mkv', self.root / 'out.mkv', 'video'))
        self.assertEqual((real_dir / 'video.mkv').read_bytes(), b'PARENT')
        self.assertFalse((self.root / 'out.mkv').exists())

    def test_ancestor_move_after_binding_capture_refused_internal(self):
        src_dir = self.root / 'src_parent'
        dst_dir = self.root / 'dst_parent'
        src_dir.mkdir(); dst_dir.mkdir()
        src = src_dir / 'source.bin'; dst = dst_dir / 'target.bin'
        src.write_bytes(b'OWN-VIDEO')
        token = fs.identity(src, ar.file_sha256)
        binding = fs._linux_capture_binding(src, dst, token)
        moved = self.root / 'src_parent_moved'
        os.rename(src_dir, moved)
        src_dir.mkdir()
        (src_dir / 'source.bin').write_bytes(b'DECOY')
        with self.assertRaises(fs.NativeRenameRefused):
            fs._linux_execute_rename(src, dst, binding)
        self.assertEqual((moved / 'source.bin').read_bytes(), b'OWN-VIDEO')
        self.assertEqual((src_dir / 'source.bin').read_bytes(), b'DECOY')
        self.assertFalse(dst.exists())

    def test_residual_source_basename_swap_halts_and_records_review(self):
        rec = self.recorder()
        real = fs._linux_call_renameat2
        hold = self.root / 'source_original_hold.bin'

        def race(old_fd, old_name, new_fd, new_name):
            if old_name == b'source.mkv':
                os.rename(self.src, hold)
                self.src.write_bytes(b'REPLACEMENT')
            return real(old_fd, old_name, new_fd, new_name)

        with patch.object(fs, '_linux_call_renameat2', side_effect=race):
            with self.assertRaises(fs.JournalError):
                rec.rename(self.src, self.dst, 'video')
        self.assertTrue(rec.halted)
        self.assertEqual(self.dst.read_bytes(), b'REPLACEMENT')
        self.assertEqual(hold.read_bytes(), b'OWN-VIDEO')
        rows = ar.load_ops_file(rec.journal_path)
        self.assertTrue(any(r.get('recovery_review') for r in rows), rows)
        self.assertFalse(any(r.get('ok') for r in rows))

    def test_source_content_change_at_rename_boundary_halts(self):
        rec = self.recorder()
        real = fs._linux_call_renameat2

        def race(old_fd, old_name, new_fd, new_name):
            if old_name == b'source.mkv':
                with open(self.src, 'r+b') as fh:
                    fh.seek(0); fh.write(b'CHANGED-VIDEO'); fh.flush(); os.fsync(fh.fileno())
            return real(old_fd, old_name, new_fd, new_name)

        with patch.object(fs, '_linux_call_renameat2', side_effect=race):
            with self.assertRaises(fs.JournalError):
                rec.rename(self.src, self.dst, 'video')
        self.assertTrue(rec.halted)
        self.assertFalse(self.src.exists())
        self.assertEqual(self.dst.read_bytes(), b'CHANGED-VIDEO')
        rows = ar.load_ops_file(rec.journal_path)
        self.assertTrue(any(r.get('recovery_review') for r in rows), rows)

    def test_ancestor_move_at_rename_boundary_uses_bound_parent_and_halts(self):
        src_dir = self.root / 'src_ancestor'
        dst_dir = self.root / 'dst_ancestor'
        src_dir.mkdir(); dst_dir.mkdir()
        src = src_dir / 'source.bin'; dst = dst_dir / 'target.bin'
        src.write_bytes(b'OWN-VIDEO')
        moved = self.root / 'src_ancestor_moved'
        rec = self.recorder('ancestor_move.jsonl')
        real = fs._linux_call_renameat2
        attacker_move_error = None

        def race(old_fd, old_name, new_fd, new_name):
            nonlocal attacker_move_error
            if old_name == b'source.bin':
                try:
                    os.rename(src_dir, moved)
                except OSError as exc:
                    attacker_move_error = exc
                else:
                    src_dir.mkdir()
                    (src_dir / 'source.bin').write_bytes(b'DECOY')
                return real(old_fd, old_name, new_fd, new_name)
            return real(old_fd, old_name, new_fd, new_name)

        err = None; result = None
        with patch.object(fs, '_linux_call_renameat2', side_effect=race):
            try:
                result = rec.rename(src, dst, 'video')
            except fs.JournalError as exc:
                err = exc
        if attacker_move_error is None:
            # 本地文件系统：祖先在系统调用前被外部移动，持有目录 fd 仍移动原对象；
            # 事后词法路径链检查失败，必须按结果不确定停审。
            self.assertIsNotNone(err)
            self.assertTrue(rec.halted)
            self.assertEqual(dst.read_bytes(), b'OWN-VIDEO')
            self.assertFalse((moved / 'source.bin').exists())
            self.assertEqual((src_dir / 'source.bin').read_bytes(), b'DECOY')
            rows = ar.load_ops_file(rec.journal_path)
            self.assertTrue(any(r.get('recovery_review') for r in rows), rows)
        else:
            # 网络挂载可能拒绝并发移动仍打开的文件/目录；攻击未发生，正常改名为原对象成品。
            self.assertIsNone(err)
            self.assertIs(result, True)
            self.assertFalse(rec.halted)
            self.assertEqual(dst.read_bytes(), b'OWN-VIDEO')
            self.assertFalse((src_dir / 'source.bin').exists())
            self.assertFalse(moved.exists())

    def test_copy_roundtrip_method_and_rollback(self):
        rec = self.recorder('copy.jsonl')
        self.assertTrue(rec.copy(self.src, self.dst, 'video'))
        rows = ar.load_ops_file(rec.journal_path)
        self.assertEqual(rows[0].get('native_rename_method'), 'renameat2_noreplace')
        self.assertNotIn('temp_native_identity', rows[0])
        self.assertNotIn('dest_native_identity', rows[0])
        self.assertEqual(self.dst.read_bytes(), b'OWN-VIDEO')
        self.assertEqual(self.src.read_bytes(), b'OWN-VIDEO')
        results = ar.rollback_from_ops(ar.load_ops_file(rec.journal_path), False)
        self.assertTrue(all(status == 'ok' for _, status, _ in results), results)
        self.assertFalse(self.dst.exists())
        self.assertEqual(self.src.read_bytes(), b'OWN-VIDEO')

    def test_copy_temp_swap_at_publish_halts(self):
        rec = self.recorder('copy_swap.jsonl')
        real = fs._linux_call_renameat2
        hold = self.root / 'temp_hold.bin'

        def race(old_fd, old_name, new_fd, new_name):
            if os.fsdecode(old_name).startswith('.anime_renamer_partial_'):
                temp_path = self.root / os.fsdecode(old_name)
                os.rename(temp_path, hold)
                temp_path.write_bytes(b'FOREIGN-TEMP')
            return real(old_fd, old_name, new_fd, new_name)

        with patch.object(fs, '_linux_call_renameat2', side_effect=race):
            with self.assertRaises(fs.JournalError):
                rec.copy(self.src, self.dst, 'video')
        self.assertTrue(rec.halted)
        self.assertEqual(self.dst.read_bytes(), b'FOREIGN-TEMP')
        self.assertEqual(hold.read_bytes(), b'OWN-VIDEO')
        rows = ar.load_ops_file(rec.journal_path)
        self.assertTrue(any(r.get('recovery_review') for r in rows), rows)

    def test_rmdir_empty_bound_success_and_nonempty_refused(self):
        empty = self.root / 'empty_dir'
        empty.mkdir()
        rec = self.recorder('rmdir.jsonl')
        self.assertTrue(rec.rmdir_empty(empty, 'empty_dir'))
        self.assertFalse(empty.exists())
        rows = ar.load_ops_file(rec.journal_path)
        self.assertTrue(rows and rows[0].get('ok'))

        nonempty = self.root / 'nonempty_dir'
        nonempty.mkdir()
        (nonempty / 'keep.txt').write_bytes(b'KEEP')
        rec2 = self.recorder('rmdir_nonempty.jsonl')
        self.assertFalse(rec2.rmdir_empty(nonempty, 'empty_dir'))
        self.assertFalse(rec2.halted)
        self.assertEqual((nonempty / 'keep.txt').read_bytes(), b'KEEP')

    def test_rmdir_basename_swap_detected_when_attacker_move_allowed(self):
        target = self.root / 'empty_swap'
        hold = self.root / 'empty_swap_hold'
        target.mkdir()
        rec = self.recorder('rmdir_swap.jsonl')
        real = fs.os.rmdir
        attacker_error = None

        def race(path, *args, **kwargs):
            nonlocal attacker_error
            if os.fsdecode(path) == 'empty_swap':
                try:
                    os.rename(target, hold)
                except OSError as exc:
                    attacker_error = exc
                else:
                    target.mkdir()
            return real(path, *args, **kwargs)

        error = None; result = None
        with patch.object(fs.os, 'rmdir', race):
            try:
                result = rec.rmdir_empty(target, 'empty_dir')
            except fs.JournalError as exc:
                error = exc
        if attacker_error is None:
            # 本地文件系统：替换后的空目录被 rmdir 删除，但原目录 fd 仍有链接，必须检测并停审。
            self.assertIsNotNone(error)
            self.assertTrue(rec.halted)
            self.assertTrue(hold.is_dir())
            self.assertFalse(target.exists())
            rows = ar.load_ops_file(rec.journal_path)
            self.assertTrue(any(r.get('recovery_review') for r in rows), rows)
        else:
            # 服务端拒绝并发移动仍打开的目录：攻击未发生，正常 rmdir 完成。
            self.assertIsNone(error)
            self.assertIs(result, True)
            self.assertFalse(rec.halted)
            self.assertFalse(target.exists())
            self.assertFalse(hold.exists())


if __name__ == '__main__':
    unittest.main()
