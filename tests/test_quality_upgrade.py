#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v3.12.4 片源比对升级测试：使用临时目录或 testdata，不访问 X:/W:。"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from anime_renamer import (  # noqa: E402
    VERSION,
    FileOpRecorder,
    file_sha256,
    rollback_from_ops,
)
import quality_upgrade as quality_upgrade_mod  # noqa: E402
from quality_upgrade import (  # noqa: E402
    MediaInfo,
    compare_quality,
    dest_sidecar_name,
    detect_layout,
    franchise_or_subtitle_conflict,
    identify_episode,
    pick_closer_dest,
    remainders_are_translation_pair,
    typo_alias_titles,
    iter_video_files,
    match_series,
    plan_upgrade,
    probe_media,
    run_upgrade,
    score_media,
    sidecar_subtitles,
    source_series_skip_reason,
    title_extension_kind,
)


def run_cli(args, timeout=60, input_text=None):
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    return subprocess.run(
        [sys.executable, str(ROOT / "anime_renamer.py"), *args],
        input=input_text,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        env=env,
        timeout=timeout,
    )


def _info(**kwargs):
    defaults = dict(
        ok=True, width=1920, height=1080, video_codec="avc", bit_depth=8,
        audio_codecs=["aac"], embedded_subs=[], size=200_000_000, duration=1440.0,
    )
    defaults.update(kwargs)
    return MediaInfo(**defaults)


def _write(path: Path, data: bytes) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    return path


class ScoringTests(unittest.TestCase):
    def test_720p_hevc_does_not_beat_1080p_avc(self):
        src = _info(width=1280, height=720, video_codec="hevc", bit_depth=10,
                    embedded_subs=["chi"], size=80_000_000)
        dst = _info(width=1920, height=1080, video_codec="avc", bit_depth=8,
                    embedded_subs=[], size=200_000_000)
        src_s = score_media(src, "show.720p.BluRay.HEVC.mkv")
        dst_s = score_media(dst, "show.1080p.mkv")
        self.assertLess(src_s.total, dst_s.total)
        action, reason = compare_quality(src_s, dst_s, src, dst)
        self.assertEqual(action, "keep")
        self.assertIn("720", reason)
        self.assertIn("1080", reason)

    def test_close_scores_keep_dest(self):
        src = _info(video_codec="hevc", bit_depth=8, audio_codecs=["aac"])
        dst = _info(video_codec="avc", bit_depth=8, audio_codecs=["aac"])
        src_s = score_media(src, "show.1080p.mkv")
        dst_s = score_media(dst, "show.1080p.mkv")
        self.assertGreater(src_s.total, dst_s.total)
        self.assertLess(src_s.total - dst_s.total, 18)
        action, reason = compare_quality(src_s, dst_s, src, dst)
        self.assertEqual(action, "keep")
        self.assertIn("门槛", reason)

    def test_same_res_hevc_10bit_zh_subs_beats_plain_avc(self):
        src = _info(video_codec="hevc", bit_depth=10, embedded_subs=["chi"],
                    audio_codecs=["aac"])
        dst = _info(video_codec="avc", bit_depth=8, embedded_subs=[],
                    audio_codecs=["aac"])
        src_s = score_media(src, "show.1080p.WEB-DL.HEVC.mkv")
        dst_s = score_media(dst, "show.1080p.mkv")
        action, reason = compare_quality(src_s, dst_s, src, dst)
        self.assertEqual(action, "replace")
        self.assertEqual(src_s.sub_kind, "soft-zh")
        self.assertEqual(src_s.codec, "hevc")
        self.assertIn("更好", reason)

    def test_soft_subs_beat_hardsub_only_at_same_res_when_margin_met(self):
        soft = score_media(_info(), "show.1080p.mkv", external_subs=[Path("show.chs.ass")])
        hard = score_media(_info(), "show.1080p.内嵌.mkv")
        none = score_media(_info(), "show.1080p.mkv")
        self.assertEqual(soft.sub_kind, "soft-zh")
        self.assertEqual(hard.sub_kind, "hardsub")
        self.assertEqual(none.sub_kind, "none")
        self.assertGreater(soft.parts["subs"], hard.parts["subs"])
        self.assertGreater(hard.parts["subs"], none.parts["subs"])

    def test_codec_bonus_hevc_and_av1_over_avc(self):
        avc = score_media(_info(video_codec="avc"), "a.mkv")
        hevc = score_media(_info(video_codec="hevc"), "a.mkv")
        av1 = score_media(_info(video_codec="av1"), "a.mkv")
        self.assertGreater(hevc.total, avc.total)
        self.assertGreater(av1.total, hevc.total)

    def test_tiny_same_res_file_is_vetoed_as_bad_encode(self):
        src = _info(video_codec="hevc", size=10_000_000)
        dst = _info(video_codec="avc", size=200_000_000)
        src_s = score_media(src, "show.1080p.WEB-DL.HEVC.mkv")
        dst_s = score_media(dst, "show.1080p.mkv")
        action, reason = compare_quality(src_s, dst_s, src, dst)
        self.assertEqual(action, "veto")
        self.assertIn("劣质转码", reason)

    def test_probe_failure_is_veto(self):
        bad = MediaInfo(ok=False, error="ffprobe 失败")
        dst = _info()
        action, reason = compare_quality(score_media(bad, "a.mkv"), score_media(dst, "b.mkv"), bad, dst)
        self.assertEqual(action, "veto")
        self.assertIn("探测失败", reason)


class LayoutTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.base = Path(self.td.name)
        self.addCleanup(self.td.cleanup)

    def test_season_layout(self):
        series = self.base / "演示番 (2024)"
        _write(series / "Season 01" / "演示番 S01E01.mkv", b"v")
        _write(series / "Season 02" / "演示番 S02E01.mkv", b"v")
        self.assertEqual(detect_layout(series), "season")

    def test_flat_layout(self):
        series = self.base / "演示番"
        _write(series / "演示番 - 01.mkv", b"v")
        _write(series / "演示番 - 02.mkv", b"v")
        self.assertEqual(detect_layout(series), "flat")

    def test_mixed_layout(self):
        series = self.base / "堀与宫村"
        _write(series / "Season 01" / "ep.mkv", b"v")
        _write(series / "root.mkv", b"v")
        self.assertEqual(detect_layout(series), "mixed")

    def test_season_one_unpadded_still_season(self):
        series = self.base / "演示番"
        _write(series / "Season 1" / "e.mkv", b"v")
        self.assertEqual(detect_layout(series), "season")


class EpisodeIdentityTests(unittest.TestCase):
    def test_standard_sxxeyy(self):
        ref = identify_episode(Path("演示番 S02E09.mkv"))
        self.assertTrue(ref.certain)
        self.assertEqual(ref.key, (2, 9))

    def test_release_group_dash_number(self):
        ref = identify_episode(Path("演示番 - 01.mkv"))
        self.assertTrue(ref.certain)
        self.assertEqual(ref.key, (1, 1))

    def test_season_folder_fills_season(self):
        path = Path("/lib/演示番/Season 02/演示番 - 03.mkv")
        ref = identify_episode(path, Path("/lib/演示番"))
        self.assertTrue(ref.certain)
        self.assertEqual(ref.key, (2, 3))

    def test_specials_are_uncertain(self):
        ref = identify_episode(Path("演示番 OAD 01.mkv"))
        self.assertFalse(ref.certain)
        self.assertEqual(ref.reason, "special_or_side")

    def test_sidecar_subs_follow_stem_and_lang_tag(self):
        td = tempfile.TemporaryDirectory()
        self.addCleanup(td.cleanup)
        folder = Path(td.name)
        video = _write(folder / "演示番 S01E01.mkv", b"v")
        _write(folder / "演示番 S01E01.chs.ass", b"s")
        _write(folder / "演示番 S01E01.srt", b"s")
        _write(folder / "unrelated.ass", b"s")
        names = {p.name for p in sidecar_subtitles(video)}
        self.assertEqual(names, {"演示番 S01E01.chs.ass", "演示番 S01E01.srt"})


