#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""续作零散归档：同名字幕与同名压缩包跟随动作的关联重算（隔离测试，假文件）。

覆盖：
- 根目录零散续作旁有同名 .ass/.srt，字幕为独立 planned 动作（另含与视频同一 bundle 的情形）；正向/反向顺序。
- 同名 .zip/.rar/.7z 跟随，含名字像字体包的压缩包；字体包跟随不等于字幕证据。
- 对照：源文件本身在留审目录内、新目标首段仍留审时，视频和跟随文件仍拦住。
- 系列目录内续作仍原地待确认。
全部调用真实 _LegacyState 计划、留审、续作改写、sidecar 跟随与 finish 逻辑。
"""
from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from anime_renamer import (
    AnimeRenamer,
    _LegacyState,
    _duplicate_sidecar_subtitle_present,
    sequel_loose_archive_destination,
)


def _touch(p: Path, data: bytes = b"diag"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


STEM = "[Group] Sample Sequel II - 07 [WebRip 1080p HEVC-10bit AAC ASSx2]"


class SequelLooseArchiveSidecarRebindTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.rejected_series = self.root / "Rejected Show (2025)"
        _touch(self.rejected_series / "Season 01" / "Rejected Show S01E05.mkv")
        self.bare = self.root / "Rejected Show"
        self.bare.mkdir(parents=True, exist_ok=True)
        self.series_dir = self.rejected_series / "Season 01"

        self.video = self.root / f"{STEM}.mkv"
        self.ass = self.root / f"{STEM}.ass"
        self.srt = self.root / f"{STEM}.srt"
        self.zip = self.root / f"{STEM}.zip"
        self.rar = self.root / f"{STEM}.rar"
        self.seven = self.root / f"{STEM}.7z"
        self.font = self.root / f"{STEM}.fonts.7z"
        self.font_zip = self.root / f"{STEM} [Fonts].zip"
        self.all_sidecars = [self.ass, self.srt, self.zip, self.rar, self.seven, self.font]
        for p in [self.video, *self.all_sidecars, self.font_zip]:
            _touch(p)
        self.archive_folder = sequel_loose_archive_destination(self.video, self.root).parent

    def tearDown(self):
        self.tmp.cleanup()

    # ---------- helpers ----------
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

    def _plan_independent(self, ctx, sidecars, series_dir=None, video=None):
        """视频与每个 sidecar 分别作为独立动作计划进旧目标系列。"""
        series_dir = series_dir or self.series_dir
        video = video or self.video
        results = {"video": self._plan(ctx, video, series_dir / "Rejected Show S01E07.mkv")}
        for p in sidecars:
            kind = "subtitle" if p.suffix.lower() in {".ass", ".srt"} else "file"
            results[p.name] = self._plan(ctx, p, series_dir / p.name, kind)
        return results

    def _reject(self, ctx, *paths):
        ctx.scope = set()
        for p in paths:
            ctx.reject(p, "diag: refused")

    def _apply_and_finish(self, r, ctx):
        with contextlib.redirect_stdout(io.StringIO()):
            r._apply_sequel_loose_archive_and_series_review()
            ctx.finish()
            r._emit_sequel_loose_archive_final_summary()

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

    def _assert_followed_and_planned(self, ctx, path: Path, folder: Path):
        acts = self._actions_for(ctx, path)
        self.assertEqual(len(acts), 1, msg=path.name)
        a = acts[0]
        m = self._move_for(a, path)
        self.assertIsNotNone(m, msg=path.name)
        self.assertEqual(Path(m["destination"]), folder / path.name, msg=path.name)
        self.assertEqual(
            a["status"], "planned",
            msg=f"{path.name} -> {a['status']} roots={sorted(a.get('roots') or [])} rejected={sorted(ctx.rejected)}",
        )
        self.assertFalse(set(a.get("roots") or []) & ctx.rejected, msg=path.name)
        return a

    def _assert_blocked(self, ctx, path: Path):
        acts = self._actions_for(ctx, path)
        self.assertTrue(acts, msg=path.name)
        for a in acts:
            self.assertEqual(a["status"], "blocked_review", msg=f"{path.name} -> {a['status']}")

    def _run_loose(self, order: str, sidecars, independent=True):
        r, ctx = self._renamer()
        if order == "reverse":
            for p in [self.rejected_series, self.bare, self.video, *sidecars]:
                ctx.node(p)
            self._reject(ctx, self.rejected_series, self.bare)
        if independent:
            res = self._plan_independent(ctx, sidecars)
            self.assertTrue(all(res.values()), msg=res)
            # 字幕/压缩包确实是独立动作
            video_actions = self._actions_for(ctx, self.video)
            for p in sidecars:
                side_actions = self._actions_for(ctx, p)
                self.assertEqual(len(side_actions), 1, msg=p.name)
                self.assertIsNot(side_actions[0], video_actions[0], msg=p.name)
        else:
            n = ctx.node(self.video)
            ctx.scope = set(n["roots"]) if n else set()
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertTrue(r.rename_video_bundle(self.video, self.series_dir / "Rejected Show S01E07.mkv"))
            # 新规则：同名 zip/rar/7z 由 rename_video_bundle 纳入同一 bundle，不再独立规划
            bundle_sources = {Path(m["source"]).name for a in ctx.actions for m in (a.get("moves") or [])}
            for p in sidecars:
                if p.suffix.lower() in {".ass", ".srt"}:
                    continue
                self.assertIn(p.name, bundle_sources)
        if order == "forward":
            self._reject(ctx, self.rejected_series, self.bare)
        # 前提：finish 之前，旧目标系列确实处于留审
        self.assertIn("source:" + self.rejected_series.name, ctx.rejected)
        self._apply_and_finish(r, ctx)
        return r, ctx

    # ---------- 独立字幕动作 ----------
    def test_forward_independent_subtitle_actions_follow_and_stay_planned(self):
        """正向：独立 .ass/.srt 动作随视频进入原名文件夹，且不因旧目标系列被拦。"""
        _, ctx = self._run_loose("forward", [self.ass, self.srt])
        v = self._assert_followed_and_planned(ctx, self.video, self.archive_folder)
        self.assertTrue(v.get("sequel_loose_archived"))
        self._assert_followed_and_planned(ctx, self.ass, self.archive_folder)
        self._assert_followed_and_planned(ctx, self.srt, self.archive_folder)
        # 旧目标系列本身仍在留审名单中，没有被一起放开
        self.assertIn("source:" + self.rejected_series.name, ctx.rejected)

    def test_reverse_independent_subtitle_actions_follow_and_stay_planned(self):
        """反向：先留审系列，再计划，独立 .ass/.srt 跟随动作仍 planned。"""
        _, ctx = self._run_loose("reverse", [self.ass, self.srt])
        v = self._assert_followed_and_planned(ctx, self.video, self.archive_folder)
        self.assertTrue(v.get("sequel_loose_archived"))
        self._assert_followed_and_planned(ctx, self.ass, self.archive_folder)
        self._assert_followed_and_planned(ctx, self.srt, self.archive_folder)
        self.assertIn("source:" + self.rejected_series.name, ctx.rejected)

    # ---------- 压缩包（含字体包） ----------
    def test_forward_archives_including_font_pack_follow_and_stay_planned(self):
        """正向：独立 .zip/.rar/.7z 与字体包压缩包跟随，保持 planned。"""
        _, ctx = self._run_loose("forward", [self.ass, self.zip, self.rar, self.seven, self.font])
        self._assert_followed_and_planned(ctx, self.video, self.archive_folder)
        for p in (self.ass, self.zip, self.rar, self.seven, self.font):
            self._assert_followed_and_planned(ctx, p, self.archive_folder)

    def test_reverse_archives_including_font_pack_follow_and_stay_planned(self):
        """反向：独立 .zip/.rar/.7z 与字体包压缩包跟随，保持 planned。"""
        _, ctx = self._run_loose("reverse", [self.ass, self.zip, self.rar, self.seven, self.font])
        self._assert_followed_and_planned(ctx, self.video, self.archive_folder)
        for p in (self.ass, self.zip, self.rar, self.seven, self.font):
            self._assert_followed_and_planned(ctx, p, self.archive_folder)

    def test_bundle_subtitles_and_independent_archives_both_orders(self):
        """字幕与视频同一 bundle、压缩包为独立动作：两种顺序下都跟随并 planned。"""
        for order in ("forward", "reverse"):
            with self.subTest(order=order):
                self.tearDown()
                self.setUp()
                _, ctx = self._run_loose(order, [self.zip, self.rar, self.seven, self.font], independent=False)
                v = self._assert_followed_and_planned(ctx, self.video, self.archive_folder)
                bundle_moves = {Path(m["source"]).name for m in v.get("moves") or []}
                self.assertIn(self.ass.name, bundle_moves)
                self.assertIn(self.srt.name, bundle_moves)
                self._assert_followed_and_planned(ctx, self.ass, self.archive_folder)
                self._assert_followed_and_planned(ctx, self.srt, self.archive_folder)
                for p in (self.zip, self.rar, self.seven, self.font):
                    self._assert_followed_and_planned(ctx, p, self.archive_folder)

    def test_font_archive_follows_but_is_not_subtitle_evidence(self):
        """字体包压缩包跟随归档，但不能作为「有字幕」的证据。"""
        font_only_stem = "[Group] Sample Sequel II - 08 [1080p]"
        font_only_video = self.root / f"{font_only_stem}.mkv"
        font_only_pack = self.root / f"{font_only_stem}.fonts.zip"
        _touch(font_only_video)
        _touch(font_only_pack)
        self.assertFalse(_duplicate_sidecar_subtitle_present(font_only_video))

        r, ctx = self._renamer()
        self.assertTrue(self._plan(ctx, font_only_video, self.series_dir / "Rejected Show S01E08.mkv"))
        self.assertTrue(self._plan(ctx, font_only_pack, self.series_dir / font_only_pack.name))
        self._reject(ctx, self.rejected_series, self.bare)
        self._apply_and_finish(r, ctx)
        folder = sequel_loose_archive_destination(font_only_video, self.root).parent
        self._assert_followed_and_planned(ctx, font_only_video, folder)
        self._assert_followed_and_planned(ctx, font_only_pack, folder)
        # 跟随之后仍然不是字幕证据
        self.assertFalse(_duplicate_sidecar_subtitle_present(font_only_video))

    # ---------- 对照：仍应拦住 ----------
    def _hook_setup(self):
        hook_top = self.root / STEM
        hook_top.mkdir(parents=True, exist_ok=True)
        _touch(hook_top / "placeholder.txt")
        return hook_top

    def test_forward_new_destination_top_rejected_blocks_video_and_followers(self):
        """正向：新目标首段（原名文件夹）仍留审时，视频与跟随文件都 blocked_review。"""
        hook_top = self._hook_setup()
        r, ctx = self._renamer()
        sidecars = [self.ass, self.srt, self.zip, self.font]
        self.assertTrue(all(self._plan_independent(ctx, sidecars).values()))
        self._reject(ctx, self.rejected_series, self.bare, hook_top)
        self._apply_and_finish(r, ctx)
        self._assert_blocked(ctx, self.video)
        for p in sidecars:
            self._assert_blocked(ctx, p)

    def test_reverse_new_destination_top_rejected_blocks_video_and_followers(self):
        """反向：新目标首段仍留审时，视频与跟随文件都 blocked_review。"""
        hook_top = self._hook_setup()
        r, ctx = self._renamer()
        sidecars = [self.ass, self.srt, self.zip, self.font]
        for p in [self.rejected_series, self.bare, hook_top, self.video, *sidecars]:
            ctx.node(p)
        self._reject(ctx, self.rejected_series, self.bare, hook_top)
        self.assertTrue(all(self._plan_independent(ctx, sidecars).values()))
        self._apply_and_finish(r, ctx)
        self._assert_blocked(ctx, self.video)
        for p in sidecars:
            self._assert_blocked(ctx, p)

    def test_forward_source_inside_rejected_top_blocks_video_and_followers(self):
        """正向：源视频与同名跟随文件本身在已留审顶层目录内，仍 blocked_review。"""
        base = self.rejected_series / "Season 01"
        stem = "[Group] Sample Sequel II inside - 06"
        video = base / f"{stem}.mkv"
        sidecars = [base / f"{stem}.ass", base / f"{stem}.zip", base / f"{stem}.fonts.7z"]
        for p in [video, *sidecars]:
            _touch(p)
        other = self.root / "Other Show (2024)"
        _touch(other / "Season 01" / ".keep")
        r, ctx = self._renamer()
        self.assertTrue(self._plan(ctx, video, other / "Season 01" / video.name))
        for p in sidecars:
            kind = "subtitle" if p.suffix.lower() == ".ass" else "file"
            self.assertTrue(self._plan(ctx, p, other / "Season 01" / p.name, kind))
        self._reject(ctx, self.rejected_series)
        self._apply_and_finish(r, ctx)
        self._assert_blocked(ctx, video)
        for p in sidecars:
            self._assert_blocked(ctx, p)
        # 没有被改写到原名文件夹
        for p in [video, *sidecars]:
            m = self._move_for(self._actions_for(ctx, p)[0], p)
            self.assertEqual(Path(m["destination"]).parent, other / "Season 01")

    def test_reverse_source_inside_rejected_top_cannot_plan(self):
        """反向：源在留审目录内时，视频与跟随文件都无法计划，不形成放行动作。"""
        base = self.rejected_series / "Season 01"
        stem = "[Group] Sample Sequel II inside - 06"
        video = base / f"{stem}.mkv"
        sidecars = [base / f"{stem}.ass", base / f"{stem}.zip", base / f"{stem}.fonts.7z"]
        for p in [video, *sidecars]:
            _touch(p)
        other = self.root / "Other Show (2024)"
        _touch(other / "Season 01" / ".keep")
        r, ctx = self._renamer()
        for p in [self.rejected_series, video, *sidecars]:
            ctx.node(p)
        self._reject(ctx, self.rejected_series)
        self.assertFalse(self._plan(ctx, video, other / "Season 01" / video.name))
        for p in sidecars:
            kind = "subtitle" if p.suffix.lower() == ".ass" else "file"
            self.assertFalse(self._plan(ctx, p, other / "Season 01" / p.name, kind))
        self._apply_and_finish(r, ctx)
        for p in [video, *sidecars]:
            self.assertFalse(self._actions_for(ctx, p), msg=p.name)

    # ---------- 系列目录内续作 ----------
    def test_series_folder_sequel_video_still_in_place_pending(self):
        """系列目录内续作：视频与独立同名跟随文件均原地待确认，目标路径不变。"""
        sdir = self.root / "Show Sequel II"
        stem = "Show Sequel II S01E01"
        video = sdir / "Season 01" / f"{stem}.mkv"
        sub = sdir / "Season 01" / f"{stem}.ass"
        pack = sdir / "Season 01" / f"{stem}.zip"
        for p in (video, sub, pack):
            _touch(p)
        dest_dir = self.root / "Show (2020)" / "Season 01"
        r, ctx = self._renamer()
        self.assertTrue(self._plan(ctx, video, dest_dir / "Show S01E01.mkv"))
        self.assertTrue(self._plan(ctx, sub, dest_dir / sub.name, "subtitle"))
        self.assertTrue(self._plan(ctx, pack, dest_dir / pack.name))
        self._apply_and_finish(r, ctx)
        acts = self._actions_for(ctx, video)
        self.assertEqual(len(acts), 1)
        self.assertEqual(acts[0]["status"], "blocked_review")
        self.assertTrue(acts[0].get("sequel_series_review"))
        self.assertEqual(Path(acts[0]["destination"]), dest_dir / "Show S01E01.mkv")
        self.assertFalse(acts[0].get("sequel_loose_archived"))
        # 独立字幕/压缩包也应一并 blocked_review，不能仍 planned 指向原系列目标
        self._assert_blocked(ctx, sub)
        self._assert_blocked(ctx, pack)
        self.assertEqual(Path(self._move_for(self._actions_for(ctx, sub)[0], sub)["destination"]), dest_dir / sub.name)
        self.assertEqual(Path(self._move_for(self._actions_for(ctx, pack)[0], pack)["destination"]), dest_dir / pack.name)


if __name__ == "__main__":
    unittest.main()
