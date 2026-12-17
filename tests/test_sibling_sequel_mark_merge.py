#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""同级目录合并：续作标记不一致时不自动合并（隔离测试，假文件）。

覆盖：
- 标记不一致：find_existing_same_work_folder 不返回对方目录，并记下源目录待确认原因
- 两边都无续作标记：仍可按原同作品逻辑找到同级目录
- 两边同一续作标记：仍可合并查找
- 目录名 _2/_3 冲突后缀不是续作标记
- 跟随字幕与 zip/rar/7z（含字体包名）留在源系列目录侧（不规划进对方）
不写死真实作品名；不调用 --execute。
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from anime_renamer import (
    AnimeRenamer,
    sequel_mark_identity_review_issue,
    sequel_mark_numbers,
    sequel_marks_disagree,
    sequel_season_marks,
    titles_are_same_work,
)


def _touch(p: Path, data: bytes = b"diag"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


class SequelMarkHelperTests(unittest.TestCase):
    def test_disagree_one_sided_mark(self):
        self.assertTrue(sequel_marks_disagree("Alpha Show", "Alpha Show Ⅱ"))
        self.assertTrue(sequel_marks_disagree("Alpha Show", "Alpha Show II"))
        issue = sequel_mark_identity_review_issue("Alpha Show", "Alpha Show Ⅱ (2025)")
        self.assertIn("续作标记不一致", issue)

    def test_agree_both_empty_or_same(self):
        self.assertFalse(sequel_marks_disagree("Alpha Show", "Alpha Show (2024)"))
        self.assertFalse(sequel_marks_disagree("Alpha Show Ⅱ", "Alpha Show II (2025)"))
        self.assertEqual(sequel_mark_identity_review_issue("Alpha Show", "Alpha Show (2024)"), "")

    def test_conflict_suffix_not_sequel(self):
        # _2 / _3 是冲突后缀，不应单独构成续作标记
        self.assertEqual(sequel_mark_numbers("Alpha Show_2"), set())
        self.assertEqual(sequel_mark_numbers("Alpha Show_3"), set())
        self.assertFalse(sequel_marks_disagree("Alpha Show", "Alpha Show_2"))
        marks = sequel_season_marks("Alpha Show_2")
        self.assertFalse(any(n >= 2 for _, n in marks))


class SiblingSequelMarkMergeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _renamer(self):
        r = AnimeRenamer(str(self.root), tmdb_api_key="", dry_run=True, data_source="bangumi")
        r.changes = []
        return r

    def test_disagree_marks_do_not_merge(self):
        parent = self.root / "Parent Alpha Show"
        sequel = self.root / "Parent Alpha Show Ⅱ"
        parent.mkdir()
        sequel.mkdir()
        _touch(parent / "Season 01" / "Parent Alpha Show S01E01.mkv")
        _touch(parent / "Season 01" / "Parent Alpha Show S01E01.ass")
        _touch(parent / "Season 01" / "Parent Alpha Show S01E01.zip")
        _touch(parent / "Season 01" / "Parent Alpha Show S01E01.fonts.7z")
        _touch(sequel / "Season 01" / "Parent Alpha Show Ⅱ S01E01.mkv")

        # 相似度应足以触发 titles_are_same_work（否则测不到合并守卫）
        self.assertTrue(titles_are_same_work(parent.name, sequel.name))

        r = self._renamer()
        found = r.find_existing_same_work_folder(
            self.root, parent.name, year=None, exclude=parent,
        )
        self.assertIsNone(found, msg="续作标记不一致时不应返回同级合并目标")
        pending = getattr(r, "_pending_sequel_mark_issues", {}) or {}
        keys = list(pending.keys())
        self.assertTrue(keys, msg="应记下源目录的续作标记待确认原因")
        self.assertIn("续作标记不一致", next(iter(pending.values())))

    def test_both_unmarked_still_merge(self):
        a = self.root / "Plain Show Title"
        b = self.root / "Plain Show Title (2024)"
        a.mkdir()
        b.mkdir()
        _touch(a / "Season 01" / "x.mkv")
        _touch(b / "Season 01" / "y.mkv")
        self.assertTrue(titles_are_same_work(a.name, "Plain Show Title"))
        r = self._renamer()
        found = r.find_existing_same_work_folder(
            self.root, a.name, year=2024, exclude=a,
        )
        self.assertIsNotNone(found)
        self.assertEqual(found.resolve(), b.resolve())
        pending = getattr(r, "_pending_sequel_mark_issues", {}) or {}
        self.assertFalse(pending)

    def test_same_sequel_mark_still_merge(self):
        a = self.root / "Marked Show Ⅱ"
        b = self.root / "Marked Show II (2025)"
        a.mkdir()
        b.mkdir()
        _touch(a / "Season 01" / "x.mkv")
        _touch(b / "Season 01" / "y.mkv")
        self.assertEqual(sequel_mark_numbers(a.name), {2})
        self.assertEqual(sequel_mark_numbers(b.name), {2})
        r = self._renamer()
        found = r.find_existing_same_work_folder(
            self.root, a.name, year=2025, exclude=a,
        )
        self.assertIsNotNone(found)
        self.assertEqual(found.resolve(), b.resolve())

    def test_conflict_suffix_directory_not_treated_as_sequel_target(self):
        # 带 _2 的目录本身会被 is_leftover_suffixed_name 跳过，不能当合并目标
        a = self.root / "Suffix Show"
        b = self.root / "Suffix Show_2"
        a.mkdir()
        b.mkdir()
        _touch(a / "Season 01" / "x.mkv")
        _touch(b / "Season 01" / "y.mkv")
        r = self._renamer()
        found = r.find_existing_same_work_folder(
            self.root, a.name, year=None, exclude=a,
        )
        self.assertIsNone(found)
        # 且 _2 名本身不含续作标记
        self.assertFalse(sequel_marks_disagree(a.name, b.name))

    def test_sidecar_files_remain_under_source_when_disagree(self):
        """守卫只阻止合并查找；源树内视频与跟随文件仍在原系列目录。"""
        parent = self.root / "Bundle Alpha"
        sequel = self.root / "Bundle Alpha Ⅱ"
        parent.mkdir()
        sequel.mkdir()
        video = parent / "Season 01" / "Bundle Alpha S01E01.mkv"
        ass = parent / "Season 01" / "Bundle Alpha S01E01.ass"
        z = parent / "Season 01" / "Bundle Alpha S01E01.zip"
        font = parent / "Season 01" / "Bundle Alpha S01E01 [Fonts].7z"
        for p in (video, ass, z, font):
            _touch(p)
        _touch(sequel / "Season 01" / "Bundle Alpha Ⅱ S01E01.mkv")

        r = self._renamer()
        found = r.find_existing_same_work_folder(
            self.root, parent.name, year=None, exclude=parent,
        )
        self.assertIsNone(found)
        for p in (video, ass, z, font):
            self.assertTrue(p.is_file(), msg=f"跟随文件应仍在原地: {p}")
            self.assertEqual(p.parent, video.parent)


if __name__ == "__main__":
    unittest.main(verbosity=2)
