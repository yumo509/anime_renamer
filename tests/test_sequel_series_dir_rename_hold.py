#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""系列目录改名若会改变已原地待确认续作路径 → 目录改名也 blocked_review（隔离测试）。

覆盖：
- 扁平续作系列目录：先规划目录改名再规划视频（贴近真实流水线逻辑路径），
  视频因续作规则原地待确认后，补年份的系列目录改名也留审
- 对照：无续作标记的普通系列目录改名仍 planned
- 对照：续作系列但视频目标不是 Season 01（不命中系列留审）时，目录改名仍 planned
- 不调用 reject 株连：同根下无关文件的独立动作不因目录改名留审而变 blocked_review
"""
from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from anime_renamer import AnimeRenamer, _LegacyState


def _touch(p: Path, data: bytes = b"diag"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


class SequelSeriesDirRenameHoldTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _renamer(self):
        r = AnimeRenamer(str(self.root), tmdb_api_key="", dry_run=True, data_source="bangumi")
        r.changes = []
        ctx = _LegacyState(r)
        r._legacy_context = ctx
        return r, ctx

    def _plan(self, ctx, src: Path, dst: Path, kind: str = "file"):
        n = ctx.node(src)
        self.assertIsNotNone(n, msg=f"missing node for {src}")
        ctx.scope = set(n["roots"]) if n else set()
        return bool(ctx.rename([(src, dst, kind)], bundle=True))

    def _apply_and_finish(self, r, ctx):
        with contextlib.redirect_stdout(io.StringIO()):
            r._apply_sequel_loose_archive_and_series_review()
            ctx.finish()

    def _actions_for_original(self, ctx, original: Path):
        """按节点 original 匹配动作（目录改名后 logical 已变）。"""
        out = []
        key = str(original.absolute()).casefold()
        for a in ctx.actions:
            if a.get("kind") in {"mkdir", "rmdir"}:
                continue
            moves = a.get("moves") or []
            for m in moves:
                node = ctx.nodes.get(m.get("node")) if m.get("node") is not None else None
                orig = node.get("original") if node else m.get("source")
                if orig is not None and str(Path(orig).absolute()).casefold() == key:
                    out.append(a)
                    break
        return out

    def _folder_rename_actions(self, ctx, src_dir: Path):
        key = str(src_dir.absolute()).casefold()
        out = []
        for a in ctx.actions:
            if a.get("kind") in {"mkdir", "rmdir"}:
                continue
            for m in a.get("moves") or []:
                if (m.get("kind") or "") != "folder":
                    continue
                src = m.get("source")
                if src is not None and str(Path(src).absolute()).casefold() == key:
                    out.append(a)
                    break
        return out

    def _plan_folder_then_video(self, sdir: Path, video: Path, new_dir: Path, dest_video: Path):
        """先目录改名再视频：视频源用改名后的 logical 路径（与真实流水线一致）。"""
        r, ctx = self._renamer()
        self.assertTrue(self._plan(ctx, sdir, new_dir, "folder"))
        logical_video = new_dir / video.name
        self.assertTrue(self._plan(ctx, logical_video, dest_video))
        self._apply_and_finish(r, ctx)
        return r, ctx

    def test_sequel_flat_dir_year_rename_held(self):
        """扁平续作目录：视频原地待确认后，补年份目录改名也 blocked_review。"""
        sdir = self.root / "Show Sequel II"
        video = sdir / "Show Sequel II - 01.mkv"
        _touch(video)
        new_dir = self.root / "Show Sequel II (2025)"
        dest_video = new_dir / "Season 01" / "Show S01E01.mkv"

        r, ctx = self._plan_folder_then_video(sdir, video, new_dir, dest_video)

        folder_acts = self._folder_rename_actions(ctx, sdir)
        self.assertEqual(len(folder_acts), 1)
        self.assertEqual(folder_acts[0]["status"], "blocked_review")
        self.assertTrue(folder_acts[0].get("sequel_series_dir_rename_hold"))

        video_acts = self._actions_for_original(ctx, video)
        self.assertEqual(len(video_acts), 1)
        self.assertEqual(video_acts[0]["status"], "blocked_review")
        self.assertTrue(video_acts[0].get("sequel_series_review"))
        m = next(
            m for m in video_acts[0]["moves"]
            if ctx.nodes.get(m.get("node")) and
            str(Path(ctx.nodes[m["node"]]["original"]).absolute()).casefold() == str(video.absolute()).casefold()
        )
        self.assertEqual(Path(m["destination"]), dest_video)

    def test_non_sequel_dir_year_rename_stays_planned(self):
        """无续作标记的普通系列目录改名不受影响，仍 planned。"""
        sdir = self.root / "Ordinary Show"
        video = sdir / "Ordinary Show - 01.mkv"
        _touch(video)
        new_dir = self.root / "Ordinary Show (2020)"
        dest_video = new_dir / "Season 01" / "Ordinary Show S01E01.mkv"

        r, ctx = self._plan_folder_then_video(sdir, video, new_dir, dest_video)

        folder_acts = self._folder_rename_actions(ctx, sdir)
        self.assertEqual(len(folder_acts), 1)
        self.assertEqual(folder_acts[0]["status"], "planned")
        self.assertFalse(folder_acts[0].get("sequel_series_dir_rename_hold"))

        video_acts = self._actions_for_original(ctx, video)
        self.assertEqual(len(video_acts), 1)
        self.assertEqual(video_acts[0]["status"], "planned")

    def test_sequel_target_season02_dir_rename_stays_planned(self):
        """续作系列但目标 Season 02（不命中系列留审）时，目录改名仍 planned。"""
        sdir = self.root / "Show Sequel II"
        video = sdir / "Show Sequel II - 01.mkv"
        _touch(video)
        new_dir = self.root / "Show Sequel II (2025)"
        dest_video = new_dir / "Season 02" / "Show S02E01.mkv"

        r, ctx = self._plan_folder_then_video(sdir, video, new_dir, dest_video)

        folder_acts = self._folder_rename_actions(ctx, sdir)
        self.assertEqual(len(folder_acts), 1)
        self.assertEqual(folder_acts[0]["status"], "planned")
        video_acts = self._actions_for_original(ctx, video)
        self.assertEqual(len(video_acts), 1)
        self.assertEqual(video_acts[0]["status"], "planned")

    def test_dir_hold_does_not_reject_unrelated_action(self):
        """目录改名留审不经 reject 株连：同根下无关系列的独立动作仍 planned。"""
        sequel = self.root / "Show Sequel II"
        video = sequel / "ep01.mkv"
        other = self.root / "Other Show"
        other_video = other / "ep01.mkv"
        _touch(video)
        _touch(other_video)
        new_sequel = self.root / "Show Sequel II (2025)"
        dest_video = new_sequel / "Season 01" / "Show S01E01.mkv"
        other_dest = self.root / "Other Show (2019)" / "Season 01" / "Other S01E01.mkv"

        r, ctx = self._renamer()
        self.assertTrue(self._plan(ctx, sequel, new_sequel, "folder"))
        logical_video = new_sequel / video.name
        self.assertTrue(self._plan(ctx, logical_video, dest_video))
        self.assertTrue(self._plan(ctx, other_video, other_dest))
        self._apply_and_finish(r, ctx)

        folder_acts = self._folder_rename_actions(ctx, sequel)
        self.assertEqual(folder_acts[0]["status"], "blocked_review")
        other_acts = self._actions_for_original(ctx, other_video)
        self.assertEqual(len(other_acts), 1)
        self.assertEqual(other_acts[0]["status"], "planned")


if __name__ == "__main__":
    unittest.main()
