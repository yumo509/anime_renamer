#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""同一集多版本优选：文件名标记与隔离用例。不访问真实媒体，不 --execute。"""
import os
import tempfile
import io
import contextlib
import unittest
from unittest import mock
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import anime_renamer as ar  # noqa: E402
from anime_renamer import (  # noqa: E402
    resolve_qb_settings,
    qb_relative_under_save_root,
    qb_relative_to_local_path,
    qb_local_path_to_relative,
    format_qb_progress_percent,
    AnimeRenamer,
    parse_release_quality_tags,
    merge_duplicate_version_quality,
    prefer_duplicate_video_version,
    duplicate_version_identity_issue,
    duplicate_episode_group_key,
    duplicate_probe_candidate_to_overrides,
    normalize_duplicate_probe_path_key,
    series_directory_under_root,
    sample_source_dest_mismatch,
    sequel_loose_archive_hit,
    sequel_series_folder_review_hit,
    sequel_loose_archive_destination,
    max_sequel_season_number,
    strip_release_brackets_for_sequel,
    season_directory_number_under_root,
)


class ParseReleaseQualityTagsTests(unittest.TestCase):
    def test_hevc_aliases_without_10bit_are_hevc_not_8bit(self):
        for name in (
            "show - 01 [1080p HEVC][CHS].mkv",
            "show - 01 [1080p H.265][CHS].mkv",
            "show - 01 [1080p h265][CHS].mkv",
            "show - 01 [1080p x265][CHS].mkv",
        ):
            info = parse_release_quality_tags(name)
            self.assertEqual(info["codec"], "hevc", name)
            self.assertIsNone(info["bit_depth"], name)

    def test_hevc_10bit_parses_bit_depth(self):
        info = parse_release_quality_tags("show - 01 [1080p HEVC-10bit SRTx2].mkv")
        self.assertEqual(info["codec"], "hevc")
        self.assertEqual(info["bit_depth"], 10)
        self.assertEqual(info["subtitle_tier"], 3)

    def test_avc_aliases(self):
        for name in (
            "show - 01 [1080P][AVC][CHT].mp4",
            "show - 01 [1080p x264][CHT].mp4",
            "show - 01 [1080p h264][CHT].mp4",
            "show - 01 [1080p H.264][CHT].mp4",
            "show - 01 [1080p 264][CHT].mp4",
            "[Group] Title - 01 [BDRip 1080p 264 AAC].mp4",
        ):
            self.assertEqual(parse_release_quality_tags(name)["codec"], "avc", name)

    def test_episode_number_264_is_not_avc(self):
        self.assertIsNone(parse_release_quality_tags("show S01E264.mkv")["codec"])


