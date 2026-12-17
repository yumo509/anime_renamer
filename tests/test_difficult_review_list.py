#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""少量疑难待确认清单：隔离测试（假文件，无交互，不 --execute）。"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from anime_renamer import (
    AnimeRenamer,
    DIFFICULT_REVIEW_MINORITY_VIDEO_THRESHOLD,
    build_difficult_review_basename_index,
    build_difficult_review_entries,
    difficult_review_category,
    format_difficult_review_report,
    is_sequel_bundle_sidecar,
    resolve_difficult_review_path,
)


def _touch(p: Path, data: bytes = b"diag"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


class DifficultReviewCategoryTests(unittest.TestCase):
    def test_include_sequel_mark_identity(self):
        cat = difficult_review_category(
            "续作标记不一致（sequel_mark_identity）：Alpha / Alpha Ⅱ，不自动合并"
        )
        self.assertIsNotNone(cat)
        self.assertEqual(cat[0], "sequel_mark_identity")

    def test_exclude_duplicate_inferior(self):
        self.assertIsNone(
            difficult_review_category("duplicate_version_inferior: lower resolution")
        )
        self.assertIsNone(
            difficult_review_category("同集较差版本不归档: a.mkv （保留 b.mkv；reason）")
        )

    def test_exclude_qb_and_series_sequel_rule(self):
        self.assertIsNone(difficult_review_category("qB 未下载完：foo.mkv"))
        self.assertIsNone(
            difficult_review_category(
                "续作系列目录待确认: foo.mkv（源系列目录带续作标记且目标为 Season 01）"
            )
        )


class DifficultReviewExpandTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_folder_review_lists_inner_videos_and_sidecars(self):
        series = self.root / "Parent Alpha Show"
        s01 = series / "Season 01"
        s02 = series / "Season 02"
        v1 = s01 / "Parent Alpha Show S01E01.mkv"
        v2 = s02 / "Parent Alpha Show S02E01.mkv"
        _touch(v1)
        _touch(v2)
        _touch(s01 / "Parent Alpha Show S01E01.ass")
        _touch(s01 / "Parent Alpha Show S01E01.zip")
        _touch(s01 / "Parent Alpha Show S01E01.fonts.7z")

        issue = "续作标记不一致（sequel_mark_identity）：Parent Alpha Show / Parent Alpha Show Ⅱ，不自动合并"
        entries = build_difficult_review_entries([(str(series), issue)])
        self.assertEqual(len(entries), 1)
        e = entries[0]
        self.assertEqual(e["code"], "sequel_mark_identity")
        self.assertEqual(e["video_count"], 2)
        paths = {Path(v["path"]).name for v in e["videos"]}
        self.assertEqual(paths, {"Parent Alpha Show S01E01.mkv", "Parent Alpha Show S02E01.mkv"})
        v1_entry = next(v for v in e["videos"] if v["path"].endswith("S01E01.mkv"))
        side_names = {Path(s).name for s in v1_entry["sidecars"]}
        self.assertIn("Parent Alpha Show S01E01.ass", side_names)
        self.assertIn("Parent Alpha Show S01E01.zip", side_names)
        self.assertIn("Parent Alpha Show S01E01.fonts.7z", side_names)
        self.assertTrue(
            is_sequel_bundle_sidecar(
                "Parent Alpha Show S01E01",
                s01 / "Parent Alpha Show S01E01.fonts.7z",
            )
        )

    def test_inferior_duplicate_not_in_list(self):
        v = self.root / "Show" / "Season 01" / "Show S01E01.mkv"
        _touch(v)
        entries = build_difficult_review_entries([
            (str(v), "duplicate_version_inferior: bitrate"),
            (str(v), "同集较差版本不归档: Show S01E01.mkv （保留 other；reason）"),
        ])
        self.assertEqual(entries, [])

    def test_minority_vs_recurring_threshold(self):
        series = self.root / "Bulk Show"
        issue = "作品匹配待确认（title_mismatch）：文件名「X」与目标「Y」"
        items = []
        n = DIFFICULT_REVIEW_MINORITY_VIDEO_THRESHOLD + 3
        for i in range(n):
            p = series / "Season 01" / f"Bulk Show S01E{i+1:02d}.mkv"
            _touch(p)
            items.append((str(p), issue))
        entries = build_difficult_review_entries(items)
        self.assertEqual(len(entries), 1)
        self.assertFalse(entries[0]["minority"])
        self.assertEqual(entries[0]["video_count"], n)
        report = format_difficult_review_report(entries, meta={"mode": "预览"})
        self.assertIn("反复出现", report)

        few_root = self.root / "Few Show"
        few = []
        for i in range(3):
            p = few_root / f"Few Show S01E{i+1:02d}.mkv"
            _touch(p)
            few.append((str(p), issue))
        few_entries = build_difficult_review_entries(few)
        self.assertTrue(few_entries[0]["minority"])
        few_report = format_difficult_review_report(few_entries)
        self.assertIn("少量疑难", few_report)

    def test_write_list_no_input_hook(self):
        series = self.root / "Parent Beta Show"
        _touch(series / "Season 01" / "Parent Beta Show S01E01.mkv")
        _touch(series / "Season 01" / "Parent Beta Show S01E01.ass")
        r = AnimeRenamer(str(self.root), tmdb_api_key="", dry_run=True, data_source="bangumi")
        r.changes = [
            f"待确认: {series}（续作标记不一致（sequel_mark_identity）：Parent Beta Show / Parent Beta Show Ⅱ，不自动合并），不改名/合并"
        ]
        import builtins
        real = builtins.input
        def boom(*a, **k):
            raise AssertionError("input() must not be called")
        builtins.input = boom
        try:
            out = r.write_difficult_review_list()
            self.assertIsNotNone(out)
            text = Path(out).read_text(encoding="utf-8")
            self.assertIn("Parent Beta Show S01E01.mkv", text)
            self.assertIn("Parent Beta Show S01E01.ass", text)
            self.assertIn("续作标记不一致", text)
            self.assertIn("请用户手动", text)
        finally:
            builtins.input = real



class DifficultReviewScopeTests(unittest.TestCase):
    def test_exclude_episode_container_and_multi_episode(self):
        self.assertIsNone(
            difficult_review_category(
                "目录范围与单集身份待确认（episode_container_ambiguous）：可能为整季打包范围，不用于单集预合并"
            )
        )
        self.assertIsNone(
            difficult_review_category("多集标记待确认（multi_episode）：S01E01-E02")
        )
        self.assertIsNone(
            difficult_review_category(
                "legacy_dependency_review: original entity/group was refused"
            )
        )

    def test_keep_named_part_and_season_conflict(self):
        self.assertEqual(
            difficult_review_category(
                "篇章作品身份待确认（named_part_identity）：A / B，不自动合并"
            )[0],
            "named_part_identity",
        )
        self.assertEqual(
            difficult_review_category(
                "季数证据冲突（未按其中任一方自动改季号）：文件名=[1, 2]；目录 Season 01=[1]"
            )[0],
            "season_evidence_conflict",
        )

    def test_report_mentions_exclusions(self):
        report = format_difficult_review_report([], meta={"mode": "预览"})
        self.assertIn("episode_container_ambiguous", report)
        self.assertIn("整季打包", report)
        self.assertIn("multi_episode", report)
        self.assertIn("legacy_dependency_review", report)
        self.assertIn("无法定位", report)


class DifficultReviewPathResolveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_unique_basename_resolves_and_lists_sidecars(self):
        series = self.root / "Show Alpha"
        season = series / "Season 01"
        video = season / "Show Alpha S01E01.mkv"
        _touch(video)
        _touch(season / "Show Alpha S01E01.ass")
        _touch(season / "Show Alpha S01E01.zip")
        index = build_difficult_review_basename_index(self.root)
        entries = build_difficult_review_entries(
            [
                (
                    "Show Alpha S01E01.mkv",
                    "季数证据冲突（未按其中任一方自动改季号）：文件名=[1, 2]",
                )
            ],
            root_path=self.root,
            basename_index=index,
        )
        self.assertEqual(len(entries), 1)
        self.assertEqual(entries[0]["code"], "season_evidence_conflict")
        self.assertEqual(entries[0]["video_count"], 1)
        v = entries[0]["videos"][0]
        self.assertEqual(Path(v["path"]), video)
        side_names = {Path(s).name for s in v["sidecars"]}
        self.assertIn("Show Alpha S01E01.ass", side_names)
        self.assertIn("Show Alpha S01E01.zip", side_names)
        self.assertIn("补全完整路径", v["note"])

    def test_ambiguous_basename_not_invented(self):
        a = self.root / "DirA" / "Season 01" / "Dup Name S01E01.mkv"
        b = self.root / "DirB" / "Season 01" / "Dup Name S01E01.mkv"
        _touch(a)
        _touch(b)
        index = build_difficult_review_basename_index(self.root)
        entries = build_difficult_review_entries(
            [
                (
                    "Dup Name S01E01.mkv",
                    "季数证据冲突（未按其中任一方自动改季号）：x",
                )
            ],
            root_path=self.root,
            basename_index=index,
        )
        self.assertEqual(entries[0]["video_count"], 1)
        v = entries[0]["videos"][0]
        self.assertEqual(v["path"], "Dup Name S01E01.mkv")
        self.assertEqual(v["sidecars"], [])
        self.assertIn("无法定位完整路径", v["note"])
        self.assertIn("多个同名", v["note"])

    def test_missing_basename_marked_unlocated(self):
        index = build_difficult_review_basename_index(self.root)
        entries = build_difficult_review_entries(
            [
                (
                    "Missing Only S01E01.mkv",
                    "季数证据冲突（未按其中任一方自动改季号）：x",
                )
            ],
            root_path=self.root,
            basename_index=index,
        )
        v = entries[0]["videos"][0]
        self.assertEqual(v["path"], "Missing Only S01E01.mkv")
        self.assertIn("未找到同名文件", v["note"])
        self.assertEqual(v["sidecars"], [])

    def test_dead_plan_hint_not_used_when_missing(self):
        hints = {
            "Ghost S01E01.mkv": [str(self.root / "gone" / "Ghost S01E01.mkv")],
        }
        entries = build_difficult_review_entries(
            [
                (
                    "Ghost S01E01.mkv",
                    "季数证据冲突（未按其中任一方自动改季号）：x",
                )
            ],
            root_path=self.root,
            basename_index={},
            path_hints=hints,
        )
        v = entries[0]["videos"][0]
        self.assertEqual(v["path"], "Ghost S01E01.mkv")
        self.assertIn("无法定位完整路径", v["note"])

if __name__ == "__main__":
    unittest.main()
