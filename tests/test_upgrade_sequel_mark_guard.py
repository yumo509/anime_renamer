#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""upgrade 续作/季号身份护栏测试（隔离合成夹具，不访问真实媒体）。

覆盖：
- 续作标记目录被当独立系列并映射到默认 S01 时，add/replace 均转 needs_review；
- 来源基础标题遇到目标库续作标记目录（含同时存在基础目标目录）时转 needs_review；
- 计划新系列时遇到目标库同名/基础标题续作目录时转 needs_review，且不重定向目标；
- 正常系列、显式匹配的 S02 来源不被误拦；
- 既有 needs_review 原因不被覆盖；reason_code / identity_evidence 可追溯。
"""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from quality_upgrade import (
    EpisodeRef,
    MediaInfo,
    UpgradeItem,
    _audit_sequel_mark_identity,
    plan_upgrade,
)
from upgrade_review import item_audit_fields, reason_code


def _write(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


def _probe(path: Path) -> MediaInfo:
    raw = path.read_bytes()
    if b"NEW" in raw:
        return MediaInfo(
            ok=True, width=1920, height=1080, video_codec="hevc", bit_depth=10,
            audio_codecs=["aac"], embedded_subs=["chi"], size=len(raw) + 50_000_000,
        )
    return MediaInfo(
        ok=True, width=1920, height=1080, video_codec="avc", bit_depth=8,
        audio_codecs=["aac"], embedded_subs=[], size=len(raw) + 50_000_000,
    )


def _tree(root: Path):
    if not root.exists():
        return []
    return [
        (p.relative_to(root).as_posix(), p.read_bytes() if p.is_file() else None)
        for p in sorted(root.rglob("*"))
    ]


class SequelMarkGuardPlanTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.base = Path(self.td.name)
        self.src = self.base / "src"
        self.dst = self.base / "dst"
        self.src.mkdir()
        self.dst.mkdir()
        self.addCleanup(self.td.cleanup)

    def test_marked_standalone_folder_s01_reviews_add_and_replace(self):
        for series_name in ("演示番 贰", "演示番 II", "演示番 叁之章"):
            with self.subTest(series_name=series_name), tempfile.TemporaryDirectory() as t:
                root = Path(t)
                src, dst = root / "src", root / "dst"
                old_target = _write(dst / series_name / "Season 01" / f"{series_name} S01E01.mkv", b"OLD")
                _write(src / series_name / "Season 01" / f"{series_name} S01E01.mkv", b"NEW-BETTER-VIDEO-1")
                _write(src / series_name / "Season 01" / f"{series_name} S01E02.mkv", b"NEW-ADD-E02")
                before = _tree(root)
                items = plan_upgrade(src, dst, probe=_probe, compute_hashes=False)
                self.assertTrue(items)
                self.assertTrue(all(it.action == "needs_review" for it in items), [(it.action, it.reason) for it in items])
                self.assertTrue(all(not it.auto_ok for it in items))
                originals = {it.identity_evidence.get("original_action") for it in items}
                self.assertEqual(originals, {"replace", "add"})
                for it in items:
                    ev = it.identity_evidence
                    self.assertEqual(ev["kind"], "sequel_mark_guard")
                    self.assertEqual(ev["guard_cases"], ["standalone_sequel_mark_season1"])
                    self.assertEqual(ev["source_series_name"], series_name)
                    self.assertEqual(ev["target_series_name"], series_name)
                    self.assertTrue(ev["source_sequel_marks"])
                    self.assertIn("续作季号标记待确认", it.reason)
                    self.assertIn("演示番", it.reason)
                    self.assertEqual(reason_code(it.action, it.reason), "sequel_mark_guard")
                    self.assertEqual(item_audit_fields(it)["reason_code"], "sequel_mark_guard")
                self.assertEqual(old_target.read_bytes(), b"OLD")
                self.assertEqual(_tree(root), before)

    def test_marked_source_new_series_s01_reviews(self):
        _write(self.src / "演示番 贰" / "Season 01" / "演示番 贰 S01E01.mkv", b"NEW-ADD")
        items = plan_upgrade(self.src, self.dst, probe=_probe, compute_hashes=False)
        self.assertTrue(items)
        self.assertTrue(all(it.action == "needs_review" for it in items), [(it.action, it.reason) for it in items])
        self.assertEqual(items[0].dst_series, self.dst / "演示番 贰")
        self.assertEqual(items[0].identity_evidence["guard_cases"], ["standalone_sequel_mark_season1"])
        self.assertIn("演示番 贰", items[0].reason)
        self.assertFalse((self.dst / "演示番 贰").exists())

    def test_marked_source_into_base_target_s01_reviews(self):
        _write(self.src / "演示番 贰" / "Season 01" / "演示番 贰 S01E01.mkv", b"NEW-ADD")
        _write(self.dst / "演示番" / "Season 01" / "演示番 S01E01.mkv", b"OLD")
        items = plan_upgrade(self.src, self.dst, probe=_probe, compute_hashes=False)
        self.assertTrue(items)
        self.assertTrue(all(it.action == "needs_review" for it in items), [(it.action, it.reason) for it in items])
        self.assertEqual(items[0].dst_series, self.dst / "演示番")
        self.assertEqual(items[0].identity_evidence["guard_cases"], ["standalone_sequel_mark_season1"])
        self.assertIn("演示番 贰", items[0].reason)
        self.assertEqual(reason_code(items[0].action, items[0].reason), "sequel_mark_guard")

    def test_marked_folder_keep_and_skip_same_also_review(self):
        for compute_hashes, expected_original in ((False, "keep"), (True, "skip_same")):
            with self.subTest(compute_hashes=compute_hashes), tempfile.TemporaryDirectory() as t:
                root = Path(t)
                src, dst = root / "src", root / "dst"
                _write(src / "演示番 贰" / "Season 01" / "演示番 贰 S01E01.mkv", b"SAME")
                _write(dst / "演示番 贰" / "Season 01" / "演示番 贰 S01E01.mkv", b"SAME")
                items = plan_upgrade(src, dst, probe=_probe, compute_hashes=compute_hashes)
                self.assertEqual(len(items), 1, items)
                self.assertEqual(items[0].action, "needs_review")
                self.assertEqual(items[0].identity_evidence["original_action"], expected_original)
                self.assertEqual(reason_code(items[0].action, items[0].reason), "sequel_mark_guard")

    def test_base_title_with_base_and_sequel_targets_reviews(self):
        _write(self.src / "演示番" / "Season 01" / "演示番 S01E02.mkv", b"NEW-ADD")
        _write(self.dst / "演示番" / "Season 01" / "演示番 S01E01.mkv", b"BASE-OLD")
        _write(self.dst / "演示番 贰" / "Season 01" / "演示番 贰 S01E01.mkv", b"SEQUEL-OLD")
        before = _tree(self.base)
        items = plan_upgrade(self.src, self.dst, probe=_probe, compute_hashes=False)
        self.assertTrue(items)
        self.assertTrue(all(it.action == "needs_review" for it in items), [(it.action, it.reason) for it in items])
        self.assertTrue(all(not it.auto_ok for it in items))
        item = items[0]
        ev = item.identity_evidence
        self.assertEqual(ev["kind"], "sequel_mark_guard")
        self.assertEqual(ev["guard_cases"], ["base_title_vs_sequel_target"])
        self.assertEqual(ev["source_series_name"], "演示番")
        self.assertEqual(ev["related_target_sequel_dirs"], ["演示番 贰"])
        self.assertEqual(ev["original_action"], "add")
        self.assertEqual(item.dst_series, self.dst / "演示番")
        self.assertIn("演示番 贰", item.reason)
        self.assertIn(self.dst / "演示番 贰", item.candidate_targets)
        self.assertEqual(reason_code(item.action, item.reason), "sequel_mark_guard")
        self.assertEqual(_tree(self.base), before)

    def test_base_title_only_against_sequel_target_reviews_without_new_dir(self):
        _write(self.src / "演示番" / "演示番 S01E01.mkv", b"NEW")
        _write(self.dst / "演示番 贰" / "Season 01" / "演示番 贰 S01E01.mkv", b"OLD")
        items = plan_upgrade(self.src, self.dst, probe=_probe, compute_hashes=False)
        self.assertTrue(items)
        self.assertTrue(all(it.action == "needs_review" for it in items), [(it.action, it.reason) for it in items])
        self.assertTrue(all(not it.auto_ok for it in items))
        self.assertIn("演示番 贰", items[0].reason)
        self.assertFalse((self.dst / "演示番").exists())

    def test_new_series_plan_against_related_sequel_target_reviews(self):
        src_root = self.base / "src"
        dst_root = self.base / "dst"
        _write(dst_root / "演示新番 贰" / "Season 01" / "演示新番 贰 S01E01.mkv", b"OLD")
        src_video = _write(src_root / "演示新番" / "演示新番 S01E01.mkv", b"NEW")
        original_dst = dst_root / "演示新番"
        item = UpgradeItem(
            "add", src_root / "演示新番", original_dst,
            src_video=src_video, episode=EpisodeRef(1, 1, True, "ok"),
            reason="目标库尚无此系列，将按新系列复制",
        )
        _audit_sequel_mark_identity([item], src_root, dst_root)
        self.assertEqual(item.action, "needs_review")
        self.assertFalse(item.auto_ok)
        self.assertEqual(item.dst_series, original_dst)
        self.assertIsNone(item.dest_final)
        ev = item.identity_evidence
        self.assertEqual(ev["kind"], "sequel_mark_guard")
        self.assertEqual(ev["guard_cases"], ["new_series_vs_sequel_target"])
        self.assertEqual(ev["original_action"], "add")
        self.assertIn("新系列", item.reason)
        self.assertIn("演示新番 贰", item.reason)
        self.assertIn(dst_root / "演示新番 贰", item.candidate_targets)
        self.assertEqual(item_audit_fields(item)["reason_code"], "sequel_mark_guard")
        self.assertFalse(original_dst.exists())

    def test_explicit_matching_season_source_not_blocked(self):
        _write(self.src / "演示番 第二季" / "Season 02" / "演示番 S02E02.mkv", b"NEW-ADD")
        _write(self.dst / "演示番" / "Season 02" / "演示番 S02E01.mkv", b"OLD")
        items = plan_upgrade(self.src, self.dst, probe=_probe, compute_hashes=False)
        self.assertEqual([it.action for it in items], ["add"], [(it.action, it.reason) for it in items])
        self.assertEqual(items[0].episode.key, (2, 2))
        self.assertEqual(items[0].dest_final.parent.name, "Season 02")
        self.assertFalse(items[0].identity_evidence)

    def test_normal_unmarked_series_stays_add(self):
        _write(self.src / "演示番 (2024)" / "Season 01" / "演示番 S01E02.mkv", b"NEW-ADD")
        _write(self.dst / "演示番" / "Season 01" / "演示番 S01E01.mkv", b"OLD")
        items = plan_upgrade(self.src, self.dst, probe=_probe, compute_hashes=False)
        self.assertEqual([it.action for it in items], ["add"], [(it.action, it.reason) for it in items])
        self.assertEqual(items[0].dest_final.parent.name, "Season 01")
        self.assertFalse(items[0].identity_evidence)

    def test_existing_review_reason_not_overwritten(self):
        src_series = self.src / "演示番 贰"
        item = UpgradeItem(
            "needs_review", src_series, self.dst / "演示番 贰",
            src_video=src_series / "Season 01" / "演示番 贰 S01E01.mkv",
            episode=EpisodeRef(1, 1, True, "ok"), reason="人工核对",
        )
        _audit_sequel_mark_identity([item], self.src, self.dst)
        self.assertEqual(item.action, "needs_review")
        self.assertEqual(item.reason, "人工核对")
        self.assertFalse(item.identity_evidence)


if __name__ == "__main__":
    unittest.main(verbosity=2)