class PreferDuplicateVideoVersionTests(unittest.TestCase):
    def test_firefly_hevc_srtx2_beats_avc_cht(self):
        a = parse_release_quality_tags(
            "[LoliHouse] Hotaru no Yomeiri - 09 [WebRip 1080p HEVC-10bit AAC SRTx2].mkv"
        )
        b = parse_release_quality_tags(
            "[ANi] 螢火蟲的出嫁 - 09 [1080P][Baha][WEB-DL][AAC AVC][CHT].mp4"
        )
        winner, reason = prefer_duplicate_video_version(a, b)
        self.assertEqual(winner, "a")
        self.assertTrue(winner)

    def test_goblin_same_as_firefly(self):
        a = parse_release_quality_tags(
            "[LoliHouse] Tensei Goblin dakedo Shitsumon Aru - 10 [WebRip 1080p HEVC-10bit AAC SRTx2].mkv"
        )
        b = parse_release_quality_tags(
            "[ANi] 轉生哥布林有問題嗎？ - 10 [1080P][Baha][WEB-DL][AAC AVC][CHT].mp4"
        )
        self.assertEqual(prefer_duplicate_video_version(a, b)[0], "a")

    def test_1080_traditional_beats_720_bilingual(self):
        a = parse_release_quality_tags("show - 01 [1080p AVC][CHT].mp4")
        b = parse_release_quality_tags("show - 01 [720p HEVC][SRTx2].mkv")
        winner, reason = prefer_duplicate_video_version(a, b)
        self.assertEqual(winner, "a")
        self.assertIn("分辨率", reason)

    def test_explicit_no_subtitle_hevc_loses_to_avc_with_subs(self):
        a = merge_duplicate_version_quality(
            "show - 01 [1080p HEVC-10bit].mkv",
            {"has_subtitles": False},
        )
        b = parse_release_quality_tags("show - 01 [1080p AVC][CHT].mp4")
        winner, reason = prefer_duplicate_video_version(a, b)
        self.assertEqual(winner, "b")
        self.assertIn("无字幕", reason)

    def test_unknown_missing_tracks_not_treated_as_no_subs(self):
        # 探测不到字幕轨且无外挂 → has_subtitles 保持未知，不得判成「明确无字幕」
        a = merge_duplicate_version_quality(
            "show - 01 [1080p HEVC-10bit SRTx2].mkv",
            {"has_subtitles": True, "subtitle_tier": 3},
        )
        b = merge_duplicate_version_quality(
            "show - 01 [1080p AVC].mp4",
            {"has_subtitles": None},
        )
        winner, reason = prefer_duplicate_video_version(a, b)
        self.assertNotIn("一方明确无字幕", reason)
        # 未知不等于无字幕；此处仍可能因编码/字幕档其他规则选出胜者，但不能走无字幕规则
        self.assertNotEqual(winner, "b")

    def test_both_have_subs_different_codec_keeps_hevc(self):
        a = parse_release_quality_tags("show - 01 [1080p HEVC-10bit][CHT].mkv")
        b = parse_release_quality_tags("show - 01 [1080p AVC][CHT].mp4")
        self.assertEqual(prefer_duplicate_video_version(a, b)[0], "a")

    def test_x265_only_filename_beats_avc_when_both_have_subs(self):
        a = parse_release_quality_tags("show - 01 [1080p x265][CHS].mkv")
        b = parse_release_quality_tags("show - 01 [1080p x264][CHS].mp4")
        winner, reason = prefer_duplicate_video_version(a, b)
        self.assertEqual(winner, "a")
        self.assertIn("编码", reason)

    def test_h265_only_filename_beats_avc_when_both_have_subs(self):
        a = parse_release_quality_tags("show - 01 [1080p h265][CHT].mkv")
        b = parse_release_quality_tags("show - 01 [1080p AVC][CHT].mp4")
        self.assertEqual(prefer_duplicate_video_version(a, b)[0], "a")

    def test_bilingual_outranks_hevc_traditional_at_same_resolution(self):
        a = parse_release_quality_tags("show - 01 [1080p HEVC-10bit][CHT].mkv")
        b = parse_release_quality_tags("show - 01 [1080p AVC][SRTx2].mkv")
        winner, reason = prefer_duplicate_video_version(a, b)
        self.assertEqual(winner, "b")
        self.assertIn("字幕档", reason)

    def test_same_codec_bitrate_dominance(self):
        a = merge_duplicate_version_quality(
            "show - 01 [1080p HEVC][CHS].mkv",
            {"bitrate_kbps": 900, "subtitle_tier": 2, "has_subtitles": True},
        )
        b = merge_duplicate_version_quality(
            "show - 01 [1080p HEVC][CHS].mp4",
            {"bitrate_kbps": 2000, "subtitle_tier": 2, "has_subtitles": True},
        )
        winner, reason = prefer_duplicate_video_version(a, b)
        self.assertEqual(winner, "b")
        self.assertIn("码率", reason)

    def test_known_avc_vs_unknown_codec_is_undecided(self):
        avc = parse_release_quality_tags("show - 01 [1080p 264][CHT].mp4")
        unknown = parse_release_quality_tags("作品 S01E01.mkv")
        self.assertEqual(avc["codec"], "avc")
        self.assertIsNone(unknown["codec"])
        self.assertIsNone(prefer_duplicate_video_version(avc, unknown)[0])
        self.assertIsNone(prefer_duplicate_video_version(unknown, avc)[0])

    def test_known_hevc_bilingual_vs_unknown_codec_is_undecided(self):
        """t219u：对侧编码完全未知（未探测、文件名无编码标记）时，已知 HEVC 双语也不降级对侧。

        补探证明编码未知的一侧可能本身是 HEVC-10bit 双语（世界在起舞 S01E01_2.mkv、茉莉花酱 S01E06_2.mkv）。
        """
        hevc = parse_release_quality_tags("show - 01 [1080p x265][SRTx2].mkv")
        unknown = parse_release_quality_tags("作品 S01E01.mp4")
        self.assertEqual(hevc["codec"], "hevc")
        self.assertEqual(hevc["subtitle_tier"], 3)
        self.assertIsNone(unknown["codec"])
        w1, r1 = prefer_duplicate_video_version(hevc, unknown)
        w2, r2 = prefer_duplicate_video_version(unknown, hevc)
        self.assertIsNone(w1)
        self.assertIsNone(w2)
        self.assertIn("编码未知", r1)
        self.assertIn("编码未知", r2)

    def test_known_hevc_vs_known_avc_still_demotes_avc(self):
        """t219u：对侧编码已知为 AVC 时，跨编码仍由 HEVC 胜出，不受“编码未知”改动影响。"""
        hevc = parse_release_quality_tags("show - 01 [1080p HEVC-10bit][SRTx2].mkv")
        avc_from_probe = merge_duplicate_version_quality(
            "作品 S01E01.mp4", {"resolution": 1080, "codec": "h264", "bit_depth": 8}
        )
        avc_from_name = parse_release_quality_tags("show - 01 [1080p AVC][CHT].mp4")
        self.assertEqual(avc_from_probe["codec"], "avc")
        for avc in (avc_from_probe, avc_from_name):
            w1, r1 = prefer_duplicate_video_version(hevc, avc)
            w2, _ = prefer_duplicate_video_version(avc, hevc)
            self.assertEqual(w1, "a")
            self.assertEqual(w2, "b")
            self.assertIn("编码", r1)

    def test_same_codec_bitrate_dominance_decides_despite_unknown_tier(self):
        """新规则：同编码码率差距≥2×时先按码率决定，字幕档未知不阻止该判断。"""
        bilingual = merge_duplicate_version_quality(
            "在超市后门吸烟的二人 S01E02.mkv",
            {"resolution": 1080, "codec": "hevc", "bit_depth": 10, "subtitle_tier": 3,
             "has_subtitles": True, "bitrate_kbps": 814},
        )
        unknown_tier = merge_duplicate_version_quality(
            "在超市后门吸烟的二人 S01E02_3.mp4",
            {"resolution": 1080, "codec": "hevc", "bit_depth": 10, "bitrate_kbps": 2225},
        )
        self.assertIsNone(unknown_tier.get("subtitle_tier"))
        winner, reason = prefer_duplicate_video_version(bilingual, unknown_tier)
        self.assertEqual(winner, "b")
        self.assertIn("码率", reason)
        winner2, reason2 = prefer_duplicate_video_version(unknown_tier, bilingual)
        self.assertEqual(winner2, "a")
        self.assertIn("码率", reason2)

    def test_supermarket_ep3_bitrate_dominance_when_tier_unknown_vs_bilingual(self):
        a = merge_duplicate_version_quality(
            "躲在超市后门抽烟的两人 S01E03.mkv",
            {
                "resolution": 1080,
                "codec": "hevc",
                "bit_depth": 10,
                "subtitle_tier": 3,
                "has_subtitles": True,
                "bitrate_kbps": 934,
            },
        )
        b = merge_duplicate_version_quality(
            "躲在超市后门抽烟的两人 S01E03.mp4",
            {
                "resolution": 1080,
                "codec": "hevc",
                "bit_depth": 10,
                "has_subtitles": True,  # 用户：无轨无外挂仍可能是画面内嵌翻译，不得判无字幕
                "bitrate_kbps": 2191,
            },
        )
        winner, reason = prefer_duplicate_video_version(a, b)
        self.assertEqual(winner, "b")
        self.assertIn("码率", reason)

    def test_supermarket_ep3_bitrate_dominance_when_missing_tracks_left_unknown(self):
        """探测把缺失轨留成 None 时，同编码也不得靠 ≥2x 码率自动判定。"""
        a = merge_duplicate_version_quality(
            "躲在超市后门抽烟的两人 S01E03.mkv",
            {
                "resolution": 1080,
                "codec": "hevc",
                "bit_depth": 10,
                "subtitle_tier": 3,
                "has_subtitles": True,
                "bitrate_kbps": 934,
            },
        )
        b = merge_duplicate_version_quality(
            "躲在超市后门抽烟的两人 S01E03.mp4",
            {
                "resolution": 1080,
                "codec": "hevc",
                "bit_depth": 10,
                "bitrate_kbps": 2191,
                # 不写 has_subtitles：保持未知
            },
        )
        self.assertIsNone(b.get("has_subtitles"))
        winner, reason = prefer_duplicate_video_version(a, b)
        self.assertEqual(winner, "b")
        self.assertIn("码率", reason)

    def test_cross_codec_hevc_bilingual_beats_avc_with_missing_tracks(self):
        a = merge_duplicate_version_quality(
            "show - 01 [1080p HEVC-10bit SRTx2].mkv",
            {"resolution": 1080, "codec": "hevc", "bit_depth": 10, "subtitle_tier": 3, "has_subtitles": True},
        )
        b = merge_duplicate_version_quality(
            "show - 01.mp4",
            {"resolution": 1080, "codec": "avc", "bit_depth": 8},  # 字幕轨缺失 → 未知
        )
        self.assertIsNone(b.get("has_subtitles"))
        self.assertIsNone(b.get("subtitle_tier"))
        winner, reason = prefer_duplicate_video_version(a, b)
        self.assertEqual(winner, "a")
        self.assertIn("编码", reason)


class ProbeOverrideMappingTests(unittest.TestCase):
    def test_zero_subtitle_tracks_leave_has_subtitles_unknown(self):
        ov = duplicate_probe_candidate_to_overrides({
            "codec_raw": "h264",
            "height": 1080,
            "bit_depth": 8,
            "video_bitrate_bps": 2000000,
            "subtitle_count": 0,
            "subtitle_tracks": [],
            "subtitle_quality": "无内嵌字幕",
        })
        self.assertNotIn("has_subtitles", ov)
        self.assertNotIn("subtitle_tier", ov)
        self.assertEqual(ov.get("codec"), "h264")
        self.assertEqual(ov.get("resolution"), 1080)
        merged = merge_duplicate_version_quality("作品 S01E01.mp4", ov)
        self.assertIsNone(merged.get("has_subtitles"))
        self.assertIsNone(merged.get("subtitle_tier"))
        self.assertEqual(merged.get("codec"), "avc")

    def test_bilingual_tracks_set_tier_and_has_subtitles(self):
        ov = duplicate_probe_candidate_to_overrides({
            "codec_raw": "hevc",
            "height": 1080,
            "bit_depth": 10,
            "overall_bitrate_bps": 933804,
            "subtitle_count": 2,
            "subtitle_quality": "简繁双语",
            "subtitle_tracks": [
                {"class": "GB/简体"},
                {"class": "Big5/繁体"},
            ],
        })
        self.assertEqual(ov.get("subtitle_tier"), 3)
        self.assertIs(ov.get("has_subtitles"), True)

    def test_path_key_normalizes_backslashes(self):
        a = normalize_duplicate_probe_path_key(r"X:\media\downloads\a\b.mkv")
        b = normalize_duplicate_probe_path_key("X:/media/downloads/a/b.mkv")
        self.assertEqual(a, b)


