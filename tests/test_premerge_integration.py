"""BOX-only I1/I2 synthetic premerge guard contracts; no metadata/network calls."""
import contextlib,errno,io,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import anime_renamer as a
import file_safety as fs

def tree(root):
    return {str(p.relative_to(root)):p.read_bytes() if p.is_file() else None for p in root.rglob('*') if not p.name.endswith('.jsonl') and not p.name.endswith('.recovery.lock')}
def put(root,name,data=b'V'):
    p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(data);return p
def runner(root,dry=False):return a.AnimeRenamer(str(root),dry_run=dry,data_source='bangumi')
def merge(r):
    with contextlib.redirect_stdout(io.StringIO()):r.merge_single_episode_folders()

class PremergeIntegration(unittest.TestCase):
    def refused(self,root,dry=False,code='premerge'):
        before=tree(root);r=runner(root,dry);merge(r);self.assertEqual(tree(root),before);self.assertFalse(r.recorder.ops);self.assertTrue(any(code in x for x in r.changes),r.changes);return r
    def test_original_folder_file_conflict_all_orders_preview_execute(self):
        for reverse in (False,True):
            for dry in (False,True):
                with self.subTest(reverse=reverse,dry=dry),tempfile.TemporaryDirectory() as t:
                    root=Path(t);names=[('作品 S01E01/作品 S02E01.mkv',b'A'),('作品 S01E02/作品 S01E02.mkv',b'B'),('作品 S01E03/作品 S01E03.mkv',b'C')]
                    for n,v in names[::(-1 if reverse else 1)]:put(root,n,v)
                    self.refused(root,dry,'季数')
    def test_nested_original_ancestry_conflict_not_clean_target(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);put(root,'作品 S01E01/extras/Season 02/作品 - 01.mkv');put(root,'作品 S01E02/extras/作品 - 02.mkv');self.refused(root,code='季数')
    def test_unsupported_original_season_refused(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);put(root,'作品 S01E01/作品 4rd Season - 01.mkv');put(root,'作品 S01E02/作品 S01E02.mkv');self.refused(root,code='季数')
    def test_unreadable_original_member_blocks_all_three(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            for n in (1,2,3):put(root,f'作品 - 0{n}/ep0{n}.mkv')
            bad=root/'作品 - 01';native=Path.iterdir;before=tree(root);r=runner(root)
            def scan(p):
                if p==bad:raise PermissionError(errno.EACCES,'synthetic scan refusal')
                return native(p)
            with patch.object(Path,'iterdir',scan):merge(r)
            self.assertEqual(tree(root),before);self.assertFalse(r.recorder.ops);self.assertTrue(any('scan' in x or '扫描' in x for x in r.changes))
    def test_deep_scan_error_refuses_whole_group(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);put(root,'作品 - 01/deep/deeper/01.mkv');put(root,'作品 - 02/deep/02.mkv');bad=root/'作品 - 01/deep/deeper';native=Path.iterdir;before=tree(root);r=runner(root)
            def scan(p):
                if p==bad:raise OSError(errno.EIO,'synthetic scan EIO')
                return native(p)
            with patch.object(Path,'iterdir',scan):merge(r)
            self.assertEqual(tree(root),before);self.assertFalse(r.recorder.ops)
    def test_existing_target_scan_failure_has_no_partial_move(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);put(root,'作品 - 01/01.mkv');put(root,'作品 - 02/02.mkv');put(root,'作品/Season 01/03.mkv');bad=root/'作品/Season 01';native=Path.iterdir;before=tree(root);r=runner(root)
            def scan(p):
                if p==bad:raise PermissionError(errno.EACCES,'synthetic target scan')
                return native(p)
            with patch.object(Path,'iterdir',scan):merge(r)
            self.assertEqual(tree(root),before);self.assertFalse(r.recorder.ops)
    def test_colliding_videos_subtitles_insertion_orders_and_modes(self):
        for reverse in (False,True):
            for dry in (False,True):
                with self.subTest(reverse=reverse,dry=dry),tempfile.TemporaryDirectory() as t:
                    root=Path(t)
                    for n in ([2,1] if reverse else [1,2]):
                        put(root,f'作品 - 0{n}/release.en.srt',f'SUB{n}'.encode());put(root,f'作品 - 0{n}/release.mkv',f'V{n}'.encode())
                    self.refused(root,dry,'premerge_collision')
    def test_one_sided_subtitle_video_collision_refused_before_any_other_file(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);put(root,'作品 - 01/first.txt');put(root,'作品 - 01/release.mkv',b'A');put(root,'作品 - 02/release.mkv',b'B');put(root,'作品 - 02/release.en.srt',b'SUB-B');self.refused(root,code='premerge_collision')
    def test_nested_media_collision_refuses_container_moves(self):
        for depth in (1,3):
            with self.subTest(depth=depth),tempfile.TemporaryDirectory() as t:
                root=Path(t);part='/'.join(['deep']*depth)
                for n in (1,2):put(root,f'作品 - 0{n}/{part}/release.mkv',bytes([n]));put(root,f'作品 - 0{n}/{part}/release.chs.ass',bytes([n+2]))
                self.refused(root,code='premerge_collision')
    def test_existing_target_video_collision_holds_sources_and_target(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);put(root,'作品/release.mkv',b'OLD');put(root,'作品 - 01/release.mkv',b'NEW');put(root,'作品 - 02/other.mkv');self.refused(root,code='premerge_collision')
    def test_cross_extension_same_stem_would_create_new_subtitle_owner(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);put(root,'作品 - 01/release.mkv',b'A');put(root,'作品 - 02/release.mp4',b'B');put(root,'作品 - 02/release.en.srt',b'SUB-B');self.refused(root,code='premerge_sidecar')
    def test_orphan_subtitle_must_not_be_silently_attached_to_other_folder_video(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);put(root,'作品 - 01/release.mkv');put(root,'作品 - 02/other.mkv');put(root,'作品 - 02/release.en.srt');self.refused(root,code='premerge_sidecar')
    def test_unrecognized_version_sidecar_keeps_original_container(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);put(root,'作品 - 01/01.mkv');put(root,'作品 - 01/01.v2.srt');put(root,'作品 - 02/02.mkv');self.refused(root,code='sidecar_tag_ambiguous')
    def test_case_alias_collision_portable_refusal(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);put(root,'作品 - 01/release.mkv');put(root,'作品 - 02/RELEASE.MKV');put(root,'作品 - 02/RELEASE.en.srt');self.refused(root,code='premerge_collision')
    def test_noncolliding_premerge_sidecars_first_preserves_names(self):
        for reverse in (False,True):
            with self.subTest(reverse=reverse),tempfile.TemporaryDirectory() as t:
                root=Path(t)
                for n in ([2,1] if reverse else [1,2]):put(root,f'作品 - 0{n}/作品 S01E0{n}.en.srt',b'S');put(root,f'作品 - 0{n}/作品 S01E0{n}.mkv',bytes([n]))
                merge(runner(root));self.assertTrue(all((root/f'作品/作品 S01E0{n}.mkv').exists() and (root/f'作品/作品 S01E0{n}.en.srt').exists() for n in (1,2)))
    def test_positive_preview_execute_rollback_repeat(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            for n in (1,2):put(root,f'作品 - 0{n}/作品 S01E0{n}.mkv',bytes([n]));put(root,f'作品 - 0{n}/作品 S01E0{n}.chs&jpn.ass',bytes([n+2]))
            before=tree(root);merge(runner(root,True));self.assertEqual(tree(root),before);r=runner(root);merge(r);self.assertNotEqual(tree(root),before)
            with contextlib.redirect_stdout(io.StringIO()):a.rollback_from_ops(a.load_ops_file(r.recorder.journal_path),False)
            # Existing mkdir is not journalled; empty target directory may remain.
            after=tree(root);after.pop('作品',None);self.assertEqual(after,before)
            with contextlib.redirect_stdout(io.StringIO()):result=a.rollback_from_ops(a.load_ops_file(r.recorder.journal_path),False)
            self.assertTrue(all(status=='skip' for _,status,_ in result),result)
    def test_nonmedia_collision_retains_existing_suffix_behavior(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            for n in (1,2):put(root,f'作品 - 0{n}/ep0{n}.mkv');put(root,f'作品 - 0{n}/notes.txt',bytes([n]))
            merge(runner(root));self.assertEqual({p.read_bytes() for p in (root/'作品').glob('notes*.txt')},{b'\x01',b'\x02'})
    def test_rejected_group_is_not_processed_or_cleaned_later_in_same_run(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            for n in (1,2):put(root,f'作品 - 0{n}/release.mkv',bytes([n]));put(root,f'作品 - 0{n}/extra/Season 01/作品 S01E01_2.mkv')
            before=tree(root);r=runner(root);r.search_chinese_name=lambda name:self.fail('refused group reached metadata/move path');r.save_log=lambda:None;r.save_tree=lambda:None
            with contextlib.redirect_stdout(io.StringIO()):r.run()
            self.assertEqual(tree(root),before)
    def test_multi_and_named_part_evidence_still_refused(self):
        for file,folder in [('作品 S01E01-E02.mkv','作品 - 01'),('作品 S01E01.mkv','作品 第2部分 - 01')]:
            with self.subTest(file=file),tempfile.TemporaryDirectory() as t:
                root=Path(t);put(root,folder+'/'+file);put(root,'作品 - 02/作品 S01E02.mkv');before=tree(root);merge(runner(root));self.assertEqual(tree(root),before)
    def test_definite_sidecar_failure_compensates_bundle_and_stops_group(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);v=put(root,'作品 - 01/作品 S01E01.mkv');sub=put(root,'作品 - 01/作品 S01E01.en.srt');put(root,'作品 - 02/作品 S01E02.mkv');before=tree(root);r=runner(root);native=fs.rename_noreplace
            def fail(src,dst):
                if Path(src)==sub:raise PermissionError(errno.EACCES,'synthetic sidecar refusal')
                return native(src,dst)
            with patch.object(fs,'rename_noreplace',side_effect=fail):merge(r)
            after=tree(root);after.pop('作品',None);self.assertEqual(after,before);self.assertTrue(any(x.get('compensated') for x in a.load_ops_file(r.recorder.journal_path)))
    def test_nested_noncolliding_bundles_merge_into_existing_subdirectory(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            for n in (1,2):put(root,f'作品 - 0{n}/extra/作品 S01E0{n}.mkv',bytes([n]));put(root,f'作品 - 0{n}/extra/作品 S01E0{n}.en.srt',bytes([n+2]))
            merge(runner(root));self.assertTrue(all((root/f'作品/extra/作品 S01E0{n}.mkv').exists() and (root/f'作品/extra/作品 S01E0{n}.en.srt').exists() for n in (1,2)))
    def test_file_directory_collision_refuses_before_creating_target(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);put(root,'作品 - 01/extra',b'text');put(root,'作品 - 01/01.mkv');put(root,'作品 - 02/extra/02.mkv');self.refused(root,code='premerge_collision')
    def test_subtitle_only_collision_still_refuses_whole_group(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            for n in (1,2):put(root,f'作品 - 0{n}/ep0{n}.mkv');put(root,f'作品 - 0{n}/orphan.en.srt',bytes([n]))
            self.refused(root,code='premerge_collision')
    def test_root_scan_error_does_not_start_a_group(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);put(root,'作品 - 01/01.mkv');put(root,'作品 - 02/02.mkv');before=tree(root);r=runner(root);native=Path.iterdir
            def scan(p):
                if p==root:raise PermissionError(errno.EACCES,'synthetic root scan')
                return native(p)
            with patch.object(Path,'iterdir',scan):merge(r)
            self.assertEqual(tree(root),before);self.assertFalse(r.recorder.ops)
    def test_unknown_native_result_never_compensates_or_starts_next_group(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            for show in ('Alpha','Omega'):
                for n in (1,2):put(root,f'{show} - 0{n}/{show} S01E0{n}.mkv');put(root,f'{show} - 0{n}/{show} S01E0{n}.en.srt')
            r=runner(root);native=fs.rename_noreplace;calls=[]
            def fail(src,dst):
                calls.append((Path(src),Path(dst)));native(src,dst);raise OSError(errno.EIO,'synthetic unknown post-commit')
            with patch.object(fs,'rename_noreplace',side_effect=fail),contextlib.redirect_stdout(io.StringIO()),self.assertRaises(a.JournalError):r.merge_single_episode_folders()
            self.assertTrue(r.recorder.halted);self.assertEqual(len(calls),1);self.assertFalse(any(op.get('compensated') for op in r.recorder.ops));self.assertEqual(len([p for p in root.iterdir() if p.name in {'Alpha','Omega'}]),1)
    def test_explicit_s00_bucket_is_not_a_false_regular_season_conflict(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);put(root,'作品 S01E01/作品 S00E01.mkv');put(root,'作品 S01E02/作品 S01E02.mkv');merge(runner(root));self.assertTrue((root/'作品/作品 S00E01.mkv').exists());self.assertTrue((root/'作品/作品 S01E02.mkv').exists())
if __name__=='__main__':unittest.main()
