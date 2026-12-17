#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""预览：依赖已非 planned 的前置动作时，标 not_attempted_dependency（隔离测试）。

覆盖：
- 系列目录改名因续作路径留审为 blocked_review 后，依赖它的 mkdir / 并入改名
  在 finish 后为 not_attempted_dependency，destination 不变
- 间接依赖同样传播
- 无依赖的 rmdir 保持 planned
- 与留审无关的独立 planned 动作不受影响
- 已 blocked_review 的续作视频保持 blocked_review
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


class PreviewDependencyStatusTests(unittest.TestCase):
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

    def _actions_for_original(self, ctx, original: Path):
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

    def test_dependent_mkdir_and_move_not_attempted_when_dir_held(self):
        sequel = self.root / "Show Sequel II"
        video = sequel / "Show Sequel II - 01.mkv"
        parent = self.root / "Parent Show"
        parent_video = parent / "Season 01" / "Parent S01E01.mkv"
        _touch(video)
        _touch(parent_video)
        new_sequel = self.root / "Show Sequel II (2025)"
        season_dir = new_sequel / "Season 01"
        dest_video = season_dir / "Show S01E01.mkv"
        parent_dest = season_dir / "Parent S01E01.mkv"
        r, ctx = self._renamer()
        self.assertTrue(self._plan(ctx, sequel, new_sequel, "folder"))
        logical_video = new_sequel / video.name
        self.assertTrue(self._plan(ctx, logical_video, dest_video))
        self.assertTrue(self._plan(ctx, parent_video, parent_dest))
        self._apply_and_finish(r, ctx)
        folder_acts = self._folder_rename_actions(ctx, sequel)
        self.assertEqual(len(folder_acts), 1)
        self.assertEqual(folder_acts[0]["status"], "blocked_review")
        folder_id = folder_acts[0]["id"]
        video_acts = self._actions_for_original(ctx, video)
        self.assertEqual(len(video_acts), 1)
        self.assertEqual(video_acts[0]["status"], "blocked_review")
        self.assertEqual(Path(video_acts[0]["destination"]), dest_video)
        mkdir_acts = [a for a in ctx.actions if a.get("kind") == "mkdir"]
        self.assertTrue(mkdir_acts)
        matched_mkdir = False
        for a in mkdir_acts:
            if folder_id in (a.get("dependencies") or []):
                self.assertEqual(a["status"], "not_attempted_dependency")
                self.assertEqual(Path(a["destination"]), season_dir)
                matched_mkdir = True
        self.assertTrue(matched_mkdir)
        parent_acts = self._actions_for_original(ctx, parent_video)
        self.assertEqual(len(parent_acts), 1)
        self.assertEqual(parent_acts[0]["status"], "not_attempted_dependency")
        self.assertEqual(Path(parent_acts[0]["destination"]), parent_dest)
        self.assertTrue(parent_acts[0].get("dependencies"))

    def test_rmdir_without_deps_stays_planned(self):
        sequel = self.root / "Show Sequel II"
        video = sequel / "ep01.mkv"
        emptyish = self.root / "EmptyParent"
        leftover = emptyish / "keep.txt"
        _touch(video)
        _touch(leftover)
        new_sequel = self.root / "Show Sequel II (2025)"
        dest_video = new_sequel / "Season 01" / "Show S01E01.mkv"
        r, ctx = self._renamer()
        self.assertTrue(self._plan(ctx, sequel, new_sequel, "folder"))
        self.assertTrue(self._plan(ctx, new_sequel / video.name, dest_video))
        node = ctx.node(emptyish)
        self.assertIsNotNone(node)
        action = dict(
            id=len(ctx.actions),
            kind="rmdir",
            status="planned",
            dependencies=[],
            node=node["id"],
            entities=[],
            parent=None,
            name=emptyish.name,
            source=emptyish,
            destination=emptyish,
            roots=set(node["roots"]),
            rmdir_kind="empty_dir",
        )
        ctx.actions.append(action)
        self._apply_and_finish(r, ctx)
        rmdirs = [a for a in ctx.actions if a.get("kind") == "rmdir"]
        self.assertEqual(len(rmdirs), 1)
        self.assertEqual(rmdirs[0]["status"], "planned")
        self.assertEqual(rmdirs[0].get("dependencies") or [], [])

    def test_unrelated_planned_unaffected(self):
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
        self.assertTrue(self._plan(ctx, new_sequel / video.name, dest_video))
        self.assertTrue(self._plan(ctx, other_video, other_dest))
        self._apply_and_finish(r, ctx)
        other_acts = self._actions_for_original(ctx, other_video)
        self.assertEqual(len(other_acts), 1)
        self.assertEqual(other_acts[0]["status"], "planned")


    def test_dependent_status_change_keeps_entity_final(self):
        """依赖被留审后动作标 not_attempted_dependency，实体 final 仍保持改写前的最终路径。

        场景：父系列文件的第一次搬移已被 blocked_review（文件仍在原位置），
        其后续改名依赖被留审的系列目录改名。改写前该后续改名仍 planned，
        实体 final 取节点 logical（原位置）；改写后不得改取该阶段的 move 目标。
        """
        sequel = self.root / "Show Sequel II"
        video = sequel / "Show Sequel II - 01.mkv"
        parent_video = self.root / "Parent Show" / "Season 01" / "Parent S01E01.mp4"
        _touch(video)
        _touch(parent_video)
        new_sequel = self.root / "Show Sequel II (2025)"
        season_dir = new_sequel / "Season 01"
        moved_parent = season_dir / "Parent S01E01.mp4"
        later_dest = season_dir / "Show Sequel II S01E01_2.mp4"

        r, ctx = self._renamer()
        self.assertTrue(self._plan(ctx, sequel, new_sequel, "folder"))
        self.assertTrue(self._plan(ctx, new_sequel / video.name, season_dir / "Show S01E01.mkv"))
        self.assertTrue(self._plan(ctx, parent_video, moved_parent))
        self.assertTrue(self._plan(ctx, moved_parent, later_dest))
        first_moves = [
            a for a in ctx.actions
            if a.get("kind") not in {"mkdir", "rmdir"}
            and any(m.get("source") is not None and Path(m["source"]) == parent_video
                    for m in a.get("moves") or [])
        ]
        self.assertEqual(len(first_moves), 1)
        # 模拟第一次搬移已被其他规则（如同集多版本优选）标为 blocked_review
        first_moves[0]["status"] = "blocked_review"
        self._apply_and_finish(r, ctx)

        folder_acts = self._folder_rename_actions(ctx, sequel)
        self.assertEqual(folder_acts[0]["status"], "blocked_review")
        later = [
            a for a in ctx.actions
            if any(m.get("destination") is not None and Path(m["destination"]) == later_dest
                   for m in a.get("moves") or [])
        ]
        self.assertEqual(len(later), 1)
        self.assertEqual(later[0]["status"], "not_attempted_dependency")
        self.assertEqual(Path(later[0]["destination"]), later_dest)

        with contextlib.redirect_stdout(io.StringIO()):
            plan = r.complete_preflight_plan(export=False)
        ents = [e for e in plan["entities"] if Path(e["original"]) == parent_video]
        self.assertEqual(len(ents), 1)
        self.assertEqual(Path(ents[0]["final"]), parent_video)
        self.assertNotEqual(Path(ents[0]["final"]), later_dest)


if __name__ == "__main__":
    unittest.main()
