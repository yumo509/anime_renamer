"""BOX-only deterministic F2/F3 regressions; fixtures are synthetic, no network."""
import tempfile,unittest,json
from pathlib import Path
from unittest.mock import Mock,patch
import anime_renamer as a
import quality_upgrade as q
from upgrade_review import reason_code,item_audit_fields,write_review_exports

BAD=['作品 S01E01-E02.mkv','作品 S01E01E02.mkv','作品 - 01-02.mkv',
     '作品 - 01~02.mkv','作品 E01-E02.mkv','作品 第01-02集.mkv',
     '作品 S00E01-E02.mkv','作品 OVA 01-02.mkv']

def tree(root):
    return {str(p.relative_to(root)):p.read_bytes() if p.is_file() else None for p in root.rglob('*')}

def renamer(root,dry=False,result=None):
    r=a.AnimeRenamer(str(root),dry_run=dry,data_source='bangumi')
    r.search_chinese_name=Mock(return_value=result)
    return r

class F2F3Tests(unittest.TestCase):
    def test_audited_truncation_repro(self):
        for name in BAD[:3]:
            with self.subTest(name=name):
                self.assertEqual(a.extract_season_and_episode(name),(None,None))
                ref=q.identify_episode(Path(name));self.assertFalse(ref.certain);self.assertIn('multi_episode',ref.reason)
    def test_explicit_range_matrix(self):
        for name in BAD+['作品 S01E01-S01E03.mkv','作品 - [01-02] [1080p].mkv','作品 - 01～02.mkv','作品 S01E01-E02v2.mkv','作品 S01E01v2-E02v2.mkv','作品 - 01-02v2.mkv','作品 - 01-02 1080p.mkv']:
            with self.subTest(name=name):
                self.assertIn('multi_episode',a.multi_episode_review_issue(name))
                self.assertFalse(q.identify_episode(Path(name)).certain)
    def test_negative_matrix_not_newly_flagged(self):
        for name in ['作品 S01E01.mkv','作品 - 01v2.mkv','作品 - 01 [1920-1080 x264-10bit].mkv',
                     '作品 (2020-2021) - 01.mkv','作品 2026-01-02 - 01.mkv','作品 S01E01 - 01-02事件.mkv',
                     '作品 S01E01 - 1-2 Plan.mkv','[AB12-CD34] 作品 - 01.mkv','作品 - 01 [720-480].mkv',
                     '86 Eighty Six - 01.mkv','作品 4th Season - 01.mkv','作品 S00E01.mkv']:
            with self.subTest(name=name):self.assertEqual(a.multi_episode_review_issue(name),'')
    def test_legacy_direct_sequential_and_special_no_mutation(self):
        for name in BAD:
            with self.subTest(name=name),tempfile.TemporaryDirectory() as t:
                root=Path(t);source=root/'source';source.mkdir();video=source/name;video.write_bytes(b'VID');video.with_suffix('.chs.ass').write_bytes(b'SUB')
                r=renamer(root);r.safe_rename=Mock(return_value=True);before=tree(root)
                r.rename_video_files_in_folder(source,root/'target','作品',1,move_files=True,dest_root=root/'target')
                self.assertEqual(tree(root),before);r.safe_rename.assert_not_called();self.assertIn('multi_episode',' '.join(r.changes))
    def test_parent_folder_no_fallback_or_move(self):
        for dry in (True,False):
            with self.subTest(dry=dry),tempfile.TemporaryDirectory() as t:
                root=Path(t);folder=root/'[Group] Work';folder.mkdir();(folder/BAD[0]).write_bytes(b'VID')
                r=renamer(root,dry);r.safe_rename=Mock(return_value=True);before=tree(root)
                r.process_anime_folder(folder)
                self.assertEqual(tree(root),before);r.safe_rename.assert_not_called();r.search_chinese_name.assert_not_called()
                self.assertIn('multi_episode',' '.join(r.changes))
    def test_deep_parent_and_season_entry_are_protected(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);folder=root/'作品';deep=folder.joinpath(*['nested']*6);deep.mkdir(parents=True);(deep/BAD[2]).write_bytes(b'V')
            r=renamer(root);r.safe_rename=Mock(return_value=True);before=tree(root)
            r.process_anime_folder(folder);r.process_season_folders(folder,'作品')
            self.assertEqual(tree(root),before);r.safe_rename.assert_not_called()
    def test_root_fallback_does_not_collect_rejected_sources(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            for name in ('作品 - 01-02.mkv','作品 - 03-04.mkv'):
                (root/name).write_bytes(b'V');(root/name).with_suffix('.srt').write_bytes(b'S')
            r=renamer(root);before=tree(root);r.process_root_video_files()
            self.assertEqual(tree(root),before);r.search_chinese_name.assert_not_called();self.assertIn('multi_episode',' '.join(r.changes))
    def test_merge_stage_cannot_move_multiepisode_container(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t)
            for i in (1,2):
                folder=root/f'作品 - {i:02d}';folder.mkdir();(folder/BAD[0]).write_bytes(b'V');(folder/'notes.txt').write_bytes(b'N')
            r=renamer(root);before=tree(root);r.merge_single_episode_folders();self.assertEqual(tree(root),before)
    def test_direct_subtitle_helper_cannot_bypass_rejection(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);video=root/BAD[0];video.write_bytes(b'V');video.with_suffix('.chs.ass').write_bytes(b'S')
            recorder=Mock();before=tree(root)
            a.rename_matching_subtitles(video,root/'作品 S01E01.mkv',recorder=recorder)
            self.assertEqual(tree(root),before);recorder.rename.assert_not_called()
    def test_safe_rename_and_suffix_cleanup_cannot_bypass(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);folder=root/'作品'/'Season 01';folder.mkdir(parents=True);v=folder/'作品 S01E01-E02_2.mkv';v.write_bytes(b'V')
            r=renamer(root);before=tree(root)
            self.assertFalse(r.safe_rename(v,folder/'renamed.mkv','file'))
            r.cleanup_duplicate_suffixes();self.assertEqual(tree(root),before)
    def test_upgrade_source_review_exports_traceable(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=root/'src';folder=src/'作品';folder.mkdir(parents=True);dst=root/'dst';dst.mkdir()
            (folder/BAD[0]).write_bytes(b'V');(folder/BAD[0]).with_suffix('.chs.ass').write_bytes(b'S');before=tree(root)
            items=q.plan_upgrade(src,dst,compute_hashes=False);self.assertEqual(len(items),1);item=items[0]
            self.assertEqual(item.action,'needs_review');self.assertFalse(item.episode.certain)
            fields=item_audit_fields(item);self.assertEqual(fields['reason_code'],'multi_episode');self.assertTrue(fields['audit_id']);self.assertEqual(len(item.src_subs),1)
            self.assertEqual(tree(root),before)
            with tempfile.TemporaryDirectory() as out:
                row=dict(fields,action=item.action,reason=item.reason,src_video=str(item.src_video),dst_video='',dest_final='',episode='')
                exports=write_review_exports(Path(out),'synthetic',{'items':[row]})
                review=next(p for p in exports if p.name.endswith('.md'))
                self.assertIn(fields['audit_id'],review.read_text());self.assertIn('multi_episode',review.read_text())
    def test_multiepisode_target_blocks_unsafe_add_and_replacement(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=root/'src';s=src/'作品';s.mkdir(parents=True);dst=root/'dst';d=dst/'作品';d.mkdir(parents=True)
            for n in (1,2,3):(s/f'作品 S01E{n:02d}.mkv').write_bytes(b'NEW')
            (d/BAD[0]).write_bytes(b'OLD');before=tree(root)
            items=q.plan_upgrade(src,dst,compute_hashes=False)
            self.assertTrue(items);self.assertTrue(all(i.action=='needs_review' for i in items));self.assertEqual(tree(root),before)
    def test_audited_legacy_finder_divergence(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);(root/'赛马娘 (2021)').mkdir();r=renamer(root)
            name='赛马娘 芦毛灰姑娘 第2部分'
            self.assertIsNone(q.match_series(name,['赛马娘 (2021)'])[0])
            self.assertIsNone(r.find_existing_same_work_folder(root,name))
            self.assertIn('named_part_identity',' '.join(r.changes))
    def test_part_guard_shared_and_exact_part_still_allowed(self):
        for left,right in [('赛马娘 芦毛灰姑娘 第2部分','赛马娘'),('作品 第2部分','作品'),('作品 第2部分','作品 第1部分')]:
            self.assertIn('named_part_identity',a.named_part_identity_review_issue(left,right))
            self.assertIsNone(q.match_series(left,[right])[0])
        self.assertEqual(a.named_part_identity_review_issue('作品 第2部分 (2026)','作品 第2部分（2026）'),'')
        self.assertEqual(a.named_part_identity_review_issue('作品 前半','作品'),'')
    def test_legacy_cleaned_alias_cannot_erase_original_part_evidence(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);(root/'赛马娘 (2021)').mkdir();r=renamer(root)
            self.assertIsNone(r.find_existing_same_work_folder(root,'赛马娘 芦毛灰姑娘 第2部分','赛马娘',year=2021))
    def test_legacy_single_episode_merge_keeps_season_partitions(self):
        for names in [('作品 S01E01','作品 S02E02'),('赛马娘 芦毛灰姑娘 第1部分 - 01','赛马娘 芦毛灰姑娘 第2部分 - 02')]:
            with self.subTest(names=names),tempfile.TemporaryDirectory() as t:
                root=Path(t)
                for i,name in enumerate(names):
                    folder=root/name;folder.mkdir();(folder/f'作品 - {i+1:02d}.mkv').write_bytes(b'V');(folder/f'作品 - {i+1:02d}.srt').write_bytes(b'S')
                r=renamer(root);before=tree(root);r.merge_single_episode_folders();self.assertEqual(tree(root),before)
    def test_known_single_episode_behavior_retained(self):
        self.assertEqual(a.extract_season_and_episode('作品 S02E03v2.mkv'),(2,3))
        self.assertEqual(q.identify_episode(Path('作品 4th Season - 01.mkv')).key,(4,1))
        self.assertEqual(q.identify_episode(Path('作品 S00E01.mkv')).key,(0,1))
    def test_direct_special_helper_no_mutation(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);video=root/'OVA 01-02.mkv';video.write_bytes(b'V');video.with_suffix('.srt').write_bytes(b'S')
            r=renamer(root);before=tree(root);r.rename_special_episodes(root,'作品',move_files=True,dest_root=root)
            self.assertEqual(tree(root),before);self.assertIn('multi_episode',' '.join(r.changes))
    def test_folder_central_guard_protects_nested_video(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);folder=root/'series';folder.mkdir();(folder/BAD[0]).write_bytes(b'V')
            r=renamer(root);before=tree(root);self.assertFalse(r.safe_rename(folder,root/'other','folder'))
            self.assertEqual(tree(root),before)
    def test_execution_preflight_rejects_detached_truncated_plan(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=root/BAD[0];src.write_bytes(b'V')
            item=q.UpgradeItem('add',root,root/'dst',src_video=src,episode=q.EpisodeRef(1,1,True,'old truncated'),plan_stats={str(src):q.file_stamp(src)})
            before=tree(root)
            with self.assertRaisesRegex(OSError,'multi_episode'):q._validate_plan_item(item)
            self.assertEqual(tree(root),before)
    def test_bad_api_result_cannot_erase_named_part_before_folder_move(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);folder=root/'赛马娘 芦毛灰姑娘 第2部分';folder.mkdir();(folder/'作品 - 01.mkv').write_bytes(b'V')
            r=renamer(root,result={'name':'赛马娘','year':2021});before=tree(root)
            r.process_anime_folder(folder);self.assertEqual(tree(root),before);self.assertIn('named_part_identity',' '.join(r.changes))
    def test_exact_part_existing_folder_and_year_policy_retained(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);same=root/'作品 第2部分 (2026)';same.mkdir();r=renamer(root)
            self.assertEqual(r.find_existing_same_work_folder(root,'作品 第2部分',year=2025),same)
            self.assertEqual(q.match_series('作品 第2部分',['作品 第2部分 (2026)'])[0],same.name)
    def test_scan_failure_does_not_mean_safe_empty_directory(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);folder=root/'series';folder.mkdir();r=renamer(root);before=tree(root)
            with patch.object(Path,'iterdir',side_effect=PermissionError('synthetic denied')):
                self.assertFalse(r.safe_rename(folder,root/'other','folder'))
            self.assertEqual(tree(root),before);self.assertIn('预检扫描失败',' '.join(r.changes))
    def test_named_part_words_in_real_title_are_not_part_tokens(self):
        for left,right in [('第一部队 S01E01','第一部队'),('特别篇章 S01E01','特别篇章'),('火山 第2部分','星空 第3部分')]:
            self.assertEqual(a.named_part_identity_review_issue(left,right),'')
    def test_legacy_existing_multi_target_prevents_fallback_merge(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);target=root/'测试作品 (2026)';target.mkdir();(target/'测试作品 S01E01-E02.mkv').write_bytes(b'OLD')
            src=root/'测试作品 (2026)_1';src.mkdir();(src/'测试作品 S01E03.mkv').write_bytes(b'NEW')
            r=renamer(root);before=tree(root);r.process_anime_folder(src);self.assertEqual(tree(root),before)
    def test_batch_directory_range_is_not_multi_video_evidence(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);folder=root/'测试作品 [01-12]';folder.mkdir()
            for n in (1,2,3):(folder/f'测试作品 S01E{n:02d}.mkv').write_bytes(b'V')
            r=renamer(root)
            self.assertEqual(r._multi_episode_tree_issue(folder),'')
            before=tree(root);r.merge_single_episode_folders();self.assertEqual(tree(root),before)
            self.assertIn('episode_container_ambiguous',' '.join(r.changes))
    def test_finder_does_not_recursively_scan_unrelated_candidates(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);(root/'OMEGA').mkdir();r=renamer(root)
            r._multi_episode_tree_issue=Mock(side_effect=AssertionError('unrelated recursive scan'))
            self.assertIsNone(r.find_existing_same_work_folder(root,'ALPHA'))
            r._multi_episode_tree_issue.assert_not_called()

if __name__=='__main__':unittest.main()