class DuplicateIdentityAndKeyTests(unittest.TestCase):
    def test_clevatess_s1_vs_s2_folders_are_identity_conflict(self):
        a = Path("/lib/Clevatess-魔兽之王与婴儿与尸之勇者-/Season 01/ep.mkv")
        b = Path("/lib/Clevatess Ⅱ－魔兽之王与虚假的勇者传承－/ep.mp4")
        issue = duplicate_version_identity_issue(a, b)
        self.assertIsNotNone(issue)
        self.assertIn("不一致", issue)

    def test_sample_vs_main_is_identity_conflict(self):
        a = Path("/lib/与你相恋到生命尽头 样片/Season 01/ep.mkv")
        b = Path("/lib/与你相恋到生命尽头/Season 01/ep.mp4")
        self.assertIn("样片", duplicate_version_identity_issue(a, b))

    def test_conflict_suffix_folders_not_identity_conflict(self):
        a = Path("/lib/再见菈菈_2/ep.mkv")
        b = Path("/lib/再见菈菈/Season 01/ep.mp4")
        self.assertIsNone(duplicate_version_identity_issue(a, b))

    def test_episode_group_key_strips_conflict_suffix_not_extension(self):
        k1 = duplicate_episode_group_key("/show/Season 01/作品 S01E01.mkv")
        k2 = duplicate_episode_group_key("/show/Season 01/作品 S01E01.mp4")
        k3 = duplicate_episode_group_key("/show/Season 01/作品 S01E01_2.mp4")
        self.assertEqual(k1, k2)
        self.assertEqual(k1, k3)


class DuplicateKeepPipelineIsolationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _renamer(self):
        r = AnimeRenamer(str(self.base), tmdb_api_key="", dry_run=True, data_source="bangumi")

        def fake_search(name):
            core = name.split("(")[0].strip()
            return {
                "name": core,
                "year": 2026,
                "source": "mock",
                "original_name": core,
                "similarity": 1.0,
            }

        r.search_chinese_name = fake_search
        return r

    def test_run_demotes_inferior_mp4_keeps_hevc_srtx2(self):
        root = self.base
        (root / "[LoliHouse] Hotaru no Yomeiri - 09 [WebRip 1080p HEVC-10bit AAC SRTx2].mkv").write_bytes(b"HEVC")
        (root / "[ANi] 螢火蟲的出嫁 - 09 [1080P][Baha][WEB-DL][AAC AVC][CHT].mp4").write_bytes(b"AVC")
        r = self._renamer()
        # 根目录散文件路径会建作品目录；用两个发行文件夹更接近现场
        self.tmp.cleanup = self.tmp.cleanup  # keep
        # 改为文件夹布局
        for p in list(root.iterdir()):
            p.unlink()
        f1 = root / "Hotaru LoliHouse"
        f2 = root / "Hotaru ANi"
        f1.mkdir(); f2.mkdir()
        (f1 / "[LoliHouse] Hotaru no Yomeiri - 09 [WebRip 1080p HEVC-10bit AAC SRTx2].mkv").write_bytes(b"HEVC")
        (f2 / "[ANi] 螢火蟲的出嫁 - 09 [1080P][Baha][WEB-DL][AAC AVC][CHT].mp4").write_bytes(b"AVC")

        # 两文件夹都搜到同一中文名，才会进同一目标季目录
        def fake_search(name):
            return {
                "name": "萤火虫的出嫁",
                "year": 2026,
                "source": "mock",
                "original_name": "蛍の嫁入り",
                "similarity": 1.0,
            }

        r = AnimeRenamer(str(self.base), tmdb_api_key="", dry_run=True, data_source="bangumi")
        r.search_chinese_name = fake_search
        rc = r.run()
        self.assertIn(rc, (0, 1))
        planned_videos = []
        blocked = []
        for a in r._legacy_context.actions:
            if a.get("kind") in {"mkdir", "rmdir"}:
                continue
            moves = a.get("moves") or []
            if not moves and a.get("source"):
                moves = [dict(source=a.get("source"), destination=a.get("destination"), kind=a.get("kind"))]
            for m in moves:
                src = str(m.get("source") or "")
                if not src.lower().endswith((".mkv", ".mp4")):
                    continue
                if a.get("status") == "planned":
                    planned_videos.append(src)
                elif a.get("status") == "blocked_review" and a.get("duplicate_keep_demoted"):
                    blocked.append(src)
        planned_l = "\n".join(planned_videos).lower()
        blocked_l = "\n".join(blocked).lower()
        self.assertTrue(any(p.lower().endswith(".mkv") and "lolihouse" in p.lower() for p in planned_videos), planned_videos)
        self.assertTrue(any("ani" in b.lower() and b.lower().endswith(".mp4") for b in blocked), blocked)
        # 预览不得搬文件
        self.assertTrue((f1 / "[LoliHouse] Hotaru no Yomeiri - 09 [WebRip 1080p HEVC-10bit AAC SRTx2].mkv").exists())
        self.assertTrue((f2 / "[ANi] 螢火蟲的出嫁 - 09 [1080P][Baha][WEB-DL][AAC AVC][CHT].mp4").exists())

    def test_tied_best_only_demotes_clearly_inferior(self):
        """两份并列最优 HEVC 双语 + 一份明确更差 AVC：只降更差的，两份最优保持 planned。"""
        root = self.base
        f1 = root / "Kurumi LoliHouse"
        f2 = root / "Kurumi LoliHouse v2"
        f3 = root / "Kurumi ANi"
        f1.mkdir(); f2.mkdir(); f3.mkdir()
        (f1 / "[LoliHouse] FX Warrior Kurumi - 06 [WebRip 1080p HEVC-10bit AAC SRTx2].mkv").write_bytes(b"H1")
        (f2 / "[LoliHouse] FX Warrior Kurumi - 06v2 [WebRip 1080p HEVC-10bit AAC SRTx2].mkv").write_bytes(b"H2")
        (f3 / "[ANi] FX战士久留美 - 06 [1080P][Baha][WEB-DL][AAC AVC][CHT].mp4").write_bytes(b"A")

        def fake_search(name):
            return {
                "name": "FX战士久留美",
                "year": 2026,
                "source": "mock",
                "original_name": "FX Warrior Kurumi",
                "similarity": 1.0,
            }

        r = AnimeRenamer(str(self.base), tmdb_api_key="", dry_run=True, data_source="bangumi")
        r.search_chinese_name = fake_search
        rc = r.run()
        self.assertIn(rc, (0, 1))
        planned_final = []
        blocked = []
        for a in r._legacy_context.actions:
            if a.get("kind") in {"mkdir", "rmdir"}:
                continue
            moves = a.get("moves") or []
            if not moves and a.get("source"):
                moves = [dict(source=a.get("source"), destination=a.get("destination"), kind=a.get("kind"))]
            for m in moves:
                src = str(m.get("source") or "")
                dst = str(m.get("destination") or "")
                if not src.lower().endswith((".mkv", ".mp4")):
                    continue
                # 只看进 Season 的终态视频，忽略单集文件夹合并的中间搬移
                if "season" not in dst.lower():
                    continue
                if a.get("status") == "planned":
                    planned_final.append((src, dst))
                elif a.get("status") == "blocked_review" and a.get("duplicate_keep_demoted"):
                    blocked.append(src)
        planned_mkv = [p for p in planned_final if p[0].lower().endswith(".mkv")]
        self.assertEqual(len(planned_mkv), 2, planned_final)
        self.assertTrue(any("lolihouse" in s.lower() and "06 [" in s.lower() for s, _ in planned_mkv), planned_mkv)
        self.assertTrue(any("06v2" in s.lower() for s, _ in planned_mkv), planned_mkv)
        self.assertTrue(any(s.lower().endswith(".mp4") and "ani" in s.lower() for s in blocked), blocked)
        self.assertFalse(any(s.lower().endswith(".mkv") for s in blocked), blocked)
        # 预览不得搬文件
        self.assertTrue((f1 / "[LoliHouse] FX Warrior Kurumi - 06 [WebRip 1080p HEVC-10bit AAC SRTx2].mkv").exists())
        self.assertTrue((f2 / "[LoliHouse] FX Warrior Kurumi - 06v2 [WebRip 1080p HEVC-10bit AAC SRTx2].mkv").exists())
        self.assertTrue((f3 / "[ANi] FX战士久留美 - 06 [1080P][Baha][WEB-DL][AAC AVC][CHT].mp4").exists())

    def test_identity_conflict_group_not_demoted(self):
        s1 = self.base / "Clevatess-魔兽之王与婴儿与尸之勇者-"
        s2 = self.base / "Clevatess Ⅱ－魔兽之王与虚假的勇者传承－"
        (s1 / "Season 01").mkdir(parents=True)
        s2.mkdir()
        (s1 / "Season 01" / "Clevatess-魔兽之王与婴儿与尸之勇者- S01E01.mkv").write_bytes(b"S1")
        (s2 / "[ANi] Clevatess Ⅱ－魔獸之王與虛假的勇者傳承－ - 01 [1080P][Baha][WEB-DL][AAC AVC][CHT].mp4").write_bytes(b"S2")

        def fake_search(name):
            # 故意都回到同一显示名，模拟错误合并目标；优选仍不得丢掉任一侧
            return {
                "name": "Clevatess Ⅱ－魔兽之王与虚假的勇者传承－",
                "year": 2025,
                "source": "mock",
                "original_name": "クレバテス",
                "similarity": 0.5,
            }

        r = AnimeRenamer(str(self.base), tmdb_api_key="", dry_run=True, data_source="bangumi")
        r.search_chinese_name = fake_search
        r.run()
        demoted = [a for a in r._legacy_context.actions if a.get("duplicate_keep_demoted")]
        self.assertEqual(demoted, [], demoted)


