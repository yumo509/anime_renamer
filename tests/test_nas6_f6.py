"""Synthetic BOX-only F6/F7/F8 regressions; no Windows or user media."""
import ast, errno, os, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import anime_renamer as a
import file_safety as fs
import quality_upgrade as q

def media(root):
    return {str(p.relative_to(root)): p.read_bytes() for p in root.rglob('*') if p.is_file() and p.suffix != '.jsonl' and (not p.name.endswith('.recovery.lock'))}

def renamer(root, dry=False):
    r = a.AnimeRenamer(str(root), dry_run=dry, data_source='bangumi')
    r.search_chinese_name = lambda n: None
    return r

class F6Tests(unittest.TestCase):

    def test_existing_specials_execute_really_renames_in_place(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            folder = root / 'Specials'
            folder.mkdir()
            v = folder / 'OVA 03.mkv'
            v.write_bytes(b'VIDEO')
            v.with_suffix('.chs.ass').write_bytes(b'CHS')
            r = renamer(root)
            r.rename_special_episodes(folder, '测试作品', move_files=False, dest_root=root)
            self.assertFalse(v.exists())
            self.assertEqual((folder / '测试作品 S00E03.mkv').read_bytes(), b'VIDEO')
            self.assertEqual((folder / '测试作品 S00E03.chs.ass').read_bytes(), b'CHS')
            self.assertFalse((root / 'Season 00').exists())

    def test_specials_preview_never_mutates(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            folder = root / 'Specials'
            folder.mkdir()
            (folder / 'OVA 03.mkv').write_bytes(b'V')
            r = renamer(root, True)
            before = media(root)
            r.rename_special_episodes(folder, '测试作品', False, dest_root=root)
            self.assertEqual(media(root), before)
            self.assertTrue(r.recorder.ops)

    def test_whole_specials_folder_and_bundle_rollback_repeat(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            series = root / '测试作品'
            folder = series / 'Specials'
            folder.mkdir(parents=True)
            v = folder / 'OVA 03.mkv'
            v.write_bytes(b'V')
            v.with_suffix('.en.srt').write_bytes(b'S')
            before = media(root)
            r = renamer(root)
            r.process_season_folders(series, '测试作品')
            self.assertTrue((series / 'Season 00' / '测试作品 S00E03.mkv').exists())
            result = a.rollback_from_ops(a.load_ops_file(r.recorder.journal_path), False)
            self.assertTrue(all((status == 'ok' for _, status, _ in result)), result)
            self.assertEqual(media(root), before)
            result = a.rollback_from_ops(a.load_ops_file(r.recorder.journal_path), False)
            self.assertTrue(all((status == 'skip' for _, status, _ in result)), result)

    def test_cleanup_renames_language_sidecars_and_not_documents(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            folder = root / 'Season 01'
            folder.mkdir()
            v = folder / '测试作品 S01E01_2.mkv'
            v.write_bytes(b'V')
            for tag in ('chs.ass', 'zh-Hans.srt', 'en.forced.srt'):
                v.with_suffix('.' + tag).write_bytes(tag.encode())
            (folder / 'notes_2.txt').write_bytes(b'NOTE')
            (folder / 'Area_51.mkv').write_bytes(b'UNRELATED')
            r = renamer(root)
            r.cleanup_duplicate_suffixes()
            self.assertFalse(v.exists())
            self.assertTrue((folder / '测试作品 S01E01.mkv').exists())
            for tag in ('chs.ass', 'zh-Hans.srt', 'en.forced.srt'):
                self.assertTrue((folder / ('测试作品 S01E01.' + tag)).exists())
            self.assertEqual((folder / 'notes_2.txt').read_bytes(), b'NOTE')
            self.assertEqual((folder / 'Area_51.mkv').read_bytes(), b'UNRELATED')

    def test_cleanup_subtitle_collision_preserves_whole_bundle(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            folder = root / 'Season 01'
            folder.mkdir()
            v = folder / '测试作品 S01E01_2.mkv'
            v.write_bytes(b'V')
            v.with_suffix('.chs.ass').write_bytes(b'S')
            (folder / '测试作品 S01E01.chs.ass').write_bytes(b'FOREIGN')
            r = renamer(root)
            before = media(root)
            r.cleanup_duplicate_suffixes()
            self.assertEqual(media(root), before)
            self.assertIn('bundle_collision', ' '.join(r.changes))

    def test_cleanup_case_alias_collision_portable_refusal(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            folder = root / 'Season 01'
            folder.mkdir()
            v = folder / 'Show S01E01_2.mkv'
            v.write_bytes(b'V')
            v.with_suffix('.en.srt').write_bytes(b'S')
            (folder / 'show s01e01.EN.SRT').write_bytes(b'OTHER')
            r = renamer(root)
            before = media(root)
            r.cleanup_duplicate_suffixes()
            self.assertEqual(media(root), before)

    def test_unknown_version_sidecar_is_not_grabbed_or_orphaned(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            v = root / '测试作品 S01E01_2.mkv'
            v.write_bytes(b'V')
            v.with_suffix('.v2.ass').write_bytes(b'VERSION')
            r = renamer(root)
            before = media(root)
            self.assertFalse(r.rename_video_bundle(v, root / '测试作品 S01E01.mkv'))
            self.assertEqual(media(root), before)
            self.assertIn('sidecar_tag_ambiguous', ' '.join(r.changes))

    def test_subtitle_longer_video_owner_is_reviewed(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            v = root / 'Show S01E01.mkv'
            v.write_bytes(b'A')
            (root / 'Show S01E01.en.mkv').write_bytes(b'B')
            (root / 'Show S01E01.en.ass').write_bytes(b'S')
            r = renamer(root)
            before = media(root)
            self.assertFalse(r.rename_video_bundle(v, root / 'New S01E01.mkv'))
            self.assertEqual(media(root), before)

    def test_other_episode_version_and_language_suffixes_not_stolen(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            v = root / 'Show S01E01_2.mkv'
            v.write_bytes(b'V')
            v.with_suffix('.en.srt').write_bytes(b'EN')
            others = ['Show S01E02_2.en.srt', 'Show S01E01_2v2.en.srt', 'Show S01E010_2.en.srt']
            for name in others:
                (root / name).write_bytes(name.encode())
            r = renamer(root)
            self.assertTrue(r.rename_video_bundle(v, root / 'Show S01E01.mkv'))
            for name in others:
                self.assertEqual((root / name).read_bytes(), name.encode())

    def test_definite_sidecar_failure_compensates_with_durable_child(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            v = root / 'Show S01E01_2.mkv'
            v.write_bytes(b'V')
            sub = v.with_suffix('.en.srt')
            sub.write_bytes(b'S')
            r = renamer(root)
            before = media(root)
            native = fs.rename_noreplace

            def fail(src, dst):
                if Path(src) == sub:
                    raise PermissionError(errno.EACCES, 'synthetic definite refusal')
                return native(src, dst)
            with patch.object(fs, 'rename_noreplace', side_effect=fail):
                self.assertFalse(r.rename_video_bundle(v, root / 'Show S01E01.mkv'))
            self.assertEqual(media(root), before)
            loaded = a.load_ops_file(r.recorder.journal_path)
            self.assertFalse(any((x.get('recovery_review') for x in loaded)))
            self.assertTrue(any((x.get('compensated') for x in loaded)))

    def test_unknown_native_failure_halts_without_compensation(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            v = root / 'Show S01E01_2.mkv'
            v.write_bytes(b'V')
            sub = v.with_suffix('.en.srt')
            sub.write_bytes(b'S')
            r = renamer(root)
            native = fs.rename_noreplace

            def fail(src, dst):
                if Path(src) == sub:
                    raise OSError(errno.EIO, 'synthetic unknown')
                return native(src, dst)
            with patch.object(fs, 'rename_noreplace', side_effect=fail), self.assertRaises(a.JournalError):
                r.rename_video_bundle(v, root / 'Show S01E01.mkv')
            self.assertTrue(r.recorder.halted)
            self.assertFalse(v.exists())
            self.assertTrue((root / 'Show S01E01.mkv').exists())
            self.assertTrue(any((x.get('recovery_review') for x in a.load_ops_file(r.recorder.journal_path))))

    def test_bundle_rollback_never_removes_replaced_foreign_subtitle(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            v = root / 'Show S01E01_2.mkv'
            v.write_bytes(b'V')
            v.with_suffix('.en.srt').write_bytes(b'S')
            r = renamer(root)
            self.assertTrue(r.rename_video_bundle(v, root / 'Show S01E01.mkv'))
            foreign = root / 'Show S01E01.en.srt'
            foreign.unlink()
            foreign.write_bytes(b'FOREIGN')
            a.rollback_from_ops(a.load_ops_file(r.recorder.journal_path), False)
            self.assertEqual(foreign.read_bytes(), b'FOREIGN')

    def test_single_sanitizer_and_safe_names_preserved(self):
        module = ast.parse(Path(a.__file__).read_text())
        self.assertEqual(sum((isinstance(x, ast.FunctionDef) and x.name == 'sanitize_filename' for x in module.body)), 1)
        for name in ('测试作品', 'Fate_Zero', 'Show S00E01.mkv', '.hidden', 'COM10', '第一部队'):
            self.assertEqual(a.sanitize_filename(name), name)
        self.assertEqual(a.sanitize_filename('测试:副标题'), '测试_副标题')

    def test_unsafe_sanitizer_inputs_refuse_with_code(self):
        for name in ('', '.', '..', 'CON', 'con.txt', 'CON. ', 'Title.', 'Title ', 'NUL.ass', 'COM1', 'LPT¹.txt', 'CONIN$', 'a\x00b', 'a\nb', '../escape', 'C:\\escape', '\\\\server\\share'):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, 'unsafe_component'):
                a.sanitize_filename(name)

    def test_legacy_component_refusal_no_media_changes(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            folder = root / 'Specials'
            folder.mkdir()
            (folder / 'OVA 03.mkv').write_bytes(b'V')
            r = renamer(root)
            before = media(root)
            r.rename_special_episodes(folder, 'CON', False, dest_root=root)
            self.assertEqual(media(root), before)
            self.assertIn('unsafe_component', ' '.join(r.changes))

    def test_destination_escape_and_symlink_refused(self):
        with tempfile.TemporaryDirectory() as t, tempfile.TemporaryDirectory() as out:
            root = Path(t) / 'allowed'
            root.mkdir()
            v = root / 'Show S01E01.mkv'
            v.write_bytes(b'V')
            r = renamer(root)
            before = media(root)
            self.assertFalse(r.safe_rename(v, root / '..' / 'escaped.mkv', 'file'))
            self.assertEqual(media(root), before)
            (root / 'linked').symlink_to(out, target_is_directory=True)
            self.assertFalse(r.safe_rename(v, root / 'linked' / 'escaped.mkv', 'file'))
            self.assertFalse((Path(out) / 'escaped.mkv').exists())

    def test_upgrade_unsafe_new_series_is_review_not_sanitized_redirect(self):
        if os.name == 'nt': self.skipTest('POSIX-only reserved device directory fixture')
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            src = root / 'src'
            folder = src / 'CON'
            folder.mkdir(parents=True)
            (folder / 'Show S01E01.mkv').write_bytes(b'V')
            dst = root / 'dst'
            dst.mkdir()
            before = media(root)
            items = q.plan_upgrade(src, dst, compute_hashes=False)
            self.assertTrue(items)
            self.assertTrue(all((x.action == 'needs_review' for x in items)))
            self.assertTrue(any(('unsafe_component' in x.reason for x in items)))
            self.assertEqual(media(root), before)

    def test_sanitizer_alias_destination_collision_is_not_merge_permission(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            existing = root / '测试_作品 (2026)'
            existing.mkdir()
            source = root / '[Group] Test'
            source.mkdir()
            (source / 'Show S01E01.mkv').write_bytes(b'V')
            r = renamer(root)
            r.search_chinese_name = lambda n: dict(name='测试:作品', year=2026)
            before = media(root)
            r.process_anime_folder(source)
            self.assertEqual(media(root), before)
            self.assertIn('unsafe_component_collision', ' '.join(r.changes))

    def test_multiepisode_never_bypasses_new_bundle_or_specials(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            v = root / 'Show S00E01-E02_2.mkv'
            v.write_bytes(b'V')
            v.with_suffix('.en.srt').write_bytes(b'S')
            r = renamer(root)
            before = media(root)
            self.assertFalse(r.rename_video_bundle(v, root / 'Show S00E01.mkv'))
            r.rename_special_episodes(root, 'Show', False, dest_root=root)
            self.assertEqual(media(root), before)

    def test_upgrade_ambiguous_sidecar_reviews_only_affected_series(self):
        from upgrade_review import reason_code
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            src = root / 'src'
            bad = src / '作品甲'
            bad.mkdir(parents=True)
            dst = root / 'dst'
            dst.mkdir()
            v = bad / '作品甲 S01E01.mkv'
            v.write_bytes(b'V')
            v.with_suffix('.v2.ass').write_bytes(b'S')
            good = src / '作品乙'
            good.mkdir()
            (good / '作品乙 S01E01.mkv').write_bytes(b'V')
            before = media(root)
            probe = lambda p: q.MediaInfo(ok=True, width=1920, height=1080, duration=24, video_codec='h264')
            items = q.plan_upgrade(src, dst, compute_hashes=False, probe=probe)
            rejected = [i for i in items if i.src_series == bad]
            self.assertTrue(rejected)
            self.assertTrue(all((i.action == 'needs_review' for i in rejected)))
            self.assertEqual(reason_code(rejected[0].action, rejected[0].reason), 'sidecar_tag_ambiguous')
            self.assertTrue(any((i.src_series == good and i.auto_ok for i in items)))
            self.assertEqual(media(root), before)

    def test_shared_sidecar_guard_refuses_codec_and_version_not_language(self):
        for tag in ('v2', 'v02', 'BD', 'WEB', 'ABC'):
            with self.subTest(tag=tag), tempfile.TemporaryDirectory() as t:
                root = Path(t)
                v = root / 'Show S01E01.mkv'
                v.write_bytes(b'V')
                v.with_suffix('.' + tag + '.ass').write_bytes(b'S')
                before = media(root)
                with self.assertRaisesRegex(a.UnsafeComponentError, 'sidecar_tag_ambiguous'):
                    q.sidecar_subtitles(v)
                self.assertEqual(media(root), before)

    def test_upgrade_declared_foreign_subtitle_rejected_before_mutation(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            v = root / 'Show S01E01.mkv'
            v.write_bytes(b'V')
            foreign = root / 'Show S01E02.en.srt'
            foreign.write_bytes(b'OTHER')
            item = q.UpgradeItem('add', root, root, src_video=v, src_subs=[foreign])
            before = media(root)
            with self.assertRaisesRegex(OSError, 'sidecar_owner_ambiguous'):
                q._validate_plan_item(item)
            self.assertEqual(media(root), before)

    def test_standalone_subtitle_helper_compensates_definite_partial_failure(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            v = root / 'Show S01E01.mkv'
            v.write_bytes(b'V')
            v.with_suffix('.en.srt').write_bytes(b'EN')
            sub = v.with_suffix('.ja.srt')
            sub.write_bytes(b'JA')
            r = renamer(root)
            native = fs.rename_noreplace
            before = media(root)

            def fail(src, dst):
                if Path(src) == sub:
                    raise PermissionError(errno.EACCES, 'synthetic refusal')
                return native(src, dst)
            with patch.object(fs, 'rename_noreplace', side_effect=fail):
                self.assertFalse(a.rename_matching_subtitles(v, root / 'New S01E01.mkv', recorder=r.recorder))
            self.assertEqual(media(root), before)
            self.assertTrue(any((o.get('compensated') for o in a.load_ops_file(r.recorder.journal_path))))

    def test_standalone_dry_request_cannot_mutate_execute_recorder(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            v = root / 'Show S01E01.mkv'
            v.write_bytes(b'V')
            v.with_suffix('.en.srt').write_bytes(b'EN')
            r = renamer(root)
            before = media(root)
            with self.assertRaises(a.JournalError):
                a.rename_matching_subtitles(v, root / 'New S01E01.mkv', True, r.recorder)
            self.assertEqual(media(root), before)

    def test_bundle_incomplete_compensation_amendment_blocks_session_restart(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            v = root / 'Show S01E01_2.mkv'
            v.write_bytes(b'V')
            sub = v.with_suffix('.en.srt')
            sub.write_bytes(b'S')
            r = renamer(root)
            native = fs.rename_noreplace

            def fail(src, dst):
                if Path(src) == sub:
                    raise PermissionError(errno.EACCES, 'synthetic refusal')
                return native(src, dst)
            with patch.object(fs, 'rename_noreplace', side_effect=fail), patch.object(r.recorder, 'amend', side_effect=a.JournalError('synthetic WAL failure')), self.assertRaises(a.JournalError):
                r.rename_video_bundle(v, root / 'Show S01E01.mkv')
            self.assertTrue(r.recorder.halted)
            loaded = a.load_ops_file(r.recorder.journal_path)
            self.assertTrue(any((x.get('recovery_review') for x in loaded)))
            before = media(root)
            a.rollback_from_ops(loaded, False)
            self.assertEqual(media(root), before)

    def test_cleanup_dry_run_and_repeat_rollback(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            folder = root / 'Season 01'
            folder.mkdir()
            v = folder / 'Show S01E01_3.mkv'
            v.write_bytes(b'V')
            v.with_suffix('.chs&jpn.ass').write_bytes(b'S')
            before = media(root)
            dry = renamer(root, True)
            import contextlib, io
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                dry.cleanup_duplicate_suffixes()
            self.assertIn('[字幕同步]', output.getvalue())
            self.assertIn('.chs&jpn.ass', output.getvalue())
            self.assertEqual(media(root), before)
            r = renamer(root)
            r.cleanup_duplicate_suffixes()
            self.assertFalse(v.exists())
            results = a.rollback_from_ops(a.load_ops_file(r.recorder.journal_path), False)
            self.assertTrue(all((status == 'ok' for _, status, _ in results)), results)
            self.assertEqual(media(root), before)
            results = a.rollback_from_ops(a.load_ops_file(r.recorder.journal_path), False)
            self.assertTrue(all((status == 'skip' for _, status, _ in results)), results)

    def test_safe_folder_rename_case_alias_refused(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            src = root / 'source'
            src.mkdir()
            (src / 'Show S01E01.mkv').write_bytes(b'V')
            (root / 'Target').mkdir()
            r = renamer(root)
            before = media(root)
            self.assertFalse(r.safe_rename(src, root / 'target', 'folder'))
            self.assertEqual(media(root), before)
            self.assertIn('unsafe_component_collision', ' '.join(r.changes))

    def test_sanitizer_portable_length_and_utf16_controls(self):
        for value in ('a' * 256, '测' * 86, 'a' + chr(55296), 'LPT².txt', 'PRN.mkv', 'COM9.txt'):
            with self.subTest(value=repr(value)), self.assertRaisesRegex(a.UnsafeComponentError, 'unsafe_component'):
                a.sanitize_filename(value)
        self.assertEqual(a.sanitize_filename('测' * 85), '测' * 85)
    def test_new_bundle_and_cleanup_preserve_ordinal_conflict_refusal(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            folder = root / 'Season 02'
            folder.mkdir()
            video = folder / 'Show S01E01_2.mkv'
            video.write_bytes(b'V')
            video.with_suffix('.en.srt').write_bytes(b'S')
            r = renamer(root)
            before = media(root)
            self.assertFalse(r.rename_video_bundle(video, folder / 'Show S01E01.mkv'))
            r.cleanup_duplicate_suffixes()
            self.assertEqual(media(root), before)
            self.assertIn('季数证据冲突', ' '.join(r.changes))

    def test_new_bundle_cannot_erase_related_named_part(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            video = root / '赛马娘 芦毛灰姑娘 第2部分 S01E01.mkv'
            video.write_bytes(b'V')
            video.with_suffix('.en.srt').write_bytes(b'S')
            r = renamer(root)
            before = media(root)
            self.assertFalse(r.rename_video_bundle(video, root / '赛马娘 S01E01.mkv'))
            self.assertEqual(media(root), before)
            self.assertIn('named_part_identity', ' '.join(r.changes))

    def test_s00_and_same_part_title_episode_tail_remain_supported(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            folder = root / '作品 第二季'
            folder.mkdir()
            video = folder / '作品 第2部分 S00E01_2.mkv'
            video.write_bytes(b'V')
            video.with_suffix('.en.srt').write_bytes(b'S')
            r = renamer(root)
            self.assertTrue(r.rename_video_bundle(video, folder / '作品 第2部分 S00E01.mkv'))
            video = folder / '作品 S02E01 - 第2部分.mkv'
            video.write_bytes(b'V')
            self.assertTrue(r.rename_video_bundle(video, folder / '作品 S02E01.mkv'))

    def test_shared_sidecar_scan_permission_failure_is_not_safe_empty(self):
        with tempfile.TemporaryDirectory() as t:
            video = Path(t) / 'Show S01E01.mkv'
            video.write_bytes(b'V')
            with patch.object(Path, 'iterdir', side_effect=PermissionError('synthetic scan refusal')):
                with self.assertRaises(PermissionError):
                    q.sidecar_subtitles(video)

    def test_root_season_adjustment_cannot_erase_sanitizer_collision(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            (root / '测试_作品 (2026)').mkdir()
            video = root / 'Show S01E01.mkv'
            video.write_bytes(b'V')
            r = renamer(root)
            r.search_chinese_name = lambda name: dict(name='测试:作品第二季', year=2026)
            before = media(root)
            dirs = set(p for p in root.rglob('*') if p.is_dir())
            r.process_root_video_files()
            self.assertEqual(media(root), before)
            self.assertEqual(set(p for p in root.rglob('*') if p.is_dir()), dirs)
            self.assertIn('unsafe_component_collision', ' '.join(r.changes))

    def test_root_case_alias_refuses_before_creating_empty_directories(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t)
            (root / '测试abc (2026)').mkdir()
            video = root / 'Show S01E01.mkv'
            video.write_bytes(b'V')
            r = renamer(root)
            r.search_chinese_name = lambda name: dict(name='测试ABC', year=2026)
            before = media(root)
            dirs = set(p for p in root.rglob('*') if p.is_dir())
            r.process_root_video_files()
            self.assertEqual(media(root), before)
            self.assertEqual(set(p for p in root.rglob('*') if p.is_dir()), dirs)
            self.assertIn('unsafe_component_collision', ' '.join(r.changes))

    def test_new_bundle_cannot_move_source_outside_root_through_dot_or_symlink(self):
        with tempfile.TemporaryDirectory() as t:
            outer = Path(t)
            root = outer / 'allowed'
            root.mkdir()
            foreign = outer / 'Show S01E01.mkv'
            foreign.write_bytes(b'FOREIGN')
            r = renamer(root)
            self.assertFalse(r.rename_video_bundle(root / '..' / foreign.name, root / 'Show S01E01.mkv'))
            linked = root / 'linked'
            linked.symlink_to(outer, target_is_directory=True)
            self.assertFalse(r.rename_video_bundle(linked / foreign.name, root / 'Show S01E01.mkv'))
            self.assertEqual(foreign.read_bytes(), b'FOREIGN')
            self.assertFalse((root / 'Show S01E01.mkv').exists())

    def test_standalone_subtitle_guard_preserves_season_and_part_review(self):
        pairs = [('Show 4th Season S01E01.mkv', 'Show S01E01.mkv'),
                 ('赛马娘 芦毛灰姑娘 第2部分 S01E01.mkv', '赛马娘 S01E01.mkv')]
        for old, new in pairs:
            with self.subTest(old=old), tempfile.TemporaryDirectory() as t:
                root = Path(t)
                video = root / old
                video.write_bytes(b'V')
                video.with_suffix('.en.srt').write_bytes(b'S')
                before = media(root)
                self.assertFalse(a.rename_matching_subtitles(video, root / new))
                self.assertEqual(media(root), before)

if __name__ == '__main__':
    unittest.main()
