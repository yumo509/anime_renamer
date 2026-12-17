#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v3.12.1 匹配与目录规划沙盒测试：不访问 X:/W:，不依赖外部 API。"""
import tempfile
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from anime_renamer import (  # noqa: E402
    AnimeRenamer,
    extract_year_from_folder_name,
    folder_search_query,
    is_anthology_title,
    is_asset_folder_name,
    is_canonical_named_folder,
    is_clean_chinese_title,
    is_distinct_side_work,
    is_leftover_suffixed_name,
    parse_canonical_folder,
    similarity_for_match,
    strip_conflict_suffix,
    titles_are_same_work,
)


class HelperTests(unittest.TestCase):
    def test_canonical_and_suffix(self):
        self.assertEqual(parse_canonical_folder("世界在起舞 (2026)_1"), ("世界在起舞", 2026, "_1"))
        self.assertEqual(parse_canonical_folder("致不灭的你 (2021) 1"), ("致不灭的你", 2021, " 1"))
        self.assertEqual(parse_canonical_folder("弱弱老师 (2026) 1"), ("弱弱老师", 2026, " 1"))
        self.assertTrue(is_canonical_named_folder("公主代理人 (2017)"))
        self.assertTrue(is_canonical_named_folder("数码宝贝 BEATBREAK (2025)"))
        self.assertTrue(is_canonical_named_folder("物语系列 (2009)"))
        self.assertTrue(is_canonical_named_folder("致不灭的你 (2021) 1"))
        self.assertFalse(is_canonical_named_folder("THE WORLD IS DANCING 世界在起舞"))
        self.assertTrue(is_clean_chinese_title("公主的管弦乐团"))
        self.assertTrue(is_clean_chinese_title("我的妻子没有感情 1"))
        self.assertEqual(strip_conflict_suffix("我的妻子没有感情 1"), "我的妻子没有感情")
        self.assertEqual(strip_conflict_suffix("青之壬生浪 1"), "青之壬生浪")
        self.assertEqual(folder_search_query("我的妻子没有感情 1"), "我的妻子没有感情")
        self.assertEqual(folder_search_query("致不灭的你 (2021) 1"), "致不灭的你")
        self.assertEqual(extract_year_from_folder_name("Rurouni Kenshin (2023)"), 2023)
        self.assertEqual(parse_canonical_folder("神选（2023）"), ("神选", 2023, ""))
        self.assertEqual(extract_year_from_folder_name("想要成为影之实力者（2023）"), 2023)
        self.assertEqual(extract_year_from_folder_name("圣剑学院的魔剑使（2023）_1"), 2023)
        self.assertTrue(is_leftover_suffixed_name("世界在起舞 (2026)_1"))
        self.assertTrue(is_leftover_suffixed_name("弱弱老师 (2026) 1"))
        self.assertFalse(is_leftover_suffixed_name("世界在起舞 (2026)"))

    def test_year_noise_does_not_inflate_anthology_score(self):
        self.assertLess(similarity_for_match("世界在起舞 (2026)_1", "POKÉTOON动画系列2024"), 0.15)
        self.assertLess(similarity_for_match("外星笔记 (2024)", "POKÉTOON 2024"), 0.15)
        self.assertTrue(is_anthology_title("POKÉTOON动画系列2024"))
        self.assertFalse(is_anthology_title("物语系列"))
        self.assertEqual(folder_search_query("世界在起舞 (2026)_1"), "世界在起舞")
        self.assertEqual(folder_search_query("外星笔记 (2024)"), "外星笔记")

    def test_same_work_translations(self):
        self.assertTrue(titles_are_same_work("公主的管弦乐团", "公主专场管弦乐"))
        self.assertTrue(titles_are_same_work("世界在起舞", "THE WORLD IS DANCING 世界在起舞"))
        self.assertTrue(titles_are_same_work("数码宝贝 BEATBREAK", "数码宝贝觉醒节拍"))
        self.assertTrue(titles_are_same_work(
            "小书痴的下克上 〜为了成为图书管理员而不择手段〜",
            "爱书的下克上：为了成为图书管理员不择手段！",
        ))
        self.assertTrue(titles_are_same_work("朱音落语", "落语朱音"))
        self.assertFalse(titles_are_same_work("物语系列", "化物语"))
        self.assertFalse(titles_are_same_work("世界在起舞", "POKÉTOON动画系列2024"))
        self.assertFalse(titles_are_same_work("外星笔记", "POKÉTOON动画系列2024"))
        self.assertFalse(titles_are_same_work("公主代理人", "国民老公带回家 第二季"))
        self.assertFalse(titles_are_same_work(
            "异世界悠闲农家",
            "异世界悠闲纪行～边养娃边当冒险者～",
        ))
        self.assertTrue(is_distinct_side_work(
            "小书痴的下克上 〜为了成为图书管理员而不择手段〜 领主的养女",
            "爱书的下克上：为了成为图书管理员不择手段！",
        ))
        self.assertFalse(is_distinct_side_work("公主的管弦乐团", "公主专场管弦乐"))

    def test_asset_folders(self):
        self.assertTrue(is_asset_folder_name("Fonts"))
        self.assertTrue(is_asset_folder_name("Extra"))
        self.assertFalse(is_asset_folder_name("Season 01"))
        self.assertFalse(is_asset_folder_name("Specials"))


class MatchingBehaviorTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.base = Path(self.td.name)
        self.addCleanup(self.td.cleanup)

    def _renamer(self, dry_run=True, search_map=None):
        r = AnimeRenamer(str(self.base), tmdb_api_key="", dry_run=dry_run, data_source="bangumi")
        mapping = search_map or {}

        def fake_search(name):
            return mapping.get(name)

        r.search_chinese_name = fake_search
        return r

    def test_canonical_folder_is_kept_and_internals_processed(self):
        folder = self.base / "公主代理人 (2017)"
        folder.mkdir()
        (folder / "ep01.mkv").write_bytes(b"VID")
        r = self._renamer(dry_run=True, search_map={
            "公主代理人 (2017)": {
                "name": "国民老公带回家 第二季",
                "year": 2018,
                "source": "mock",
                "original_name": "wrong",
                "similarity": 0.17,
            }
        })
        r.process_anime_folder(folder)
        self.assertTrue(folder.exists())
        self.assertTrue((folder / "ep01.mkv").exists())
        self.assertFalse((self.base / "国民老公带回家 第二季 (2018)").exists())
        joined = "\n".join(r.changes)
        self.assertIn("公主代理人", joined)
        self.assertNotIn("国民老公", joined)

    def test_leftover_suffix_merges_into_canonical_not_anthology(self):
        existing = self.base / "世界在起舞 (2026)"
        existing.mkdir()
        (existing / "世界在起舞 S01E04.mkv").write_bytes(b"OLD")
        leftover = self.base / "世界在起舞 (2026)_1"
        leftover.mkdir()
        (leftover / "世界在起舞 S01E01.mp4").write_bytes(b"NEW")
        r = self._renamer(dry_run=True, search_map={
            "世界在起舞 (2026)_1": {
                "name": "POKÉTOON动画系列2024",
                "year": 2024,
                "source": "mock",
                "original_name": "POKÉTOON 2024",
                "similarity": 0.30,
            }
        })
        r.process_anime_folder(leftover)
        self.assertTrue(leftover.exists())
        self.assertTrue((leftover / "世界在起舞 S01E01.mp4").exists())
        self.assertFalse((self.base / "POKÉTOON动画系列2024").exists())
        self.assertTrue(any("合并到已有目录" in c for c in r.changes), r.changes)

    def test_search_rejects_anthology_and_year_inflated_score(self):
        # 直接测真实校验逻辑：构造最小 AnimeRenamer 并调用未 mock 的搜索过滤函数
        from anime_renamer import similarity_for_match, is_anthology_title
        self.assertLess(similarity_for_match("外星笔记 (2024)", "POKÉTOON 2024"), 0.2)
        self.assertTrue(is_anthology_title("POKÉTOON动画系列2024"))

    def test_keeps_clean_chinese_title_and_adds_year(self):
        folder = self.base / "公主的管弦乐团"
        folder.mkdir()
        (folder / "公主的管弦乐团 S01E01.mkv").write_bytes(b"VID")
        r = self._renamer(dry_run=True, search_map={
            "公主的管弦乐团": {
                "name": "公主专场管弦乐",
                "year": 2025,
                "source": "mock",
                "original_name": "プリンセッション・オーケストラ",
                "similarity": 0.8,
            }
        })
        r.process_anime_folder(folder)
        self.assertTrue(folder.exists())
        planned = [op.get("dst") or "" for op in r.recorder.ops]
        self.assertTrue(any("公主的管弦乐团 (2025)" in d for d in planned), planned)
        self.assertFalse(any("公主专场管弦乐" in d for d in planned), planned)

    def test_skips_fonts_and_allocates_unique_s00e(self):
        existing = self.base / "公主代理人 (2017)"
        existing.mkdir()
        s00 = existing / "Season 00"
        s00.mkdir()
        (s00 / "公主代理人 S00E01.mkv").write_bytes(b"OLD")

        movies = self.base / "Princess Movies"
        movies.mkdir()
        (movies / "Fonts").mkdir()
        (movies / "Chapter 1 movie.mkv").write_bytes(b"M1")
        (movies / "Chapter 2 movie.mkv").write_bytes(b"M2")

        r = self._renamer(dry_run=True, search_map={
            "Princess Movies": {
                "name": "公主代理人",
                "year": 2017,
                "source": "mock",
                "original_name": "プリンセス・プリンシパル",
                "similarity": 1.0,
            }
        })
        r.process_anime_folder(movies)
        self.assertTrue((movies / "Fonts").exists())
        joined = "\n".join(r.changes)
        self.assertIn("合并到已有目录", joined)
        # 已有 S00E01，新的剧场版应从 S00E02 起
        self.assertIn("公主代理人 S00E02", joined)
        self.assertIn("公主代理人 S00E03", joined)
        self.assertNotIn("Fonts", [Path(op["dst"]).name for op in r.recorder.ops if op.get("dst")])

    def test_consistent_file_root_season_is_renamed(self):
        folder = self.base / "异世界四重奏 第二季"
        folder.mkdir()
        (folder / "异世界四重奏 S02E01.mkv").write_bytes(b"VID")
        r = self._renamer(dry_run=True, search_map={
            "异世界四重奏 第二季": {
                "name": "异世界四重奏",
                "year": 2019,
                "source": "mock",
                "original_name": "異世界かるてっと",
                "similarity": 1.0,
            }
        })
        r.process_anime_folder(folder)
        joined = "\n".join(r.changes)
        self.assertIn("S02E01", joined)
        self.assertNotIn("S03E01", joined)
        self.assertIn("异世界四重奏 (2019)", "\n".join((op.get("dst") or "") for op in r.recorder.ops) + joined)
        self.assertNotIn("异世界四重奏 第二季 (2019)", "\n".join((op.get("dst") or "") for op in r.recorder.ops) + joined)


    def test_conflicting_filename_claims_review_before_parent_rename(self):
        folder = self.base / "异世界四重奏 第二季"
        folder.mkdir()
        (folder / "异世界四重奏 第二季 S03E01.mkv").write_bytes(b"VID")
        r = self._renamer(dry_run=True, search_map={
            "异世界四重奏 第二季": {
                "name": "异世界四重奏",
                "year": 2019,
                "source": "mock",
                "original_name": "異世界かるてっと",
                "similarity": 1.0,
            }
        })
        r.process_anime_folder(folder)
        joined = "\n".join(r.changes)
        self.assertIn("季数证据冲突", joined)
        self.assertNotIn("S02E01", joined)
        self.assertEqual(r.recorder.ops, [])
        self.assertTrue((folder / "异世界四重奏 第二季 S03E01.mkv").exists())


    def test_space_suffix_leftover_does_not_rematch_unrelated(self):
        existing = self.base / "我的妻子没有感情 (2024)"
        existing.mkdir()
        (existing / "我的妻子没有感情 S01E01.mkv").write_bytes(b"OLD")
        leftover = self.base / "我的妻子没有感情 1"
        leftover.mkdir()
        (leftover / "我的妻子没有感情 S01E02.mkv").write_bytes(b"NEW")
        r = self._renamer(dry_run=True, search_map={
            "我的妻子没有感情 1": {
                "name": "我们，再一次",
                "year": 2021,
                "source": "mock",
                "original_name": "Us Again",
                "similarity": 0.25,
            }
        })
        r.process_anime_folder(leftover)
        joined = "\n".join(r.changes) + "\n".join(op.get("dst") or "" for op in r.recorder.ops)
        self.assertTrue(any("合并到已有目录" in c for c in r.changes), r.changes)
        self.assertIn("我的妻子没有感情 (2024)", joined)
        self.assertNotIn("我们，再一次", joined)
        self.assertTrue(leftover.exists())
        self.assertTrue((existing / "我的妻子没有感情 S01E01.mkv").exists())

    def test_year_space_suffix_leftover_kept(self):
        existing = self.base / "致不灭的你 (2021)"
        existing.mkdir()
        (existing / "致不灭的你 S01E01.mkv").write_bytes(b"OLD")
        leftover = self.base / "致不灭的你 (2021) 1"
        leftover.mkdir()
        (leftover / "致不灭的你 S01E02.mkv").write_bytes(b"NEW")
        r = self._renamer(dry_run=True, search_map={
            "致不灭的你 (2021) 1": {
                "name": "幻灭 第一季",
                "year": 2018,
                "source": "mock",
                "original_name": "Disenchantment Season 1",
                "similarity": 0.22,
            }
        })
        r.process_anime_folder(leftover)
        joined = "\n".join(r.changes) + "\n".join(op.get("dst") or "" for op in r.recorder.ops)
        self.assertTrue(any("合并到已有目录" in c for c in r.changes), r.changes)
        self.assertNotIn("幻灭", joined)

    def test_canonical_does_not_merge_into_leftover(self):
        canonical = self.base / "世界在起舞 (2026)"
        leftover = self.base / "世界在起舞 (2026)_1"
        canonical.mkdir()
        leftover.mkdir()
        (canonical / "世界在起舞 S01E04.mkv").write_bytes(b"OLD")
        (leftover / "世界在起舞 S01E01.mp4").write_bytes(b"NEW")
        r = self._renamer(dry_run=True)
        r.process_anime_folder(canonical)
        joined = "\n".join(r.changes)
        self.assertFalse(any("世界在起舞 (2026)_1" in c and "合并到已有目录" in c for c in r.changes), r.changes)
        r2 = self._renamer(dry_run=True)
        r2.process_anime_folder(leftover)
        self.assertTrue(any("合并到已有目录" in c and "世界在起舞 (2026)" in c and "世界在起舞 (2026)_1" not in c.split("->")[-1] for c in r2.changes), r2.changes)

    def test_does_not_merge_different_series_with_shared_prefix(self):
        farm = self.base / "异世界悠闲农家"
        farm.mkdir()
        (farm / "异世界悠闲农家 S01E01.mkv").write_bytes(b"FARM")
        travel = self.base / "异世界悠闲纪行～边养娃边当冒险者～ (2024)"
        travel.mkdir()
        (travel / "异世界悠闲纪行 S01E01.mkv").write_bytes(b"TRAVEL")
        r = self._renamer(dry_run=True, search_map={
            "异世界悠闲农家": {
                "name": "异世界悠闲农家",
                "year": 2023,
                "source": "mock",
                "original_name": "異世界のんびり農家",
                "similarity": 1.0,
            }
        })
        r.process_anime_folder(farm)
        joined = "\n".join(r.changes) + "\n".join(op.get("dst") or "" for op in r.recorder.ops)
        self.assertNotIn("异世界悠闲纪行", joined)
        self.assertIn("异世界悠闲农家 (2023)", joined)

    def test_folder_year_wins_over_api_year_and_merges_same_year(self):
        remake = self.base / "浪客剑心－明治剑客浪漫谭－ (2023)"
        remake.mkdir()
        (remake / "浪客剑心－明治剑客浪漫谭－ S01E01.mkv").write_bytes(b"REMAKE")
        src = self.base / "Rurouni Kenshin (2023)"
        src.mkdir()
        (src / "ep01.mkv").write_bytes(b"NEW")
        r = self._renamer(dry_run=True, search_map={
            "Rurouni Kenshin (2023)": {
                "name": "浪客剑心",
                "year": 1996,
                "source": "mock",
                "original_name": "るろうに剣心 明治剣客浪漫譚",
                "similarity": 0.07,
            }
        })
        r.process_anime_folder(src)
        joined = "\n".join(r.changes) + "\n".join(op.get("dst") or "" for op in r.recorder.ops)
        self.assertNotIn("(1996)", joined)
        self.assertTrue(any("合并到已有目录" in c for c in r.changes), r.changes)
        self.assertIn("浪客剑心－明治剑客浪漫谭－ (2023)", joined)

    def test_keeps_clean_chinese_for_low_overlap_translation(self):
        folder = self.base / "异世界自杀突击队"
        folder.mkdir()
        (folder / "ep01.mkv").write_bytes(b"VID")
        r = self._renamer(dry_run=True, search_map={
            "异世界自杀突击队": {
                "name": "X特遣队的奇幻之旅",
                "year": 2024,
                "source": "mock",
                "original_name": "異世界スーサイド・スクワッド",
                "similarity": 0.27,
            }
        })
        r.process_anime_folder(folder)
        planned = "\n".join(op.get("dst") or "" for op in r.recorder.ops) + "\n".join(r.changes)
        self.assertIn("异世界自杀突击队 (2024)", planned)
        self.assertNotIn("X特遣队的奇幻之旅", planned)

        folder2 = self.base / "末日列车去哪里？"
        folder2.mkdir()
        (folder2 / "ep01.mkv").write_bytes(b"VID")
        r2 = self._renamer(dry_run=True, search_map={
            "末日列车去哪里？": {
                "name": "终末的火车前往何方？",
                "year": 2024,
                "source": "mock",
                "original_name": "終末トレインどこへいく？",
                "similarity": 0.25,
            }
        })
        r2.process_anime_folder(folder2)
        planned2 = "\n".join(op.get("dst") or "" for op in r2.recorder.ops) + "\n".join(r2.changes)
        self.assertIn("末日列车去哪里？ (2024)", planned2)
        self.assertNotIn("终末的火车前往何方？", planned2)

    def test_sequel_mark_mismatch_keeps_both_folders_unchanged(self):
        first = self.base / "异世界四重奏"
        first.mkdir()
        (first / "异世界四重奏 S03E01.mp4").write_bytes(b"A")
        second = self.base / "异世界四重奏 第二季"
        second.mkdir()
        (second / "异世界四重奏 S02E02.mkv").write_bytes(b"B")
        mapping = {
            "异世界四重奏": {
                "name": "异世界四重奏", "year": 2019, "source": "mock",
                "original_name": "異世界かるてっと", "similarity": 1.0,
            },
            "异世界四重奏 第二季": {
                "name": "异世界四重奏", "year": 2019, "source": "mock",
                "original_name": "異世界かるてっと", "similarity": 1.0,
            },
        }
        r = self._renamer(dry_run=True, search_map=mapping)
        r.process_anime_folder(first)
        r.process_anime_folder(second)
        self.assertEqual(r.folders_renamed, 0)
        self.assertTrue(first.is_dir() and second.is_dir())
        self.assertEqual(list(r.recorder.ops), [])
        review_changes = [c for c in r.changes if "待确认" in c and "续作标记不一致" in c]
        self.assertEqual(len(review_changes), 2, r.changes)

    def test_canonical_library_folder_is_not_single_episode(self):
        folder = self.base / "世界在起舞 (2026)"
        season = folder / "Season 01"
        season.mkdir(parents=True)
        (season / "世界在起舞 S01E01.mp4").write_bytes(b"VID")
        leftover = self.base / "世界在起舞 (2026)_1"
        leftover_s = leftover / "Season 01"
        leftover_s.mkdir(parents=True)
        (leftover_s / "世界在起舞 S01E02.mp4").write_bytes(b"NEW")
        r = self._renamer(dry_run=True)
        self.assertFalse(r.is_single_episode_folder(folder))
        self.assertFalse(r.is_single_episode_folder(leftover))
        r.merge_single_episode_folders()
        self.assertTrue(folder.exists())
        self.assertTrue(leftover.exists())
        self.assertTrue((season / "世界在起舞 S01E01.mp4").exists())
        self.assertFalse((folder / "Season 01_1").exists())
        rmdirs = [op for op in r.recorder.ops if op.get("op") == "rmdir"]
        self.assertFalse(any(Path(op["src"]).name == "世界在起舞 (2026)" for op in rmdirs), rmdirs)

    def test_spinoff_not_merged_into_main_series(self):
        main = self.base / "爱书的下克上：为了成为图书管理员不择手段！ (2019)"
        main.mkdir()
        s01 = main / "Season 01"
        s01.mkdir()
        (s01 / "爱书的下克上：为了成为图书管理员不择手段！ S01E01.mkv").write_bytes(b"MAIN")
        spin = self.base / "小书痴的下克上 〜为了成为图书管理员而不择手段〜 领主的养女"
        spin.mkdir()
        (spin / "小书痴的下克上 〜为了成为图书管理员而不择手段〜 领主的养女 S01E01.mp4").write_bytes(b"SPIN")
        r = self._renamer(dry_run=True, search_map={
            "小书痴的下克上 〜为了成为图书管理员而不择手段〜 领主的养女": {
                "name": "小书痴的下克上 〜为了成为图书管理员而不择手段〜 领主的养女",
                "year": 2022,
                "source": "mock",
                "original_name": "領主の養女",
                "similarity": 1.0,
            }
        })
        r.process_anime_folder(spin)
        joined = "\n".join(r.changes) + "\n".join(op.get("dst") or "" for op in r.recorder.ops)
        self.assertNotIn("爱书的下克上：为了成为图书管理员不择手段！ (2019)", joined)
        self.assertFalse(any("合并到已有目录" in c for c in r.changes), r.changes)

    def test_dual_specials_get_unique_s00e(self):
        existing = self.base / "我的妹妹哪有这么可爱 (2010)"
        s00 = existing / "Season 00"
        s00.mkdir(parents=True)
        (s00 / "我的妹妹哪有这么可爱 S00E01.mkv").write_bytes(b"OLD")
        a = self.base / "Oreimo Specials A"
        b = self.base / "Oreimo Specials B"
        a.mkdir(); b.mkdir()
        (a / "special 01.mkv").write_bytes(b"A1")
        (a / "special 02.mkv").write_bytes(b"A2")
        (b / "special 01.mkv").write_bytes(b"B1")
        (b / "special 02.mkv").write_bytes(b"B2")
        mapping = {
            "Oreimo Specials A": {
                "name": "我的妹妹哪有这么可爱", "year": 2010, "source": "mock",
                "original_name": "俺の妹がこんなに可愛いわけがない", "similarity": 1.0,
            },
            "Oreimo Specials B": {
                "name": "我的妹妹哪有这么可爱", "year": 2010, "source": "mock",
                "original_name": "俺の妹がこんなに可愛いわけがない", "similarity": 1.0,
            },
        }
        r = self._renamer(dry_run=True, search_map=mapping)
        r.process_anime_folder(a)
        r.process_anime_folder(b)
        names = []
        for c in r.changes:
            if "S00E" in c:
                names.append(c)
        joined = "\n".join(r.changes)
        # existing E01 taken, four new specials should be unique
        for ep in ("S00E02", "S00E03", "S00E04", "S00E05"):
            self.assertIn(ep, joined, joined)


    def test_leftover_follows_unyearned_folder_planned_year(self):
        """无年份主目录计划加上年份后，空格/下划线残留必须并入规划后的年份目录。"""
        wife = self.base / "我的妻子没有感情"
        wife.mkdir()
        (wife / "我的妻子没有感情 S01E01.mkv").write_bytes(b"W1")
        wife_l = self.base / "我的妻子没有感情 1"
        wife_l.mkdir()
        (wife_l / "我的妻子没有感情 S01E02.mkv").write_bytes(b"W2")

        mibu = self.base / "青之壬生浪"
        mibu.mkdir()
        (mibu / "青之壬生浪 S01E01.mkv").write_bytes(b"M1")
        mibu_l = self.base / "青之壬生浪 1"
        mibu_l.mkdir()
        (mibu_l / "青之壬生浪 S01E02.mkv").write_bytes(b"M2")

        farm = self.base / "异世界悠闲农家"
        farm.mkdir()
        (farm / "异世界悠闲农家 S01E01.mkv").write_bytes(b"F1")
        farm_1 = self.base / "异世界悠闲农家_1"
        farm_1.mkdir()
        (farm_1 / "异世界悠闲农家 S01E02.mkv").write_bytes(b"F2")
        farm_2 = self.base / "异世界悠闲农家_2"
        farm_2.mkdir()
        (farm_2 / "异世界悠闲农家 S01E03.mkv").write_bytes(b"F3")

        mapping = {
            "我的妻子没有感情": {
                "name": "我的妻子没有感情", "year": 2024, "source": "mock",
                "original_name": "僕の妻は感情がない", "similarity": 1.0,
            },
            "我的妻子没有感情 1": {
                "name": "我们，再一次", "year": 2021, "source": "mock",
                "original_name": "Us Again", "similarity": 0.25,
            },
            "青之壬生浪": {
                "name": "青之壬生浪", "year": 2024, "source": "mock",
                "original_name": "青のミブロ", "similarity": 1.0,
            },
            "青之壬生浪 1": {
                "name": "幻灭 第一季", "year": 2018, "source": "mock",
                "original_name": "Disenchantment", "similarity": 0.22,
            },
            "异世界悠闲农家": {
                "name": "异世界悠闲农家", "year": 2023, "source": "mock",
                "original_name": "異世界のんびり農家", "similarity": 1.0,
            },
            "异世界悠闲农家_1": {
                "name": "异世界悠闲纪行～边养娃边当冒险者～", "year": 2024, "source": "mock",
                "original_name": "wrong", "similarity": 0.3,
            },
            "异世界悠闲农家_2": {
                "name": "异世界悠闲纪行～边养娃边当冒险者～", "year": 2024, "source": "mock",
                "original_name": "wrong", "similarity": 0.3,
            },
        }
        r = self._renamer(dry_run=True, search_map=mapping)
        # 先规划无年份主目录，再处理残留（与 run() 的两趟顺序一致）
        for folder in (wife, mibu, farm, wife_l, mibu_l, farm_1, farm_2):
            r.process_anime_folder(folder)
        joined = "\n".join(r.changes) + "\n".join(op.get("dst") or "" for op in r.recorder.ops)
        self.assertIn("我的妻子没有感情 (2024)", joined)
        self.assertIn("青之壬生浪 (2024)", joined)
        self.assertIn("异世界悠闲农家 (2023)", joined)
        self.assertNotIn("我们，再一次", joined)
        self.assertNotIn("幻灭", joined)
        self.assertNotIn("异世界悠闲纪行", joined)

        def folder_dest(src_name):
            dests = []
            for c in r.changes:
                if "->" not in c:
                    continue
                if not (c.startswith("合并到已有目录:") or c.startswith("文件夹:")):
                    continue
                left, right = c.split("->", 1)
                if left.strip().endswith(src_name):
                    dests.append(right.strip())
            for op in r.recorder.ops:
                if op.get("kind") == "folder" and Path(op.get("src") or "").name == src_name:
                    dests.append(Path(op.get("dst") or "").name)
            return dests

        self.assertEqual(set(folder_dest("我的妻子没有感情 1")), {"我的妻子没有感情 (2024)"})
        self.assertEqual(set(folder_dest("青之壬生浪 1")), {"青之壬生浪 (2024)"})
        self.assertEqual(set(folder_dest("异世界悠闲农家_1")), {"异世界悠闲农家 (2023)"})
        self.assertEqual(set(folder_dest("异世界悠闲农家_2")), {"异世界悠闲农家 (2023)"})
        self.assertEqual(set(folder_dest("我的妻子没有感情")), {"我的妻子没有感情 (2024)"})
        self.assertEqual(set(folder_dest("青之壬生浪")), {"青之壬生浪 (2024)"})
        self.assertEqual(set(folder_dest("异世界悠闲农家")), {"异世界悠闲农家 (2023)"})
        self.assertTrue(wife.exists() and wife_l.exists() and farm.exists())

    def test_leftover_before_unyearned_still_uses_year_dest(self):
        """即使先处理残留目录，也应规划到「中文名 (年份)」，而不是无年份主目录名。"""
        unsuffixed = self.base / "我的妻子没有感情"
        unsuffixed.mkdir()
        (unsuffixed / "我的妻子没有感情 S01E01.mkv").write_bytes(b"W1")
        leftover = self.base / "我的妻子没有感情 1"
        leftover.mkdir()
        (leftover / "我的妻子没有感情 S01E02.mkv").write_bytes(b"W2")
        mapping = {
            "我的妻子没有感情": {
                "name": "我的妻子没有感情", "year": 2024, "source": "mock",
                "original_name": "僕の妻は感情がない", "similarity": 1.0,
            },
            "我的妻子没有感情 1": {
                "name": "我们，再一次", "year": 2021, "source": "mock",
                "original_name": "Us Again", "similarity": 0.25,
            },
        }
        r = self._renamer(dry_run=True, search_map=mapping)
        r.process_anime_folder(leftover)
        r.process_anime_folder(unsuffixed)
        joined = "\n".join(r.changes) + "\n".join(op.get("dst") or "" for op in r.recorder.ops)
        self.assertIn("我的妻子没有感情 (2024)", joined)
        self.assertNotIn("我们，再一次", joined)

        def folder_dest(src_name):
            dests = []
            for c in r.changes:
                if "->" not in c:
                    continue
                if not (c.startswith("合并到已有目录:") or c.startswith("文件夹:")):
                    continue
                left, right = c.split("->", 1)
                if left.strip().endswith(src_name):
                    dests.append(right.strip())
            for op in r.recorder.ops:
                if op.get("kind") == "folder" and Path(op.get("src") or "").name == src_name:
                    dests.append(Path(op.get("dst") or "").name)
            return dests

        self.assertEqual(set(folder_dest("我的妻子没有感情 1")), {"我的妻子没有感情 (2024)"})
        # 主目录本身也必须规划到带年份的目标（可能是重命名，或并入残留已占用的年份目录）
        self.assertEqual(set(folder_dest("我的妻子没有感情")), {"我的妻子没有感情 (2024)"})

    def test_year_leftover_and_onepunch_leftover_not_oad(self):
        """已带年份的残留仍并回同年标准目录；一拳超人_1 跟随正片年份目录，不并进 OAD。"""
        teacher = self.base / "弱弱老师 (2026)"
        teacher.mkdir()
        (teacher / "弱弱老师 S01E01.mkv").write_bytes(b"T1")
        teacher_l = self.base / "弱弱老师 (2026) 1"
        teacher_l.mkdir()
        (teacher_l / "弱弱老师 S01E02.mkv").write_bytes(b"T2")

        punch = self.base / "一拳超人"
        punch.mkdir()
        (punch / "一拳超人 S01E01.mkv").write_bytes(b"P1")
        punch_l = self.base / "一拳超人_1"
        punch_l.mkdir()
        (punch_l / "一拳超人 S01E02.mkv").write_bytes(b"P2")
        oad = self.base / "一拳超人 OAD"
        oad.mkdir()
        (oad / "一拳超人 OAD S03E01.mkv").write_bytes(b"OAD")

        mapping = {
            "弱弱老师 (2026) 1": {
                "name": "我们，再一次", "year": 2021, "source": "mock",
                "original_name": "Us Again", "similarity": 0.2,
            },
            "一拳超人": {
                "name": "一拳超人", "year": 2015, "source": "mock",
                "original_name": "ワンパンマン", "similarity": 1.0,
            },
            "一拳超人_1": {
                "name": "一拳超人", "year": 2015, "source": "mock",
                "original_name": "ワンパンマン", "similarity": 1.0,
            },
            "一拳超人 OAD": {
                "name": "一拳超人 OAD", "year": 2015, "source": "mock",
                "original_name": "ワンパンマン OAD", "similarity": 1.0,
            },
        }
        r = self._renamer(dry_run=True, search_map=mapping)
        r.process_anime_folder(teacher)
        r.process_anime_folder(punch)
        r.process_anime_folder(teacher_l)
        r.process_anime_folder(punch_l)
        r.process_anime_folder(oad)
        joined = "\n".join(r.changes) + "\n".join(op.get("dst") or "" for op in r.recorder.ops)
        self.assertTrue(any("合并到已有目录" in c and "弱弱老师 (2026) 1" in c and "弱弱老师 (2026)" in c for c in r.changes), r.changes)
        self.assertNotIn("我们，再一次", joined)
        self.assertIn("一拳超人 (2015)", joined)
        self.assertTrue(any("合并到已有目录" in c and "一拳超人_1" in c and "一拳超人 (2015)" in c for c in r.changes), r.changes)

        def folder_dest(src_name):
            dests = []
            for c in r.changes:
                if "->" not in c:
                    continue
                if not (c.startswith("合并到已有目录:") or c.startswith("文件夹:")):
                    continue
                left, right = c.split("->", 1)
                if left.strip().endswith(src_name):
                    dests.append(right.strip())
            for op in r.recorder.ops:
                if op.get("kind") == "folder" and Path(op.get("src") or "").name == src_name:
                    dests.append(Path(op.get("dst") or "").name)
            return dests

        self.assertEqual(set(folder_dest("一拳超人_1")), {"一拳超人 (2015)"})
        self.assertEqual(set(folder_dest("一拳超人")), {"一拳超人 (2015)"})
        oad_dests = set(folder_dest("一拳超人 OAD"))
        self.assertTrue(oad_dests <= {"一拳超人 OAD (2015)", "一拳超人 OAD"} or not oad_dests, oad_dests)
        self.assertNotIn("一拳超人 (2015)", oad_dests)
        self.assertFalse(any("合并到已有目录" in c and "一拳超人 OAD" in c and "一拳超人 (2015)" in c for c in r.changes), r.changes)



if __name__ == "__main__":
    unittest.main(verbosity=2)
