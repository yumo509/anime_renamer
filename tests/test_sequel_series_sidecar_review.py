#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""系列目录内续作：独立同名跟随文件也应一并 blocked_review（隔离测试，假文件）。

覆盖：
- 贴近真实合并路径：rename_video_bundle（视频+字幕同包）+ 独立 rename（zip/rar/7z/字体包）
- 手工独立规划：字幕与压缩包各自独立动作（正向/反向顺序）
- 同包字幕随整动作待确认；独立压缩包补标待确认；目标路径不变
- 不放宽根目录零散续作已正确的跟随归档；系列内视频仍原地待确认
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


STEM = "Show Sequel II S01E01"


class SequelSeriesSidecarReviewTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.sdir = self.root / "Show Sequel II" / "Season 01"
        self.video = self.sdir / f"{STEM}.mkv"
        self.ass = self.sdir / f"{STEM}.ass"
        self.srt = self.sdir / f"{STEM}.srt"
        self.zip = self.sdir / f"{STEM}.zip"
        self.rar = self.sdir / f"{STEM}.rar"
        self.seven = self.sdir / f"{STEM}.7z"
        self.font = self.sdir / f"{STEM}.fonts.7z"
        for p in (self.video, self.ass, self.srt, self.zip, self.rar, self.seven, self.font):
            _touch(p)
        self.dest_dir = self.root / "Show (2020)" / "Season 01"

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
        ctx.scope = set(n["roots"]) if n else set()
        return bool(ctx.rename([(src, dst, kind)], bundle=True))

    def _apply_and_finish(self, r, ctx):
        with contextlib.redirect_stdout(io.StringIO()):
            r._apply_sequel_loose_archive_and_series_review()
            ctx.finish()

    def _actions_for(self, ctx, path: Path):
        out = []
        key = str(path.absolute()).casefold()
        for a in ctx.actions:
            if a.get("kind") in {"mkdir", "rmdir"}:
                continue
            moves = a.get("moves") or []
            srcs = [m.get("source") for m in moves] or [a.get("source")]
            if any(s is not None and str(Path(s).absolute()).casefold() == key for s in srcs):
                out.append(a)
        return out

    def _move_for(self, action, path: Path):
        key = str(path.absolute()).casefold()
        for m in action.get("moves") or []:
            if str(Path(m["source"]).absolute()).casefold() == key:
                return m
        return None

    def _assert_blocked_exists(self, ctx, path: Path, expected_dest: Path):
        acts = self._actions_for(ctx, path)
        self.assertEqual(len(acts), 1, msg=path.name)
        a = acts[0]
        self.assertEqual(a["status"], "blocked_review", msg=f"{path.name} -> {a['status']}")
        self.assertTrue(a.get("sequel_series_review"), msg=path.name)
        m = self._move_for(a, path)
        self.assertIsNotNone(m, msg=path.name)
        self.assertEqual(Path(m["destination"]), expected_dest, msg=path.name)
        return a

    def _run_realistic(self, order: str):
        r, ctx = self._renamer()
        if order == "reverse":
            for p in (self.video, self.ass, self.srt, self.zip, self.rar, self.seven, self.font):
                ctx.node(p)
        n = ctx.node(self.video)
        ctx.scope = set(n["roots"]) if n else set()
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertTrue(r.rename_video_bundle(self.video, self.dest_dir / "Show S01E01.mkv"))
        # 新规则：同名 zip/rar/7z 已由 rename_video_bundle 纳入同一 bundle
        bundle_sources = {Path(m["source"]).name for a in ctx.actions for m in (a.get("moves") or [])}
        for p in (self.zip, self.rar, self.seven, self.font):
            self.assertIn(p.name, bundle_sources)
        self._apply_and_finish(r, ctx)
        return ctx

    def _run_independent(self, order: str):
        r, ctx = self._renamer()
        if order == "reverse":
            for p in (self.video, self.ass, self.srt, self.zip, self.rar, self.seven, self.font):
                ctx.node(p)
        self.assertTrue(self._plan(ctx, self.video, self.dest_dir / "Show S01E01.mkv"))
        for p in (self.ass, self.srt):
            self.assertTrue(self._plan(ctx, p, self.dest_dir / p.name, "subtitle"))
        for p in (self.zip, self.rar, self.seven, self.font):
            self.assertTrue(self._plan(ctx, p, self.dest_dir / p.name))
        self._apply_and_finish(r, ctx)
        return ctx

    def test_realistic_merge_forward_blocks_archives_and_bundled_subs(self):
        """真实合并路径（正向）：同包字幕与独立压缩包/字体包均 blocked_review，目标不变。"""
        ctx = self._run_realistic("forward")
        self._assert_blocked_exists(ctx, self.video, self.dest_dir / "Show S01E01.mkv")
        # matching_subtitle_plan 会把字幕目标改成与视频同主干
        self._assert_blocked_exists(ctx, self.ass, self.dest_dir / "Show S01E01.ass")
        self._assert_blocked_exists(ctx, self.srt, self.dest_dir / "Show S01E01.srt")
        for p in (self.zip, self.rar, self.seven, self.font):
            self._assert_blocked_exists(ctx, p, self.dest_dir / ("Show S01E01" + p.name[len(STEM):]))

    def test_realistic_merge_reverse_blocks_archives_and_bundled_subs(self):
        """真实合并路径（反向）：同上。"""
        ctx = self._run_realistic("reverse")
        self._assert_blocked_exists(ctx, self.video, self.dest_dir / "Show S01E01.mkv")
        self._assert_blocked_exists(ctx, self.ass, self.dest_dir / "Show S01E01.ass")
        self._assert_blocked_exists(ctx, self.srt, self.dest_dir / "Show S01E01.srt")
        for p in (self.zip, self.rar, self.seven, self.font):
            self._assert_blocked_exists(ctx, p, self.dest_dir / ("Show S01E01" + p.name[len(STEM):]))

    def test_independent_forward_blocks_all_sidecars(self):
        """独立规划（正向）：字幕与压缩包各自独立动作，全部 blocked_review。"""
        ctx = self._run_independent("forward")
        self._assert_blocked_exists(ctx, self.video, self.dest_dir / "Show S01E01.mkv")
        for p in (self.ass, self.srt, self.zip, self.rar, self.seven, self.font):
            self._assert_blocked_exists(ctx, p, self.dest_dir / p.name)

    def test_independent_reverse_blocks_all_sidecars(self):
        """独立规划（反向）：同上。"""
        ctx = self._run_independent("reverse")
        self._assert_blocked_exists(ctx, self.video, self.dest_dir / "Show S01E01.mkv")
        for p in (self.ass, self.srt, self.zip, self.rar, self.seven, self.font):
            self._assert_blocked_exists(ctx, p, self.dest_dir / p.name)

    def test_unrelated_sidecar_not_blocked(self):
        """株连保护：同目录但不同主干的压缩包不随系列留审被标 blocked_review。"""
        other = self.sdir / "Other Show S01E02.zip"
        _touch(other)
        r, ctx = self._renamer()
        self.assertTrue(self._plan(ctx, self.video, self.dest_dir / "Show S01E01.mkv"))
        self.assertTrue(self._plan(ctx, self.zip, self.dest_dir / self.zip.name))
        self.assertTrue(self._plan(ctx, other, self.dest_dir / other.name))
        self._apply_and_finish(r, ctx)
        self._assert_blocked_exists(ctx, self.video, self.dest_dir / "Show S01E01.mkv")
        self._assert_blocked_exists(ctx, self.zip, self.dest_dir / self.zip.name)
        other_acts = self._actions_for(ctx, other)
        self.assertEqual(len(other_acts), 1)
        self.assertEqual(other_acts[0]["status"], "planned")


if __name__ == "__main__":
    unittest.main()
