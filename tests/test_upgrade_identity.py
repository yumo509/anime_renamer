import json
import tempfile
import unittest
from pathlib import Path
from quality_upgrade import (UpgradeItem, MediaInfo, plan_upgrade, match_series,
    _audit_filename_series_identity, _audit_new_target_identities, _plain_canonical_video_title,
    _same_identity_season_notation)
from upgrade_review import item_audit_fields


class IdentityGuardTests(unittest.TestCase):
    def item(self, filename="小林家的龙女仆 怕寂寞的龙 S00E01.mkv", source="一家之主", target=None, action="add"):
        root=Path("/srcroot")
        return UpgradeItem(action, root/source, Path("/dstroot")/(target or source),
            src_video=root/source/filename, reason="目标库尚无此系列，将按新系列复制")

    def test_known_misfiled_add_review_no_redirect(self):
        i=self.item();original=i.dst_series
        _audit_filename_series_identity([i],Path("/srcroot"))
        self.assertEqual(i.action,"needs_review")
        self.assertEqual(i.dst_series,original)
        self.assertIn("小林家的龙女仆",i.reason)
        self.assertIn("一家之主",i.reason)
        self.assertEqual(item_audit_fields(i)["reason_code"],"filename_series_conflict")
        self.assertEqual(i.identity_evidence["original_action"],"add")

    def test_replace_also_blocked(self):
        i=self.item(action="replace");_audit_filename_series_identity([i],Path("/srcroot"))
        self.assertEqual(i.action,"needs_review")
        self.assertEqual(i.identity_evidence["original_action"],"replace")

    def test_target_only_mismatch_blocked(self):
        i=self.item(source="小林家的龙女仆 怕寂寞的龙",target="一家之主")
        _audit_filename_series_identity([i],Path("/srcroot"))
        self.assertEqual(i.action,"needs_review")
        self.assertEqual([e["role"] for e in i.identity_evidence["comparisons"]],["target_series"])

    def test_valid_existing_aliases_cours_and_season_notation(self):
        for title,folder in [("我回来了，欢迎回家","我回来了，欢迎回来"),("数码宝贝 觉醒节拍","数码宝贝 BEATBREAK"),("战国妖狐 救世姐弟篇","战国妖狐"),("战国妖狐","战国妖狐 救世姐弟篇"),("朱音落语","落语朱音"),("爱书的下克上：为了成为图书管理员不择手段！","爱书的下克上"),("住在拔作岛上的我应该如何是好？","拔作岛"),("万界神主 第二季","万界神主 S02")]:
            with self.subTest(title=title):
                i=self.item(title+" S01E01.mkv",folder)
                _audit_filename_series_identity([i],Path("/srcroot"))
                self.assertEqual(i.action,"add",i.reason)
        self.assertTrue(_same_identity_season_notation("万界神主 第二季","万界神主 S02"))
        self.assertFalse(_same_identity_season_notation("万界神主 第三季","万界神主 S02"))
        i=self.item("万界神主 第三季 S03E01.mkv","万界神主 S02")
        _audit_filename_series_identity([i],Path("/srcroot"));self.assertEqual(i.action,"needs_review")

    def test_raw_release_episode_and_codec_names_not_forced(self):
        for filename in ["[组] 小林家的龙女仆 S00E01.mkv","[Group] Kobayashi-san - 01 [1080p HEVC].mkv","Kobayashi S01E01.mkv","小林家的龙女仆 S01E01 - Episode Title.mkv","小林家的龙女仆 HEVC S01E01.mkv"]:
            self.assertIsNone(_plain_canonical_video_title(Path(filename)))
        self.assertEqual(_plain_canonical_video_title(Path("一家之主 S01E01_2.mkv")),"一家之主")

    def test_existing_reviews_are_not_overwritten(self):
        i=self.item(action="needs_review");i.reason="同一轮多个来源计划写入同一目标集"
        _audit_filename_series_identity([i],Path("/srcroot"));_audit_new_target_identities([i])
        self.assertEqual(i.reason,"同一轮多个来源计划写入同一目标集")
        self.assertFalse(i.identity_evidence)

    def test_new_target_year_punctuation_variants_review_not_merge(self):
        a=self.item("演示新番 S01E01.mkv","演示新番",target="演示新番")
        b=self.item("演示新番 S01E02.mkv","演示新番 (2026)",target="演示新番 (2026)")
        targets=[a.dst_series,b.dst_series]
        _audit_new_target_identities([a,b])
        self.assertEqual([a.action,b.action],["needs_review","needs_review"])
        self.assertEqual([a.dst_series,b.dst_series],targets)
        self.assertEqual(len(a.candidate_targets),2)
        self.assertEqual(a.identity_evidence["kind"],"new_target_identity_conflict")

    def test_franchise_parts_not_normalized_into_one_new_identity(self):
        items=[self.item(source=n) for n in ["赛马娘","赛马娘 芦毛灰姑娘","叹气的亡灵想隐退","叹气的亡灵想隐退 第2部分"]]
        _audit_new_target_identities(items)
        self.assertTrue(all(i.action=="add" for i in items))
        self.assertIsNone(match_series("赛马娘 芦毛灰姑娘 第2部分",["赛马娘"])[0])

    def test_actual_source_path_in_merged_leftover_is_checked(self):
        i=self.item();i.src_series=Path("/srcroot/小林家的龙女仆 怕寂寞的龙")
        i.dst_series=Path("/dstroot/小林家的龙女仆 怕寂寞的龙")
        _audit_filename_series_identity([i],Path("/srcroot"))
        self.assertEqual(i.action,"needs_review")
        self.assertTrue(i.identity_evidence["actual_source_series"].endswith("一家之主"))

    def test_full_plan_known_misfiled_add_and_replace(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=root/"src";dst=root/"dst"
            (src/"一家之主").mkdir(parents=True);dst.mkdir()
            video=src/"一家之主"/"小林家的龙女仆 怕寂寞的龙 S00E01.mkv";video.write_bytes(b"source")
            items=plan_upgrade(src,dst,compute_hashes=False)
            self.assertEqual(len(items),1);self.assertEqual(items[0].action,"needs_review")
            (dst/"一家之主").mkdir();old=dst/"一家之主"/"一家之主 S00E01.mp4";old.write_bytes(b"old")
            def probe(p):
                return MediaInfo(ok=True,width=1920,height=1080,video_codec="hevc" if p.suffix==".mkv" else "h264",bit_depth=10 if p.suffix==".mkv" else 8,audio_codecs=["aac"],embedded_subs=["chi"] if p.suffix==".mkv" else [])
            items=plan_upgrade(src,dst,compute_hashes=False,probe=probe)
            self.assertEqual(items[0].action,"needs_review")
            self.assertEqual(items[0].identity_evidence["original_action"],"replace")
            self.assertEqual(old.read_bytes(),b"old")

    def test_full_plan_two_complementary_new_folders_blocked(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=root/"src";dst=root/"dst";src.mkdir();dst.mkdir()
            for name,ep in [("演示新番",1),("演示新番 (2026)",2)]:
                p=src/name;p.mkdir();(p/(f"演示新番 S01E{ep:02d}.mkv")).write_bytes(b"source")
            items=plan_upgrade(src,dst,compute_hashes=False)
            self.assertEqual(len(items),2)
            self.assertTrue(all(i.action=="needs_review" for i in items))
            self.assertFalse(list(dst.iterdir()))


if __name__ == "__main__":unittest.main()
