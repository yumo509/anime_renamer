import ast
import hashlib
import re
import tempfile
import unittest
from pathlib import Path
from anime_renamer import (VERSION, extract_season_and_episode,
    extract_season_from_folder, season_marker_evidence)
from quality_upgrade import (identify_episode, plan_upgrade, MediaInfo, detect_layout,
    existing_season_dir, is_season_dir_name, run_upgrade, rollback_from_ops)
from upgrade_review import reason_code


class OrdinalSeasonTests(unittest.TestCase):
    def test_all_proper_ordinals_1_to_99(self):
        for n in range(1,100):
            suffix='th' if 11<=n%100<=13 else {1:'st',2:'nd',3:'rd'}.get(n%10,'th')
            with self.subTest(n=n):
                token=f'{n}{suffix} Season'
                self.assertEqual(extract_season_and_episode(f'[Group] Show {token} - 01(73) [HEVC].mkv'),(n,1))
                self.assertEqual(extract_season_from_folder(token),n)

    def test_separators_and_case(self):
        for token in ['4th Season','4TH SEASON','4th.Season','4th_Season','4th-Season']:
            with self.subTest(token=token):
                ref=identify_episode(Path(f'Show {token} - 02.mkv'))
                self.assertTrue(ref.certain);self.assertEqual(ref.key,(4,2))

    def test_standard_explicit_formats_and_zero(self):
        for name,key in [('Show S04E02.mkv',(4,2)),('Show Season 4 Episode 2.mkv',(4,2)),('演示 第四季 - 02.mkv',(4,2)),('Show Season IV - 02.mkv',(4,2)),('Show S00E01.mkv',(0,1))]:
            with self.subTest(name=name):
                ref=identify_episode(Path(name));self.assertTrue(ref.certain,ref);self.assertEqual(ref.key,key)

    def test_consistent_repeated_evidence(self):
        ref=identify_episode(Path('/series/4th Season/Show 第四季 Season 4 S04E02.mkv'),Path('/series'))
        self.assertTrue(ref.certain,ref);self.assertEqual(ref.key,(4,2))

    def test_conflicting_filename_claims(self):
        for name in ['Show 4th Season S02E01.mkv','Show Season 3 4th Season - 01.mkv','演示 第二季 4th Season - 01.mkv','Show Season III 4th Season - 01.mkv','Show S02E01 S03E01.mkv','Show 4th Season S00E01.mkv']:
            with self.subTest(name=name):
                self.assertEqual(extract_season_and_episode(name),(None,None))
                ref=identify_episode(Path(name));self.assertFalse(ref.certain);self.assertIn('季数证据冲突',ref.reason)

    def test_filename_directory_conflict(self):
        for directory,name in [('Season 02','Show 4th Season - 01.mkv'),('4th Season','Show S02E01.mkv'),('第2季','Show S03E01.mkv')]:
            with self.subTest(directory=directory):
                ref=identify_episode(Path('/series')/directory/name,Path('/series'))
                self.assertFalse(ref.certain);self.assertIn('季数证据冲突',ref.reason)

    def test_nested_directory_evidence_conflict(self):
        ref=identify_episode(Path('/series/Season 02/4th Season/disc/Show - 01.mkv'),Path('/series'))
        self.assertFalse(ref.certain);self.assertIn('季数证据冲突',ref.reason)

    def test_ordinal_directory_fills_missing_filename_season(self):
        for directory in ['4th Season','Show 4th Season']:
            ref=identify_episode(Path('/series')/directory/'Show - 03.mkv',Path('/series'))
            self.assertTrue(ref.certain,ref);self.assertEqual(ref.key,(4,3))

    def test_ordinal_directory_layout_and_existing_target(self):
        with tempfile.TemporaryDirectory() as t:
            r=Path(t);p=r/'4th Season';p.mkdir();(p/'Show - 01.mkv').write_bytes(b'v')
            self.assertTrue(is_season_dir_name(p.name));self.assertEqual(detect_layout(r),'season');self.assertEqual(existing_season_dir(r,4),p)
            self.assertFalse(is_season_dir_name('4rd Season'))

    def test_invalid_ordinals_fail_closed(self):
        for token in ['4rd Season','2th Season','11st Season','0th Season','04th Season','100th Season','2026th Season','4thSeason','4th Seasons','Season 2026']:
            with self.subTest(token=token):
                self.assertEqual(extract_season_and_episode('Show '+token+' - 01.mkv'),(None,None))
                ref=identify_episode(Path('Show '+token+' - 01.mkv'))
                self.assertFalse(ref.certain);self.assertIn('季数标记不支持',ref.reason)
                self.assertIsNone(extract_season_from_folder(token))

    def test_invalid_directory_cannot_default_s01(self):
        ref=identify_episode(Path('/series/4rd Season/Show - 01.mkv'),Path('/series'))
        self.assertFalse(ref.certain);self.assertIn('季数标记不支持',ref.reason)

    def test_invalid_pure_directory_without_series_hint_fails_closed(self):
        for directory in ['4rd Season', '4thSeason', '100th Season', 'Season 2026']:
            with self.subTest(directory=directory):
                ref=identify_episode(Path('/series')/directory/'Show - 01.mkv')
                self.assertFalse(ref.certain)
                self.assertIn('季数标记不支持',ref.reason)

    def test_year_codec_title_substrings_not_seasons(self):
        for title in ['Show 2026','Area4th Season','Title 4th Seasonal','H264th Season','Show 4K Season','Show 1080p HEVC-10bit','Show Season 1080p']:
            with self.subTest(title=title):
                values,issues=season_marker_evidence(title,filename=True)
                self.assertEqual(values,[]);self.assertEqual(issues,[])
                self.assertIsNone(extract_season_from_folder(title))

    def test_episode_title_not_new_ordinal_evidence(self):
        for name,key in [('Show S02E01 - The 4th Season.mkv',(2,1)),('Show - 01 - The 4th Season.mkv',(1,1)),('Show [01] The 4th Season.mkv',(1,1)),('Show EP01 - 4th Season.mkv',(1,1))]:
            with self.subTest(name=name):
                ref=identify_episode(Path(name));self.assertTrue(ref.certain,ref);self.assertEqual(ref.key,key)

    def test_root_and_file_explicit_conflict_is_not_an_override(self):
        root=Path('/series/万界神主 第二季');ref=identify_episode(root/'万界神主 S01E01.mkv',root)
        self.assertFalse(ref.certain);self.assertIn('季数证据冲突',ref.reason)

    def test_root_season_fills_missing_file_season(self):
        root=Path('/series/无职转生 第二季');ref=identify_episode(root/'无职转生 - 01.mkv',root)
        self.assertTrue(ref.certain,ref);self.assertEqual(ref.key,(2,1))

    def test_root_season_is_compatible_with_explicit_special_bucket(self):
        root=Path('/series/演示 第二季');ref=identify_episode(root/'Season 00'/'演示 S00E01.mkv',root)
        self.assertTrue(ref.certain,ref);self.assertEqual(ref.key,(0,1))

    def test_full_plan_root_second_season_never_adds_as_first(self):
        with tempfile.TemporaryDirectory() as t:
            r=Path(t);src=r/'src';dst=r/'dst';folder=src/'无职转生 第二季';folder.mkdir(parents=True);(dst/'无职转生').mkdir(parents=True)
            (folder/'无职转生 - 01.mkv').write_bytes(b'video')
            items=plan_upgrade(src,dst,compute_hashes=False)
            self.assertTrue(items)
            self.assertFalse(any(i.action=='add' and i.episode.season==1 for i in items))
            self.assertTrue(all(i.episode is None or i.episode.season in (None,2) for i in items))

    def test_ordinal_repartition_cannot_promote_old_collision(self):
        with tempfile.TemporaryDirectory() as t:
            r=Path(t);src=r/'src';dst=r/'dst';folder=src/'同一作品';folder.mkdir(parents=True);dst.mkdir()
            for marker in ['2nd Season','3rd Season']:
                (folder/f'[Group] Show {marker} - 01.mkv').write_bytes(b'video')
            items=plan_upgrade(src,dst,compute_hashes=False)
            self.assertEqual(len(items),2);self.assertTrue(all(i.action=='needs_review' for i in items))
            self.assertEqual({i.episode.season for i in items},{2,3});self.assertTrue(all('序数季数重分桶待确认' in i.reason for i in items))

    def test_existing_canonical_distinct_seasons_not_repartition_reviews(self):
        with tempfile.TemporaryDirectory() as t:
            r=Path(t);src=r/'src';dst=r/'dst';folder=src/'同一作品';folder.mkdir(parents=True);dst.mkdir()
            for season in (2,3):(folder/f'同一作品 S{season:02d}E01.mkv').write_bytes(b'video')
            items=plan_upgrade(src,dst,compute_hashes=False)
            self.assertEqual(len(items),2);self.assertTrue(all(i.action=='add' for i in items))

    def test_special_oad_protection_and_s00(self):
        ref=identify_episode(Path('Show 4th Season OAD 01.mkv'))
        self.assertFalse(ref.certain);self.assertEqual(ref.reason,'special_or_side')
        self.assertEqual(identify_episode(Path('Show S00E01.mkv')).key,(0,1))

    def test_no_absolute_episode_offset_inference(self):
        self.assertEqual(extract_season_and_episode('Show 4th Season - 18(90).mkv'),(4,18))
        self.assertEqual(extract_season_and_episode('Show 4th Season - 90.mkv'),(4,90))

    def test_ordinal_with_bare_episode_does_not_reuse_season_word(self):
        for n,token in [(1,'1st'),(2,'2nd'),(3,'3rd'),(4,'4th')]:
            self.assertEqual(extract_season_and_episode(f'Show {token} Season 02.mkv'),(n,2))

    def test_extra_source_pure_season_directory_retained(self):
        ref=identify_episode(Path('/src/show_1/Season 04/Show - 03.mkv'),Path('/src/show'))
        self.assertTrue(ref.certain,ref);self.assertEqual(ref.key,(4,3))

    def test_target_repartition_not_treated_as_missing_episode(self):
        with tempfile.TemporaryDirectory() as t:
            r=Path(t);src=r/'src';dst=r/'dst';s=src/'同一作品';d=dst/'同一作品';s.mkdir(parents=True);d.mkdir(parents=True)
            (s/'同一作品 S02E01.mkv').write_bytes(b'new')
            for marker in ['2nd Season','3rd Season']:(d/f'[Group] Show {marker} - 01.mkv').write_bytes(b'old')
            items=plan_upgrade(src,dst,compute_hashes=False)
            self.assertTrue(items);self.assertTrue(all(i.action=='needs_review' for i in items))

    def test_reason_codes(self):
        self.assertEqual(reason_code('needs_review','来源集数无法确定（季数证据冲突：2/4）'),'season_evidence_conflict')
        self.assertEqual(reason_code('needs_review','来源集数无法确定（季数标记不支持：4rd Season）'),'season_marker_unsupported')

    def test_18_known_slime_entries_remain_identity_reviews(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=root/'src';dst=root/'dst';src.mkdir();dst.mkdir()
            for n in range(1,19):
                folder=src/('转生史莱姆日记' if n<=15 else '转生史莱姆日记 (2021)');folder.mkdir(exist_ok=True)
                (folder/f'[BeanSub&LoliHouse] Tensei Shitara Slime Datta Ken 4th Season - {n:02d}({n+72}) [WebRip 1080p HEVC-10bit AAC ASSx2].mkv').write_bytes(b'video')
            items=plan_upgrade(src,dst,compute_hashes=False)
            self.assertEqual(len(items),18)
            for item in items:
                self.assertEqual(item.action,'needs_review',item.reason);self.assertEqual(item.episode.season,4)
                self.assertIn('新系列多目标身份待确认',item.reason)
                self.assertIn('转生史莱姆日记',item.dst_series.name)
            self.assertFalse(list(dst.iterdir()))

    def test_conflict_blocks_add_and_replace_in_plan(self):
        for existing in [False,True]:
            with self.subTest(existing=existing), tempfile.TemporaryDirectory() as t:
                root=Path(t);src=root/'src';dst=root/'dst';folder=src/'测试作品';folder.mkdir(parents=True);dst.mkdir()
                (folder/'测试作品 4th Season S02E01.mkv').write_bytes(b'new')
                if existing:
                    target=dst/'测试作品';target.mkdir();(target/'测试作品 S02E01.mkv').write_bytes(b'old')
                items=plan_upgrade(src,dst,compute_hashes=False)
                self.assertTrue(items);self.assertTrue(all(i.action=='needs_review' for i in items))
                self.assertTrue(any('季数证据冲突' in i.reason for i in items))

    def test_target_conflict_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=root/'src';dst=root/'dst';s=src/'测试作品';s.mkdir(parents=True);d=dst/'测试作品';d.mkdir(parents=True)
            (s/'测试作品 S02E01.mkv').write_bytes(b'new');bad=d/'测试作品 4th Season S02E01.mkv';bad.write_bytes(b'old')
            items=plan_upgrade(src,dst,compute_hashes=False)
            self.assertTrue(any(i.dst_video==bad and i.action=='needs_review' for i in items))
            self.assertTrue(all(i.action=='needs_review' for i in items));self.assertEqual(bad.read_bytes(),b'old')


class EmbeddedHistoryTests(unittest.TestCase):
    def test_exactly_latest_five_entries_and_full_versions_documented(self):
        r=Path(__file__).resolve().parents[1];s=(r/'anime_renamer.py').read_text(encoding='utf-8');doc=ast.get_docstring(ast.parse(s));versions=re.findall(r'^v([\d.]+) 更新内容：',doc,re.M)
        c=(r/'CHANGELOG.md').read_text(encoding='utf-8');latest=re.findall(r'^###? \[([^]]+)\]',c,re.M)[:5]
        self.assertEqual(versions,latest);self.assertEqual(len(versions),5);self.assertEqual('v'+versions[0],VERSION)
        for p in r.glob('*.py'):
            module=ast.get_docstring(ast.parse(p.read_text(encoding='utf-8'))) or ''
            self.assertLessEqual(len(re.findall(r'^v[\d.]+ 更新内容：',module,re.M)),5)

    def test_old_embedded_history_lossless_and_all_versions_documented(self):
        r=Path(__file__).resolve().parents[1];a=(r/'CHANGELOG_ARCHIVE.md').read_text(encoding='utf-8');start='<!-- BEGIN LEGACY_ANIME_RENAMER_HEADER_3_12_9 -->';end='<!-- END LEGACY_ANIME_RENAMER_HEADER_3_12_9 -->'
        old=a.split(start,1)[1].split(end,1)[0].strip('\n')
        self.assertEqual(hashlib.sha256(old.encode('utf-8')).hexdigest(),'ff5e425bc8380c4b5bbf30d17b910c1f283cdf26149b0aa61bc044ac019c4ad7')
        versions=re.findall(r'^v([\d.]+) 更新内容：',old,re.M);self.assertEqual(len(versions),15)
        docs=(r/'CHANGELOG.md').read_text(encoding='utf-8')+'\n'+a
        for version in versions:self.assertRegex(docs,r'(?m)^#{2,3} \['+re.escape(version)+r'\]')




class HistoryMigrationTests(unittest.TestCase):
    def test_dropped_source_header_is_preserved_verbatim(self):
        import hashlib
        r=Path(__file__).resolve().parents[1]
        archive=(r/'CHANGELOG_ARCHIVE.md').read_text(encoding='utf-8')
        start='<!-- BEGIN LEGACY_ANIME_RENAMER_HEADER_3_12_6 -->\n'
        end='<!-- END LEGACY_ANIME_RENAMER_HEADER_3_12_6 -->'
        old=archive.split(start,1)[1].split(end,1)[0]
        self.assertEqual(hashlib.sha256(old.encode('utf-8')).hexdigest(), '373a697ffb98290aac9cc7fd82aa214b8e317dec0ae31a98a88aef4282193cd2')


if __name__=='__main__':unittest.main()
