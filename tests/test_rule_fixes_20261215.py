# -*- coding: utf-8 -*-
"""Tests for the 2026-12-15 approved rule fixes (isolated synthetic files only)."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import anime_renamer as a
import quality_upgrade as q


class DualSourceSeasonTests(unittest.TestCase):
    def test_helper_matching_and_missing_metadata(self):
        tmdb = {"seasons": [
            {"season_number": 1, "episode_count": 12},
            {"season_number": 2, "episode_count": 10},
        ]}
        self.assertEqual(a.dual_source_season_metadata_issue(
            tmdb, {"name": "Show", "episode_count": 12}, "Show"), "")
        self.assertIn("双源集数不一致", a.dual_source_season_metadata_issue(
            tmdb, {"name": "Show", "episode_count": 13}, "Show"))
        self.assertEqual(a.dual_source_season_metadata_issue(tmdb, {"name": "Show"}, "Show"), "")
        self.assertEqual(a.dual_source_season_metadata_issue({}, {"name": "Show", "episode_count": 12}, "Show"), "")

    def test_helper_season_number_conflict(self):
        tmdb = {"seasons": [{"season_number": 1, "episode_count": 12}]}
        issue = a.dual_source_season_metadata_issue(
            tmdb, {"name": "Show 第2季", "episode_count": 12}, "Show 第2季")
        self.assertIn("未列出第2季", issue)
        issue2 = a.dual_source_season_metadata_issue(
            tmdb, {"name": "Show Season 1", "episode_count": 12}, "Show 第2季")
        self.assertIn("双源季号不一致", issue2)

    def test_clients_parse_metadata(self):
        tmdb = a.TMDBClient("test-key")
        def fake(url, params=None):
            if url.endswith("/alternative_titles"):
                return {"results": [{"iso_3166_1": "CN", "title": "示例动画"}]}
            if params and params.get("language") == "en-US":
                return {"name": "Show EN"}
            return {
                "name": "Show", "original_name": "Show", "number_of_seasons": 2,
                "first_air_date": "2020-01-01", "overview": "",
                "seasons": [
                    {"season_number": 1, "episode_count": 12, "air_date": "2020-01-01", "name": "S1"},
                    {"season_number": 2, "episode_count": 10, "air_date": "2021-01-01", "name": "S2"},
                ],
            }
        tmdb._make_request = fake
        data = tmdb.get_tv_details(1)
        self.assertEqual(data["number_of_seasons"], 2)
        self.assertEqual(data["seasons"][1]["season_number"], 2)
        self.assertEqual(data["seasons"][1]["episode_count"], 10)

        bgm = a.BangumiClient()
        bgm._make_request = lambda url, params=None: {
            "name_cn": "示例动画", "name": "Show", "air_date": "2020-01-01", "eps": 12,
        }
        info = bgm.get_subject_details(2)
        self.assertEqual(info["episode_count"], 12)
        self.assertEqual(info["eps"], 12)
        bgm._make_request = lambda url, params=None: {
            "name_cn": "示例动画", "name": "Show", "air_date": "2020-01-01", "total_episodes": 13,
        }
        info2 = bgm.get_subject_details(3)
        self.assertEqual(info2["episode_count"], 13)

    def test_search_attaches_dual_source_issue(self):
        r = object.__new__(a.AnimeRenamer)
        r._name_cache = {}
        r._identity_search_memory = {}
        r.data_source = "auto"
        r.tmdb_client = SimpleNamespace(search_tv=lambda query: {
            "id": 1, "name": "示例动画", "original_name": "Sample Show", "year": 2020,
            "number_of_seasons": 1, "alternative_titles": [], "english_name": "Sample Show",
            "seasons": [{"season_number": 1, "episode_count": 12}],
        })
        r.bangumi_client = SimpleNamespace(search_anime=lambda query: {
            "id": 2, "name": "示例动画", "name_cn": "示例动画", "original_name": "Sample Show",
            "year": 2020, "episode_count": 13,
        })
        with mock.patch.object(a, "REQUEST_DELAY", 0):
            result = a.AnimeRenamer.search_chinese_name(r, "Sample Show")
        self.assertIsNotNone(result)
        self.assertIn("双源集数不一致", result.get("dual_source_season_issue", ""))

    def test_process_anime_folder_holds_without_rename(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "Show"
            folder.mkdir()
            (folder / "Show S01E01.mkv").write_bytes(b"V")
            r = a.AnimeRenamer(str(root), tmdb_api_key="", dry_run=True, data_source="bangumi")
            r.search_chinese_name = lambda name: {
                "name": "Show", "year": 2020, "original_name": "Show", "source": "TMDB",
                "dual_source_season_issue": "季数证据冲突（TMDB/Bangumi 双源季数测试；不自动改目标位置）",
            }
            with contextlib.redirect_stdout(io.StringIO()):
                r.process_anime_folder(folder)
            self.assertTrue(folder.is_dir())
            self.assertEqual(list(r.recorder.ops), [])
            self.assertTrue(any("双源" in c and "待确认" in c for c in r.changes), r.changes)
            self.assertEqual(r.folders_skipped, 1)

    def test_identity_from_found_work_returns_dual_issue(self):
        r = object.__new__(a.AnimeRenamer)
        result = r._identity_from_found_work(
            "File", {"name": "Found", "dual_source_season_issue": "双源测试"}, "Container", Path("."), Path("."))
        self.assertEqual(result[3], "双源测试")


class ArchiveFollowTests(unittest.TestCase):
    def _touch(self, p, data=b"x"):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        return p

    def test_archive_plan_excludes_subtitles_and_matches_same_stem(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = self._touch(root / "Show S01E01.mkv")
            ass = self._touch(root / "Show S01E01.ass")
            z = self._touch(root / "Show S01E01.zip")
            rar = self._touch(root / "Show S01E01.rar")
            sev = self._touch(root / "Show S01E01.7z")
            font = self._touch(root / "Show S01E01.fonts.zip")
            self._touch(root / "Other.zip")
            sub_names = [p.name for p, _d, _k in a.matching_subtitle_plan(video, video)]
            self.assertEqual(sub_names, [ass.name])
            plans = a.matching_archive_plan(video, root / "Dest" / "New S01E01.mkv")
            by_src = {p.name: (str(dst), kind) for p, dst, kind in plans}
            self.assertEqual(set(by_src), {z.name, rar.name, sev.name, font.name})
            self.assertEqual(by_src[z.name], (str(root / "Dest" / "New S01E01.zip"), "archive"))
            self.assertEqual(by_src[font.name], (str(root / "Dest" / "New S01E01.fonts.zip"), "archive"))

    def test_archive_owner_ambiguity_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            v1 = self._touch(root / "Show S01E01.mkv")
            self._touch(root / "Show S01E01.5.mkv")
            self._touch(root / "Show S01E01.5.zip")
            with self.assertRaises(a.UnsafeComponentError) as ctx:
                a.matching_archive_plan(v1, root / "dst.mkv")
            self.assertIn("asset_owner_ambiguous", str(ctx.exception))

    def test_rename_video_bundle_includes_archives(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            series = root / "Show" / "Season 01"
            video = self._touch(series / "Show S01E01.mkv")
            ass = self._touch(series / "Show S01E01.ass")
            z = self._touch(series / "Show S01E01.zip")
            font = self._touch(series / "Show S01E01.fonts.7z")
            r = a.AnimeRenamer(str(root), tmdb_api_key="", dry_run=True, data_source="bangumi")
            dst = series / "Show S01E01.new.mkv"
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertTrue(r.rename_video_bundle(video, dst))
            ops = r.recorder.ops
            kinds = [(op["kind"], Path(op["src"]).name, Path(op["dst"]).name) for op in ops]
            self.assertIn(("file", video.name, dst.name), kinds)
            self.assertIn(("subtitle", ass.name, "Show S01E01.new.ass"), kinds)
            self.assertIn(("archive", z.name, "Show S01E01.new.zip"), kinds)
            self.assertIn(("archive", font.name, "Show S01E01.new.fonts.7z"), kinds)

    def test_upgrade_add_copies_archives_without_treating_as_subtitles(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src"
            dst = root / "dst"
            src_series = src / "Show"
            self._touch(src_series / "Show S01E01.mkv", b"video")
            self._touch(src_series / "Show S01E01.chs.ass", b"sub")
            self._touch(src_series / "Show S01E01.zip", b"zipdata")
            self._touch(src_series / "Show S01E01.fonts.7z", b"fontdata")
            dst.mkdir()
            items = q.plan_upgrade(str(src), str(dst), compute_hashes=False)
            self.assertEqual(len(items), 1)
            item = items[0]
            self.assertEqual(item.action, "add")
            self.assertEqual([p.name for p in item.src_subs], ["Show S01E01.chs.ass"])
            self.assertEqual(set(p.name for p in item.src_assets), {"Show S01E01.zip", "Show S01E01.fonts.7z"})
            with contextlib.redirect_stdout(io.StringIO()):
                code = q.run_upgrade(str(src), str(dst), dry_run=False, yes=True, probe=lambda p: q.MediaInfo(ok=True))
            self.assertEqual(code, 0)
            out_series = dst / "Show" / "Season 01"
            self.assertEqual((out_series / "Show S01E01.mkv").read_bytes(), b"video")
            self.assertEqual((out_series / "Show S01E01.chs.ass").read_bytes(), b"sub")
            self.assertEqual((out_series / "Show S01E01.zip").read_bytes(), b"zipdata")
            self.assertEqual((out_series / "Show S01E01.fonts.7z").read_bytes(), b"fontdata")

    def test_upgrade_replace_archives_old_and_copies_new_archives(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src"
            dst = root / "dst"
            archive = root / "archive"
            self._touch(src / "Sample Show" / "Sample Show S01E01.mkv", b"newvideo")
            self._touch(src / "Sample Show" / "Sample Show S01E01.zip", b"newzip")
            old_series = dst / "Sample Show" / "Season 01"
            self._touch(old_series / "Sample Show S01E01.mkv", b"oldvideo")
            self._touch(old_series / "Sample Show S01E01.zip", b"oldzip")

            def probe(path):
                if Path(path).is_relative_to(src):
                    return q.MediaInfo(ok=True, width=1920, height=1080, video_codec="hevc",
                                       bit_depth=10, size=2000, duration=100)
                return q.MediaInfo(ok=True, width=1280, height=720, video_codec="avc",
                                   bit_depth=8, size=2000, duration=100)

            with contextlib.redirect_stdout(io.StringIO()):
                code = q.run_upgrade(str(src), str(dst), archive=str(archive), dry_run=False, yes=True, probe=probe)
            self.assertEqual(code, 0)
            self.assertEqual((old_series / "Sample Show S01E01.mkv").read_bytes(), b"newvideo")
            self.assertEqual((old_series / "Sample Show S01E01.zip").read_bytes(), b"newzip")
            archived = list(archive.rglob("*"))
            old_zip_files = [p for p in archived if p.is_file() and p.name.endswith(".zip")]
            old_video_files = [p for p in archived if p.is_file() and p.suffix == ".mkv"]
            self.assertTrue(any(p.read_bytes() == b"oldzip" for p in old_zip_files), archived)
            self.assertTrue(any(p.read_bytes() == b"oldvideo" for p in old_video_files), archived)


class PreferDuplicateRulesTests(unittest.TestCase):
    def _merge(self, name, **ov):
        return a.merge_duplicate_version_quality(name, ov)

    def test_bitrate_dominance_precedes_subtitle_tier(self):
        a_q = self._merge("Show S01E01.mkv", resolution=1080, codec="hevc", bit_depth=10,
                          subtitle_tier=3, has_subtitles=True, bitrate_kbps=800)
        b_q = self._merge("Show S01E01.mp4", resolution=1080, codec="hevc", bit_depth=10,
                          subtitle_tier=2, has_subtitles=True, bitrate_kbps=3000)
        winner, reason = a.prefer_duplicate_video_version(a_q, b_q)
        self.assertEqual(winner, "b")
        self.assertIn("码率", reason)

    def test_subtitle_tier_decides_when_bitrate_same_tier(self):
        a_q = self._merge("Show S01E01.mkv", resolution=1080, codec="hevc", bit_depth=10,
                          subtitle_tier=3, has_subtitles=True, bitrate_kbps=1400)
        b_q = self._merge("Show S01E01.mp4", resolution=1080, codec="hevc", bit_depth=10,
                          subtitle_tier=2, has_subtitles=True, bitrate_kbps=1800)
        winner, reason = a.prefer_duplicate_video_version(a_q, b_q)
        self.assertEqual(winner, "a")
        self.assertIn("字幕档", reason)

    def test_unknown_tier_does_not_block_bitrate_dominance(self):
        a_q = self._merge("Show S01E01.mkv", resolution=1080, codec="hevc", bit_depth=10,
                          subtitle_tier=3, has_subtitles=True, bitrate_kbps=800)
        b_q = self._merge("Show S01E01.mp4", resolution=1080, codec="hevc", bit_depth=10,
                          has_subtitles=True, bitrate_kbps=3000)
        winner, reason = a.prefer_duplicate_video_version(a_q, b_q)
        self.assertEqual(winner, "b")
        self.assertIn("码率", reason)

    def test_unknown_tier_without_other_evidence_still_undecided(self):
        a_q = self._merge("Show S01E01.mkv", resolution=1080, codec="hevc", bit_depth=10,
                          subtitle_tier=3, has_subtitles=True, bitrate_kbps=1500)
        b_q = self._merge("Show S01E01.mp4", resolution=1080, codec="hevc", bit_depth=10,
                          has_subtitles=True, bitrate_kbps=1800)
        winner, reason = a.prefer_duplicate_video_version(a_q, b_q)
        self.assertIsNone(winner)
        self.assertIn("字幕档未知", reason)

    def test_sample_filename_is_identity_conflict(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "Show"
            p1 = root / "Show S01E01.mkv"
            p2 = root / "Show S01E01.sample.mkv"
            issue = a.duplicate_version_identity_issue(p1, p2)
            self.assertIsNotNone(issue)
            self.assertIn("样片", issue)


class SidecarSubtitleEvidenceTests(unittest.TestCase):
    def _touch(self, p, data=b"x"):
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)
        return p

    def test_tagged_sidecar_tiers(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            for tag, expected in (("chs.ass", (2, True)), ("chs&cht.ass", (3, True)),
                                  ("cht.ass", (1, True)), ("ass", (None, True))):
                d = base / tag.replace("&", "_").replace(".", "_")
                d.mkdir()
                video = self._touch(d / "Show S01E01.mkv")
                if tag == "ass":
                    self._touch(d / "Show S01E01.ass")
                else:
                    self._touch(d / ("Show S01E01." + tag))
                self.assertEqual(a._sidecar_subtitle_evidence(video), expected, tag)
                self.assertTrue(a._duplicate_sidecar_subtitle_present(video), tag)

    def test_unknown_tagged_sidecar_not_positive_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            video = self._touch(base / "Show S01E01.mkv")
            self._touch(base / "Show S01E01.v2.ass")
            self.assertFalse(a._duplicate_sidecar_subtitle_present(video))

    def test_probe_uses_tagged_sidecar_when_ffprobe_unavailable(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            video = self._touch(base / "Show S01E01.mkv", b"video")
            self._touch(base / "Show S01E01.chs&cht.ass", b"sub")
            ov = a.probe_duplicate_media_overrides(video, ffprobe=base / "missing-ffprobe.exe")
            self.assertTrue(ov.get("has_subtitles"))
            self.assertEqual(ov.get("subtitle_tier"), 3)


class SequelHoldPipelineTests(unittest.TestCase):
    def test_mismatched_sequel_marks_hold_both_folders_in_both_orders(self):
        for order in ("unmarked_first", "marked_first"):
            with self.subTest(order=order), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                first = root / "Alpha Show"
                second = root / "Alpha Show II"
                first.mkdir(); second.mkdir()
                (first / "Alpha Show S03E01.mp4").write_bytes(b"A")
                (second / "Alpha Show S02E02.mkv").write_bytes(b"B")
                mapping = {
                    "Alpha Show": {"name": "Alpha Show", "year": 2019, "source": "mock",
                                   "original_name": "Alpha Show", "similarity": 1.0},
                    "Alpha Show II": {"name": "Alpha Show", "year": 2019, "source": "mock",
                                      "original_name": "Alpha Show", "similarity": 1.0},
                }
                r = a.AnimeRenamer(str(root), tmdb_api_key="", dry_run=True, data_source="bangumi")
                r.search_chinese_name = lambda name: dict(mapping.get(name, {}))
                folders = [first, second] if order == "unmarked_first" else [second, first]
                with contextlib.redirect_stdout(io.StringIO()):
                    for folder in folders:
                        r.process_anime_folder(folder)
                self.assertEqual(list(r.recorder.ops), [])
                self.assertEqual(sorted(p.name for p in root.iterdir()), ["Alpha Show", "Alpha Show II"])
                self.assertTrue(first.is_dir() and second.is_dir())
                review_changes = [c for c in r.changes if "待确认" in c and "续作标记不一致" in c]
                self.assertEqual(len(review_changes), 2, r.changes)
                self.assertEqual(r.folders_renamed, 0)


if __name__ == "__main__":
    unittest.main()