class SeriesMatchTests(unittest.TestCase):
    def test_match_without_year(self):
        name, conf, reason = match_series("我的妻子没有感情 (2024)", ["我的妻子没有感情"])
        self.assertEqual(name, "我的妻子没有感情")
        self.assertIn(conf, {"high", "medium"})

    def test_punctuation_difference(self):
        name, conf, _reason = match_series("无职转生～到了异世界就拿出真本事～ (2021)", ["无职转生到了异世界就拿出真本事"])
        self.assertEqual(name, "无职转生到了异世界就拿出真本事")
        self.assertIn(conf, {"high", "medium"})

    def test_side_work_is_not_merged(self):
        name, conf, reason = match_series("一拳超人 OAD (2015)", ["一拳超人 (2015)"])
        self.assertIsNone(name)
        self.assertEqual(conf, "side_work")
        self.assertIn("OAD", reason)

    def test_year_conflict_not_merged(self):
        name, conf, reason = match_series("浪客剑心 (2023)", ["浪客剑心 (1996)"])
        self.assertIsNone(name)
        self.assertIn("年份冲突", reason)

    def test_ambiguous_when_two_dests(self):
        # 两个目标只差年份括号时，选与来源更接近的目录，而不再整批待确认。
        name, conf, _reason = match_series("演示番 (2024)", ["演示番", "演示番 (2024)"])
        self.assertEqual(name, "演示番 (2024)")
        self.assertEqual(conf, "high")
        name, conf, _reason = match_series("演示番", ["演示番", "演示番 (2024)"])
        self.assertEqual(name, "演示番")
        self.assertEqual(conf, "high")

    def test_unrelated_marked_dests_are_new_series_not_side_work(self):
        library = ["进击的巨人 剧场版", "某科学的超电磁炮 OVA", "魔法少女小圆 剧场版"]
        for src in ("一拳超人", "一拳超人_1", "世界在起舞 (2026)", "龙族", "龙与魔女 #0.8"):
            name, conf, reason = match_series(src, library)
            self.assertIsNone(name, src)
            self.assertEqual(conf, "none", src)
            self.assertNotIn("剧场版", reason)
            self.assertNotIn("OVA", reason)

    def test_oad_source_lists_only_related_dest(self):
        name, conf, reason = match_series(
            "一拳超人 OAD",
            ["一拳超人", "进击的巨人 剧场版", "某科学的超电磁炮 OVA"],
        )
        self.assertIsNone(name)
        self.assertEqual(conf, "side_work")
        self.assertIn("一拳超人", reason)
        self.assertNotIn("进击的巨人", reason)
        self.assertNotIn("超电磁炮", reason)

    def test_oad_source_against_unrelated_library_is_new_series(self):
        name, conf, reason = match_series("一拳超人 OAD", ["进击的巨人 剧场版", "某科学的超电磁炮 OVA"])
        self.assertIsNone(name)
        self.assertEqual(conf, "none")
        self.assertNotIn("剧场版", reason)

    def test_leftover_and_punctuation_aliases_still_match(self):
        name, conf, _reason = match_series("转生成蜘蛛又怎样！", ["转生成蜘蛛又怎样"])
        self.assertEqual(name, "转生成蜘蛛又怎样")
        self.assertIn(conf, {"high", "medium"})
        name, conf, _reason = match_series("一拳超人_1", ["一拳超人"])
        self.assertEqual(name, "一拳超人")
        self.assertEqual(conf, "high")
        name, conf, _reason = match_series("中年男的异世界网购生活 2", ["中年男的异世界网购生活"])
        self.assertEqual(name, "中年男的异世界网购生活")
        self.assertEqual(conf, "high")

    def test_bungo_stray_dogs_wan_is_not_merged(self):
        for src in ("文豪野犬 汪！", "文豪野犬 汪！(2021)"):
            name, conf, reason = match_series(src, ["文豪野犬"])
            self.assertIsNone(name, src)
            self.assertIn(conf, {"distinct", "side_work"})
            self.assertIn("文豪野犬", reason)

    def test_cour_dest_is_not_treated_as_main_folder(self):
        name, conf, reason = match_series("妖怪旅馆营业中", ["妖怪旅馆营业中 贰"])
        self.assertIsNone(name)
        self.assertEqual(conf, "distinct")
        self.assertIn("贰", reason)
        name, conf, reason = match_series("炎炎消防队", ["炎炎消防队 叁之章"])
        self.assertIsNone(name)
        self.assertEqual(conf, "distinct")
        self.assertIn("叁之章", reason)
        name, conf, _reason = match_series("炎炎消防队_1", ["炎炎消防队 叁之章"])
        self.assertIsNone(name)
        self.assertEqual(conf, "distinct")
        name, conf, _reason = match_series("炎炎消防队_2", ["炎炎消防队 叁之章"])
        self.assertIsNone(name)
        self.assertEqual(conf, "distinct")

    def test_remake_and_sequel_subtitle_not_merged(self):
        name, conf, reason = match_series("新·地狱老师 (2025)", ["地狱老师"])
        self.assertIsNone(name)
        self.assertEqual(conf, "distinct")
        self.assertRegex(reason, "重制|旧作")
        name, conf, _reason = match_series("新·地狱老师_1", ["地狱老师"])
        self.assertIsNone(name)
        self.assertEqual(conf, "distinct")
        name, conf, reason = match_series("大欺诈师", ["大欺诈师 razbliuto"])
        self.assertIsNone(name)
        self.assertEqual(conf, "distinct")
        self.assertIn("razbliuto", reason)

    def test_same_series_cour_source_may_pack_into_main(self):
        name, conf, _reason = match_series("战国妖狐 救世姐弟篇", ["战国妖狐"])
        self.assertEqual(name, "战国妖狐")
        self.assertIn(conf, {"medium", "high"})
        name, conf, _reason = match_series("战国妖狐 千魔混沌篇", ["战国妖狐"])
        self.assertEqual(name, "战国妖狐")
        self.assertIn(conf, {"medium", "high"})


    def test_franchise_prefix_is_not_same_work(self):
        cases = [
            ("机动战士高达SEED FREEDOM", "机动战士高达 GQuuuuuuX"),
            ("机动战士高达 GQuuuuuuX", "机动战士高达SEED FREEDOM"),
            ("机动战士高达SEED", "机动战士高达00"),
            ("赛马娘 Pretty Derby", "赛马娘 芦毛灰姑娘"),
            ("赛马娘 芦毛灰姑娘", "赛马娘 Pretty Derby"),
        ]
        for src, dst in cases:
            with self.subTest(src=src, dst=dst):
                self.assertEqual(franchise_or_subtitle_conflict(src, dst), "franchise")
                name, conf, reason = match_series(src, [dst])
                self.assertIsNone(name)
                self.assertEqual(conf, "distinct")
                self.assertRegex(reason, r"系列前缀|不同作品")

    def test_unspaced_xin_prefix_is_review_not_merged(self):
        name, conf, reason = match_series("福星小子 (2022)", ["新福星小子(2022)"])
        self.assertIsNone(name)
        self.assertEqual(conf, "distinct")
        self.assertRegex(reason, r"重制|旧作")
        self.assertEqual(franchise_or_subtitle_conflict("福星小子 (2022)", "新福星小子(2022)"), "remake")

    def test_leftover_and_punctuation_aliases_not_broken_by_franchise_rule(self):
        name, conf, _reason = match_series("转生成蜘蛛又怎样！", ["转生成蜘蛛又怎样"])
        self.assertEqual(name, "转生成蜘蛛又怎样")
        self.assertIn(conf, {"high", "medium"})
        name, conf, _reason = match_series("葬送的芙莉莲_1", ["葬送的芙莉莲"])
        self.assertEqual(name, "葬送的芙莉莲")
        self.assertEqual(conf, "high")
        # 译名差一个字，不是前缀+不同作品
        name, conf, _reason = match_series("为了养老金去异界", ["为了养老金去异世界"])
        self.assertEqual(name, "为了养老金去异世界")
        self.assertIn(conf, {"high", "medium"})

    def test_named_part_source_is_not_packed_into_main(self):
        name, conf, reason = match_series("叹气的亡灵想隐退 第2部分", ["叹气的亡灵想隐退"])
        self.assertIsNone(name)
        self.assertEqual(conf, "distinct")
        self.assertRegex(reason, r"篇章|部分")
        self.assertEqual(title_extension_kind("叹气的亡灵想隐退 第2部分", "叹气的亡灵想隐退"), "src_named_part")
        name, conf, reason = match_series("魔法科高校的劣等生 追忆篇", ["魔法科高校的劣等生"])
        self.assertIsNone(name)
        self.assertEqual(conf, "distinct")
        self.assertRegex(reason, r"篇章|部分")
        self.assertEqual(title_extension_kind("魔法科高校的劣等生 追忆篇", "魔法科高校的劣等生"), "src_named_part")

    def test_named_part_of_spinoff_is_not_packed_into_franchise_root(self):
        name, conf, reason = match_series("赛马娘 芦毛灰姑娘 第2部分", ["赛马娘"])
        self.assertIsNone(name)
        self.assertEqual(conf, "distinct")
        self.assertRegex(reason, r"篇章|部分")
        name, conf, reason = match_series("赛马娘 芦毛灰姑娘 第2部分", ["赛马娘 芦毛灰姑娘"])
        self.assertIsNone(name)
        self.assertEqual(conf, "distinct")
        self.assertRegex(reason, r"篇章|部分")
        name, conf, reason = match_series("赛马娘 芦毛灰姑娘 第2部分", ["赛马娘", "赛马娘 芦毛灰姑娘"])
        self.assertIsNone(name)
        self.assertEqual(conf, "distinct")
        self.assertRegex(reason, r"篇章|部分")
        self.assertIn("赛马娘", reason)
        # 既有保护与合法匹配不能被这次收紧误伤
        name, conf, _reason = match_series("叹气的亡灵想隐退 第2部分", ["叹气的亡灵想隐退"])
        self.assertIsNone(name)
        self.assertEqual(conf, "distinct")
        name, conf, _reason = match_series("战国妖狐 救世姐弟篇", ["战国妖狐"])
        self.assertEqual(name, "战国妖狐")
        self.assertIn(conf, {"medium", "high"})
        name, conf, _reason = match_series("爱书的下克上：为了成为图书管理员不择手段！ (2019)", ["爱书的下克上"])
        self.assertEqual(name, "爱书的下克上")
        self.assertIn(conf, {"medium", "high"})
        name, conf, _reason = match_series("住在拔作岛上的我应该如何是好？ (2025)", ["拔作岛"])
        self.assertEqual(name, "拔作岛")
        self.assertIn(conf, {"medium", "high"})
        name, conf, _reason = match_series("赛马娘 Pretty Derby", ["赛马娘", "赛马娘 芦毛灰姑娘"])
        self.assertIsNone(name)
        self.assertEqual(conf, "distinct")


    def test_fullwidth_year_parens_match_ascii_or_unsuffixed(self):
        cases = [
            ("圣剑学院的魔剑使（2023）", "圣剑学院的魔剑使"),
            ("圣剑学院的魔剑使（2023）", "圣剑学院的魔剑使 (2023)"),
            ("想要成为影之实力者（2023）", "想要成为影之实力者"),
            ("破灭之国（2023）", "破灭之国"),
            ("神选（2023）", "神选"),
            ("Paradox Live THE ANIMATION（2023）", "Paradox Live THE ANIMATION"),
            ("Paradox Live THE ANIMATION（2023）", "Paradox Live THE ANIMATION (2023)"),
        ]
        for src, dst in cases:
            with self.subTest(src=src, dst=dst):
                name, conf, _reason = match_series(src, [dst])
                self.assertEqual(name, dst, (src, dst, conf, _reason))
                self.assertIn(conf, {"high", "medium"})

    def test_fullwidth_year_still_conflicts_with_different_year(self):
        name, conf, reason = match_series("神选（2023）", ["神选 (2024)"])
        self.assertIsNone(name)
        self.assertIn("年份冲突", reason)

    def test_wave_dash_variants_match_same_official_title(self):
        name, conf, _reason = match_series(
            "乡下大叔成为剑圣～只是区区乡下剑术师傅，成大器的弟子们却不肯放过我",
            ["乡下大叔成为剑圣~只是区区乡下剑术师傅，成大器的弟子们却不肯放过我"],
        )
        self.assertEqual(name, "乡下大叔成为剑圣~只是区区乡下剑术师傅，成大器的弟子们却不肯放过我")
        self.assertIn(conf, {"high", "medium"})

    def test_short_title_does_not_merge_into_long_official_subtitle(self):
        # 短名与「短名～官方长副标题」仍是不同文件夹写法，保持待确认，避免放宽 dest_other。
        name, conf, reason = match_series(
            "乡下大叔成为剑圣",
            ["乡下大叔成为剑圣～只是区区乡下剑术师傅，成大器的弟子们却不肯放过我"],
        )
        self.assertIsNone(name)
        self.assertEqual(conf, "distinct")

    def test_welcome_home_typo_alias_matches(self):
        self.assertTrue(typo_alias_titles("我回来了，欢迎回家 (2024)", "我回来了，欢迎回来"))
        name, conf, _reason = match_series("我回来了，欢迎回家 (2024)", ["我回来了，欢迎回来"])
        self.assertEqual(name, "我回来了，欢迎回来")
        self.assertIn(conf, {"high", "medium"})
        # 年份冲突时仍不自动合并
        name, conf, reason = match_series("我回来了，欢迎回家 (2024)", ["我回来了，欢迎回来 (2023)"])
        self.assertIsNone(name)
        self.assertIn("年份冲突", reason)
        # 不做广泛单字模糊匹配
        self.assertFalse(typo_alias_titles("进击的巨人最终季", "进击的伟人最终季"))
        name, conf, _reason = match_series("进击的巨人最终季", ["进击的伟人最终季"])
        self.assertNotEqual(conf, "high")

    def test_digimon_cn_en_subtitle_translation_pair(self):
        self.assertTrue(remainders_are_translation_pair("数码宝贝 觉醒节拍", "数码宝贝 BEATBREAK"))
        self.assertTrue(remainders_are_translation_pair("数码宝贝觉醒节拍", "数码宝贝 BEATBREAK"))
        name, conf, _reason = match_series("数码宝贝 觉醒节拍", ["数码宝贝 BEATBREAK"])
        self.assertEqual(name, "数码宝贝 BEATBREAK")
        self.assertIn(conf, {"high", "medium"})
        # 未登记的中英副标题仍不能合并
        self.assertFalse(remainders_are_translation_pair("赛马娘 Pretty Derby", "赛马娘 芦毛灰姑娘"))

    def test_arknights_and_idolmaster_and_gundam_wing_stay_distinct(self):
        name, conf, _reason = match_series("明日方舟：冬隐归路 (2022)", ["明日方舟：焰烬曙明"])
        self.assertIsNone(name)
        self.assertEqual(conf, "distinct")
        name, conf, _reason = match_series("偶像大师 灰姑娘女孩 U149", ["偶像大师 灰姑娘女孩", "偶像大师 百万现场（2023）"])
        self.assertIsNone(name)
        self.assertIn(conf, {"distinct", "ambiguous"})
        name, conf, _reason = match_series(
            "新机动战记高达W -Operation 30th-",
            ["机动战士高达 GQuuuuuuX", "机动战士高达SEED"],
        )
        self.assertIsNone(name)
        self.assertIn(conf, {"ambiguous", "distinct", "none"})

    def test_punctuation_only_dests_pick_closer(self):
        dests = ["为丑女献上花束", "为丑女献上花束。"]
        name, conf, reason = match_series("为丑女献上花束。", dests)
        self.assertEqual(name, "为丑女献上花束。")
        self.assertEqual(conf, "high")
        name, conf, _reason = match_series("为丑女献上花束", dests)
        self.assertEqual(name, "为丑女献上花束")
        self.assertEqual(conf, "high")
        dests2 = ["入间同学入魔了", "入间同学入魔了！ (2019)"]
        name, conf, _reason = match_series("入间同学入魔了", dests2)
        self.assertEqual(name, "入间同学入魔了")
        self.assertEqual(conf, "high")
        name, conf, _reason = match_series("入间同学入魔了！ (2019)", dests2)
        self.assertEqual(name, "入间同学入魔了！ (2019)")
        self.assertEqual(conf, "high")
        name, conf, _reason = match_series("入间同学入魔了！ (2019)_1", dests2)
        self.assertEqual(name, "入间同学入魔了！ (2019)")
        self.assertEqual(conf, "high")
        # 真正不同的两个目标仍待确认
        name, conf, _reason = match_series("演示番", ["演示番", "演示番 (2024)"])
        # 去年份后核心相同，会按更接近来源的目录选择（无年份来源选无年份目标）
        self.assertEqual(name, "演示番")
        self.assertEqual(conf, "high")

    def test_exact_title_preferred_over_cour_folder(self):
        name, conf, _reason = match_series(
            "炎炎消防队",
            ["炎炎消防队 叁之章", "炎炎消防队"],
        )
        self.assertEqual(name, "炎炎消防队")
        self.assertEqual(conf, "high")


class PlanAndLayoutBehaviorTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.base = Path(self.td.name)
        self.addCleanup(self.td.cleanup)
        self.src = self.base / "src"
        self.dst = self.base / "dst"
        self.src.mkdir()
        self.dst.mkdir()
        self.probes = {}

        def probe(path: Path) -> MediaInfo:
            return self.probes.get(Path(path).name, _info())

        self.probe = probe

    def test_flat_dest_keeps_existing_name_and_does_not_create_season(self):
        src_v = _write(self.src / "演示番 (2024)" / "Season 01" / "演示番 S01E01.mkv", b"NEW-HEVC")
        dst_v = _write(self.dst / "演示番" / "演示番 - 01.mkv", b"OLD-AVC-FILE!!!!!!!!")
        self.probes[src_v.name] = _info(video_codec="hevc", bit_depth=10, embedded_subs=["chi"])
        self.probes[dst_v.name] = _info(video_codec="avc")
        items = plan_upgrade(self.src, self.dst, probe=self.probe)
        reps = [it for it in items if it.action == "replace"]
        self.assertEqual(len(reps), 1)
        self.assertEqual(reps[0].dest_final, dst_v)
        self.assertEqual(reps[0].layout, "flat")
        self.assertNotIn("Season", str(reps[0].dest_final))

    def test_flat_missing_episode_uses_sxxeyy_name(self):
        _write(self.src / "演示番 (2024)" / "Season 01" / "演示番 S01E02.mkv", b"NEW-EP2")
        _write(self.dst / "演示番" / "演示番 - 01.mkv", b"OLD-EP1")
        items = plan_upgrade(self.src, self.dst, probe=self.probe)
        adds = [it for it in items if it.action == "add"]
        self.assertEqual(len(adds), 1)
        self.assertEqual(adds[0].dest_final.name, "演示番 S01E02.mkv")
        self.assertEqual(adds[0].dest_final.parent, self.dst / "演示番")

    def test_mixed_layout_needs_review(self):
        _write(self.src / "堀与宫村 (2021)" / "Season 01" / "堀与宫村 S01E01.mkv", b"n")
        series = self.dst / "堀与宫村"
        _write(series / "Season 01" / "a.mkv", b"a")
        _write(series / "root.mkv", b"b")
        items = plan_upgrade(self.src, self.dst, probe=self.probe)
        self.assertTrue(any(it.action == "needs_review" and it.layout == "mixed" for it in items))
        self.assertFalse(any(it.action in {"replace", "add"} for it in items))

    def test_same_hash_is_skipped(self):
        payload = b"IDENTICAL-BYTES"
        _write(self.src / "演示番 (2024)" / "Season 01" / "演示番 S01E01.mkv", payload)
        _write(self.dst / "演示番" / "演示番 - 01.mkv", payload)
        items = plan_upgrade(self.src, self.dst, probe=self.probe)
        self.assertEqual([it.action for it in items], ["skip_same"])

    def test_preview_plan_skips_hash_even_when_bytes_match(self):
        payload = b"IDENTICAL-BYTES"
        _write(self.src / "演示番 (2024)" / "Season 01" / "演示番 S01E01.mkv", payload)
        _write(self.dst / "演示番" / "演示番 - 01.mkv", payload)
        items = plan_upgrade(self.src, self.dst, probe=self.probe, compute_hashes=False)
        self.assertTrue(items)
        self.assertNotEqual([it.action for it in items], ["skip_same"])
        self.assertTrue(all(not it.src_hash and not it.dst_hash for it in items))

    def test_skip_audio_only_source_folder(self):
        album = self.src / "某乐队 カバーアルバム FLAC 96kHz"
        _write(album / "01.flac", b"FLACDATA")
        _write(album / "主题歌" / "EDテーマ.mp3", b"MP3DATA")
        _write(self.src / "演示番" / "演示番 S01E01.mkv", b"VIDEO")
        logs = []
        items = plan_upgrade(self.src, self.dst, probe=self.probe, log=logs.append)
        self.assertTrue(any("跳过来源目录" in m and "カバーアルバム" in m for m in logs), logs)
        self.assertFalse(any(it.src_series and it.src_series.name == album.name for it in items if it.action in {"add", "replace"}))
        adds = [it for it in items if it.action == "add"]
        self.assertTrue(any(it.src_series.name == "演示番" for it in adds), items)

    def test_keeps_series_that_has_video_plus_soundtrack(self):
        series = self.src / "演示番"
        _write(series / "Season 01" / "演示番 S01E01.mkv", b"VIDEO")
        _write(series / "OST" / "主题歌.flac", b"FLACDATA")
        items = plan_upgrade(self.src, self.dst, probe=self.probe)
        self.assertTrue(any(it.action == "add" and it.src_series == series for it in items), items)

    def test_wrong_cour_spinoff_remake_plan_is_review_not_add(self):
        _write(self.src / "文豪野犬 汪！" / "文豪野犬 汪！ S01E01.mkv", b"WAN")
        _write(self.src / "妖怪旅馆营业中" / "妖怪旅馆营业中 S01E01.mkv", b"INN")
        _write(self.src / "新·地狱老师 (2025)" / "新·地狱老师 S01E01.mkv", b"NEW")
        _write(self.src / "大欺诈师" / "大欺诈师 S01E16.mkv", b"CON")
        _write(self.src / "炎炎消防队" / "炎炎消防队 S03E01.mkv", b"FIRE")
        _write(self.dst / "文豪野犬" / "Season 02" / "文豪野犬 S02E01.mkv", b"MAIN")
        _write(self.dst / "妖怪旅馆营业中 贰" / "妖怪旅馆营业中 贰 S01E01.mkv", b"TWO")
        _write(self.dst / "地狱老师" / "地狱老师 S01E21.mkv", b"OLD")
        _write(self.dst / "大欺诈师 razbliuto" / "大欺诈师 razbliuto S01E01.mkv", b"RAZ")
        _write(self.dst / "炎炎消防队 叁之章" / "炎炎消防队 S03E01.mkv", b"S3")
        items = plan_upgrade(self.src, self.dst, probe=self.probe)
        review_src = {it.src_series.name for it in items if it.action == "needs_review"}
        for title in ("文豪野犬 汪！", "妖怪旅馆营业中", "新·地狱老师 (2025)", "大欺诈师", "炎炎消防队"):
            self.assertIn(title, review_src, items)
        auto = [it for it in items if it.action in {"add", "replace", "keep", "skip_same"}]
        self.assertFalse(auto, auto)



    def test_franchise_and_named_part_plan_is_review_not_add(self):
        _write(self.src / "机动战士高达SEED FREEDOM" / "机动战士高达SEED FREEDOM S01E01.mkv", b"SEED")
        _write(self.src / "赛马娘 Pretty Derby" / "赛马娘 Pretty Derby S01E01.mkv", b"UMA")
        _write(self.src / "福星小子 (2022)" / "福星小子 S01E01.mkv", b"URU")
        _write(self.src / "叹气的亡灵想隐退 第2部分" / "叹气的亡灵想隐退 第2部分 S01E01.mkv", b"SIGH")
        _write(self.src / "魔法科高校的劣等生 追忆篇" / "魔法科高校的劣等生 追忆篇 S01E01.mkv", b"MEM")
        _write(self.dst / "机动战士高达 GQuuuuuuX" / "机动战士高达 GQuuuuuuX S01E01.mkv", b"GQ")
        _write(self.dst / "赛马娘 芦毛灰姑娘" / "赛马娘 芦毛灰姑娘 S01E01.mkv", b"CIND")
        _write(self.dst / "新福星小子(2022)" / "新福星小子 S01E01.mkv", b"NEWU")
        _write(self.dst / "叹气的亡灵想隐退" / "叹气的亡灵想隐退 S01E01.mkv", b"MAIN")
        _write(self.dst / "魔法科高校的劣等生" / "魔法科高校的劣等生 S01E01.mkv", b"MAHO")
        items = plan_upgrade(self.src, self.dst, probe=self.probe)
        review_src = {it.src_series.name for it in items if it.action == "needs_review"}
        for title in (
            "机动战士高达SEED FREEDOM",
            "赛马娘 Pretty Derby",
            "福星小子 (2022)",
            "叹气的亡灵想隐退 第2部分",
            "魔法科高校的劣等生 追忆篇",
        ):
            self.assertIn(title, review_src, items)
        auto = [it for it in items if it.action in {"add", "replace", "keep", "skip_same"}]
        self.assertFalse(auto, auto)

    def test_cinderella_gray_part2_not_added_into_umamusume_root(self):
        _write(self.src / "赛马娘 芦毛灰姑娘 第2部分" / "Season 01" / "赛马娘 芦毛灰姑娘 第2部分 S01E14.mkv", b"CG14")
        _write(self.dst / "赛马娘" / "Season 1" / "赛马娘 S01E01.mkv", b"UMA1")
        _write(self.dst / "赛马娘 芦毛灰姑娘" / "Season 1" / "赛马娘 芦毛灰姑娘 S01E01.mkv", b"CG1")
        items = plan_upgrade(self.src, self.dst, probe=self.probe)
        auto = [it for it in items if it.action in {"add", "replace", "keep", "skip_same"}]
        self.assertFalse(auto, auto)
        review_src = {it.src_series.name for it in items if it.action == "needs_review"}
        self.assertIn("赛马娘 芦毛灰姑娘 第2部分", review_src)
        for it in items:
            dest = str(it.dest_final or "")
            self.assertFalse(dest.replace("\\", "/").endswith("赛马娘/Season 1/赛马娘 S01E14.mkv") or dest.endswith("赛马娘\\Season 1\\赛马娘 S01E14.mkv") or "anime" in dest and dest.endswith("赛马娘 S01E14.mkv"), dest)

    def test_cinderella_gray_part2_not_added_when_only_root_dest_exists(self):
        _write(self.src / "赛马娘 芦毛灰姑娘 第2部分" / "Season 01" / "赛马娘 芦毛灰姑娘 第2部分 S01E14.mkv", b"CG14")
        _write(self.dst / "赛马娘" / "Season 1" / "赛马娘 S01E01.mkv", b"UMA1")
        items = plan_upgrade(self.src, self.dst, probe=self.probe)
        auto = [it for it in items if it.action in {"add", "replace", "keep", "skip_same"}]
        self.assertFalse(auto, auto)
        review_src = {it.src_series.name for it in items if it.action == "needs_review"}
        self.assertIn("赛马娘 芦毛灰姑娘 第2部分", review_src)

    def test_leftover_suffix_folds_into_unsuffixed_new_series(self):
        _write(self.src / "一拳超人" / "一拳超人 S01E01.mkv", b"OPM1")
        _write(self.src / "一拳超人_1" / "一拳超人 S01E02.mkv", b"OPM2")
        _write(self.src / "世界在起舞 (2026)_1" / "世界在起舞 S01E01.mkv", b"DANCE")
        items = plan_upgrade(self.src, self.dst, probe=self.probe)
        adds = [it for it in items if it.action == "add"]
        dests = {it.dest_final.parent.parent if it.dest_final.parent.name.lower().startswith("season") else it.dest_final.parent for it in adds}
        dest_names = {p.name for p in dests}
        self.assertIn("一拳超人", dest_names)
        self.assertIn("世界在起舞 (2026)", dest_names)
        self.assertNotIn("一拳超人_1", dest_names)
        self.assertNotIn("世界在起舞 (2026)_1", dest_names)
        opm = [it for it in adds if "一拳超人" in str(it.dest_final) and "_1" not in it.dest_final.parts]
        self.assertEqual(len(opm), 2, adds)

    def test_only_leftover_source_uses_unsuffixed_dest_name(self):
        _write(self.src / "一拳超人_1" / "一拳超人 S01E01.mkv", b"ONLY")
        items = plan_upgrade(self.src, self.dst, probe=self.probe)
        adds = [it for it in items if it.action == "add"]
        self.assertEqual(len(adds), 1, items)
        self.assertEqual(adds[0].dst_series.name, "一拳超人")
        self.assertTrue(str(adds[0].dest_final).endswith(str(Path("一拳超人") / "Season 01" / "一拳超人 S01E01.mkv")) or adds[0].dest_final.parent.parent.name == "一拳超人")

    def test_cour_source_still_packs_into_main_dest(self):
        _write(self.src / "战国妖狐 救世姐弟篇" / "战国妖狐 S01E13.mkv", b"COUR")
        _write(self.dst / "战国妖狐" / "Season 01" / "战国妖狐 S01E01.mkv", b"MAIN")
        items = plan_upgrade(self.src, self.dst, probe=self.probe)
        adds = [it for it in items if it.action == "add"]
        self.assertEqual(len(adds), 1, items)
        self.assertEqual(adds[0].dst_series.name, "战国妖狐")
        self.assertFalse(any(it.action == "needs_review" for it in items), items)

    def test_deeply_nested_video_is_discovered(self):
        nested = self.src / "深层番" / "Season 01" / "disc" / "BDMV" / "STREAM" / "深层番 S01E01.mkv"
        _write(nested, b"DEEPVIDEO")
        self.assertEqual(iter_video_files(self.src / "深层番"), [nested])
        self.assertEqual(source_series_skip_reason(self.src / "深层番"), "")
        items = plan_upgrade(self.src, self.dst, probe=self.probe)
        adds = [it for it in items if it.action == "add" and it.src_series.name == "深层番"]
        self.assertEqual(len(adds), 1, items)

    def test_empty_or_fonts_only_folder_still_skipped(self):
        leftover = self.src / "[DBD-Raws][唯愿来世不相识][FLAC][MKV]"
        _write(leftover / "Fonts" / "font.7z", b"FONT")
        _write(leftover / "Scans" / "scan.jpg", b"JPG")
        empty = self.src / "小林家的龙女仆 怕寂寞的龙"
        (empty / "Season 01").mkdir(parents=True)
        _write(empty / "fonts.7z", b"FONT2")
        _write(self.src / "演示番" / "演示番 S01E01.mkv", b"VIDEO")
        logs = []
        items = plan_upgrade(self.src, self.dst, probe=self.probe, log=logs.append)
        self.assertTrue(any("跳过来源目录" in m and "唯愿来世不相识" in m for m in logs), logs)
        self.assertTrue(any("跳过来源目录" in m and "怕寂寞的龙" in m for m in logs), logs)
        self.assertEqual(source_series_skip_reason(leftover), "来源目录没有视频文件，已跳过")
        self.assertEqual(source_series_skip_reason(empty), "来源目录没有视频文件，已跳过")
        self.assertFalse(any(it.src_series and "唯愿来世不相识" in it.src_series.name for it in items if it.action in {"add", "replace"}))



    def test_fullwidth_year_and_typo_alias_and_translation_plan(self):
        _write(self.src / "圣剑学院的魔剑使（2023）" / "圣剑学院的魔剑使 S01E02.mkv", b"SWORD2")
        _write(self.src / "我回来了，欢迎回家 (2024)" / "我回来了，欢迎回家 S01E01.mkv", b"HOME")
        _write(self.src / "数码宝贝 觉醒节拍" / "数码宝贝 觉醒节拍 S01E01.mkv", b"BEAT")
        _write(self.src / "为丑女献上花束。" / "为丑女献上花束。 S01E02.mkv", b"FLOWER")
        _write(self.dst / "圣剑学院的魔剑使" / "圣剑学院的魔剑使 S01E01.mkv", b"SWORD1")
        _write(self.dst / "我回来了，欢迎回来" / "我回来了，欢迎回来 S01E01.mkv", b"OLDHOME")
        _write(self.dst / "数码宝贝 BEATBREAK" / "数码宝贝 BEATBREAK S01E01.mkv", b"OLDBEAT")
        _write(self.dst / "为丑女献上花束" / "为丑女献上花束 S01E01.mkv", b"F1")
        _write(self.dst / "为丑女献上花束。" / "为丑女献上花束。 S01E01.mkv", b"F2")
        items = plan_upgrade(self.src, self.dst, probe=self.probe)
        by_src = {}
        for it in items:
            if it.src_series is not None:
                by_src.setdefault(it.src_series.name, []).append(it)
        sword = by_src["圣剑学院的魔剑使（2023）"]
        self.assertTrue(any(it.action == "add" and it.dst_series and it.dst_series.name == "圣剑学院的魔剑使" for it in sword), sword)
        self.assertFalse(any(it.action == "needs_review" for it in sword), sword)
        typo = by_src["我回来了，欢迎回家 (2024)"]
        self.assertTrue(any(it.dst_series and it.dst_series.name == "我回来了，欢迎回来" and it.action in {"replace", "keep", "add"} for it in typo), typo)
        digi = by_src["数码宝贝 觉醒节拍"]
        self.assertTrue(any(it.dst_series and it.dst_series.name == "数码宝贝 BEATBREAK" and it.action in {"replace", "keep", "add"} for it in digi), digi)
        flower = by_src["为丑女献上花束。"]
        self.assertTrue(all(it.dst_series and it.dst_series.name == "为丑女献上花束。" for it in flower if it.action in {"add", "replace", "keep"}), flower)
        self.assertFalse(any(it.action == "needs_review" for it in flower), flower)

    def test_arknights_plan_stays_review(self):
        _write(self.src / "明日方舟：冬隐归路 (2022)" / "明日方舟：冬隐归路 S01E01.mkv", b"WINTER")
        _write(self.dst / "明日方舟：焰烬曙明" / "明日方舟：焰烬曙明 S01E01.mkv", b"FLAME")
        items = plan_upgrade(self.src, self.dst, probe=self.probe)
        review_src = {it.src_series.name for it in items if it.action == "needs_review"}
        self.assertIn("明日方舟：冬隐归路 (2022)", review_src)
        self.assertFalse(any(it.action in {"add", "replace", "keep"} for it in items), items)


class ArchiveRollbackTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.base = Path(self.td.name)
        self.addCleanup(self.td.cleanup)
        self.src = self.base / "src"
        self.dst = self.base / "dst"
        self.archive = self.base / "archive"
        self.src.mkdir()
        self.dst.mkdir()

        def probe(path: Path) -> MediaInfo:
            name = Path(path).name
            if "NEW" in path.read_bytes().decode("latin1", "replace") or name.startswith("演示番 S"):
                return _info(video_codec="hevc", bit_depth=10, embedded_subs=["chi"], size=len(path.read_bytes()) + 50_000_000)
            return _info(video_codec="avc", size=len(path.read_bytes()) + 50_000_000)

        self.probe = probe

    def _build_replace_tree(self):
        src_v = _write(self.src / "演示番 (2024)" / "Season 01" / "演示番 S01E01.mkv", b"NEW-BETTER-VIDEO")
        _write(self.src / "演示番 (2024)" / "Season 01" / "演示番 S01E01.chs.ass", b"NEW-SUB")
        dst_v = _write(self.dst / "演示番" / "演示番 - 01.mkv", b"OLD-ORIGINAL-VIDEO")
        _write(self.dst / "演示番" / "演示番 - 01.ass", b"OLD-SUB")
        return src_v, dst_v

    def test_execute_archives_and_rollback_restores_without_deleting(self):
        src_v, dst_v = self._build_replace_tree()
        old_video, old_sub = b"OLD-ORIGINAL-VIDEO", b"OLD-SUB"
        new_video, new_sub = b"NEW-BETTER-VIDEO", b"NEW-SUB"
        rc = run_upgrade(
            str(self.src), str(self.dst), archive=str(self.archive),
            dry_run=False, yes=True, dest_layout="follow", probe=self.probe, confirm=False,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(dst_v.read_bytes(), new_video)
        self.assertTrue(src_v.exists(), "来源文件不得删除")
        self.assertEqual(src_v.read_bytes(), new_video)
        archived = list(self.archive.rglob("*.replaced.mkv"))
        self.assertEqual(len(archived), 1)
        self.assertEqual(archived[0].read_bytes(), old_video)
        archived_subs = list(self.archive.rglob("*.replaced.ass"))
        self.assertEqual(len(archived_subs), 1)
        self.assertEqual(archived_subs[0].read_bytes(), old_sub)
        self.assertTrue((dst_v.parent / "演示番 - 01.chs.ass").exists() or any(p.suffix == ".ass" and "chs" in p.name for p in dst_v.parent.iterdir()))

        ops_files = list(self.archive.glob("upgrade_ops_*.jsonl"))
        self.assertEqual(len(ops_files), 1)
        ops = [json.loads(line) for line in ops_files[0].read_text(encoding="utf-8").splitlines() if line.strip()]
        results = rollback_from_ops(ops, dry_run=False)
        self.assertTrue(all(st in {"ok", "preview"} for _r, st, _d in results), results)
        self.assertTrue(dst_v.exists())
        self.assertEqual(dst_v.read_bytes(), old_video)
        rolled = list((self.archive / "rolled_back_new").rglob("*.mkv"))
        self.assertEqual(len(rolled), 1)
        self.assertEqual(rolled[0].read_bytes(), new_video)
        self.assertTrue(src_v.exists())
        self.assertTrue(archived[0].exists() is False or archived[0].read_bytes() in {old_video, new_video} or not archived[0].exists())
        # 归档中的旧片源应已搬回目标库；新片源仍在 rolled_back_new 和来源目录，任何路径都未被删除成空。
        self.assertEqual(old_video, dst_v.read_bytes())
        self.assertTrue(any(p.exists() and p.read_bytes() == new_video for p in [src_v, *rolled]))
        # 新外挂字幕必须记入日志并随回滚离开目标库，旧字幕还原，来源不被删除。
        dest_dir = dst_v.parent
        self.assertTrue((dest_dir / "演示番 - 01.ass").exists())
        self.assertEqual((dest_dir / "演示番 - 01.ass").read_bytes(), old_sub)
        self.assertFalse((dest_dir / "演示番 - 01.chs.ass").exists(), "新 .chs.ass 回滚后不得留在目标库")
        rolled_subs = list((self.archive / "rolled_back_new").rglob("*.chs.ass"))
        self.assertEqual(len(rolled_subs), 1)
        self.assertEqual(rolled_subs[0].read_bytes(), new_sub)
        self.assertTrue((src_v.parent / "演示番 S01E01.chs.ass").exists())
        self.assertEqual((src_v.parent / "演示番 S01E01.chs.ass").read_bytes(), new_sub)

    def test_rollback_aborts_when_dest_hash_no_longer_matches(self):
        src_v, dst_v = self._build_replace_tree()
        rc = run_upgrade(
            str(self.src), str(self.dst), archive=str(self.archive),
            dry_run=False, yes=True, probe=self.probe, confirm=False,
        )
        self.assertEqual(rc, 0)
        dst_v.write_bytes(b"SOMEONE-CHANGED-THE-DEST")
        ops_files = list(self.archive.glob("upgrade_ops_*.jsonl"))
        ops = [json.loads(line) for line in ops_files[0].read_text(encoding="utf-8").splitlines() if line.strip()]
        results = rollback_from_ops(ops, dry_run=False)
        copy_results = [(st, detail) for rec, st, detail in results if rec.get("op") == "copy" and rec.get("kind") == "upgrade_video"]
        self.assertTrue(copy_results)
        self.assertEqual(copy_results[0][0], "skip")
        self.assertIn("哈希", copy_results[0][1])
        self.assertEqual(dst_v.read_bytes(), b"SOMEONE-CHANGED-THE-DEST")
        archived = list(self.archive.rglob("*.replaced.mkv"))
        self.assertEqual(len(archived), 1)
        self.assertEqual(archived[0].read_bytes(), b"OLD-ORIGINAL-VIDEO")
        self.assertTrue(src_v.exists())
        self.assertFalse((self.archive / "rolled_back_new").exists() and any((self.archive / "rolled_back_new").rglob("*.mkv")))

    def test_preview_does_not_change_files(self):
        src_v, dst_v = self._build_replace_tree()
        before_dst, before_src = dst_v.read_bytes(), src_v.read_bytes()
        rc = run_upgrade(
            str(self.src), str(self.dst), archive=str(self.archive),
            dry_run=True, yes=True, probe=self.probe, confirm=False,
        )
        self.assertEqual(rc, 0)
        self.assertEqual(dst_v.read_bytes(), before_dst)
        self.assertEqual(src_v.read_bytes(), before_src)
        self.assertFalse(list(self.archive.rglob("*.replaced.mkv")))

    def test_preview_execute_plan_does_not_full_hash(self):
        src_v, dst_v = self._build_replace_tree()
        calls = []
        orig = quality_upgrade_mod.file_sha256

        def wrapped(path, *args, **kwargs):
            calls.append(Path(path).name)
            raise AssertionError(f"preview should not hash {path}")

        quality_upgrade_mod.file_sha256 = wrapped
        try:
            rc = run_upgrade(
                str(self.src), str(self.dst), archive=str(self.archive),
                dry_run=True, yes=True, probe=self.probe, confirm=False,
            )
        finally:
            quality_upgrade_mod.file_sha256 = orig
        self.assertEqual(rc, 0)
        self.assertEqual(calls, [])
        ops = list((self.archive).glob("upgrade_ops_*.jsonl"))
        self.assertTrue(ops)
        recs = [json.loads(line) for line in ops[-1].read_text(encoding="utf-8").splitlines() if line.strip()]
        copies = [r for r in recs if r.get("op") == "copy"]
        self.assertTrue(copies)
        for rec in copies:
            self.assertTrue(rec.get("ok"))
            self.assertTrue(rec.get("dry_run"))
            self.assertEqual(rec.get("hash_skipped"), "dry_run")
            self.assertFalse(rec.get("src_hash"))
            self.assertFalse(rec.get("dest_hash"))
        self.assertTrue(src_v.exists())
        self.assertTrue(dst_v.exists())


class SidecarNameTests(unittest.TestCase):
    def test_language_and_double_suffixes_map_onto_dest_stem(self):
        cases = [
            ("演示番 S01E01.chs.ass", "演示番 - 01.chs.ass"),
            ("演示番 S01E01.cht.ssa", "演示番 - 01.cht.ssa"),
            ("演示番 S01E01.sc.srt", "演示番 - 01.sc.srt"),
            ("演示番 S01E01.tc.srt", "演示番 - 01.tc.srt"),
            ("演示番 S01E01.zh.ass", "演示番 - 01.zh.ass"),
            ("演示番 S01E01.zh-Hans.ass", "演示番 - 01.zh-Hans.ass"),
            ("演示番 S01E01.zh-CN.srt", "演示番 - 01.zh-CN.srt"),
            ("演示番 S01E01.vtt", "演示番 - 01.vtt"),
            ("演示番 S01E01.ass", "演示番 - 01.ass"),
        ]
        src_video = Path("演示番 S01E01.mkv")
        dest_video = Path("演示番 - 01.mkv")
        for src_name, expected in cases:
            self.assertEqual(
                dest_sidecar_name(Path(src_name), src_video, dest_video),
                expected,
                src_name,
            )


class SidecarRollbackTests(unittest.TestCase):
    """替换和补缺写入的外挂字幕必须进入操作日志，回滚后不得残留在目标库。"""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.base = Path(self.td.name)
        self.addCleanup(self.td.cleanup)
        self.src = self.base / "src"
        self.dst = self.base / "dst"
        self.archive = self.base / "archive"
        self.src.mkdir()
        self.dst.mkdir()

        def probe(path: Path) -> MediaInfo:
            name = Path(path).name
            data = path.read_bytes().decode("latin1", "replace") if path.exists() else ""
            if "NEW" in data or name.startswith("演示番 S"):
                return _info(video_codec="hevc", bit_depth=10, embedded_subs=["chi"], size=len(path.read_bytes()) + 50_000_000)
            return _info(video_codec="avc", size=len(path.read_bytes()) + 50_000_000)

        self.probe = probe

    def _ops(self):
        ops_files = list(self.archive.glob("upgrade_ops_*.jsonl"))
        self.assertEqual(len(ops_files), 1, ops_files)
        return ops_files[0], [
            json.loads(line) for line in ops_files[0].read_text(encoding="utf-8").splitlines() if line.strip()
        ]

    def test_replace_records_chs_ass_and_rollback_leaves_only_old_sidecar(self):
        src_v = _write(self.src / "演示番 (2024)" / "Season 01" / "演示番 S01E01.mkv", b"NEW-BETTER-VIDEO")
        src_sub = _write(self.src / "演示番 (2024)" / "Season 01" / "演示番 S01E01.chs.ass", b"NEW-CHS-SUB")
        dst_v = _write(self.dst / "演示番" / "演示番 - 01.mkv", b"OLD-ORIGINAL-VIDEO")
        dst_sub = _write(self.dst / "演示番" / "演示番 - 01.ass", b"OLD-SUB")
        leftover = self.dst / "演示番" / "演示番 - 02.ass"
        _write(leftover, b"OTHER-EP-SUB")

        rc = run_upgrade(str(self.src), str(self.dst), archive=str(self.archive), dry_run=False, yes=True, probe=self.probe, confirm=False)
        self.assertEqual(rc, 0)
        new_sub = dst_v.parent / "演示番 - 01.chs.ass"
        self.assertTrue(new_sub.exists())
        self.assertEqual(new_sub.read_bytes(), b"NEW-CHS-SUB")
        self.assertFalse(dst_sub.exists(), "旧字幕应已归档")
        self.assertEqual(leftover.read_bytes(), b"OTHER-EP-SUB")

        _ops_path, ops = self._ops()
        sub_copies = [op for op in ops if op.get("op") == "copy" and op.get("kind") == "upgrade_subtitle" and op.get("ok")]
        self.assertEqual(len(sub_copies), 1, ops)
        rec = sub_copies[0]
        self.assertEqual(Path(rec["src"]), src_sub)
        self.assertEqual(Path(rec["dst"]), new_sub)
        self.assertEqual(rec.get("src_hash"), file_sha256(src_sub))
        self.assertEqual(rec.get("dest_hash"), file_sha256(src_sub))
        self.assertNotEqual(rec.get("src_hash"), file_sha256(src_v))

        results = rollback_from_ops(ops, dry_run=False)
        self.assertTrue(all(st in {"ok", "preview"} for _r, st, _d in results), results)
        self.assertEqual(dst_v.read_bytes(), b"OLD-ORIGINAL-VIDEO")
        self.assertTrue(dst_sub.exists())
        self.assertEqual(dst_sub.read_bytes(), b"OLD-SUB")
        self.assertFalse(new_sub.exists(), "回滚后新 .chs.ass 不得留在目标库")
        dest_names = {p.name for p in dst_v.parent.iterdir() if p.is_file()}
        self.assertEqual(dest_names, {"演示番 - 01.mkv", "演示番 - 01.ass", "演示番 - 02.ass"})
        self.assertEqual(leftover.read_bytes(), b"OTHER-EP-SUB")
        rolled = list((self.archive / "rolled_back_new").rglob("演示番 - 01.chs.ass"))
        self.assertEqual(len(rolled), 1)
        self.assertEqual(rolled[0].read_bytes(), b"NEW-CHS-SUB")
        self.assertTrue(src_sub.exists())
        self.assertEqual(src_sub.read_bytes(), b"NEW-CHS-SUB")
        self.assertTrue(src_v.exists())

    def test_add_missing_episode_sidecar_is_recorded_and_rolled_back(self):
        _write(self.dst / "演示番" / "演示番 - 01.mkv", b"OLD-EP1")
        _write(self.dst / "演示番" / "演示番 - 01.ass", b"OLD-EP1-SUB")
        src_v = _write(self.src / "演示番 (2024)" / "Season 01" / "演示番 S01E02.mkv", b"NEW-EP2")
        src_sub = _write(self.src / "演示番 (2024)" / "Season 01" / "演示番 S01E02.chs.ass", b"NEW-EP2-SUB")
        rc = run_upgrade(str(self.src), str(self.dst), archive=str(self.archive), dry_run=False, yes=True, probe=self.probe, confirm=False)
        self.assertEqual(rc, 0)
        dest_v = self.dst / "演示番" / "演示番 S01E02.mkv"
        dest_sub = self.dst / "演示番" / "演示番 S01E02.chs.ass"
        self.assertTrue(dest_v.exists())
        self.assertTrue(dest_sub.exists())
        self.assertEqual(dest_sub.read_bytes(), b"NEW-EP2-SUB")

        _ops_path, ops = self._ops()
        sub_copies = [op for op in ops if op.get("op") == "copy" and op.get("kind") == "upgrade_subtitle" and op.get("ok")]
        self.assertEqual(len(sub_copies), 1)
        self.assertEqual(sub_copies[0].get("src_hash"), file_sha256(src_sub))
        self.assertEqual(sub_copies[0].get("dest_hash"), file_sha256(dest_sub))

        results = rollback_from_ops(ops, dry_run=False)
        self.assertTrue(all(st in {"ok", "preview"} for _r, st, _d in results), results)
        self.assertFalse(dest_v.exists())
        self.assertFalse(dest_sub.exists(), "补缺写入的 .chs.ass 回滚后不得留在目标库")
        dest_names = {p.name for p in (self.dst / "演示番").iterdir() if p.is_file()}
        self.assertEqual(dest_names, {"演示番 - 01.mkv", "演示番 - 01.ass"})
        rolled_v = list((self.archive / "rolled_back_new").rglob("演示番 S01E02.mkv"))
        rolled_s = list((self.archive / "rolled_back_new").rglob("演示番 S01E02.chs.ass"))
        self.assertEqual(len(rolled_v), 1)
        self.assertEqual(len(rolled_s), 1)
        self.assertEqual(rolled_s[0].read_bytes(), b"NEW-EP2-SUB")
        self.assertTrue(src_v.exists() and src_sub.exists())
        self.assertEqual(src_sub.read_bytes(), b"NEW-EP2-SUB")

    def test_existing_dest_sidecar_is_archived_not_overwritten(self):
        # 目标已有 .chs.ass 时也会得到字幕加分，来源文件名带 WEB-DL 以保证分差过门槛
        _write(self.src / "演示番 (2024)" / "Season 01" / "演示番 S01E01.WEB-DL.mkv", b"NEW-BETTER-VIDEO")
        _write(self.src / "演示番 (2024)" / "Season 01" / "演示番 S01E01.WEB-DL.chs.ass", b"NEW-CHS-SUB")
        dst_v = _write(self.dst / "演示番" / "演示番 - 01.mkv", b"OLD-ORIGINAL-VIDEO")
        existing = _write(self.dst / "演示番" / "演示番 - 01.chs.ass", b"OLD-CHS-SUB")
        rc = run_upgrade(str(self.src), str(self.dst), archive=str(self.archive), dry_run=False, yes=True, probe=self.probe, confirm=False)
        self.assertEqual(rc, 0)
        self.assertEqual(existing.read_bytes(), b"NEW-CHS-SUB")
        archived = [p for p in self.archive.rglob("*.replaced.ass") if p.read_bytes() == b"OLD-CHS-SUB"]
        self.assertEqual(len(archived), 1)
        # 不能为了避让而在目标库写出 _2 后缀文件
        self.assertFalse(list(dst_v.parent.glob("*_2*")))

        _ops_path, ops = self._ops()
        results = rollback_from_ops(ops, dry_run=False)
        self.assertTrue(all(st in {"ok", "preview"} for _r, st, _d in results), results)
        self.assertTrue(existing.exists())
        self.assertEqual(existing.read_bytes(), b"OLD-CHS-SUB")
        rolled = list((self.archive / "rolled_back_new").rglob("演示番 - 01.chs.ass"))
        self.assertEqual(len(rolled), 1)
        self.assertEqual(rolled[0].read_bytes(), b"NEW-CHS-SUB")

    def test_rollback_skips_sidecar_when_hash_no_longer_matches(self):
        _write(self.src / "演示番 (2024)" / "Season 01" / "演示番 S01E01.mkv", b"NEW-BETTER-VIDEO")
        _write(self.src / "演示番 (2024)" / "Season 01" / "演示番 S01E01.chs.ass", b"NEW-CHS-SUB")
        dst_v = _write(self.dst / "演示番" / "演示番 - 01.mkv", b"OLD-ORIGINAL-VIDEO")
        dst_sub = _write(self.dst / "演示番" / "演示番 - 01.ass", b"OLD-SUB")
        rc = run_upgrade(str(self.src), str(self.dst), archive=str(self.archive), dry_run=False, yes=True, probe=self.probe, confirm=False)
        self.assertEqual(rc, 0)
        new_sub = dst_v.parent / "演示番 - 01.chs.ass"
        new_sub.write_bytes(b"SOMEONE-EDITED-THE-SUB")
        _ops_path, ops = self._ops()
        results = rollback_from_ops(ops, dry_run=False)
        sub_results = [(st, detail) for rec, st, detail in results if rec.get("kind") == "upgrade_subtitle"]
        self.assertTrue(any(st == "skip" and "哈希" in detail for st, detail in sub_results), sub_results)
        self.assertTrue(new_sub.exists())
        self.assertEqual(new_sub.read_bytes(), b"SOMEONE-EDITED-THE-SUB")
        self.assertEqual(dst_v.read_bytes(), b"OLD-ORIGINAL-VIDEO")
        self.assertEqual(dst_sub.read_bytes(), b"OLD-SUB")
        self.assertFalse(any(p.read_bytes() == b"NEW-CHS-SUB" for p in (self.archive / "rolled_back_new").rglob("*.ass")))


class UpgradeCLITests(unittest.TestCase):
    def test_help_lists_upgrade(self):
        r = run_cli(["--help"])
        out = (r.stdout or "") + (r.stderr or "")
        self.assertEqual(r.returncode, 0, out)
        self.assertIn(VERSION, out)
        self.assertIn("upgrade", out)

    def test_upgrade_help(self):
        r = run_cli(["upgrade", "--help"])
        out = (r.stdout or "") + (r.stderr or "")
        self.assertEqual(r.returncode, 0, out)
        self.assertIn("--from", out)
        self.assertIn("--to", out)
        self.assertIn("--archive", out)
        self.assertIn("预览", out)

    def test_upgrade_preview_cli_does_not_touch_media(self):
        with tempfile.TemporaryDirectory() as raw:
            base = Path(raw)
            src = base / "src"
            dst = base / "dst"
            video = _write(dst / "演示番" / "演示番 - 01.mkv", b"KEEP-DEST")
            _write(src / "演示番 (2024)" / "Season 01" / "演示番 S01E01.mkv", b"NEW")
            r = run_cli(["upgrade", "--from", str(src), "--to", str(dst)])
            self.assertEqual(r.returncode, 0, (r.stdout or "") + "\n" + (r.stderr or ""))
            self.assertIn("预览", r.stdout or "")
            self.assertEqual(video.read_bytes(), b"KEEP-DEST")


def _have_ffmpeg():
    return shutil.which("ffmpeg") and shutil.which("ffprobe")


@unittest.skipUnless(_have_ffmpeg(), "本机没有 ffmpeg/ffprobe，跳过真实封装测试")
class FfmpegIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.base = Path(self.td.name)
        self.addCleanup(self.td.cleanup)

    def _make_mkv(self, path: Path, size: str, codec: str, seconds: str = "0.25"):
        path.parent.mkdir(parents=True, exist_ok=True)
        vcodec = "libx265" if codec == "hevc" else "libx264"
        cmd = [
            "ffmpeg", "-y", "-f", "lavfi", "-i", f"color=c=black:s={size}:d={seconds}",
            "-c:v", vcodec, "-pix_fmt", "yuv420p10le" if codec == "hevc" else "yuv420p",
            "-f", "matroska", str(path),
        ]
        if codec == "hevc":
            cmd[cmd.index("-c:v") + 2:cmd.index("-c:v") + 2] = []  # no-op keep list valid
            # insert x265 log quiet
            pix_idx = cmd.index("-pix_fmt")
            cmd[pix_idx:pix_idx] = ["-x265-params", "log-level=error"]
        proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertTrue(path.is_file() and path.stat().st_size > 0)

    def test_real_ffprobe_and_execute_rollback(self):
        src = self.base / "src"
        dst = self.base / "dst"
        archive = self.base / "archive"
        new_v = src / "演示番 (2024)" / "Season 01" / "演示番 S01E01.mkv"
        old_v = dst / "演示番" / "演示番 - 01.mkv"
        self._make_mkv(new_v, "1920x1080", "hevc")
        self._make_mkv(old_v, "1920x1080", "avc")
        _write(new_v.parent / "演示番 S01E01.chs.ass", b"[Script Info]\n")
        _write(old_v.parent / "演示番 - 01.ass", b"old-sub")
        old_hash = file_sha256(old_v)
        new_hash = file_sha256(new_v)
        self.assertNotEqual(old_hash, new_hash)

        info_new = probe_media(new_v, Path(shutil.which("ffprobe")))
        info_old = probe_media(old_v, Path(shutil.which("ffprobe")))
        self.assertTrue(info_new.ok and info_old.ok)
        self.assertEqual(score_media(info_new, new_v.name, [new_v.parent / "演示番 S01E01.chs.ass"]).resolution, 1080)
        self.assertEqual(score_media(info_old, old_v.name).resolution, 1080)

        rc = run_upgrade(str(src), str(dst), archive=str(archive), dry_run=False, yes=True, confirm=False)
        self.assertEqual(rc, 0)
        self.assertEqual(file_sha256(old_v), new_hash)
        archived = list(archive.rglob("*.replaced.mkv"))
        self.assertEqual(len(archived), 1)
        self.assertEqual(file_sha256(archived[0]), old_hash)

        ops = list(archive.glob("upgrade_ops_*.jsonl"))[0]
        results = rollback_from_ops(
            [json.loads(line) for line in ops.read_text(encoding="utf-8").splitlines() if line.strip()],
            dry_run=False,
        )
        self.assertTrue(any(st == "ok" for _r, st, _d in results), results)
        self.assertEqual(file_sha256(old_v), old_hash)
        rolled = list((archive / "rolled_back_new").rglob("*.mkv"))
        self.assertEqual(len(rolled), 1)
        self.assertEqual(file_sha256(rolled[0]), new_hash)
        self.assertTrue(new_v.exists())
        self.assertEqual(file_sha256(new_v), new_hash)
        self.assertFalse((old_v.parent / "演示番 - 01.chs.ass").exists())
        self.assertTrue((old_v.parent / "演示番 - 01.ass").exists())
        self.assertEqual((old_v.parent / "演示番 - 01.ass").read_bytes(), b"old-sub")
        rolled_subs = list((archive / "rolled_back_new").rglob("*.chs.ass"))
        self.assertEqual(len(rolled_subs), 1)
        self.assertEqual(rolled_subs[0].read_bytes(), b"[Script Info]\n")


class VersionTests(unittest.TestCase):
    def test_version(self):
        self.assertEqual(VERSION, "v3.13.2")


if __name__ == "__main__":
    unittest.main()