class SampleSourceDestMismatchTests(unittest.TestCase):
    """源系列目录带样片、目标不带 → blocked_review；逐项，不进重复组也能命中。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_helper_series_directory_under_root(self):
        root = "X:/media/downloads"
        self.assertEqual(
            series_directory_under_root(
                root + "/「与你相恋到生命尽头」样片/Season 01/ep.mkv", root
            ),
            "「与你相恋到生命尽头」样片",
        )
        self.assertIsNone(series_directory_under_root(root + "/loose.mkv", root))
        self.assertIsNone(series_directory_under_root(root, root))

    def test_helper_sample_mismatch_directions(self):
        self.assertTrue(sample_source_dest_mismatch("作品 样片", "作品 (2026)"))
        self.assertFalse(sample_source_dest_mismatch("作品", "作品 (2026)"))
        self.assertFalse(sample_source_dest_mismatch("作品", "作品 样片"))
        self.assertFalse(sample_source_dest_mismatch("作品 样片", "作品 样片"))
        self.assertFalse(sample_source_dest_mismatch(None, "作品"))
        self.assertFalse(sample_source_dest_mismatch("作品 样片", None))

    def _renamer_with_actions(self, specs):
        """specs: list of dict(original, dest, status='planned', action_id=None, shared_action=None)

        shared_action 相同的多项会放进同一动作的 moves，用于株连用例。
        """
        r = AnimeRenamer(str(self.base), tmdb_api_key="", dry_run=True, data_source="bangumi")

        class Ctx:
            pass

        ctx = Ctx()
        ctx.actions = []
        ctx.nodes = {}
        ctx.reasons = []
        # 按 shared_action 分组；无 shared 则每项单独动作
        groups = {}
        order = []
        for i, spec in enumerate(specs):
            key = spec.get("shared_action")
            if key is None:
                key = ("solo", i)
            if key not in groups:
                groups[key] = []
                order.append(key)
            groups[key].append((i, spec))

        for key in order:
            members = groups[key]
            moves = []
            first_node = None
            for i, spec in members:
                orig = Path(spec["original"])
                dest = Path(spec["dest"])
                node_key = f"node-{i}"
                ctx.nodes[node_key] = dict(
                    id=node_key,
                    original=orig,
                    logical=orig,
                    physical=orig,
                    visible=True,
                )
                moves.append(dict(
                    source=orig,
                    destination=dest,
                    kind="file",
                    node=node_key,
                ))
                if first_node is None:
                    first_node = node_key
            status = members[0][1].get("status", "planned")
            action = dict(
                id=len(ctx.actions),
                kind="file",
                status=status,
                source=moves[0]["source"],
                destination=moves[0]["destination"],
                node=first_node,
                moves=moves,
            )
            ctx.actions.append(action)
        r._legacy_context = ctx
        r.changes = []
        return r

    def test_sample_src_main_dst_marked_blocked_review(self):
        root = self.base
        orig = root / "作品 样片" / "Season 01" / "作品 样片 S01E01.mkv"
        dest = root / "作品 (2026)" / "Season 01" / "作品 S01E01.mkv"
        r = self._renamer_with_actions([dict(original=orig, dest=dest)])
        r._demote_sample_source_dest_mismatches()
        a = r._legacy_context.actions[0]
        self.assertEqual(a["status"], "blocked_review")
        self.assertTrue(a.get("sample_src_dest_demoted"))
        self.assertIn("样片", a.get("duplicate_keep_reason", ""))

    def test_both_non_sample_unchanged(self):
        root = self.base
        orig = root / "作品" / "Season 01" / "作品 S01E01.mkv"
        dest = root / "作品 (2026)" / "Season 01" / "作品 S01E01.mkv"
        r = self._renamer_with_actions([dict(original=orig, dest=dest)])
        r._demote_sample_source_dest_mismatches()
        self.assertEqual(r._legacy_context.actions[0]["status"], "planned")
        self.assertFalse(r._legacy_context.actions[0].get("sample_src_dest_demoted"))

    def test_reverse_dst_sample_src_main_unchanged(self):
        root = self.base
        orig = root / "作品" / "Season 01" / "作品 S01E01.mkv"
        dest = root / "作品 样片" / "Season 01" / "作品 S01E01.mkv"
        r = self._renamer_with_actions([dict(original=orig, dest=dest)])
        r._demote_sample_source_dest_mismatches()
        self.assertEqual(r._legacy_context.actions[0]["status"], "planned")

    def test_file_directly_under_downloads_skipped(self):
        root = self.base
        orig = root / "loose.mkv"
        dest = root / "作品 (2026)" / "Season 01" / "作品 S01E01.mkv"
        r = self._renamer_with_actions([dict(original=orig, dest=dest)])
        r._demote_sample_source_dest_mismatches()
        self.assertEqual(r._legacy_context.actions[0]["status"], "planned")

    def test_singleton_sample_still_hits(self):
        """单项也要能命中（不依赖重复组）。"""
        root = self.base
        orig = root / "机械手臂 样片" / "Season 01" / "机械手臂 样片 S01E06.mkv"
        dest = root / "机械手臂 (2024)" / "Season 01" / "机械手臂 S01E06.mkv"
        r = self._renamer_with_actions([dict(original=orig, dest=dest)])
        r._demote_sample_source_dest_mismatches()
        self.assertEqual(r._legacy_context.actions[0]["status"], "blocked_review")

    def test_clevatess_season_title_not_hit_by_sample_rule(self):
        """第1季标题源进第2季标题目标、源目录不带样片 → 本规则不动。"""
        root = self.base
        orig = root / "Clevatess-魔兽之王与婴儿与尸之勇者-" / "Season 01" / "Clevatess-魔兽之王与婴儿与尸之勇者- S01E01.mkv"
        dest = root / "Clevatess Ⅱ－魔兽之王与虚假的勇者传承－ (2025)" / "Season 01" / "Clevatess Ⅱ－魔兽之王与虚假的勇者传承－ S01E01.mkv"
        r = self._renamer_with_actions([dict(original=orig, dest=dest)])
        r._demote_sample_source_dest_mismatches()
        self.assertEqual(r._legacy_context.actions[0]["status"], "planned")
        self.assertFalse(r._legacy_context.actions[0].get("sample_src_dest_demoted"))

    def test_collateral_action_with_non_sample_video_skipped(self):
        root = self.base
        sample_orig = root / "作品 样片" / "Season 01" / "作品 样片 S01E01.mkv"
        sample_dest = root / "作品 (2026)" / "Season 01" / "作品 S01E01.mkv"
        main_orig = root / "作品" / "Season 01" / "作品 S01E02.mkv"
        main_dest = root / "作品 (2026)" / "Season 01" / "作品 S01E02.mkv"
        r = self._renamer_with_actions([
            dict(original=sample_orig, dest=sample_dest, shared_action="bundle"),
            dict(original=main_orig, dest=main_dest, shared_action="bundle"),
        ])
        r._demote_sample_source_dest_mismatches()
        self.assertEqual(len(r._legacy_context.actions), 1)
        self.assertEqual(r._legacy_context.actions[0]["status"], "planned")
        self.assertFalse(r._legacy_context.actions[0].get("sample_src_dest_demoted"))


class SequelLooseArchiveAndSeriesReviewTests(unittest.TestCase):
    """续作：根目录零散归档；系列目录内 blocked_review。"""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _renamer_with_actions(self, specs):
        r = AnimeRenamer(str(self.base), tmdb_api_key="", dry_run=True, data_source="bangumi")

        class Ctx:
            pass

        ctx = Ctx()
        ctx.actions = []
        ctx.nodes = {}
        ctx.reasons = []
        groups = {}
        order = []
        for i, spec in enumerate(specs):
            key = spec.get("shared_action")
            if key is None:
                key = ("solo", i)
            if key not in groups:
                groups[key] = []
                order.append(key)
            groups[key].append((i, spec))

        for key in order:
            members = groups[key]
            moves = []
            first_node = None
            for i, spec in members:
                orig = Path(spec["original"])
                dest = Path(spec["dest"])
                node_key = f"node-{i}"
                ctx.nodes[node_key] = dict(
                    id=node_key,
                    original=orig,
                    logical=orig,
                    physical=orig,
                    visible=True,
                )
                moves.append(dict(
                    source=orig,
                    destination=dest,
                    kind=spec.get("kind", "file"),
                    node=node_key,
                ))
                if first_node is None:
                    first_node = node_key
            status = members[0][1].get("status", "planned")
            action = dict(
                id=len(ctx.actions),
                kind="file",
                status=status,
                source=moves[0]["source"],
                destination=moves[0]["destination"],
                node=first_node,
                moves=moves,
            )
            ctx.actions.append(action)
        r._legacy_context = ctx
        r.changes = []
        return r

    def test_helpers_sequel_marks_and_hits(self):
        root = self.base
        self.assertEqual(max_sequel_season_number("Clevatess Ⅱ－魔兽－"), 2)
        self.assertEqual(max_sequel_season_number("妖怪旅馆营业中 贰"), 2)
        self.assertIsNone(max_sequel_season_number("Clevatess-魔兽之王与婴儿与尸之勇者-"))
        self.assertIsNone(max_sequel_season_number("Show S01E264"))
        cleaned = strip_release_brackets_for_sequel(
            "[LoliHouse] Gaikotsu Kishi-sama, Tadaima Isekai e Odekakechuu II - 08 [WebRip]"
        )
        self.assertEqual(max_sequel_season_number(cleaned), 2)
        loose = root / "[ANi] Show Ⅱ - 07 [1080P].mp4"
        dest = root / "Show (2025)" / "Season 01" / "Show S01E07.mp4"
        self.assertTrue(sequel_loose_archive_hit(loose, dest, root))
        self.assertFalse(sequel_loose_archive_hit(loose, root / "Show (2025)" / "Season 02" / "Show S02E07.mp4", root))
        series_orig = root / "Show 贰" / "Season 01" / "Show 贰 S01E01.mkv"
        series_dest = root / "Show (2018)" / "Season 01" / "Show S01E01.mkv"
        self.assertTrue(sequel_series_folder_review_hit(series_orig, series_dest, root))
        self.assertFalse(
            sequel_series_folder_review_hit(
                root / "Show" / "Season 01" / "Show S01E01.mkv", series_dest, root
            )
        )

    def test_loose_archive_keeps_filename(self):
        root = self.base
        name = "[ANi] Clevatess Ⅱ－魔獸之王與虛假的勇者傳承－ - 07 [1080P][Baha][WEB-DL][AAC AVC][CHT].mp4"
        orig = root / name
        dest = root / "克雷瓦提斯-魔兽之王与婴儿与尸之勇者- (2025)" / "Season 01" / "克雷瓦提斯 S01E07.mp4"
        r = self._renamer_with_actions([dict(original=orig, dest=dest)])
        r._apply_sequel_loose_archive_and_series_review()
        a = r._legacy_context.actions[0]
        self.assertEqual(a["status"], "planned")
        self.assertTrue(a.get("sequel_loose_archived"))
        expected = sequel_loose_archive_destination(orig, root)
        self.assertEqual(Path(a["destination"]), expected)
        self.assertEqual(Path(a["destination"]).name, name)
        self.assertEqual(season_directory_number_under_root(a["destination"], root), None)

    def test_loose_archive_follows_subtitle_and_archives(self):
        root = self.base
        stem = "[LoliHouse] Hyouken no Majutsushi ga Sekai o Suberu II - 01 [WebRip 1080p HEVC-10bit AAC SRTx2]"
        orig = root / f"{stem}.mkv"
        dest = root / "冰剑的魔术师将要统一世界 (2023)" / "Season 01" / "冰剑 S01E01.mkv"
        sub = root / f"{stem}.ass"
        zfont = root / f"{stem}.zip"
        rar = root / f"{stem}.rar"
        seven = root / f"{stem}.7z"
        # sidecars share action; destinations initially beside renamed video
        side_dest_dir = dest.parent
        r = self._renamer_with_actions([
            dict(original=orig, dest=dest, shared_action="bundle"),
            dict(original=sub, dest=side_dest_dir / sub.name, kind="subtitle", shared_action="bundle"),
            dict(original=zfont, dest=side_dest_dir / zfont.name, kind="file", shared_action="bundle"),
            dict(original=rar, dest=side_dest_dir / rar.name, kind="file", shared_action="bundle"),
            dict(original=seven, dest=side_dest_dir / seven.name, kind="file", shared_action="bundle"),
        ])
        r._apply_sequel_loose_archive_and_series_review()
        a = r._legacy_context.actions[0]
        self.assertEqual(a["status"], "planned")
        self.assertTrue(a.get("sequel_loose_archived"))
        folder = root / stem
        by_src = {str(Path(m["source"])): Path(m["destination"]) for m in a["moves"]}
        self.assertEqual(by_src[str(orig)], folder / orig.name)
        self.assertEqual(by_src[str(sub)], folder / sub.name)
        self.assertEqual(by_src[str(zfont)], folder / zfont.name)
        self.assertEqual(by_src[str(rar)], folder / rar.name)
        self.assertEqual(by_src[str(seven)], folder / seven.name)

    def test_series_folder_marked_blocked_review_path_unchanged(self):
        root = self.base
        orig = root / "Clevatess Ⅱ－魔兽之王与虚假的勇者传承－" / "[ANi] Clevatess Ⅱ - 01.mp4"
        dest = root / "Clevatess Ⅱ－魔兽之王与虚假的勇者传承－ (2025)" / "Season 01" / "Clevatess Ⅱ S01E01.mp4"
        r = self._renamer_with_actions([dict(original=orig, dest=dest)])
        r._apply_sequel_loose_archive_and_series_review()
        a = r._legacy_context.actions[0]
        self.assertEqual(a["status"], "blocked_review")
        self.assertTrue(a.get("sequel_series_review"))
        self.assertEqual(Path(a["destination"]), dest)
        self.assertEqual(Path(a["moves"][0]["destination"]), dest)

    def test_target_season_02_unchanged(self):
        root = self.base
        orig = root / "[LoliHouse] Clevatess S2 - 07.mkv"
        dest = root / "Clevatess Ⅱ (2025)" / "Season 02" / "Clevatess Ⅱ S02E07.mkv"
        r = self._renamer_with_actions([dict(original=orig, dest=dest)])
        r._apply_sequel_loose_archive_and_series_review()
        self.assertEqual(r._legacy_context.actions[0]["status"], "planned")
        self.assertFalse(r._legacy_context.actions[0].get("sequel_loose_archived"))
        self.assertEqual(Path(r._legacy_context.actions[0]["destination"]), dest)

    def test_oreimo_s00_special_unchanged(self):
        root = self.base
        orig = root / "我的妹妹哪有这么可爱" / "Season 02" / "我的妹妹哪有这么可爱 S00E21.mkv"
        dest = root / "我的妹妹哪有这么可爱 (2010)" / "Season 00" / "我的妹妹哪有这么可爱 S00E21.mkv"
        r = self._renamer_with_actions([dict(original=orig, dest=dest)])
        r._apply_sequel_loose_archive_and_series_review()
        self.assertEqual(r._legacy_context.actions[0]["status"], "planned")
        self.assertFalse(r._legacy_context.actions[0].get("sequel_series_review"))

    def test_c1_source_without_sequel_mark_unchanged(self):
        root = self.base
        orig = root / "Clevatess-魔兽之王与婴儿与尸之勇者-" / "Season 01" / "Clevatess S01E01.mkv"
        dest = root / "Clevatess Ⅱ－魔兽之王与虚假的勇者传承－ (2025)" / "Season 01" / "Clevatess Ⅱ S01E01.mkv"
        r = self._renamer_with_actions([dict(original=orig, dest=dest)])
        r._apply_sequel_loose_archive_and_series_review()
        self.assertEqual(r._legacy_context.actions[0]["status"], "planned")
        self.assertFalse(r._legacy_context.actions[0].get("sequel_series_review"))
        self.assertFalse(r._legacy_context.actions[0].get("sequel_loose_archived"))

    def test_root_file_without_sequel_mark_unchanged(self):
        root = self.base
        orig = root / "[ANi] Plain Show - 01 [1080P].mp4"
        dest = root / "Plain Show (2024)" / "Season 01" / "Plain Show S01E01.mp4"
        r = self._renamer_with_actions([dict(original=orig, dest=dest)])
        r._apply_sequel_loose_archive_and_series_review()
        self.assertEqual(r._legacy_context.actions[0]["status"], "planned")
        self.assertFalse(r._legacy_context.actions[0].get("sequel_loose_archived"))
        self.assertEqual(Path(r._legacy_context.actions[0]["destination"]), dest)

    def test_collateral_with_unrelated_video_skipped(self):
        root = self.base
        loose = root / "[ANi] Show Ⅱ - 07.mp4"
        loose_dest = root / "Show (2025)" / "Season 01" / "Show S01E07.mp4"
        other = root / "Other" / "Season 01" / "Other S01E01.mkv"
        other_dest = root / "Other (2020)" / "Season 01" / "Other S01E01.mkv"
        r = self._renamer_with_actions([
            dict(original=loose, dest=loose_dest, shared_action="bundle"),
            dict(original=other, dest=other_dest, shared_action="bundle"),
        ])
        r._apply_sequel_loose_archive_and_series_review()
        a = r._legacy_context.actions[0]
        self.assertEqual(a["status"], "planned")
        self.assertFalse(a.get("sequel_loose_archived"))
        self.assertEqual(Path(a["moves"][0]["destination"]), loose_dest)

    def test_archive_destination_conflict_blocked(self):
        root = self.base
        name = "[ANi] Show Ⅱ - 07.mp4"
        orig = root / name
        dest = root / "Show (2025)" / "Season 01" / "Show S01E07.mp4"
        # 另一动作已经占用归档目标路径
        conflict_src = root / "other_source.mp4"
        conflict_dest = sequel_loose_archive_destination(orig, root)
        r = self._renamer_with_actions([
            dict(original=orig, dest=dest),
            dict(original=conflict_src, dest=conflict_dest),
        ])
        r._apply_sequel_loose_archive_and_series_review()
        a = r._legacy_context.actions[0]
        self.assertEqual(a["status"], "blocked_review")
        self.assertTrue(a.get("sequel_loose_archive_conflict"))
        self.assertEqual(Path(a["destination"]), dest)



    def test_series_review_summary_counts_unique_videos_not_actions(self):
        """同一源视频两条动作（不同目标名）时，系列待确认汇总只计 1 个视频。"""
        root = self.base
        orig = root / "Show 贰" / "Season 01" / "Show 贰 S01E01.mkv"
        dest1 = root / "Show (2018)" / "Season 01" / "Show 贰 S01E01.mkv"
        dest2 = root / "Show (2018)" / "Season 01" / "Show S01E01.mkv"
        r = self._renamer_with_actions([
            dict(original=orig, dest=dest1),
            dict(original=orig, dest=dest2),
        ])
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            r._apply_sequel_loose_archive_and_series_review()
            out = buf.getvalue()
        acts = r._legacy_context.actions
        self.assertEqual(len(acts), 2)
        self.assertTrue(all(a.get("status") == "blocked_review" for a in acts))
        self.assertTrue(all(a.get("sequel_series_review") for a in acts))
        # 两条动作都拦，但汇总按唯一视频
        self.assertIn("已将 1 个视频标为待确认", out)
        self.assertNotIn("已将 2 个动作标为待确认", out)
        self.assertNotIn("已将 2 个视频标为待确认", out)
        # 逐条说明只写一次
        self.assertEqual(out.count("续作系列目录待确认: Show 贰 S01E01.mkv"), 1)

    def test_loose_archive_final_summary_after_finish_blocks(self):
        """零散归档改写目标后若 finish 级留审，汇总不得算进仍 planned。"""
        root = self.base
        name = "[ANi] Show Ⅱ - 07 [1080P].mp4"
        orig = root / name
        dest = root / "Show (2025)" / "Season 01" / "Show S01E07.mp4"
        r = self._renamer_with_actions([dict(original=orig, dest=dest)])
        with contextlib.redirect_stdout(io.StringIO()):
            r._apply_sequel_loose_archive_and_series_review()
        a = r._legacy_context.actions[0]
        self.assertEqual(a["status"], "planned")
        self.assertTrue(a.get("sequel_loose_archived"))
        expected = sequel_loose_archive_destination(orig, root)
        self.assertEqual(Path(a["destination"]), expected)
        # 模拟 finish() 因受管理后代/组依赖留审（不改目标，只改状态）
        a["status"] = "blocked_review"
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            r._emit_sequel_loose_archive_final_summary()
            out = buf.getvalue()
        self.assertIn("目标已改写但最终为 blocked_review，不会执行", out)
        self.assertIn("另有 1 个视频", out)
        self.assertNotIn("最终仍有 1 个视频改到原名文件夹（planned", out)
        # 目标仍是改写后的归档路径，状态未被汇总函数改回
        self.assertEqual(a["status"], "blocked_review")
        self.assertEqual(Path(a["destination"]), expected)

    def test_loose_archive_final_summary_still_planned(self):
        """finish 未拦截时，汇总报告仍为 planned 的零散归档数。"""
        root = self.base
        name = "[ANi] Show Ⅱ - 08 [1080P].mp4"
        orig = root / name
        dest = root / "Show (2025)" / "Season 01" / "Show S01E08.mp4"
        r = self._renamer_with_actions([dict(original=orig, dest=dest)])
        with contextlib.redirect_stdout(io.StringIO()):
            r._apply_sequel_loose_archive_and_series_review()
        self.assertEqual(r._legacy_context.actions[0]["status"], "planned")
        with contextlib.redirect_stdout(io.StringIO()) as buf:
            r._emit_sequel_loose_archive_final_summary()
            out = buf.getvalue()
        self.assertIn("最终仍有 1 个视频改到原名文件夹（planned，执行时会搬移）", out)
        self.assertNotIn("目标已改写但最终为 blocked_review", out)




if __name__ == "__main__":
    unittest.main()


class _FakeQbResponse:
    def __init__(self, status_code=200, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload
        self.text = text

    def json(self):
        if self._payload is None:
            raise ValueError("no json")
        return self._payload


class _FakeQbSession:
    """模拟 qB Web API：可设置登录方式、返回数据和异常。"""

    def __init__(self, torrents=None, files=None, login_required=False, login_ok=True, raise_exc=None):
        self.torrents = torrents or []
        self.files = files or {}
        self.login_required = login_required
        self.login_ok = login_ok
        self.raise_exc = raise_exc
        self.logged_in = False
        self.trust_env = True
        self.calls = []
        self.timeouts = []

    def post(self, url, data=None, headers=None, timeout=None):
        self.calls.append(("POST", url))
        self.timeouts.append(timeout)
        if self.raise_exc:
            raise self.raise_exc
        if self.login_ok:
            self.logged_in = True
            return _FakeQbResponse(200, text="Ok.")
        return _FakeQbResponse(200, text="Fails.")

    def get(self, url, params=None, timeout=None):
        self.calls.append(("GET", url))
        self.timeouts.append(timeout)
        if self.raise_exc:
            raise self.raise_exc
        if self.login_required and not self.logged_in:
            return _FakeQbResponse(403, text="Forbidden")
        if url.endswith("/api/v2/torrents/info"):
            return _FakeQbResponse(200, self.torrents)
        if url.endswith("/api/v2/torrents/files"):
            return _FakeQbResponse(200, self.files.get((params or {}).get("hash"), []))
        return _FakeQbResponse(404)

    def close(self):
        pass


class QbIncompleteReviewTests(unittest.TestCase):
    """qB 未下载完检查：可选配置、进度判定、sidecar 跟随、优先于续作零散归档。"""

    QB_ENV = ("QB_URL", "QB_USERNAME", "QB_PASSWORD", "QB_SAVE_PATH", "QB_LOCAL_ROOT")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name)
        self._env_saved = {k: os.environ.pop(k) for k in self.QB_ENV if k in os.environ}
        self._const_saved = {k: getattr(ar, k) for k in self.QB_ENV_CONST}
        for k in self.QB_ENV_CONST:
            setattr(ar, k, "")

    QB_ENV_CONST = ("QB_WEB_URL", "QB_USERNAME", "QB_PASSWORD", "QB_SAVE_PATH", "QB_LOCAL_ROOT")

    def tearDown(self):
        for k in self.QB_ENV:
            os.environ.pop(k, None)
        for k, v in self._env_saved.items():
            os.environ[k] = v
        for k, v in self._const_saved.items():
            setattr(ar, k, v)
        self.tmp.cleanup()

    _renamer_with_actions = SequelLooseArchiveAndSeriesReviewTests._renamer_with_actions

    def _configured(self, r, **extra):
        cli = dict(url="http://qb.example:8080", save_path="/downloads")
        cli.update(extra)
        r.qb_cli_overrides = cli
        return r

    def _patch_session(self, session):
        return mock.patch.object(ar.requests, "Session", return_value=session)

    def _qb(self, files_by_hash, torrents=None, **kw):
        torrents = torrents or [dict(hash="h1", save_path="/downloads", state="stalledDL")]
        return _FakeQbSession(torrents=torrents, files=files_by_hash, **kw)

    # ---- 配置优先级与默认关闭 ----
    def test_default_no_qb_config_skips_without_network(self):
        root = self.base
        orig = root / "[ANi] Show Ⅱ - 07.mp4"
        dest = root / "Show (2025)" / "Season 01" / "Show S01E07.mp4"
        r = self._renamer_with_actions([dict(original=orig, dest=dest)])
        with mock.patch.object(ar.requests, "Session", side_effect=AssertionError("不应访问网络")):
            r._apply_qb_incomplete_review()
        self.assertEqual(r._legacy_context.actions[0]["status"], "planned")
        self.assertEqual(sum("未配置 qB，跳过未下载完检查" in c for c in r.changes), 1)
        # 未配置时续作零散归档照常
        r._apply_sequel_loose_archive_and_series_review()
        self.assertTrue(r._legacy_context.actions[0].get("sequel_loose_archived"))

    def test_config_priority_cli_env_const(self):
        ar.QB_WEB_URL = "http://const:1"
        self.assertEqual(resolve_qb_settings()["url"], "http://const:1")
        os.environ["QB_URL"] = "http://env:2/"
        self.assertEqual(resolve_qb_settings()["url"], "http://env:2")
        self.assertEqual(resolve_qb_settings(dict(url="http://cli:3"))["url"], "http://cli:3")
        os.environ["QB_PASSWORD"] = "envpw"
        self.assertEqual(resolve_qb_settings(dict(password="clipw"))["password"], "clipw")
        self.assertEqual(resolve_qb_settings()["password"], "envpw")

    def test_no_default_private_address_in_source(self):
        src = Path(ar.__file__).read_text(encoding="utf-8")
        self.assertEqual(ar.QB_WEB_URL, "")
        self.assertEqual(ar.QB_SAVE_PATH, "")
        self.assertNotIn("192.0.2.10", src)

    # ---- 路径映射 ----
    def test_path_mapping_qb_save_root_to_local_root(self):
        self.assertEqual(
            qb_relative_under_save_root("/downloads", "A - 09.mkv", "/downloads"), "A - 09.mkv")
        self.assertEqual(
            qb_relative_under_save_root("/downloads/Sub", "Pack/A.mkv", "/downloads/"), "Sub/Pack/A.mkv")
        self.assertIsNone(qb_relative_under_save_root("/other", "A.mkv", "/downloads"))
        self.assertIsNone(qb_relative_under_save_root("/downloads", "../A.mkv", "/downloads"))
        local = qb_relative_to_local_path("Sub/A.mkv", "X:\\media\\downloads")
        self.assertEqual(str(local), "X:\\media\\downloads\\Sub\\A.mkv")
        self.assertEqual(qb_local_path_to_relative("X:/media/downloads/Sub/A.mkv", "X:\\media\\downloads"), "Sub/A.mkv")
        self.assertEqual(format_qb_progress_percent(0.978), "97.8%")
        self.assertEqual(format_qb_progress_percent(0.5), "50%")

    # ---- 未完成 / 已完成 ----
    def test_incomplete_video_blocked_review_path_unchanged(self):
        root = self.base
        name = "Show - 09.mkv"
        orig = root / name
        dest = root / "Show (2025)" / "Season 01" / "Show S01E09.mkv"
        r = self._configured(self._renamer_with_actions([dict(original=orig, dest=dest)]))
        sess = self._qb({"h1": [dict(name=name, progress=0.978)]})
        with self._patch_session(sess):
            r._apply_qb_incomplete_review()
        a = r._legacy_context.actions[0]
        self.assertEqual(a["status"], "blocked_review")
        self.assertTrue(a.get("qb_incomplete"))
        self.assertEqual(Path(a["destination"]), dest)
        self.assertEqual(Path(a["moves"][0]["destination"]), dest)
        self.assertTrue(any("下载未完成（qB 进度 97.8%）" in c for c in r.changes), r.changes)
        self.assertTrue(all(t is not None for t in sess.timeouts))

    def test_completed_video_unchanged(self):
        root = self.base
        orig = root / "Show - 08.mkv"
        dest = root / "Show (2025)" / "Season 01" / "Show S01E08.mkv"
        r = self._configured(self._renamer_with_actions([dict(original=orig, dest=dest)]))
        sess = self._qb({"h1": [dict(name="Show - 08.mkv", progress=1.0)]})
        with self._patch_session(sess):
            r._apply_qb_incomplete_review()
        a = r._legacy_context.actions[0]
        self.assertEqual(a["status"], "planned")
        self.assertFalse(a.get("qb_incomplete"))

    def test_incomplete_follows_same_name_subtitle_and_archives(self):
        root = self.base
        stem = "Show II - 09"
        orig = root / f"{stem}.mkv"
        dest = root / "Show (2025)" / "Season 02" / "Show S02E09.mkv"
        sub = root / f"{stem}.ass"
        z = root / f"{stem}.zip"
        rar = root / f"{stem}.rar"
        seven = root / f"{stem}.7z"
        r = self._configured(self._renamer_with_actions([
            dict(original=orig, dest=dest),
            dict(original=sub, dest=dest.parent / sub.name, kind="subtitle"),
            dict(original=z, dest=dest.parent / z.name),
            dict(original=rar, dest=dest.parent / rar.name),
            dict(original=seven, dest=dest.parent / seven.name),
        ]))
        sess = self._qb({"h1": [dict(name=orig.name, progress=0.5)]})
        with self._patch_session(sess):
            r._apply_qb_incomplete_review()
        for a in r._legacy_context.actions:
            self.assertEqual(a["status"], "blocked_review", a["source"])

    def test_incomplete_loose_sequel_not_archived(self):
        root = self.base
        name = "[ANi] Clevatess Ⅱ－魔獸之王與虛假的勇者傳承－ - 07 [1080P][Baha][WEB-DL][AAC AVC][CHT].mp4"
        orig = root / name
        dest = root / "克雷瓦提斯 (2025)" / "Season 01" / "克雷瓦提斯 S01E07.mp4"
        sub = root / (Path(name).stem + ".ass")
        r = self._configured(self._renamer_with_actions([
            dict(original=orig, dest=dest, shared_action="b"),
            dict(original=sub, dest=dest.parent / sub.name, kind="subtitle", shared_action="b"),
        ]))
        sess = self._qb({"h1": [dict(name=name, progress=0.3)]})
        with self._patch_session(sess):
            r._apply_qb_incomplete_review()
        r._apply_sequel_loose_archive_and_series_review()
        a = r._legacy_context.actions[0]
        self.assertEqual(a["status"], "blocked_review")
        self.assertFalse(a.get("sequel_loose_archived"))
        by_src = {str(Path(m["source"])): Path(m["destination"]) for m in a["moves"]}
        self.assertEqual(by_src[str(orig)], dest)
        self.assertEqual(by_src[str(sub)], dest.parent / sub.name)

    def test_completed_loose_sequel_still_archived(self):
        root = self.base
        name = "[ANi] Show Ⅱ - 07.mp4"
        orig = root / name
        dest = root / "Show (2025)" / "Season 01" / "Show S01E07.mp4"
        r = self._configured(self._renamer_with_actions([dict(original=orig, dest=dest)]))
        sess = self._qb({"h1": [dict(name=name, progress=1)]})
        with self._patch_session(sess):
            r._apply_qb_incomplete_review()
        r._apply_sequel_loose_archive_and_series_review()
        a = r._legacy_context.actions[0]
        self.assertEqual(a["status"], "planned")
        self.assertTrue(a.get("sequel_loose_archived"))

    # ---- API 失败 ----
    def _assert_api_failure(self, sess, needle):
        root = self.base
        orig = root / "Show - 09.mkv"
        dest = root / "Show (2025)" / "Season 01" / "Show S01E09.mkv"
        r = self._configured(self._renamer_with_actions([dict(original=orig, dest=dest)]))
        with self._patch_session(sess):
            r._apply_qb_incomplete_review()
        a = r._legacy_context.actions[0]
        self.assertEqual(a["status"], "planned")
        self.assertTrue(any("qB 未完成检查失败，未能确认下载状态" in c and needle in c for c in r.changes), r.changes)

    def test_api_timeout_warns_and_does_not_crash(self):
        self._assert_api_failure(self._qb({}, raise_exc=ar.requests.exceptions.Timeout()), "超时")

    def test_api_connection_error_warns(self):
        self._assert_api_failure(self._qb({}, raise_exc=ar.requests.exceptions.ConnectionError()), "连接失败")

    def test_login_required_without_credentials_warns(self):
        self._assert_api_failure(self._qb({}, login_required=True), "登录")

    def test_login_failure_warns(self):
        root = self.base
        r = self._configured(self._renamer_with_actions([
            dict(original=root / "a.mkv", dest=root / "S" / "Season 01" / "a.mkv")]),
            username="u", password="p@ss-secret")
        sess = self._qb({}, login_required=True, login_ok=False)
        with self._patch_session(sess):
            r._apply_qb_incomplete_review()
        self.assertEqual(r._legacy_context.actions[0]["status"], "planned")
        joined = "\n".join(r.changes)
        self.assertIn("qB 未完成检查失败", joined)
        self.assertNotIn("p@ss-secret", joined)

    def test_login_success_then_reads_torrents(self):
        root = self.base
        orig = root / "Show - 09.mkv"
        r = self._configured(self._renamer_with_actions([
            dict(original=orig, dest=root / "S" / "Season 01" / "b.mkv")]),
            username="u", password="pw")
        sess = self._qb({"h1": [dict(name=orig.name, progress=0.2)]}, login_required=True)
        with self._patch_session(sess):
            r._apply_qb_incomplete_review()
        self.assertEqual(r._legacy_context.actions[0]["status"], "blocked_review")
        self.assertEqual(sess.calls[0][0], "POST")
        self.assertNotIn("pw", "\n".join(r.changes))

    # ---- .!qB 附加信号 ----
    def test_qb_suffix_on_disk_marks_incomplete_even_if_api_complete(self):
        root = self.base
        orig = root / "Show - 09.mkv"
        dest = root / "Show (2025)" / "Season 01" / "Show S01E09.mkv"
        (root / "Show - 09.mkv.!qB").write_bytes(b"x")
        r = self._configured(self._renamer_with_actions([dict(original=orig, dest=dest)]))
        ctx = r._legacy_context
        ctx.nodes["qbpart"] = dict(id="qbpart", original=root / "Show - 09.mkv.!qB", created=False)
        sess = self._qb({"h1": [dict(name=orig.name, progress=1.0)]})
        with self._patch_session(sess):
            r._apply_qb_incomplete_review()
        self.assertEqual(r._legacy_context.actions[0]["status"], "blocked_review")
        self.assertTrue(any(".!qB" in c for c in r.changes), r.changes)

    def test_qb_suffix_used_when_api_fails(self):
        root = self.base
        orig = root / "Show - 09.mkv"
        dest = root / "Show (2025)" / "Season 01" / "Show S01E09.mkv"
        r = self._configured(self._renamer_with_actions([dict(original=orig, dest=dest)]))
        r._legacy_context.nodes["qbpart"] = dict(id="qbpart", original=root / "Show - 09.mkv.!qB", created=False)
        sess = self._qb({}, raise_exc=ar.requests.exceptions.Timeout())
        with self._patch_session(sess):
            r._apply_qb_incomplete_review()
        self.assertEqual(r._legacy_context.actions[0]["status"], "blocked_review")
        self.assertTrue(any("qB 未完成检查失败" in c for c in r.changes))
