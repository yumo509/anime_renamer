#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Regressions from the 2026-12-01/02 traditional preview audit.

Synthetic fixtures only. No network, no real media, no --execute.
"""
import tempfile
import unittest
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from anime_renamer import (  # noqa: E402
    AnimeRenamer,
    is_distinct_side_work,
    season_review_issue,
    titles_are_same_work,
)


OPM_S3 = "[ANi] 一拳超人(第三季) - 25 [1080P][Baha][WEB-DL][AAC AVC][CHT].mp4"
OPM_S3_26 = "[ANi] 一拳超人(第三季) - 26 [1080P][Baha][WEB-DL][AAC AVC][CHT].mp4"
KINGDOM = "[BeanSub&LoliHouse] Kingdom S6 - 01 [WebRip 1080p HEVC-10bit AAC ASSx2].mkv"
KINGDOM_SC = "[BeanSub&LoliHouse] Kingdom S6 - 01 [WebRip 1080p HEVC-10bit AAC ASSx2].简体中文.ass"


class PreviewAuditHelperTests(unittest.TestCase):
    def test_kingdom_is_not_the_beast_family_title(self):
        self.assertFalse(titles_are_same_work("Kingdom", "野兽家族"))
        self.assertFalse(titles_are_same_work("Kingdom", "野兽家族 (2016)"))

    def test_oad_folder_is_distinct_from_main_series(self):
        self.assertTrue(is_distinct_side_work("一拳超人 OAD", "一拳超人"))
        self.assertTrue(is_distinct_side_work("一拳超人 OAD", "一拳超人 (2015)"))

    def test_wanjie_second_season_vs_s01_is_conflict(self):
        issue = season_review_issue(
            "万界神主 第二季 S01E01.mkv",
            directories=["Season 01"],
            series_name="万界神主 第二季",
        )
        self.assertIn("季数证据冲突", issue)
        self.assertIn("未按其中任一方自动改季号", issue)
        self.assertIn("第二季", issue)

    def test_s00_under_season01_is_conflict(self):
        issue = season_review_issue(
            "住在拔作岛上的我应该如何是好？ S00E01.mkv",
            directories=["Season 01"],
            series_name="住在拔作岛上的我应该如何是好？",
        )
        self.assertIn("季数证据冲突", issue)
        self.assertIn("未按其中任一方自动改季号", issue)
        self.assertIn("Season 01", issue)


    def test_generic_latin_tokens_are_not_foreign_titles(self):
        r = AnimeRenamer("/tmp", tmdb_api_key="", dry_run=True, data_source="bangumi")
        self.assertTrue(r._is_uncertain_latin_release_title("Kingdom"))
        self.assertTrue(r._is_uncertain_latin_release_title("One Punch Man"))
        self.assertFalse(r._is_uncertain_latin_release_title("special 01"))
        self.assertFalse(r._is_uncertain_latin_release_title("Chapter 1 movie"))
        self.assertFalse(r._is_uncertain_latin_release_title("Show"))
        self.assertFalse(r._is_uncertain_latin_release_title("AB"))


class PreviewAuditBehaviorTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.base = Path(self.td.name)
        self.addCleanup(self.td.cleanup)

    def _renamer(self, search_map=None):
        r = AnimeRenamer(str(self.base), tmdb_api_key="", dry_run=True, data_source="bangumi")
        mapping = search_map or {}

        def fake_search(name):
            return mapping.get(name)

        r.search_chinese_name = fake_search
        return r

    def _joined(self, r):
        dests = "\n".join((op.get("dst") or "") for op in r.recorder.ops)
        return "\n".join(r.changes) + "\n" + dests

    def _dests(self, r):
        return [op.get("dst") or "" for op in r.recorder.ops]

    def test_main_series_file_in_oad_folder_goes_to_main_series(self):
        main = self.base / "一拳超人"
        main.mkdir()
        (main / "一拳超人 S01E01.mkv").write_bytes(b"MAIN")
        oad = self.base / "一拳超人 OAD"
        oad.mkdir()
        (oad / OPM_S3).write_bytes(b"S3")
        (oad / OPM_S3_26).write_bytes(b"S3B")
        r = self._renamer({
            "一拳超人": {
                "name": "一拳超人", "year": 2015, "source": "mock",
                "original_name": "ワンパンマン", "similarity": 1.0,
            },
            "一拳超人 OAD": {
                "name": "一拳超人", "year": 2015, "source": "mock",
                "original_name": "ワンパンマン", "similarity": 1.0,
            },
        })
        r.process_anime_folder(main)
        r.process_anime_folder(oad)
        joined = self._joined(r)
        dests = "\n".join(self._dests(r))
        self.assertIn("一拳超人 (2015)", joined)
        self.assertIn("Season 03", dests)
        self.assertIn("一拳超人 S03E25.mp4", dests)
        self.assertIn("一拳超人 S03E26.mp4", dests)
        self.assertNotIn("一拳超人 OAD (2015)" + "\\" , dests.replace("/", "\\"))
        self.assertNotIn("一拳超人 OAD S03", dests)
        self.assertTrue((oad / OPM_S3).exists(), "preview must not move media")
        oad_folder_ops = [
            op for op in r.recorder.ops
            if op.get("kind") == "folder" and Path(op.get("src") or "").name == "一拳超人 OAD"
        ]
        for op in oad_folder_ops:
            self.assertNotIn("一拳超人 (2015)", Path(op.get("dst") or "").name)

    def test_true_oad_named_file_is_not_sent_to_main_series_season(self):
        main = self.base / "一拳超人"
        main.mkdir()
        (main / "一拳超人 S01E01.mkv").write_bytes(b"MAIN")
        oad = self.base / "一拳超人 OAD"
        oad.mkdir()
        (oad / "一拳超人 OAD S00E01.mkv").write_bytes(b"OAD")
        r = self._renamer({
            "一拳超人": {
                "name": "一拳超人", "year": 2015, "source": "mock",
                "original_name": "ワンパンマン", "similarity": 1.0,
            },
            "一拳超人 OAD": {
                "name": "一拳超人 OAD", "year": 2015, "source": "mock",
                "original_name": "ワンパンマン OAD", "similarity": 1.0,
            },
        })
        r.process_anime_folder(main)
        r.process_anime_folder(oad)
        dests = "\n".join(self._dests(r))
        self.assertNotIn(str(self.base / "一拳超人 (2015)" / "Season 03"), dests.replace("\\", "/"))
        self.assertFalse(any(
            "一拳超人 (2015)" in (op.get("dst") or "") and "OAD S00E01" in (op.get("src") or "")
            for op in r.recorder.ops
        ), dests)

    def test_kingdom_pack_is_not_renamed_as_beast_family(self):
        beast = self.base / "野兽家族 (2016)"
        beast.mkdir()
        leftover = self.base / "野兽家族 (2016) 1"
        leftover.mkdir()
        wz = self.base / "王者天下"
        wz.mkdir()
        (wz / "王者天下 S06E01.mp4").write_bytes(b"WZ")
        for folder in (beast, leftover):
            (folder / KINGDOM).write_bytes(b"KVID")
            (folder / KINGDOM_SC).write_bytes(b"KSUB")
        mapping = {
            "Kingdom": {
                "name": "王者天下", "year": 2012, "source": "mock",
                "original_name": "キングダム", "similarity": 0.9,
            },
            "王者天下": {
                "name": "王者天下", "year": 2012, "source": "mock",
                "original_name": "キングダム", "similarity": 1.0,
            },
        }
        r = self._renamer(mapping)
        r.process_anime_folder(wz)
        r.process_anime_folder(beast)
        r.process_anime_folder(leftover)
        dests = "\n".join(self._dests(r))
        joined = self._joined(r)
        self.assertNotIn("野兽家族 S06E01", dests)
        self.assertNotIn("野兽家族 S06E01_2", dests)
        self.assertTrue((leftover / KINGDOM).exists(), "preview must not move media")
        # Prefer the already present 王者天下 library folder when search identifies it.
        self.assertTrue(
            any("王者天下" in d and "S06E01" in d and "野兽家族" not in d for d in self._dests(r)),
            dests or joined,
        )

    def test_kingdom_without_library_hit_stays_review_not_beast_family(self):
        beast = self.base / "野兽家族 (2016)"
        beast.mkdir()
        (beast / KINGDOM).write_bytes(b"KVID")
        r = self._renamer({
            "Kingdom": {
                "name": "王者天下", "year": 2012, "source": "mock",
                "original_name": "キングダム", "similarity": 0.9,
            },
        })
        r.process_anime_folder(beast)
        dests = "\n".join(self._dests(r))
        joined = self._joined(r)
        self.assertNotIn("野兽家族 S06E01", dests)
        self.assertIn("待确认", joined)
        self.assertTrue((beast / KINGDOM).exists())

    def test_wanjie_second_season_files_are_not_auto_renamed_to_s01_or_s02(self):
        folder = self.base / "万界神主 第二季"
        season = folder / "Season 01"
        season.mkdir(parents=True)
        (season / "万界神主 第二季 S01E01.mkv").write_bytes(b"W1")
        (season / "万界神主 第二季 S01E02.mkv").write_bytes(b"W2")
        r = self._renamer({
            "万界神主 第二季": {
                "name": "万界神主", "year": 2020, "source": "mock",
                "original_name": "Wan Jie Shen Zhu", "similarity": 1.0,
            },
        })
        r.process_anime_folder(folder)
        joined = self._joined(r)
        self.assertIn("季数证据冲突", joined)
        self.assertIn("未按其中任一方自动改季号", joined)
        self.assertEqual(r.recorder.ops, [])
        self.assertTrue((season / "万界神主 第二季 S01E01.mkv").exists())

    def test_mia_and_me_first_vs_s02_stays_review(self):
        folder = self.base / "米娅和我 第一季"
        season = folder / "Season 02"
        season.mkdir(parents=True)
        (season / "米娅和我 第一季 S02E22.mp4").write_bytes(b"M")
        r = self._renamer({
            "米娅和我 第一季": {
                "name": "米娅和我", "year": 2011, "source": "mock",
                "original_name": "Mia and Me", "similarity": 1.0,
            },
        })
        r.process_anime_folder(folder)
        joined = self._joined(r)
        self.assertIn("季数证据冲突", joined)
        self.assertIn("未按其中任一方自动改季号", joined)
        self.assertEqual(r.recorder.ops, [])

    def test_special_s00_under_season01_stays_review(self):
        folder = self.base / "住在拔作岛上的我应该如何是好？"
        season = folder / "Season 01"
        season.mkdir(parents=True)
        (season / "住在拔作岛上的我应该如何是好？ S00E01.mkv").write_bytes(b"S")
        r = self._renamer({
            "住在拔作岛上的我应该如何是好？": {
                "name": "住在拔作岛上的我应该如何是好？", "year": 2022,
                "source": "mock", "original_name": "Nukitashi", "similarity": 1.0,
            },
        })
        r.process_anime_folder(folder)
        joined = self._joined(r)
        self.assertIn("季数证据冲突", joined)
        self.assertIn("未按其中任一方自动改季号", joined)
        self.assertEqual(r.recorder.ops, [])

    def test_kingdom_search_miss_uses_library_aliases_not_beast_family(self):
        """Live miss: search('Kingdom') returned None; 王者天下 was already identified."""
        beast = self.base / "野兽家族 (2016)"
        beast.mkdir()
        leftover = self.base / "野兽家族 (2016) 1"
        leftover.mkdir()
        wz = self.base / "王者天下"
        wz.mkdir()
        (wz / "王者天下 S06E01.mp4").write_bytes(b"WZ")
        for folder in (beast, leftover):
            (folder / KINGDOM).write_bytes(b"KVID")
            (folder / KINGDOM_SC).write_bytes(b"KSUB")
        mapping = {
            "王者天下": {
                "name": "王者天下", "year": 2012, "source": "mock",
                "original_name": "キングダム",
                "alternative_titles": ["Kingdom", "KINGDOM"],
                "similarity": 1.0,
            },
            "野兽家族": {
                "name": "野兽家族", "year": 2016, "source": "mock",
                "original_name": "ビースターズ",
                "alternative_titles": ["BEASTARS", "Beastars"],
                "similarity": 1.0,
            },
            "野兽家族 (2016)": {
                "name": "野兽家族", "year": 2016, "source": "mock",
                "original_name": "ビースターズ",
                "alternative_titles": ["BEASTARS", "Beastars"],
                "similarity": 1.0,
            },
        }
        r = self._renamer(mapping)
        r.process_anime_folder(wz)
        r.process_anime_folder(beast)
        r.process_anime_folder(leftover)
        dests = "\n".join(self._dests(r))
        joined = self._joined(r)
        self.assertNotIn("野兽家族 S06E01", dests)
        self.assertNotIn("野兽家族 S06E01_2", dests)
        self.assertTrue(
            any("王者天下" in d and "S06E01" in d and "野兽家族" not in d for d in self._dests(r)),
            dests or joined,
        )

    def test_foreign_english_title_reviews_when_container_aliases_differ(self):
        beast = self.base / "野兽家族 (2016)"
        beast.mkdir()
        (beast / KINGDOM).write_bytes(b"KVID")
        r = self._renamer({
            "野兽家族": {
                "name": "野兽家族", "year": 2016, "source": "mock",
                "original_name": "ビースターズ",
                "alternative_titles": ["BEASTARS", "Beastars"],
                "similarity": 1.0,
            },
            "野兽家族 (2016)": {
                "name": "野兽家族", "year": 2016, "source": "mock",
                "original_name": "ビースターズ",
                "alternative_titles": ["BEASTARS", "Beastars"],
                "similarity": 1.0,
            },
        })
        r.process_anime_folder(beast)
        dests = "\n".join(self._dests(r))
        joined = self._joined(r)
        self.assertNotIn("野兽家族 S06E01", dests)
        self.assertIn("待确认", joined)
        self.assertTrue((beast / KINGDOM).exists())

    def test_english_release_name_in_matching_chinese_folder_is_kept(self):
        main = self.base / "一拳超人 (2015)"
        main.mkdir()
        fn = "[Group] One Punch Man S01E01.mkv"
        (main / fn).write_bytes(b"OPM")
        r = self._renamer({
            "一拳超人": {
                "name": "一拳超人", "year": 2015, "source": "mock",
                "original_name": "ワンパンマン",
                "alternative_titles": ["One-Punch Man", "One Punch Man"],
                "similarity": 1.0,
            },
            "一拳超人 (2015)": {
                "name": "一拳超人", "year": 2015, "source": "mock",
                "original_name": "ワンパンマン",
                "alternative_titles": ["One-Punch Man", "One Punch Man"],
                "similarity": 1.0,
            },
        })
        r.process_anime_folder(main)
        dests = "\n".join(self._dests(r))
        joined = self._joined(r)
        self.assertFalse(any("title_mismatch" in c for c in r.changes), joined)
        self.assertTrue(any("一拳超人 S01E01" in d for d in self._dests(r)) or "一拳超人 S01E01" in joined, dests or joined)

        self.assertNotIn("待确认（title_mismatch）", joined)


    def test_latin_title_reviews_when_container_aliases_missing(self):
        """Live miss: Kingdom search None; 王者天下 remembered without English alias;
        野兽家族 details have only a Japanese original (no Latin aliases). Must not
        fail-open into 野兽家族."""
        beast = self.base / "野兽家族 (2016)"
        beast.mkdir()
        leftover = self.base / "野兽家族 (2016) 1"
        leftover.mkdir()
        wz = self.base / "王者天下"
        wz.mkdir()
        (wz / "王者天下 S06E01.mp4").write_bytes(b"WZ")
        for folder in (beast, leftover):
            (folder / KINGDOM).write_bytes(b"KVID")
            (folder / KINGDOM_SC).write_bytes(b"KSUB")
        mapping = {
            "王者天下": {
                "name": "王者天下", "year": 2012, "source": "mock",
                "original_name": "キングダム",
                "alternative_titles": [],
                "similarity": 1.0,
            },
            "野兽家族": {
                "name": "野兽家族", "year": 2016, "source": "mock",
                "original_name": "ビースターズ",
                "alternative_titles": [],
                "similarity": 1.0,
            },
            "野兽家族 (2016)": {
                "name": "野兽家族", "year": 2016, "source": "mock",
                "original_name": "ビースターズ",
                "alternative_titles": [],
                "similarity": 1.0,
            },
        }
        r = self._renamer(mapping)
        r.process_anime_folder(wz)
        r.process_anime_folder(beast)
        r.process_anime_folder(leftover)
        dests = "\n".join(self._dests(r))
        joined = self._joined(r)
        self.assertNotIn("野兽家族 S06E01", dests)
        self.assertNotIn("野兽家族 S06E01_2", dests)
        self.assertIn("待确认", joined)
        self.assertIn("title_mismatch", joined)
        self.assertTrue((beast / KINGDOM).exists())
        self.assertTrue((leftover / KINGDOM).exists())

    def test_latin_title_reviews_when_container_search_also_misses(self):
        beast = self.base / "野兽家族 (2016)"
        beast.mkdir()
        (beast / KINGDOM).write_bytes(b"KVID")
        r = self._renamer({})
        r.process_anime_folder(beast)
        dests = "\n".join(self._dests(r))
        joined = self._joined(r)
        self.assertNotIn("野兽家族 S06E01", dests)
        self.assertIn("待确认", joined)
        self.assertIn("title_mismatch", joined)
        self.assertTrue((beast / KINGDOM).exists())

    def test_latin_title_reviews_when_search_returns_container_without_alias(self):
        """A container-named search hit is not enough if the filename is not a known alias."""
        beast = self.base / "野兽家族 (2016)"
        beast.mkdir()
        (beast / KINGDOM).write_bytes(b"KVID")
        r = self._renamer({
            "Kingdom": {
                "name": "野兽家族", "year": 2016, "source": "mock",
                "original_name": "ビースターズ",
                "alternative_titles": [],
                "similarity": 0.1,
            },
            "野兽家族": {
                "name": "野兽家族", "year": 2016, "source": "mock",
                "original_name": "ビースターズ",
                "alternative_titles": [],
                "similarity": 1.0,
            },
            "野兽家族 (2016)": {
                "name": "野兽家族", "year": 2016, "source": "mock",
                "original_name": "ビースターズ",
                "alternative_titles": [],
                "similarity": 1.0,
            },
        })
        r.process_anime_folder(beast)
        dests = "\n".join(self._dests(r))
        joined = self._joined(r)
        self.assertNotIn("野兽家族 S06E01", dests)
        self.assertIn("待确认", joined)
        self.assertIn("title_mismatch", joined)

    def test_english_name_field_can_keep_or_retarget(self):
        """english_name from details is a confident alias even if alternative_titles are empty."""
        main = self.base / "一拳超人 (2015)"
        main.mkdir()
        fn = "[Group] One Punch Man S01E01.mkv"
        (main / fn).write_bytes(b"OPM")
        r = self._renamer({
            "一拳超人": {
                "name": "一拳超人", "year": 2015, "source": "mock",
                "original_name": "ワンパンマン",
                "english_name": "One Punch Man",
                "alternative_titles": [],
                "similarity": 1.0,
            },
            "一拳超人 (2015)": {
                "name": "一拳超人", "year": 2015, "source": "mock",
                "original_name": "ワンパンマン",
                "english_name": "One Punch Man",
                "alternative_titles": [],
                "similarity": 1.0,
            },
        })
        r.process_anime_folder(main)
        dests = "\n".join(self._dests(r))
        joined = self._joined(r)
        self.assertFalse(any("title_mismatch" in c for c in r.changes), joined)
        self.assertTrue(any("一拳超人 S01E01" in d for d in self._dests(r)) or "一拳超人 S01E01" in joined, dests or joined)

        beast = self.base / "野兽家族 (2016)"
        beast.mkdir()
        wz = self.base / "王者天下"
        wz.mkdir()
        (wz / "王者天下 S06E01.mp4").write_bytes(b"WZ")
        (beast / KINGDOM).write_bytes(b"KVID")
        r2 = self._renamer({
            "王者天下": {
                "name": "王者天下", "year": 2012, "source": "mock",
                "original_name": "キングダム",
                "english_name": "Kingdom",
                "alternative_titles": [],
                "similarity": 1.0,
            },
            "野兽家族": {
                "name": "野兽家族", "year": 2016, "source": "mock",
                "original_name": "ビースターズ",
                "alternative_titles": [],
                "similarity": 1.0,
            },
            "野兽家族 (2016)": {
                "name": "野兽家族", "year": 2016, "source": "mock",
                "original_name": "ビースターズ",
                "alternative_titles": [],
                "similarity": 1.0,
            },
        })
        r2.process_anime_folder(wz)
        r2.process_anime_folder(beast)
        dests2 = "\n".join(self._dests(r2))
        self.assertNotIn("野兽家族 S06E01", dests2)
        self.assertTrue(
            any("王者天下" in d and "S06E01" in d and "野兽家族" not in d for d in self._dests(r2)),
            dests2 or self._joined(r2),
        )



    def test_english_folder_and_filename_keep_identified_cn_show(self):
        """Official-suite shape: files named like their English folder stay with the identified CN show."""
        folder = self.base / "Raw Series"
        season = folder / "Season 01"
        season.mkdir(parents=True)
        (season / "Raw Series S01E01.mkv").write_bytes(b"V")
        r = self._renamer({
            "Raw Series": {
                "name": "示例星旅", "year": 2026, "source": "mock",
                "original_name": "Sample Star Trek", "similarity": 1.0,
            },
        })
        r.process_anime_folder(folder)
        dests = "\n".join(self._dests(r))
        joined = self._joined(r)
        self.assertFalse(any("title_mismatch" in c for c in r.changes), joined)
        self.assertTrue(any("示例星旅" in d and "S01E01" in d for d in self._dests(r)) or "示例星旅 S01E01" in joined, dests or joined)



    def test_filename_matching_container_search_query_is_kept(self):
        """After the folder is already the CN name, a prior search query still counts as an alias."""
        folder = self.base / "示例星旅 (2026)"
        season = folder / "Season 01"
        season.mkdir(parents=True)
        (season / "Raw Series - 01.mkv").write_bytes(b"V")
        (season / "Raw Series S01E02_2.mkv").write_bytes(b"V2")
        mapping = {
            "Raw Series": {
                "name": "示例星旅", "year": 2026, "source": "mock",
                "original_name": "Sample Star Trek", "similarity": 1.0,
            },
            "示例星旅": {
                "name": "示例星旅", "year": 2026, "source": "mock",
                "original_name": "Sample Star Trek", "similarity": 1.0,
            },
            "示例星旅 (2026)": {
                "name": "示例星旅", "year": 2026, "source": "mock",
                "original_name": "Sample Star Trek", "similarity": 1.0,
            },
        }
        r = self._renamer(mapping)
        r._remember_identity_result("Raw Series", mapping["Raw Series"], trusted_query_alias=True)
        r.process_anime_folder(folder)
        dests = "\n".join(self._dests(r))
        joined = self._joined(r)
        self.assertFalse(any("title_mismatch" in c for c in r.changes), joined)
        self.assertTrue(any("示例星旅 S01E01" in d for d in self._dests(r)) or "示例星旅 S01E01" in joined, dests or joined)
        self.assertEqual("Raw Series", r._release_title_from_filename("Raw Series S01E02_2.mkv"))



    def test_fresh_search_dicts_still_keep_trusted_folder_query(self):
        """Official suites return a new dict per search_chinese_name call; trusted folder query must survive."""
        folder = self.base / "Raw Series"
        season = folder / "Season 01"
        season.mkdir(parents=True)
        (season / "Raw Series - 01.mkv").write_bytes(b"V")
        r = AnimeRenamer(str(self.base), tmdb_api_key="", dry_run=True, data_source="bangumi")
        r.search_chinese_name = lambda _: {
            "name": "示例星旅", "year": 2026, "source": "synthetic",
            "original_name": "示例星旅", "similarity": 1,
        }
        r.process_anime_folder(folder)
        dests = "\n".join(self._dests(r))
        joined = self._joined(r)
        self.assertFalse(any("title_mismatch" in c for c in r.changes), joined)
        self.assertTrue(any("示例星旅" in d and "S01E01" in d for d in self._dests(r)) or "示例星旅 S01E01" in joined, dests or joined)






class OverholdIdentityKeepTests(unittest.TestCase):
    """Tighten three easy-first over-holds without reopening Kingdom fail-open."""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.base = Path(self.td.name)
        self.addCleanup(self.td.cleanup)

    def _renamer(self, search_map=None):
        r = AnimeRenamer(str(self.base), tmdb_api_key="", dry_run=True, data_source="bangumi")
        mapping = search_map or {}

        def fake_search(name):
            if name in mapping:
                return mapping[name]
            # Also allow cleaned folder queries used by some call sites.
            from anime_renamer import folder_search_query
            cleaned = folder_search_query(name)
            if cleaned in mapping:
                return mapping[cleaned]
            return mapping.get(name)

        r.search_chinese_name = fake_search
        return r

    def _joined(self, r):
        dests = "\n".join((op.get("dst") or "") for op in r.recorder.ops)
        return "\n".join(r.changes) + "\n" + dests

    def _dests(self, r):
        return [op.get("dst") or "" for op in r.recorder.ops]

    def test_folder_title_token_keeps_mechanical_under_mechanical_universe(self):
        folder = self.base / "The Mechanical Universe (1985) 1"
        folder.mkdir()
        fn = "[Comicat][Mechanical][01][1080P][BIG5][MP4].mp4"
        (folder / fn).write_bytes(b"V")
        hit = {
            "name": "The Mechanical Universe", "year": 1985, "source": "mock",
            "id": 9001, "original_name": "The Mechanical Universe",
            "alternative_titles": [], "similarity": 1.0,
        }
        r = self._renamer({
            "The Mechanical Universe (1985) 1": dict(hit),
            "The Mechanical Universe": dict(hit),
            "Mechanical": None,
        })
        r.process_anime_folder(folder)
        joined = self._joined(r)
        self.assertFalse(any("title_mismatch" in c for c in r.changes), joined)
        self.assertNotIn("未能确认属于该目录", joined)

    def test_generic_latin_token_does_not_token_keep(self):
        r = AnimeRenamer("/tmp", tmdb_api_key="", dry_run=True, data_source="bangumi")
        self.assertFalse(
            r._filename_token_matches_container("special", "The Mechanical Universe", None)
        )
        self.assertFalse(
            r._filename_token_matches_container("The Movie", "The Mechanical Universe", None)
        )
        self.assertFalse(
            r._filename_token_matches_container("and", "The Mechanical Universe", None)
        )
        self.assertTrue(
            r._filename_token_matches_container("Mechanical", "The Mechanical Universe", None)
        )
        self.assertFalse(
            r._filename_token_matches_container("Tintin", "丁丁在鲨鱼湖", None)
        )

    def test_tintin_english_in_cn_folder_still_reviews_without_id_or_alias(self):
        folder = self.base / "丁丁在鲨鱼湖"
        folder.mkdir()
        fn = "Tintin and the Lake of Sharks 1080P SWEDISH. DANISH.FRENCH.ENGLISH.CUSTOM.mkv"
        (folder / fn).write_bytes(b"V")
        r = self._renamer({
            "丁丁在鲨鱼湖": {
                "name": "丁丁在鲨鱼湖", "year": 1972, "source": "mock",
                "id": 7001, "original_name": "Tintin et le lac aux requins",
                "alternative_titles": [], "similarity": 1.0,
            },
            "Tintin and the Lake of Sharks SWEDISH. DANISH.FRENCH.ENGLISH.CUSTOM": None,
            "Tintin and the Lake of Sharks": None,
        })
        r.process_anime_folder(folder)
        joined = self._joined(r)
        self.assertIn("title_mismatch", joined)
        self.assertTrue((folder / fn).exists())

    def test_romaji_same_work_id_keeps_container(self):
        folder = self.base / "现在多闻君是哪一面!"
        folder.mkdir()
        fn = "[LoliHouse] Tamon-kun Ima Docchi - 01 [WebRip 1080p HEVC-10bit AAC SRTx2].mkv"
        (folder / fn).write_bytes(b"V")
        shared = {
            "name": "现在多闻君是哪一面!", "year": 2025, "source": "mock",
            "id": 81001, "original_name": "タモンくん今どっち!?",
            # Alias proof required; score-only same-id keep was the Kingdom live hole.
            "alternative_titles": ["Tamon-kun Ima Docchi", "Tamon kun Ima Docchi"],
            "similarity": 1.0,
        }
        r = self._renamer({
            "现在多闻君是哪一面!": dict(shared),
            "Tamon kun Ima Docchi": dict(shared),
            "Tamon-kun Ima Docchi": dict(shared),
        })
        r.process_anime_folder(folder)
        joined = self._joined(r)
        self.assertFalse(any("title_mismatch" in c for c in r.changes), joined)

    def test_romaji_search_miss_stays_review(self):
        folder = self.base / "现在多闻君是哪一面!"
        folder.mkdir()
        fn = "[LoliHouse] Tamon-kun Ima Docchi - 01 [WebRip 1080p HEVC-10bit AAC SRTx2].mkv"
        (folder / fn).write_bytes(b"V")
        shared = {
            "name": "现在多闻君是哪一面!", "year": 2025, "source": "mock",
            "id": 81001, "original_name": "タモンくん今どっち!?",
            "alternative_titles": [], "similarity": 1.0,
        }
        r = self._renamer({
            "现在多闻君是哪一面!": dict(shared),
            "Tamon kun Ima Docchi": None,
        })
        r.process_anime_folder(folder)
        joined = self._joined(r)
        self.assertIn("title_mismatch", joined)

    def test_romaji_different_work_id_stays_review(self):
        folder = self.base / "现在多闻君是哪一面!"
        folder.mkdir()
        fn = "[LoliHouse] Tamon-kun Ima Docchi - 01 [WebRip 1080p HEVC-10bit AAC SRTx2].mkv"
        (folder / fn).write_bytes(b"V")
        r = self._renamer({
            "现在多闻君是哪一面!": {
                "name": "现在多闻君是哪一面!", "year": 2025, "source": "mock",
                "id": 81001, "original_name": "タモンくん今どっち!?",
                "alternative_titles": [], "similarity": 1.0,
            },
            "Tamon kun Ima Docchi": {
                "name": "别的作品", "year": 1999, "source": "mock",
                "id": 99999, "original_name": "Other",
                "alternative_titles": [], "similarity": 1.0,
            },
        })
        r.process_anime_folder(folder)
        joined = self._joined(r)
        self.assertIn("title_mismatch", joined)

    def test_alternate_cn_same_work_id_keeps_marie(self):
        folder = self.base / "人形机器人玛丽 (2025)"
        folder.mkdir()
        fn = "[LoliHouse] Kikaijikake no Marie - 01 [WebRip 1080p HEVC-10bit AAC ASSx2].mkv"
        (folder / fn).write_bytes(b"V")
        r = self._renamer({
            "人形机器人玛丽": {
                "name": "人形机器人玛丽", "year": 2025, "source": "mock",
                "id": 52001, "original_name": "機械仕掛けのマリー",
                "alternative_titles": [], "similarity": 1.0,
            },
            "人形机器人玛丽 (2025)": {
                "name": "人形机器人玛丽", "year": 2025, "source": "mock",
                "id": 52001, "original_name": "機械仕掛けのマリー",
                "alternative_titles": [], "similarity": 1.0,
            },
            "Kikaijikake no Marie": {
                "name": "机械女仆·玛丽", "year": 2025, "source": "mock",
                "id": 52001, "original_name": "機械仕掛けのマリー",
                "alternative_titles": [], "similarity": 1.0,
            },
        })
        r.process_anime_folder(folder)
        joined = self._joined(r)
        self.assertFalse(any("title_mismatch" in c for c in r.changes), joined)

    def test_alternate_cn_different_work_id_stays_review(self):
        folder = self.base / "人形机器人玛丽 (2025)"
        folder.mkdir()
        fn = "[LoliHouse] Kikaijikake no Marie - 01 [WebRip 1080p HEVC-10bit AAC ASSx2].mkv"
        (folder / fn).write_bytes(b"V")
        r = self._renamer({
            "人形机器人玛丽": {
                "name": "人形机器人玛丽", "year": 2025, "source": "mock",
                "id": 52001, "original_name": "機械仕掛けのマリー",
                "alternative_titles": [], "similarity": 1.0,
            },
            "人形机器人玛丽 (2025)": {
                "name": "人形机器人玛丽", "year": 2025, "source": "mock",
                "id": 52001, "original_name": "機械仕掛けのマリー",
                "alternative_titles": [], "similarity": 1.0,
            },
            "Kikaijikake no Marie": {
                "name": "机械女仆·玛丽", "year": 2025, "source": "mock",
                "id": 88888, "original_name": "別作品",
                "alternative_titles": [], "similarity": 1.0,
            },
        })
        r.process_anime_folder(folder)
        joined = self._joined(r)
        self.assertIn("title_mismatch", joined)

    def test_kingdom_aliases_missing_still_reviews_after_overhold_tighten(self):
        beast = self.base / "野兽家族 (2016)"
        beast.mkdir()
        (beast / KINGDOM).write_bytes(b"KVID")
        r = self._renamer({
            "野兽家族": {
                "name": "野兽家族", "year": 2016, "source": "mock", "id": 1001,
                "original_name": "ビースターズ",
                "alternative_titles": [], "similarity": 1.0,
            },
            "野兽家族 (2016)": {
                "name": "野兽家族", "year": 2016, "source": "mock", "id": 1001,
                "original_name": "ビースターズ",
                "alternative_titles": [], "similarity": 1.0,
            },
            "Kingdom": None,
        })
        r.process_anime_folder(beast)
        joined = self._joined(r)
        dests = "\n".join(self._dests(r))
        self.assertNotIn("野兽家族 S06E01", dests)
        self.assertIn("title_mismatch", joined)




class KingdomSilentKeepRegressionTests(unittest.TestCase):
    """OVERHOLD live miss: same-id keep must not swallow Kingdom into 野兽家族."""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.base = Path(self.td.name)
        self.addCleanup(self.td.cleanup)

    def _renamer(self, search_map=None):
        r = AnimeRenamer(str(self.base), tmdb_api_key="", dry_run=True, data_source="bangumi")
        mapping = search_map or {}

        def fake_search(name):
            if name in mapping:
                return mapping[name]
            from anime_renamer import folder_search_query
            cleaned = folder_search_query(name)
            if cleaned in mapping:
                return mapping[cleaned]
            return mapping.get(name)

        r.search_chinese_name = fake_search
        return r

    def _dests(self, r):
        return [op.get("dst") or "" for op in r.recorder.ops]

    def _joined(self, r):
        return "\n".join(r.changes) + "\n" + "\n".join(self._dests(r))

    def test_kingdom_search_returning_container_same_id_does_not_silent_keep(self):
        """Live-shaped poison: search('Kingdom') returns 野兽家族 with the folder's id."""
        beast = self.base / "野兽家族 (2016)"
        beast.mkdir()
        (beast / KINGDOM).write_bytes(b"KVID")
        wz = self.base / "王者天下"
        wz.mkdir()
        (wz / "王者天下 S06E01.mp4").write_bytes(b"WZ")
        mapping = {
            "王者天下": {
                "name": "王者天下", "year": 2012, "source": "mock", "id": 111,
                "original_name": "キングダム",
                "english_name": "Kingdom",
                "alternative_titles": ["Kingdom"],
                "similarity": 1.0,
            },
            "野兽家族": {
                "name": "野兽家族", "year": 2016, "source": "mock", "id": 222,
                "original_name": "ビースターズ",
                "alternative_titles": [], "similarity": 1.0,
            },
            "野兽家族 (2016)": {
                "name": "野兽家族", "year": 2016, "source": "mock", "id": 222,
                "original_name": "ビースターズ",
                "alternative_titles": [], "similarity": 1.0,
            },
            # Noisy hit: same id/name as the wrong container (OVERHOLD same-id hole).
            "Kingdom": {
                "name": "野兽家族", "year": 2016, "source": "mock", "id": 222,
                "original_name": "ビースターズ",
                "alternative_titles": [], "similarity": 0.1,
            },
        }
        r = self._renamer(mapping)
        r.process_anime_folder(wz)
        r.process_anime_folder(beast)
        dests = "\n".join(self._dests(r))
        joined = self._joined(r)
        self.assertNotIn("野兽家族 S06E01", dests)
        self.assertFalse(
            any("野兽家族" in d and "S06E01" in d for d in self._dests(r)),
            dests or joined,
        )
        # Prefer confident retarget to in-library 王者天下, else title_mismatch review.
        retarget = any("王者天下" in d and "S06E01" in d and "野兽家族" not in d for d in self._dests(r))
        reviewed = "title_mismatch" in joined
        self.assertTrue(retarget or reviewed, joined)
        if retarget:
            self.assertTrue(
                any("王者天下" in d and "S06E01" in d for d in self._dests(r)),
                dests,
            )


    def test_kingdomfix_live_high_conf_poison_without_latin_alias_on_wangzhe(self):
        """KINGDOMFIX live inputs (from console/plan), not the weak-score unit case.

        Live shape:
        - 王者天下 folder searched earlier (TMDB, 原名 キングダム only — no Latin alias
          visible in console); remembered without english_name/Kingdom alt.
        - 野兽家族 (2016) already canonical CN folder (skip folder search).
        - Filename search('Kingdom') returns the *container* work with the same
          catalog id and high confidence/similarity (poison).
        Prior unit test used similarity=0.1 plus english_name=Kingdom on 王者天下,
        so the score+no-competitor keep path never failed. This fixture must not
        silently plan into 野兽家族 (retarget if confident, else title_mismatch).
        """
        beast = self.base / "野兽家族 (2016)"
        beast.mkdir()
        (beast / KINGDOM).write_bytes(b"KVID")
        leftover = self.base / "野兽家族 (2016) 1"
        leftover.mkdir()
        (leftover / KINGDOM).write_bytes(b"KVID2")
        wz = self.base / "王者天下"
        wz.mkdir()
        (wz / "王者天下 S06E01.mp4").write_bytes(b"WZ")
        mapping = {
            "王者天下": {
                "name": "王者天下", "year": 2012, "source": "tmdb", "id": 111,
                "original_name": "キングダム",
                # Live console only showed 原名; no english_name / Kingdom alt.
                "alternative_titles": [],
                "similarity": 1.0, "confidence": "high",
            },
            "野兽家族": {
                "name": "野兽家族", "year": 2016, "source": "tmdb", "id": 222,
                "original_name": "ビースターズ",
                "english_name": "BEASTARS",
                "alternative_titles": ["BEASTARS", "Beastars"],
                "similarity": 1.0, "confidence": "high",
            },
            "野兽家族 (2016)": {
                "name": "野兽家族", "year": 2016, "source": "tmdb", "id": 222,
                "original_name": "ビースターズ",
                "english_name": "BEASTARS",
                "alternative_titles": ["BEASTARS", "Beastars"],
                "similarity": 1.0, "confidence": "high",
            },
            "Kingdom": {
                "name": "野兽家族", "year": 2016, "source": "tmdb", "id": 222,
                "original_name": "ビースターズ",
                "alternative_titles": [],
                "similarity": 0.82, "confidence": "high",
            },
        }
        r = self._renamer(mapping)
        r.process_anime_folder(wz)
        r.process_anime_folder(beast)
        r.process_anime_folder(leftover)
        dests = "\n".join(self._dests(r))
        joined = self._joined(r)
        self.assertNotIn("野兽家族 S06E01", dests)
        self.assertNotIn("野兽家族 S06E01_2", dests)
        self.assertFalse(
            any("野兽家族" in d and "S06E01" in d for d in self._dests(r)),
            dests or joined,
        )
        retarget = any(
            "王者天下" in d and "S06E01" in d and "野兽家族" not in d
            for d in self._dests(r)
        )
        reviewed = "title_mismatch" in joined
        self.assertTrue(retarget or reviewed, joined)

    def test_livefaithful_kingdom_animal_kingdom_token_does_not_silent_keep(self):
        """LIVEFAITHFUL console path (real TMDB shape), not Beastars poison.

        Live (SHA ac342794…): search('Kingdom') and search('野兽家族') both return
        TMDB id 66025 野兽家族 / original+english 'Animal Kingdom' (US drama),
        confidence high, similarity ~0.67. Filename token 'kingdom' then matched
        a word inside english_name 'Animal Kingdom' via _filename_token_matches_container,
        so _same_work_id_allows_keep kept the container and planned 78/78 into
        野兽家族 Season 06 with 0 review. Prior live-faithful unit used Beastars
        JP original / BEASTARS english (no 'kingdom' word), so token-keep never
        fired and the suite stayed green while live still failed.

        With in-library 王者天下 carrying latin alias Kingdom, expect retarget
        (or title_mismatch), never silent 野兽家族 S06.
        """
        beast = self.base / "野兽家族 (2016)"
        beast.mkdir()
        (beast / KINGDOM).write_bytes(b"KVID")
        leftover = self.base / "野兽家族 (2016) 1"
        leftover.mkdir()
        (leftover / KINGDOM).write_bytes(b"KVID2")
        wz = self.base / "王者天下"
        wz.mkdir()
        (wz / "王者天下 S06E01.mp4").write_bytes(b"WZ")
        animal_kingdom = {
            "name": "野兽家族", "year": 2016, "source": "tmdb", "id": 66025,
            "original_name": "Animal Kingdom",
            "english_name": "Animal Kingdom",
            "alternative_titles": ["Królestwo zwierząt", "Împaratia fiarelor"],
            "similarity": 0.6666666666666666, "confidence": "high",
        }
        mapping = {
            "王者天下": {
                "name": "王者天下", "year": 2012, "source": "tmdb", "id": 46437,
                "original_name": "キングダム",
                "english_name": "Kingdom",
                "alternative_titles": ["Kingdom", "Kingudamu"],
                "similarity": 1.0, "confidence": "high",
            },
            "野兽家族": dict(animal_kingdom),
            "野兽家族 (2016)": dict(animal_kingdom),
            # Live: bare 'Kingdom' resolves to Animal Kingdom / 野兽家族, same id.
            "Kingdom": dict(animal_kingdom),
        }
        r = self._renamer(mapping)
        r.process_anime_folder(wz)
        r.process_anime_folder(beast)
        r.process_anime_folder(leftover)
        dests = "\n".join(self._dests(r))
        joined = self._joined(r)
        self.assertFalse(
            any("野兽家族" in d and "S06" in d for d in self._dests(r)),
            dests or joined,
        )
        self.assertNotIn("野兽家族 S06E01", dests)
        self.assertNotIn("野兽家族 S06E01_2", dests)
        retarget = any(
            "王者天下" in d and "S06E01" in d and "野兽家族" not in d
            for d in self._dests(r)
        )
        reviewed = "title_mismatch" in joined
        self.assertTrue(retarget or reviewed, joined)

    def test_animal_kingdom_english_alias_does_not_token_keep_bare_kingdom(self):
        """Unit guard for the LIVEFAITHFUL token hole (Kingdom ⊂ Animal Kingdom)."""
        r = AnimeRenamer("/tmp", tmdb_api_key="", dry_run=True, data_source="bangumi")
        animal = {
            "name": "野兽家族",
            "english_name": "Animal Kingdom",
            "alternative_titles": ["Animal Kingdom"],
            "search_queries": [],
        }
        self.assertFalse(
            r._filename_token_matches_container("Kingdom", "野兽家族", animal)
        )
        # Folder-title Latin keep (Mechanical) must stay permissive.
        self.assertTrue(
            r._filename_token_matches_container(
                "Mechanical", "The Mechanical Universe", None
            )
        )
        # Full english alias under CN folder still keeps.
        self.assertTrue(
            r._filename_token_matches_container(
                "Animal Kingdom", "野兽家族", animal
            )
        )


    def test_tamon_romaji_leftover_keeps_under_cn_folder_aliases(self):
        """ANIMALKINGDOMFIX live false over-hold: leftover 现在多闻君是哪一面! 1.

        Live TMDB: file title Tamon kun Ima Docchi and folder 现在多闻君是哪一面! share
        id 276393; english_name is Tamon's B-Side (not the romaji). Multi-token
        romaji must still token-keep via API aliases; bare Kingdom must not.
        """
        can = self.base / "现在多闻君是哪一面! (2026)"
        can.mkdir()
        (can / "x.mp4").write_bytes(b"C")
        left = self.base / "现在多闻君是哪一面! 1"
        left.mkdir()
        fn = "[LoliHouse] Tamon-kun Ima Docchi - 01 [WebRip 1080p HEVC-10bit AAC SRTx2].mkv"
        (left / fn).write_bytes(b"V")
        hit = {
            "name": "现在的是哪一个多闻！ ？", "year": 2026, "source": "tmdb", "id": 276393,
            "original_name": "多聞くん今どっち！？",
            "english_name": "Tamon's B-Side",
            "alternative_titles": [
                "现在多闻君是哪一面！？",
                "Tamon's B-Side, Which Face Does Tamon Have Now?",
                "Tamon s B-side",
            ],
            "similarity": 0.55, "confidence": "high",
        }
        file_hit = dict(hit)
        file_hit["similarity"] = 0.0
        file_hit["confidence"] = "medium"
        r = self._renamer({
            "现在多闻君是哪一面!": dict(hit),
            "现在多闻君是哪一面! (2026)": dict(hit),
            "现在多闻君是哪一面! 1": dict(hit),
            "Tamon kun Ima Docchi": dict(file_hit),
        })
        r.process_anime_folder(can)
        r.process_anime_folder(left)
        joined = self._joined(r)
        self.assertFalse(any("title_mismatch" in c for c in r.changes), joined)
        self.assertTrue(
            any("现在多闻君是哪一面!" in d and "S01E01" in d for d in self._dests(r)),
            "\n".join(self._dests(r)),
        )

    def test_mamonogurai_romaji_leftover_keeps_under_cn_folder_aliases(self):
        """ANIMALKINGDOMFIX live false over-hold: leftover 吞噬魔物… (2026) 1.

        Live TMDB id 310921; english Monster Eater; alt includes longer romaji
        Mamonogurai no Boukensha: Ore dake…. File title is the short romaji.
        Must keep/merge, not title_mismatch.
        """
        can = self.base / "吞噬魔物的冒险者～只有我能通过吞噬魔物变强～ (2026)"
        can.mkdir()
        (can / "x.mp4").write_bytes(b"C")
        left = self.base / "吞噬魔物的冒险者～只有我能通过吞噬魔物变强～ (2026) 1"
        left.mkdir()
        fn = "[LoliHouse] Mamonogurai no Boukensha - 01 [WebRip 1080p HEVC-10bit AAC SRTx2].mkv"
        (left / fn).write_bytes(b"V")
        hit = {
            "name": "吞噬魔物的冒险者～只有我能通过吞噬魔物变强～", "year": 2026,
            "source": "tmdb", "id": 310921,
            "original_name": "魔物喰らいの冒険者～俺だけ魔物を喰らって強くなる～",
            "english_name": "Monster Eater",
            "alternative_titles": [
                "Mamonogurai no Boukensha: Ore dake Mamono wo Kuratte Tsuyoku Naru",
                "Monster Eater Adventurer",
                "Monster Eater",
            ],
            "similarity": 1.0, "confidence": "high",
        }
        file_hit = dict(hit)
        file_hit["similarity"] = 0.04
        file_hit["confidence"] = "medium"
        r = self._renamer({
            "吞噬魔物的冒险者～只有我能通过吞噬魔物变强～": dict(hit),
            "吞噬魔物的冒险者～只有我能通过吞噬魔物变强～ (2026)": dict(hit),
            "吞噬魔物的冒险者～只有我能通过吞噬魔物变强～ (2026) 1": dict(hit),
            "Mamonogurai no Boukensha": dict(file_hit),
        })
        r.process_anime_folder(can)
        r.process_anime_folder(left)
        joined = self._joined(r)
        self.assertFalse(any("title_mismatch" in c for c in r.changes), joined)
        self.assertTrue(
            any("吞噬魔物" in d and "S01E01" in d for d in self._dests(r)),
            "\n".join(self._dests(r)),
        )

    def test_multi_token_romaji_token_keep_but_bare_kingdom_still_strict(self):
        r = AnimeRenamer("/tmp", tmdb_api_key="", dry_run=True, data_source="bangumi")
        tamon = {
            "name": "现在多闻君是哪一面!",
            "english_name": "Tamon's B-Side",
            "alternative_titles": ["Tamon s B-side"],
            "search_queries": [],
        }
        mamono = {
            "name": "吞噬魔物的冒险者～只有我能通过吞噬魔物变强～",
            "english_name": "Monster Eater",
            "alternative_titles": [
                "Mamonogurai no Boukensha: Ore dake Mamono wo Kuratte Tsuyoku Naru",
            ],
            "search_queries": [],
        }
        animal = {
            "name": "野兽家族",
            "english_name": "Animal Kingdom",
            "alternative_titles": ["Animal Kingdom"],
            "search_queries": [],
        }
        self.assertTrue(
            r._filename_token_matches_container("Tamon kun Ima Docchi", "现在多闻君是哪一面!", tamon)
        )
        self.assertTrue(
            r._filename_token_matches_container(
                "Mamonogurai no Boukensha",
                "吞噬魔物的冒险者～只有我能通过吞噬魔物变强～",
                mamono,
            )
        )
        self.assertFalse(
            r._filename_token_matches_container("Kingdom", "野兽家族", animal)
        )
        self.assertTrue(
            r._filename_token_matches_container(
                "Mechanical", "The Mechanical Universe", None
            )
        )


    def test_alternate_cn_same_id_still_keeps_when_display_names_differ(self):
        folder = self.base / "人形机器人玛丽 (2025)"
        folder.mkdir()
        fn = "[LoliHouse] Kikaijikake no Marie - 01 [WebRip 1080p HEVC-10bit AAC ASSx2].mkv"
        (folder / fn).write_bytes(b"V")
        r = self._renamer({
            "人形机器人玛丽": {
                "name": "人形机器人玛丽", "year": 2025, "source": "mock",
                "id": 52001, "original_name": "機械仕掛けのマリー",
                "alternative_titles": [], "similarity": 1.0,
            },
            "人形机器人玛丽 (2025)": {
                "name": "人形机器人玛丽", "year": 2025, "source": "mock",
                "id": 52001, "original_name": "機械仕掛けのマリー",
                "alternative_titles": [], "similarity": 1.0,
            },
            "Kikaijikake no Marie": {
                "name": "机械女仆·玛丽", "year": 2025, "source": "mock",
                "id": 52001, "original_name": "機械仕掛けのマリー",
                "alternative_titles": [], "similarity": 1.0,
            },
        })
        r.process_anime_folder(folder)
        joined = self._joined(r)
        self.assertFalse(any("title_mismatch" in c for c in r.changes), joined)



if __name__ == "__main__":
    unittest.main(verbosity=2)
