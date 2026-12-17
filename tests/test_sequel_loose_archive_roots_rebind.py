#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""续作零散归档：改写到原名文件夹后重算 roots，避免旧目标系列过宽拦截。"""
from __future__ import annotations

import contextlib
import io
import re
import tempfile
import unittest
from pathlib import Path

from anime_renamer import (
    AnimeRenamer,
    _LegacyState,
    sequel_loose_archive_destination,
)


def _touch(p: Path, data: bytes = b"diag"):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


def _plan_loose(ctx, series_dir: Path, files, title: str):
    planned = []
    for f in files:
        m = re.search(r" - (\d{2})\b", f.name)
        epn = int(m.group(1)) if m else 0
        dst = series_dir / "Season 01" / f"{title} S01E{epn:02d}{f.suffix}"
        n = ctx.node(f)
        ctx.scope = set(n["roots"]) if n else set()
        ok = ctx.rename([(f, dst, "file")], bundle=True)
        planned.append({"src": f, "dst": dst, "ok": bool(ok),
                        "action_id": ctx.actions[-1]["id"] if ok else None})
    return planned


class SequelLooseArchiveRootsRebindTests(unittest.TestCase):
    """真实 _LegacyState：正向/反向顺序与仍应拦截的对照。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.rejected_series = self.root / "Rejected Show (2025)"
        _touch(self.rejected_series / "Season 01" / "Rejected Show S01E05.mkv")
        self.bare = self.root / "Rejected Show"
        self.bare.mkdir(parents=True, exist_ok=True)
        self.ok_series = self.root / "Contrast Show (2025)"
        _touch(self.ok_series / "Season 01" / ".keep")

        self.kata = []
        for ep in range(7, 13):
            name = (
                f"[Group] Sample Sequel II - {ep:02d} "
                f"[WebRip 1080p HEVC-10bit AAC ASSx2].mkv"
            )
            p = self.root / name
            _touch(p)
            self.kata.append(p)

        self.contrast = []
        for ep in (7, 8, 9):
            name = f"[Group] Contrast Show II - {ep:02d} [1080P].mp4"
            p = self.root / name
            _touch(p)
            self.contrast.append(p)

        self.inside = self.rejected_series / "Season 01" / "[Group] Sample Sequel II inside - 06.mkv"
        _touch(self.inside)

        # 系列目录内续作（原地待确认）
        self.series_sequel_dir = self.root / "Show Sequel II"
        self.series_sequel_orig = self.series_sequel_dir / "Season 01" / "Show Sequel II S01E01.mkv"
        _touch(self.series_sequel_orig)
        self.series_sequel_dest = self.root / "Show (2020)" / "Season 01" / "Show S01E01.mkv"

        # 新目标首段与留审顶层同名：归档文件夹名 == 已存在顶层目录名
        self.hook_fname = "[G] Hooked Sequel II - 07 [1080P].mkv"
        self.hook_loose = self.root / self.hook_fname
        _touch(self.hook_loose)
        self.hook_archive_top = self.root / Path(self.hook_fname).stem
        self.hook_archive_top.mkdir(parents=True, exist_ok=True)
        _touch(self.hook_archive_top / "placeholder.txt")
        self.hook_old_series = self.root / "Other Show (2024)"
        _touch(self.hook_old_series / "Season 01" / ".keep")

    def tearDown(self):
        self.tmp.cleanup()

    def _renamer(self):
        r = AnimeRenamer(str(self.root), tmdb_api_key="", dry_run=True, data_source="bangumi")
        r.changes = []
        ctx = _LegacyState(r)
        r._legacy_context = ctx
        return r, ctx

    def _apply_and_finish(self, r, ctx):
        with contextlib.redirect_stdout(io.StringIO()):
            r._apply_sequel_loose_archive_and_series_review()
            ctx.finish()
            r._emit_sequel_loose_archive_final_summary()

    def _actions_for_name(self, ctx, name: str):
        out = []
        for a in ctx.actions:
            if a.get("kind") in {"mkdir", "rmdir"}:
                continue
            src = a.get("source")
            if src is not None and Path(src).name == name:
                out.append(a)
                continue
            for m in a.get("moves") or []:
                if m.get("source") is not None and Path(m["source"]).name == name:
                    out.append(a)
                    break
        return out

    def test_forward_order_loose_sequels_stay_planned_after_rebind(self):
        """正向：先计划进系列，再留审系列，再改写 → 6 个保持 planned。"""
        r, ctx = self._renamer()
        _plan_loose(ctx, self.rejected_series, self.kata, "Rejected Show")
        _plan_loose(ctx, self.ok_series, self.contrast, "Contrast Show")
        n = ctx.node(self.inside)
        ctx.scope = set(n["roots"]) if n else set()
        inside_ok = ctx.rename(
            [(self.inside, self.rejected_series / "Season 01" / "Rejected Show S01E06.mkv", "file")],
            bundle=True,
        )
        self.assertTrue(inside_ok)

        ctx.scope = set()
        ctx.reject(self.rejected_series, "diag: series refused")
        ctx.reject(self.bare, "diag: bare refused")

        self._apply_and_finish(r, ctx)

        for f in self.kata:
            acts = self._actions_for_name(ctx, f.name)
            self.assertEqual(len(acts), 1, msg=f.name)
            a = acts[0]
            self.assertEqual(a["status"], "planned", msg=f"{f.name} -> {a.get('status')} roots={a.get('roots')} rejected={ctx.rejected}")
            self.assertTrue(a.get("sequel_loose_archived"))
            self.assertEqual(Path(a["destination"]), sequel_loose_archive_destination(f, self.root))
            self.assertFalse(a["roots"] & ctx.rejected)

        for f in self.contrast:
            acts = self._actions_for_name(ctx, f.name)
            self.assertEqual(len(acts), 1)
            self.assertEqual(acts[0]["status"], "planned")
            self.assertTrue(acts[0].get("sequel_loose_archived"))

        inside_acts = self._actions_for_name(ctx, self.inside.name)
        self.assertTrue(inside_acts)
        self.assertTrue(all(a["status"] == "blocked_review" for a in inside_acts))

    def test_reverse_order_loose_sequels_stay_planned_after_rebind(self):
        """反向：先留审系列，再计划零散，再改写 → 6 个保持 planned。"""
        r, ctx = self._renamer()
        _ = ctx.node(self.rejected_series)
        _ = ctx.node(self.bare)
        _ = ctx.node(self.inside)
        ctx.scope = set()
        ctx.reject(self.rejected_series, "diag: series refused")
        ctx.reject(self.bare, "diag: bare refused")

        self.assertTrue(all(p["ok"] for p in _plan_loose(ctx, self.rejected_series, self.kata, "Rejected Show")))
        self.assertTrue(all(p["ok"] for p in _plan_loose(ctx, self.ok_series, self.contrast, "Contrast Show")))

        n = ctx.node(self.inside)
        ctx.scope = set(n["roots"]) if n else set()
        inside_ok = ctx.rename(
            [(self.inside, self.rejected_series / "Season 01" / "Rejected Show S01E06.mkv", "file")],
            bundle=True,
        )
        self.assertFalse(inside_ok)

        self._apply_and_finish(r, ctx)

        for f in self.kata:
            acts = self._actions_for_name(ctx, f.name)
            self.assertEqual(len(acts), 1)
            a = acts[0]
            self.assertEqual(a["status"], "planned", msg=f"{f.name} -> {a.get('status')}")
            self.assertTrue(a.get("sequel_loose_archived"))
            self.assertFalse(a["roots"] & ctx.rejected)

        for f in self.contrast:
            acts = self._actions_for_name(ctx, f.name)
            self.assertEqual(len(acts), 1)
            self.assertEqual(acts[0]["status"], "planned")

    def test_series_folder_sequel_still_blocked_not_released(self):
        """已在系列目录内、应按规则原地待确认的续作，不被本次修正放行。"""
        r, ctx = self._renamer()
        n = ctx.node(self.series_sequel_orig)
        self.assertIsNotNone(n)
        ctx.scope = set(n["roots"])
        self.assertTrue(ctx.rename([(self.series_sequel_orig, self.series_sequel_dest, "file")], bundle=True))
        self._apply_and_finish(r, ctx)
        acts = self._actions_for_name(ctx, self.series_sequel_orig.name)
        self.assertTrue(acts)
        self.assertEqual(acts[0]["status"], "blocked_review")
        self.assertTrue(acts[0].get("sequel_series_review"))
        self.assertEqual(Path(acts[0]["destination"]), self.series_sequel_dest)

    def test_new_destination_top_still_rejected_stays_blocked(self):
        """新目标首段仍在留审范围时继续拦住。"""
        r, ctx = self._renamer()
        n = ctx.node(self.hook_loose)
        self.assertIsNotNone(n)
        ctx.scope = set(n["roots"])
        dst = self.hook_old_series / "Season 01" / "Other Show S01E07.mkv"
        self.assertTrue(ctx.rename([(self.hook_loose, dst, "file")], bundle=True))

        ctx.scope = set()
        ctx.reject(self.hook_archive_top, "diag: archive folder name top rejected")

        self._apply_and_finish(r, ctx)
        acts = self._actions_for_name(ctx, self.hook_fname)
        self.assertTrue(acts)
        a = acts[0]
        self.assertTrue(a.get("sequel_loose_archived"))
        self.assertEqual(Path(a["destination"]), sequel_loose_archive_destination(self.hook_loose, self.root))
        self.assertEqual(a["status"], "blocked_review")

    def test_reverse_inside_source_cannot_plan_after_series_reject(self):
        """反向：源已在留审系列内时 rename 失败，不形成放行动作。"""
        r, ctx = self._renamer()
        ctx.scope = set()
        ctx.reject(self.rejected_series, "diag: series refused")
        n = ctx.node(self.inside)
        ctx.scope = set(n["roots"]) if n else set()
        ok = ctx.rename(
            [(self.inside, self.rejected_series / "Season 01" / "Rejected Show S01E06.mkv", "file")],
            bundle=True,
        )
        self.assertFalse(ok)
        self.assertFalse(self._actions_for_name(ctx, self.inside.name))


if __name__ == "__main__":
    unittest.main()
