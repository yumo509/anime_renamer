#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
片源质量比对与可逆升级（anime_renamer 内部模块；版本见主入口）

把来源目录（如 Y:\\Downloads）里识别出的番剧，按集与目标库
（如 Z:\\Anime）已有文件比对；仅在新片明显更好时，
把更好的视频复制到目标库，并将旧片源连同配套字幕归档到库外，便于回滚。

默认预览不改媒体；显式归档可写审核报告。跨卷复制使用临时副本及SHA-256校验，
归档/回滚改名共用file_safety后端，跨卷改名拒绝；不保证并发源路径绑定。
本模块不读取、不打印、不写入任何 API Key。
"""

from __future__ import annotations

import argparse
import hashlib
import stat
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from anime_renamer import (
    validate_destination, UnsafeComponentError, matching_subtitle_plan, matching_archive_plan,
    multi_episode_review_issue, named_part_identity_review_issue,
    VERSION,
    FileOpRecorder,
    SPINOFF_MARKER_RE,
    _confirm_or_yes,
    _iter_dir,
    JournalError,
    journal_name,
    recovery_session,
    extract_season_and_episode,
    extract_season_from_folder,
    season_marker_evidence,
    sequel_season_marks,
    _extract_season_and_episode_legacy,
    _extract_season_from_folder_legacy,
    extract_year_from_folder_name,
    file_sha256,
    is_anthology_title,
    is_asset_folder_name,
    cjk_chars,
    is_audio_file,
    is_distinct_side_work,
    is_leftover_suffixed_name,
    is_special_episode,
    is_subtitle_file,
    is_video_file,
    normalize_title_for_compare,
    parse_canonical_folder,
    strip_conflict_suffix,
    strip_year_parens,
    titles_are_same_work,
    traditional_to_simplified, name_conversion_collision_issue,
    unique_path,
    rollback_from_ops,
    resolve_qb_settings,
    fetch_qb_incomplete_files,
    qb_local_path_to_relative,
    strip_qb_incomplete_suffix,
    format_qb_progress_percent,
    QB_INCOMPLETE_SUFFIX,
    is_sequel_bundle_sidecar,
)

# ---------------------------------------------------------------------------
# 评分：分辨率占绝对主导，同分辨率的加分总和必须小于相邻分辨率档差。
# 1080=200、720=100，同分辨率最大加分约 54，因此 720p HEVC 不能超过 1080p AVC。
# ---------------------------------------------------------------------------
RESOLUTION_SCORES = {2160: 400, 1440: 300, 1080: 200, 720: 100, 480: 40, 0: 0}
REPLACE_MARGIN = 18
BAD_ENCODE_SIZE_RATIO = 0.45
DURATION_MISMATCH_RATIO = 0.70

SOURCE_HINTS = (
    (re.compile(r"\b(remux|bdremux)\b", re.I), "remux", 20),
    (re.compile(r"\b(bluray|blu-?ray|bdrip|bdmv|bd-?rip)\b", re.I), "bluray", 16),
    (re.compile(r"\b(web-?dl)\b", re.I), "web-dl", 12),
    (re.compile(r"\b(webrip|web-?rip)\b", re.I), "webrip", 6),
    (re.compile(r"\b(hdtv|hdtvrip)\b", re.I), "hdtv", 3),
    (re.compile(r"\b(dvdrip)\b", re.I), "dvdrip", 1),
)

CODEC_BONUS = {"av1": 12, "hevc": 10, "avc": 0}
CHINESE_LANG_TAGS = {
    "chi", "zho", "zh", "zh-cn", "zh-hans", "zh-hant", "zh-tw", "zh-hk",
    "zh-sg", "chs", "cht", "cn", "sc", "tc", "gb", "big5", "chinese",
    "简", "繁", "简体", "繁体", "简中", "繁中", "中文", "中字",
}
HARDSUB_HINT = re.compile(r"(内嵌|內嵌|hardsub|hard-?sub|hardsubs)", re.I)
SEASON_DIR_RE = re.compile(r"^Season\s*(\d{1,2})$", re.I)
SKIP_DIR_NAMES = {
    "@eadir", "#recycle", "system volume information", "$recycle.bin",
    "lost+found", "__pycache__", "testdata",
}

ProbeFunc = Callable[[Path], "MediaInfo"]


@dataclass
class MediaInfo:
    ok: bool
    error: str = ""
    width: int = 0
    height: int = 0
    video_codec: str = ""
    bit_depth: int = 0
    audio_codecs: List[str] = field(default_factory=list)
    embedded_subs: List[str] = field(default_factory=list)
    size: int = 0
    duration: float = 0.0
    pix_fmt: str = ""


@dataclass
class ScoreResult:
    total: int
    resolution: int
    codec: str
    source_hint: str
    bit_depth: int
    sub_kind: str  # 取值：none / hardsub / soft / soft-zh
    audio: str
    parts: Dict[str, int] = field(default_factory=dict)
    notes: List[str] = field(default_factory=list)

    def summary(self) -> str:
        res = f"{self.resolution}p" if self.resolution else "分辨率未知"
        bit = f" {self.bit_depth}bit" if self.bit_depth else ""
        src = self.source_hint or "片源未知"
        sub = {
            "none": "无字幕",
            "hardsub": "仅硬字幕",
            "soft": "软字幕",
            "soft-zh": "软字幕(中文)",
        }.get(self.sub_kind, self.sub_kind or "无字幕")
        audio = self.audio or "音轨未知"
        codec = self.codec or "编码未知"
        return f"{res} {codec}{bit} {src} {sub} {audio}  分数 {self.total}"


@dataclass
class EpisodeRef:
    season: Optional[int]
    episode: Optional[int]
    certain: bool
    reason: str = ""

    @property
    def key(self) -> Optional[Tuple[int, int]]:
        if self.season is None or self.episode is None:
            return None
        return (int(self.season), int(self.episode))

    def label(self) -> str:
        if self.key:
            return f"S{self.season:02d}E{self.episode:02d}"
        return "集数未知"


@dataclass
class SeriesMatch:
    src_dir: Path
    dst_dir: Optional[Path]
    confidence: str  # 取值：high / medium / none / ambiguous / side_work
    reason: str = ""
    layout: str = ""  # 取值：season / flat / mixed / new / empty


@dataclass
class UpgradeItem:
    action: str
    src_series: Path
    dst_series: Optional[Path]
    src_video: Optional[Path] = None
    dst_video: Optional[Path] = None
    dest_final: Optional[Path] = None
    episode: Optional[EpisodeRef] = None
    reason: str = ""
    src_score: Optional[ScoreResult] = None
    dst_score: Optional[ScoreResult] = None
    src_subs: List[Path] = field(default_factory=list)
    dst_subs: List[Path] = field(default_factory=list)
    src_assets: List[Path] = field(default_factory=list)
    dst_assets: List[Path] = field(default_factory=list)
    src_hash: str = ""
    dst_hash: str = ""
    layout: str = ""
    plan_stats: dict = field(default_factory=dict)
    target_inventory: dict = field(default_factory=dict)
    candidate_targets: List[Path] = field(default_factory=list)
    identity_evidence: dict = field(default_factory=dict)
    source_inventory: dict = field(default_factory=dict)

    @property
    def auto_ok(self) -> bool:
        return self.action in {"replace", "add"}


# ---------------------------------------------------------------------------
# 探测与评分
# ---------------------------------------------------------------------------

def resolution_bucket(width: int, height: int) -> int:
    w, h = int(width or 0), int(height or 0)
    if w <= 0 and h <= 0:
        return 0
    long = max(w, h)
    short = min(w, h) if w > 0 and h > 0 else long
    if short >= 2160 or long >= 3840:
        return 2160
    if short >= 1440 or long >= 2560:
        return 1440
    if short >= 1040 or long >= 1920:  # 1920x800 等宽屏也算 1080 档
        return 1080
    if short >= 720 or long >= 1280:
        return 720
    if short >= 480 or long >= 720:
        return 480
    return 0


def normalize_codec(name: str) -> str:
    n = (name or "").lower().replace(".", "")
    n = n.replace("h265", "hevc").replace("x265", "hevc")
    n = n.replace("h264", "avc").replace("x264", "avc")
    if n in {"hev1", "hvc1", "hevc"}:
        return "hevc"
    if n in {"avc1", "avc", "avc3"}:
        return "avc"
    if n in {"av01", "av1"}:
        return "av1"
    return n


def source_hint_from_name(*names: str) -> Tuple[str, int]:
    text = " ".join(n or "" for n in names)
    for cre, label, bonus in SOURCE_HINTS:
        if cre.search(text):
            return label, bonus
    return "unknown", 0


def bit_depth_from_stream(stream: dict) -> int:
    raw = stream.get("bits_per_raw_sample") or stream.get("bits_per_sample")
    if raw:
        try:
            return int(raw)
        except (TypeError, ValueError):
            pass
    pix = str(stream.get("pix_fmt") or "")
    if re.search(r"(p10|10le|10be)", pix):
        return 10
    if re.search(r"(p12|12le)", pix):
        return 12
    if pix:
        return 8
    return 0


def detect_sub_kind(info: MediaInfo, filename: str, external_subs: Sequence[Path]) -> str:
    tags = []
    for lang in info.embedded_subs:
        tags.append(str(lang or "").lower())
    for sub in external_subs:
        tags.append(sub.name.lower())
        tags.append(sub.stem.lower())
    has_soft = bool(info.embedded_subs or external_subs)
    if has_soft:
        joined = " ".join(tags)
        for token in CHINESE_LANG_TAGS:
            if token in joined.split() or re.search(rf"(^|[.\-_\s]){re.escape(token)}([.\-_\s]|$)", joined):
                return "soft-zh"
        # 文件名里的中文标记（无分隔也可能出现）
        if any(tok in joined for tok in ("chs", "cht", "简", "繁", "中文", "中字", "sc", "tc")):
            return "soft-zh"
        return "soft"
    if HARDSUB_HINT.search(filename or ""):
        return "hardsub"
    return "none"


def audio_bonus(codecs: Sequence[str]) -> Tuple[str, int]:
    lowered = [normalize_codec(c) for c in codecs if c]
    if not lowered:
        return "unknown", 0
    hi = {"flac", "truehd", "dts", "dca", "atmos", "pcm", "alac"}
    mid = {"aac", "ac3", "eac3", "opus", "vorbis"}
    label = "+".join(dict.fromkeys(lowered))
    if any(c in hi or "truehd" in c or "dts" in c for c in lowered):
        return label, 5
    if any(c in mid for c in lowered):
        return label, 2
    return label, 1


def score_media(info: MediaInfo, filename: str = "", external_subs: Sequence[Path] = ()) -> ScoreResult:
    res = resolution_bucket(info.width, info.height)
    codec = normalize_codec(info.video_codec)
    hint, hint_bonus = source_hint_from_name(filename, *[p.name for p in external_subs])
    sub_kind = detect_sub_kind(info, filename, external_subs)
    audio_label, audio_pts = audio_bonus(info.audio_codecs)
    bit = int(info.bit_depth or 0)
    parts = {
        "resolution": RESOLUTION_SCORES.get(res, 0),
        "source": hint_bonus if res else 0,
        "codec": CODEC_BONUS.get(codec, 0) if res else 0,
        "bit_depth": (5 if bit >= 10 else 0) if res else 0,
        "subs": {"none": 0, "hardsub": 3, "soft": 8, "soft-zh": 12}.get(sub_kind, 0) if res else 0,
        "audio": audio_pts if res else 0,
    }
    notes = []
    if not info.ok:
        notes.append(f"探测失败: {info.error or 'unknown'}")
    if not res:
        notes.append("无法识别分辨率，不加分")
    return ScoreResult(
        total=sum(parts.values()),
        resolution=res,
        codec=codec or "unknown",
        source_hint=hint,
        bit_depth=bit,
        sub_kind=sub_kind,
        audio=audio_label,
        parts=parts,
        notes=notes,
    )


def compare_quality(src: ScoreResult, dst: ScoreResult, src_info: MediaInfo, dst_info: MediaInfo) -> Tuple[str, str]:
    """返回 (action, reason)。action: replace / keep / veto。"""
    if not src_info.ok:
        return "veto", f"新视频探测失败，跳过替换（{src_info.error or 'ffprobe 失败'}）"
    if not dst_info.ok:
        return "veto", f"目标视频探测失败，保留原片（{dst_info.error or 'ffprobe 失败'}）"
    if src.resolution == 0 or dst.resolution == 0:
        return "veto", "分辨率不明，存疑时保留目标库原片"
    if src.resolution == dst.resolution and dst_info.size > 0 and src_info.size > 0:
        if src_info.size < dst_info.size * BAD_ENCODE_SIZE_RATIO:
            return "veto", (
                f"同分辨率下新文件体积明显偏小"
                f"（{src_info.size} < {dst_info.size}×{BAD_ENCODE_SIZE_RATIO:.0%}），疑似劣质转码"
            )
    if src_info.duration and dst_info.duration:
        if src_info.duration < dst_info.duration * DURATION_MISMATCH_RATIO:
            return "veto", (
                f"时长差异过大（新 {src_info.duration:.1f}s / 旧 {dst_info.duration:.1f}s），可能不是同一集"
            )
    diff = src.total - dst.total
    if src.resolution < dst.resolution:
        return "keep", f"{src.resolution}p 不能覆盖已有 {dst.resolution}p（分辨率优先）"
    if diff < REPLACE_MARGIN:
        if diff <= 0:
            return "keep", f"新片分数未超过原片（{src.total} ≤ {dst.total}），保留目标库原片"
        return "keep", f"分差 {diff} 未达到替换门槛 {REPLACE_MARGIN}，存疑时保留原片"
    why = f"同分辨率下新片明显更好（+{diff}）" if src.resolution == dst.resolution else f"新片分辨率更高（{src.resolution}p > {dst.resolution}p，+{diff}）"
    return "replace", why


def probe_media(path: Path, ffprobe: Optional[Path], timeout: int = 60) -> MediaInfo:
    path = Path(path)
    if not path.is_file():
        return MediaInfo(ok=False, error="文件不存在", size=_safe_size(path))
    if ffprobe is None:
        return MediaInfo(ok=False, error="未找到 ffprobe", size=_safe_size(path))
    cmd = [
        str(ffprobe), "-v", "error", "-show_format", "-show_streams",
        "-print_format", "json", str(path),
    ]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, encoding="utf-8",
            errors="replace", timeout=timeout,
        )
    except Exception as exc:
        return MediaInfo(ok=False, error=str(exc), size=_safe_size(path))
    if proc.returncode != 0:
        err = (proc.stderr or proc.stdout or "ffprobe 失败").strip().splitlines()
        return MediaInfo(ok=False, error=err[-1] if err else "ffprobe 失败", size=_safe_size(path))
    try:
        data = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        return MediaInfo(ok=False, error=f"ffprobe JSON 无效: {exc}", size=_safe_size(path))
    return media_info_from_ffprobe(data, fallback_size=_safe_size(path))


def media_info_from_ffprobe(data: dict, fallback_size: int = 0) -> MediaInfo:
    fmt = data.get("format") or {}
    try:
        size = int(fmt.get("size") or fallback_size or 0)
    except (TypeError, ValueError):
        size = fallback_size
    try:
        duration = float(fmt.get("duration") or 0)
    except (TypeError, ValueError):
        duration = 0.0
    width = height = 0
    codec = ""
    bit_depth = 0
    pix_fmt = ""
    audios: List[str] = []
    subs: List[str] = []
    for stream in data.get("streams") or []:
        typ = stream.get("codec_type")
        if typ == "video" and not codec:
            codec = stream.get("codec_name") or ""
            try:
                width = int(stream.get("width") or 0)
                height = int(stream.get("height") or 0)
            except (TypeError, ValueError):
                width = height = 0
            pix_fmt = stream.get("pix_fmt") or ""
            bit_depth = bit_depth_from_stream(stream)
        elif typ == "audio":
            audios.append(stream.get("codec_name") or "")
        elif typ == "subtitle":
            tags = stream.get("tags") or {}
            lang = tags.get("language") or tags.get("LANGUAGE") or tags.get("title") or stream.get("codec_name") or "und"
            subs.append(str(lang))
    return MediaInfo(
        ok=True, width=width, height=height, video_codec=codec,
        bit_depth=bit_depth, audio_codecs=audios, embedded_subs=subs,
        size=size, duration=duration, pix_fmt=pix_fmt,
    )


def _safe_size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def resolve_ffprobe(explicit: str = "") -> Optional[Path]:
    if explicit:
        p = Path(explicit)
        if p.is_file():
            return p
        found = shutil.which(explicit)
        if found:
            return Path(found)
        return None
    found = shutil.which("ffprobe")
    if found:
        return Path(found)
    for candidate in (
        Path(r"D:\app\ffprobe.EXE"),
        Path(r"D:\app\ffprobe.exe"),
        Path(r"C:\ffmpeg\bin\ffprobe.exe"),
    ):
        if candidate.is_file():
            return candidate
    return None


# ---------------------------------------------------------------------------
# 布局、集数、系列匹配
# ---------------------------------------------------------------------------

def is_season_dir_name(name: str) -> bool:
    name = (name or "").strip()
    if SEASON_DIR_RE.fullmatch(name):
        return True
    if re.fullmatch(r"\d+(?:st|nd|rd|th)[ ._\-]+Season", name, re.I):
        values, issues = season_marker_evidence(name)
        return len(values) == 1 and not issues
    return False


def detect_layout(series_dir: Path) -> str:
    series_dir = Path(series_dir)
    if not series_dir.is_dir():
        return "empty"
    season_dirs = False
    root_videos = False
    for child in _upgrade_iter_dir(series_dir):
        if child.is_dir() and is_season_dir_name(child.name):
            season_dirs = True
        elif child.is_file() and is_video_file(child.name):
            root_videos = True
    if season_dirs and root_videos:
        return "mixed"
    if season_dirs:
        return "season"
    if root_videos:
        return "flat"
    return "empty"


def infer_season_folder_style(series_dir: Path) -> str:
    """返回用于新建季度目录的模板：'Season 01' 或 'Season 1'。"""
    padded = 0
    unpadded = 0
    if not Path(series_dir).exists():
        return "Season 01"
    for child in _upgrade_iter_dir(series_dir):
        if child.is_dir() and is_season_dir_name(child.name):
            m = SEASON_DIR_RE.fullmatch(child.name.strip())
            if not m:
                continue
            token = m.group(1)
            if len(token) >= 2 and token.startswith("0"):
                padded += 1
            elif len(token) == 1:
                unpadded += 1
    if unpadded > padded:
        return "Season 1"
    return "Season 01"


def existing_season_dir(series_dir: Path, season: int) -> Optional[Path]:
    if not Path(series_dir).exists():
        return None  # 新规划系列没有实际的 Season 目录
    for child in _upgrade_iter_dir(series_dir):
        if child.is_dir() and is_season_dir_name(child.name):
            num = extract_season_from_folder(child.name)
            if num == season:
                return child
    return None


def season_dir_for(series_dir: Path, season: int, create_style: str = "") -> Path:
    existing = existing_season_dir(series_dir, season)
    if existing is not None:
        return existing
    style = create_style or infer_season_folder_style(series_dir)
    if style == "Season 1":
        return series_dir / f"Season {season}"
    return series_dir / f"Season {season:02d}"


def identify_episode(path: Path, series_dir: Optional[Path] = None) -> EpisodeRef:
    path = Path(path)
    name = path.name
    multi = multi_episode_review_issue(name)
    if multi:
        values, issues = season_marker_evidence(name, filename=True)
        if len(set(values)) > 1:
            multi = "季数证据冲突：" + str(values) + "；" + multi
        return EpisodeRef(None, None, False, multi)
    if is_special_episode(name):
        return EpisodeRef(None, None, False, "special_or_side")
    season, episode = extract_season_and_episode(name)
    values, issues = season_marker_evidence(name, filename=True)
    evidence = [f"文件名={values}"] if values else []
    # 收集本系列内的目录季号声明；根目录的显式季号声明
    # 只是低层证据，绝不能覆盖与之矛盾的文件季号。
    parents = []
    if series_dir is not None:
        root = Path(series_dir).resolve()
        parent = path.parent.resolve()
        try:
            parent.relative_to(root)
        except ValueError:
            # 选中的视频可能来自额外的残留来源目录；保留
            # 纯季号容器的证据，但不要从另一个系列根推断。
            candidate = path.parent
            if re.fullmatch(r"(?:Season[ ._]*\d+|\d+(?:st|nd|rd|th)[ ._\-]*Seasons?)", candidate.name, re.I):
                parents.append(candidate)
            parent = root
        while parent != root and len(parents) < 4:
            parents.append(parent)
            parent = parent.parent
    elif (is_season_dir_name(path.parent.name)
          or re.fullmatch(r"(?:Season[ ._]*\d+|\d+(?:st|nd|rd|th)[ ._\-]*Seasons?)", path.parent.name, re.I)):
        # 即使纯季号容器名称无效，也仍是可信证据；
        # 不要仅因布局识别拒绝它就直接默认 S01。
        parents = [path.parent]
    for parent in parents:
        claimed, invalid = season_marker_evidence(parent.name)
        issues.extend(invalid)
        if claimed:
            evidence.append(f"目录 {parent.name}={claimed}")
            values.extend(claimed)
        # 仅在没有显式季号声明时，保留原有的具名目录/罗马数字/cour 启发式；
        # 启发式不得推翻显式声明。
        if not claimed and not invalid and season is None:
            guessed = extract_season_from_folder(parent.name)
            if guessed is not None:
                values.append(guessed)
                evidence.append(f"目录 {parent.name}={guessed}")
    if series_dir is not None:
        root_claims, root_issues = season_marker_evidence(Path(series_dir).name)
        issues.extend(root_issues)
        # 显式 S00/Season00 表示特别篇，可与根目录的正片季并存；
        # 实际子目录季号冲突仍按失败即停处理。
        if 0 not in values:
            values.extend(root_claims)
            if root_claims:
                evidence.append(f"系列根目录 {Path(series_dir).name}={root_claims}")
    values = sorted(set(values))
    if issues:
        return EpisodeRef(None, episode, False, "季数标记不支持：" + "、".join(dict.fromkeys(issues)))
    if len(values) > 1:
        return EpisodeRef(None, episode, False, "季数证据冲突：" + "；".join(evidence))
    if values:
        season = values[0]
    if season is None and episode is not None:
        season = 1
    if episode is None:
        return EpisodeRef(season, None, False, "episode_unknown")
    return EpisodeRef(int(season), int(episode), True, "ok")



# upgrade 清单在 IO 错误时有意抛错；NAS 断开不等于媒体库为空。
PARTIAL_SUFFIXES = (".!qb", ".part", ".partial", ".crdownload", ".download", ".tmp")


def _upgrade_iter_dir(path: Path) -> List[Path]:
    return sorted(Path(path).iterdir(), key=lambda p: (p.name.casefold(), p.name))


def is_partial_video(path: Path) -> bool:
    name = path.name.lower()
    if is_video_file(name) and any(Path(name).stem.endswith(s) for s in PARTIAL_SUFFIXES):
        return True
    while any(name.endswith(s) for s in PARTIAL_SUFFIXES):
        name = next(name[:-len(s)] for s in PARTIAL_SUFFIXES if name.endswith(s))
        if is_video_file(name):
            return True
    return False


def file_stamp(path: Path) -> tuple:
    st = Path(path).stat()
    if not Path(path).is_file():
        raise OSError(f"不是普通文件: {path}")
    return st.st_size, st.st_mtime_ns, st.st_dev, st.st_ino


def checked_probe(probe, path: Path) -> MediaInfo:
    try:
        before = file_stamp(path)
        with Path(path).open('rb') as f:
            f.read(1)
        info = probe(path)
        if file_stamp(path) != before:
            return MediaInfo(ok=False, error="探测期间文件发生变化")
        return info
    except Exception as exc:
        return MediaInfo(ok=False, error=f"探测/读取失败: {exc}")


def inventory_signature(series: Path) -> tuple:
    return tuple(sorted(((str(p), file_stamp(p)) for p in iter_video_files(series)), key=lambda kv: kv[0].lower()))


def _enumerate_group_source_inventory(source_roots, stop_reason, *, stop_detail=None,
                            original_scan_failed=False, initial_errors=(), group_root=None, scope="series_roots"):
    """已拒绝分组的只读、有界诊断枚举。

    沿用与 upgrade 清单相同的视频/资源目录/深度策略；IO 错误时保留部分证据。
    complete 仅表示本次枚举结束，并不代表原子快照、已校验字节、
    全部物理文件，或允许执行任何操作。
    """
    roots = sorted(set(Path(p).absolute() for p in source_roots), key=lambda p: str(p))
    def identity(value):
        return hashlib.sha256(json.dumps(value, ensure_ascii=True).encode()).hexdigest()[:24]
    anchor = str(Path(group_root).absolute()) if group_root is not None else (str(roots[0]) if len(roots) == 1 else "")
    result = dict(group_id=identity([anchor, [str(p) for p in roots]]), group_root=anchor,
                  scope=scope, source_roots=[str(p) for p in roots],
                  stop_reason=stop_reason, stop_detail=stop_detail or {}, files=[],
                  errors=list(initial_errors), policy="upgrade_video_filters_depth4",
                  original_scan_failed=original_scan_failed,
                  guarantee="enumeration_only_not_atomic_or_media_integrity")
    def failed(path, stage, exc):
        result["errors"].append(dict(path=str(path), stage=stage,
                                     error=f"{type(exc).__name__}: {exc}"))
    def walk(folder, depth, origin):
        try:
            entries = _upgrade_iter_dir(folder)
        except OSError as exc:
            failed(folder, "iterate", exc)
            return
        for child in entries:
            try:
                observed = child.stat()
                if stat.S_ISREG(observed.st_mode) and (is_video_file(child.name) or is_partial_video(child)):
                    result["files"].append(dict(source_id=identity([str(origin), str(child)]),
                        path=str(child), origin_source_dir=str(origin),
                        relative_path=str(child.relative_to(origin)), kind="video",
                        observed_size=observed.st_size, observed_mtime_ns=observed.st_mtime_ns))
                elif (stat.S_ISDIR(observed.st_mode) and depth > 0
                      and not is_asset_folder_name(child.name) and not child.name.startswith(".")):
                    walk(child, depth - 1, origin)
            except OSError as exc:
                failed(child, "stat", exc)
    for root in roots:
        walk(root, 4, root)
    result["files"].sort(key=lambda f: (f["path"].lower(), f["path"], f["origin_source_dir"]))
    result["status"] = ("incomplete" if result["files"] else "failed") if (
        result["errors"] or original_scan_failed) else "complete"
    return result


def _group_source_inventory(source_roots, stop_reason, **kwargs):
    """诊断错误必须保持可见，不能替换原始停止原因。"""
    try:
        return _enumerate_group_source_inventory(source_roots, stop_reason, **kwargs)
    except Exception as exc:
        roots = sorted(str(p) for p in source_roots)
        anchor = str(kwargs.get("group_root") or (roots[0] if len(roots) == 1 else ""))
        group_id = hashlib.sha256(json.dumps([anchor, roots], ensure_ascii=True).encode()).hexdigest()[:24]
        return dict(group_id=group_id, group_root=anchor, scope=kwargs.get("scope", "series_roots"),
            source_roots=roots, stop_reason=stop_reason, stop_detail=kwargs.get("stop_detail") or {},
            files=[], status="failed", original_scan_failed=kwargs.get("original_scan_failed", False),
            policy="upgrade_video_filters_depth4", guarantee="enumeration_only_not_atomic_or_media_integrity",
            errors=[*kwargs.get("initial_errors", ()), dict(stage="collection", path=anchor,
                    error=f"{type(exc).__name__}: {exc}")])


def _attach_group_source_inventory(items, src_root, *, original_scan_failed=False):
    """把明细附加到系列/根级停止项，绝不新增动作或改变拒绝决定。"""
    for item in items:
        if (item.action != "needs_review" or item.src_video is not None
                or item.episode is not None or item.source_inventory):
            continue
        errors = []
        roots = [item.src_series]
        if Path(item.src_series) == Path(src_root):
            try:
                roots = list_series_dirs(Path(src_root))
            except Exception as exc:  # 可选的诊断只读操作；绝不捕获 BaseException。
                roots = []
                errors.append(dict(path=str(src_root), stage="source_roots",
                                   error=f"{type(exc).__name__}: {exc}"))
        item.source_inventory = _group_source_inventory(roots, item.reason,
            original_scan_failed=original_scan_failed, initial_errors=errors, group_root=item.src_series,
            scope="library_root" if Path(item.src_series) == Path(src_root) else "series_roots")
    return items


def _plan_new_or_existing_series(src_series, dst_series, *args, **kwargs):
    try:
        return _plan_series_with_evidence(src_series, dst_series, *args, **kwargs)
    except UnsafeComponentError as exc:
        detail = dict(getattr(exc, "subtitle_evidence", {}))
        if detail:
            try:
                Path(detail["video_path"]).relative_to(Path(dst_series))
                detail["location"] = "target"
            except ValueError:
                detail["location"] = "source"
        item = UpgradeItem("needs_review", Path(src_series), Path(dst_series), reason=str(exc))
        item.source_inventory = _group_source_inventory(
            [Path(src_series), *(kwargs.get("extra_sources") or [])], str(exc), stop_detail=detail, group_root=src_series)
        return [item]


def _plan_series_with_evidence(src_series, dst_series, *args, **kwargs):
    """在选择/哈希/探测前采集证据，并拒绝不稳定或不可读的输入。"""
    sources = [Path(src_series), *(kwargs.get('extra_sources') or [])]
    initial = {}
    for root in sources + ([Path(dst_series)] if Path(dst_series).is_dir() else []):
        for v in iter_video_files(root):
            for p in [v, *sidecar_subtitles(v), *sidecar_archives(v)]:
                initial[str(p)] = file_stamp(p)
    original_probe = kwargs.get('probe')
    if original_probe is not None:
        kwargs['probe'] = lambda path: checked_probe(original_probe, path)
    items = _plan_series_impl(src_series, dst_series, *args, **kwargs)
    for it in items:
        if not it.auto_ok and it.action != 'keep' and it.action != 'skip_same':
            continue
        paths = [p for p in [it.src_video, it.dst_video, *it.src_subs, *it.dst_subs, *it.src_assets, *it.dst_assets] if p]
        try:
            for p in paths:
                expected = initial.get(str(p))
                if expected is None or file_stamp(p) != expected:
                    raise OSError(f"规划期间文件变化/消失: {p}")
                if expected[0] <= 0:
                    raise OSError(f"文件为空: {p}")
                with p.open('rb') as f:
                    f.read(1)
            it.plan_stats = {str(p): initial[str(p)] for p in paths}
            if it.dest_final and str(it.dest_final) not in it.plan_stats:
                it.plan_stats[str(it.dest_final)] = file_stamp(it.dest_final) if it.dest_final.exists() else None
            # 即使视频是缺失集，也要包含映射后的字幕目标。
            if it.dest_final and it.src_video:
                for sidecar in [*it.src_subs, *it.src_assets]:
                    dest = it.dest_final.parent / dest_sidecar_name(sidecar, it.src_video, it.dest_final)
                    if str(dest) not in it.plan_stats:
                        it.plan_stats[str(dest)] = file_stamp(dest) if dest.exists() else None
        except OSError as exc:
            it.action, it.reason = 'needs_review', str(exc)
    return items


def _same_run_conflict_reason(group) -> str:
    """写明冲突来源和目标，便于人工审核处理。"""
    srcs = []
    dests = []
    for it in group:
        if it.src_video is not None:
            series = it.src_series.name if it.src_series is not None else it.src_video.parent.name
            label = f"{series}/{it.src_video.name}"
            if label not in srcs:
                srcs.append(label)
        dest = it.dest_final or it.dst_video
        if dest is not None:
            text = str(dest)
            if text not in dests:
                dests.append(text)
    src_part = "、".join(srcs[:6])
    if len(srcs) > 6:
        src_part += f" 等{len(srcs)}个来源"
    dest_part = dests[0] if dests else ""
    ep = group[0].episode.label() if group and group[0].episode else ""
    detail = src_part or "多个来源"
    if ep or dest_part:
        detail += " → " + " ".join(x for x in (ep, dest_part) if x)
    return f"同一轮多个来源计划写入同一目标集/路径，禁止顺序覆盖，需人工选择: {detail}"


def _plain_canonical_video_title(video: Path) -> Optional[str]:
    """只有「干净中文作品名 + SxxEyy」才作为作品身份证据。

    不解析发布组/方括号/编码标签形式，也不解析集标题后缀。
    这不是通用的文件名到官方标题解析器。
    """
    match = re.fullmatch(r"(.+?)\s+S\d{1,2}E\d{1,3}(?:[_ ]\d+)?", video.stem, re.I)
    if not match:
        return None
    title = match.group(1).strip()
    return title if _plain_identity_title(title) else None


def _plain_identity_title(title: str) -> bool:
    return bool(len(cjk_chars(title)) >= 3 and not re.search(
        r"[\[\]【】{}]|(?:1080|2160|720)[pi]|hevc|x26[45]|av[1c]|webrip|web-dl|bdrip",
        title, re.I))


def _same_identity_season_notation(left: str, right: str) -> bool:
    """仅用于身份防护的等价判断：词干完全相同且显式季号相同；不是匹配器。"""
    ly, ry = series_title_and_year(left)[1], series_title_and_year(right)[1]
    if ly and ry and ly != ry:
        return False
    pattern = r"^(.*?)(?:\s+s(?:eason)?\s*\d{1,2}|\s*第[一二三四五六七八九十百零\d]+季)$"
    a, b = re.fullmatch(pattern, compare_core_title(left), re.I), re.fullmatch(pattern, compare_core_title(right), re.I)
    if not a or not b or not a[1] or not b[1]:
        return False
    sa, sb = extract_season_from_folder(a[0]), extract_season_from_folder(b[0])
    return bool(sa and sb and sa == sb and _compact_title(a[1]) == _compact_title(b[1]))


def _audit_filename_series_identity(items, src_root):
    """只降级不改写：仍由正常规划器的选择/别名逻辑主导；绝不重定向。"""
    for item in items:
        if not item.auto_ok or not item.src_video:
            continue
        title = _plain_canonical_video_title(item.src_video)
        if not title:
            continue
        try:
            relative = item.src_video.relative_to(Path(src_root))
            actual_source = Path(src_root) / relative.parts[0] if len(relative.parts) > 1 else item.src_series
        except ValueError:
            actual_source = item.src_series
        evidence = []
        for role, folder in [("source_series", actual_source), ("target_series", item.dst_series)]:
            if not folder or not _plain_identity_title(folder.name):
                continue
            # 这里只能移除自动动作，绝不能授权新的匹配；
            # 现有窄范围别名/cour 与兼容的译名仍然有效。
            matched, confidence, reason = match_series(title, [folder.name])
            source_year, folder_year = series_title_and_year(title)[1], series_title_and_year(folder.name)[1]
            known_cour = title_extension_kind(title, folder.name) in {"src_cour", "dest_cour"} and not (source_year and folder_year and source_year != folder_year)
            if matched is None and not known_cour and not _same_identity_season_notation(title, folder.name):
                evidence.append({"role": role, "folder": str(folder), "confidence": confidence, "comparison_reason": reason})
        if evidence:
            original = item.reason
            item.identity_evidence = {"kind": "filename_series_conflict", "filename_title": title,
                "actual_source_series": str(actual_source), "comparisons": evidence, "original_action": item.action, "original_reason": original}
            item.action = "needs_review"
            item.reason = (f"文件标题与系列身份冲突，禁止自动新增/替换，不重定向: 文件标题={title}；"
                + "；".join(f"{e['role']}={e['folder']}" for e in evidence) + f"；原计划: {original}")


def _audit_new_target_identities(items):
    """不要为同一个未确定身份创建多个新目标拼写。

    只按完整标题比较，标点/空白/年份/冲突后缀的忽略方式与现有比较完全一致。
    不去掉系列/季/篇章词语，不选胜者、不合并目录，也不推断两部作品相同。
    """
    groups = defaultdict(list)
    for item in items:
        if item.action == "add" and item.dst_series and "目标库尚无此系列" in item.reason:
            key = _compact_title(compare_core_title(item.dst_series.name))
            if key:
                groups[key].append(item)
    for key, group in groups.items():
        targets = sorted(set(str(it.dst_series) for it in group))
        if len(targets) < 2:
            continue
        for item in group:
            original = item.reason
            item.identity_evidence = {"kind": "new_target_identity_conflict", "normalized_full_title": key,
                "candidate_targets": targets, "original_action": item.action, "original_reason": original}
            item.candidate_targets = [Path(p) for p in targets]
            item.action = "needs_review"
            item.reason = ("新系列多目标身份待确认，仅完整标题的年份/标点/空白变体，不自动建多个目录、不合并或选择目标: "
                + "、".join(targets) + f"；原计划: {original}")


def _sequel_mark_numbers_for_guard(name: str) -> List[int]:
    """提取目录名中 ≥2 的续作季号标记（仅用于身份护栏，不是匹配放宽）。"""
    nums: List[int] = []
    for _mark, num in sequel_season_marks(name or ""):
        try:
            value = int(num)
        except (TypeError, ValueError):
            continue
        if value >= 2 and value not in nums:
            nums.append(value)
    return nums


def _sequel_mark_evidence_list(name: str) -> List[List[object]]:
    out: List[List[object]] = []
    seen = set()
    for mark, num in sequel_season_marks(name or ""):
        try:
            value = int(num)
        except (TypeError, ValueError):
            continue
        if value < 2:
            continue
        key = (str(mark), value)
        if key in seen:
            continue
        seen.add(key)
        out.append([str(mark), value])
    return out


def _related_sequel_target_dirs(src_name: str, dst_names: Sequence[str]) -> List[str]:
    """来源为无续作标记的基础标题时，找目标库“基础标题 + 续作后缀”的目录。"""
    if _sequel_mark_numbers_for_guard(src_name):
        return []
    src_title, src_year = series_title_and_year(src_name)
    related: List[str] = []
    for dst_name in dst_names:
        if not _sequel_mark_numbers_for_guard(dst_name):
            continue
        dst_title, dst_year = series_title_and_year(dst_name)
        if src_year and dst_year and src_year != dst_year:
            continue
        # 只认目标侧多出续作/篇章/季号后缀的关系，不取消其他 distinct 阻挡，
        # 不把不相关系列或来源侧更长标题算进来。
        if title_extension_kind(src_title, dst_title) in {
            "dest_cour", "dest_named_part", "dest_spinoff", "dest_sequel", "dest_other"
        }:
            related.append(dst_name)
    return sorted(set(related))


def _guard_original_plan_text(original_action: str, original_reason: str) -> str:
    return f"原计划: {original_action}" + (f"；{original_reason}" if original_reason else "")


def _audit_sequel_mark_identity(items: List[UpgradeItem], src_root, dst_root) -> None:
    """续作/季号身份窄护栏：只降级为 needs_review，不改目标、不重定向、不自动合并。

    覆盖三类风险：
    1) 来源或目标系列目录名含续作季号标记，却被当作独立系列映射到默认第 1 季
       （Season 01/S01）；
    2) 来源为无续作标记的基础标题，目标库已有同类带续作标记的目录（即使目标库
       同时存在基础标题目录，也不能静默自动写入/合并）；
    3) 计划创建新系列时，目标库已有基础标题对应的带续作标记目录（按新系列分支标注）。
    已存在的 needs_review 条目保持原原因，不被覆盖；不修改匹配字段或目标路径。
    """
    dst_names = [p.name for p in list_series_dirs(Path(dst_root))]
    groups = defaultdict(list)
    for item in items:
        if item.action == "needs_review":
            continue
        key = (
            str(Path(item.src_series)).casefold() if item.src_series is not None else "",
            str(Path(item.dst_series)).casefold() if item.dst_series is not None else "",
        )
        groups[key].append(item)

    standalone_groups = set()
    for key, group in groups.items():
        first = group[0]
        src_name = Path(first.src_series).name if first.src_series is not None else ""
        dst_name = Path(first.dst_series).name if first.dst_series is not None else ""
        if not (_sequel_mark_numbers_for_guard(src_name) or _sequel_mark_numbers_for_guard(dst_name)):
            continue
        mapped_seasons = {
            int(it.episode.season) for it in group
            if it.episode is not None and it.episode.season is not None
        }
        if 1 in mapped_seasons:
            standalone_groups.add(key)

    related_cache: Dict[str, List[str]] = {}

    def related_for(src_name: str) -> List[str]:
        if src_name not in related_cache:
            related_cache[src_name] = _related_sequel_target_dirs(src_name, dst_names)
        return related_cache[src_name]

    for item in items:
        if item.action == "needs_review":
            continue
        key = (
            str(Path(item.src_series)).casefold() if item.src_series is not None else "",
            str(Path(item.dst_series)).casefold() if item.dst_series is not None else "",
        )
        src_name = Path(item.src_series).name if item.src_series is not None else ""
        dst_name = Path(item.dst_series).name if item.dst_series is not None else ""
        related_targets = related_for(src_name) if src_name else []
        original_action, original_reason = item.action, item.reason
        original_text = _guard_original_plan_text(original_action, original_reason)

        if key in standalone_groups:
            mapped_seasons = sorted({
                int(it.episode.season) for it in groups.get(key, [item])
                if it.episode is not None and it.episode.season is not None
            })
            marks_text = "、".join(
                f"{name}（标记={sorted(set(_sequel_mark_numbers_for_guard(name)))}）"
                for name in (src_name, dst_name) if name and _sequel_mark_numbers_for_guard(name)
            )
            guard_case = "standalone_sequel_mark_season1"
            reason = (
                "续作季号标记待确认（sequel_mark_guard）：系列目录名含续作季号标记，"
                "但被当作独立系列映射到默认第 1 季（S01/Season 01），不自动新增/替换、不自动合并或重定向: "
                f"{marks_text}；映射季号={mapped_seasons}；{original_text}"
            )
        elif related_targets:
            new_plan = bool("目标库尚无此系列" in (original_reason or ""))
            guard_case = "new_series_vs_sequel_target" if new_plan else "base_title_vs_sequel_target"
            if new_plan:
                reason = (
                    "续作季号标记待确认（sequel_mark_guard）：计划作为新系列入库的来源基础标题，"
                    "遇到目标库中带续作标记的同名/基础标题目录，不自动创建独立系列、不自动合并或重定向: "
                    f"来源={src_name}；目标库续作目录={'、'.join(related_targets)}；{original_text}"
                )
            else:
                reason = (
                    "续作季号标记待确认（sequel_mark_guard）：来源基础标题遇到目标库中带续作标记的目录，"
                    "不自动新增/替换、不自动合并或重定向: "
                    f"来源={src_name}；目标库续作目录={'、'.join(related_targets)}；{original_text}"
                )
            existing = [Path(p) for p in item.candidate_targets]
            for name in related_targets:
                cand = Path(dst_root) / name
                if cand not in existing:
                    existing.append(cand)
            item.candidate_targets = existing
        else:
            continue

        item.identity_evidence = {
            "kind": "sequel_mark_guard",
            "guard_cases": [guard_case],
            "source_series_name": src_name,
            "target_series_name": dst_name,
            "source_sequel_marks": _sequel_mark_evidence_list(src_name),
            "target_series_sequel_marks": _sequel_mark_evidence_list(dst_name),
            "related_target_sequel_dirs": related_targets,
            "original_action": original_action,
            "original_reason": original_reason,
        }
        item.action = "needs_review"
        item.reason = reason


def _apply_upgrade_qb_review(items, src_root, qb_cli_overrides=None, log=None):
    """qB 未下载完检查（upgrade）：未完成源视频或其字幕/附件所在条目改待确认，不自动新增/替换。

    配置优先级与传统重命名一致（命令行 > 环境变量 > 脚本常量）；未配置 qB 地址时直接返回，
    不做 qB 网络请求。查询失败时保守降级所有带来源视频的非待确认条目并要求人工核对，
    不把下载状态未知的文件当作已完成。
    """
    settings = resolve_qb_settings(qb_cli_overrides or None)
    if not settings.get("url"):
        return
    local_root = settings.get("local_root") or str(src_root)
    if not settings["url"].lower().startswith(("http://", "https://")):
        api_files, error = [], "qB 地址需以 http:// 或 https:// 开头"
    else:
        api_files, error = fetch_qb_incomplete_files(settings)
    if error:
        if log is not None:
            log(f"qB 未完成检查失败：{error}；来源条目保持待确认，不自动新增/替换")
        for item in items:
            if item.src_video is None or item.action == "needs_review":
                continue
            original_action, original_reason = item.action, item.reason
            item.action = "needs_review"
            item.reason = (
                f"qB 未完成检查失败（{error}），无法确认来源文件下载状态，不自动处理"
                f"；原计划: {original_action}" + (f"；{original_reason}" if original_reason else "")
            )
        return
    n_video = sum(
        1 for it in api_files
        if is_video_file(strip_qb_incomplete_suffix(str(it.get("relative") or "")).rsplit("/", 1)[-1])
    )
    if log is not None:
        log(f"qB 未完成检查：qB 报告 {len(api_files)} 个未下载完的文件，其中视频 {n_video} 个")
    incomplete = {}
    for it in api_files:
        rel = strip_qb_incomplete_suffix(str(it.get("relative") or ""))
        key = rel.casefold()
        if not key:
            continue
        prev = incomplete.get(key)
        if prev is None or (it.get("progress") is not None and prev.get("progress") is not None
                            and it["progress"] < prev["progress"]):
            incomplete[key] = dict(it)
    incomplete_by_parent = defaultdict(list)
    for key, info in incomplete.items():
        clean_rel = strip_qb_incomplete_suffix(str(info.get("relative") or ""))
        parent_rel = clean_rel.rsplit("/", 1)[0].casefold() if "/" in clean_rel else ""
        incomplete_by_parent[parent_rel].append((key, clean_rel, info))
    suffix_cache = {}

    def disk_entries(folder: Path):
        entries = suffix_cache.get(folder)
        if entries is None:
            try:
                entries = {child.name.casefold(): child.name for child in folder.iterdir()}
            except OSError:
                entries = {}
            suffix_cache[folder] = entries
        return entries

    def has_disk_suffix(path: Path) -> bool:
        return (path.name + ".!qB").casefold() in disk_entries(path.parent)

    def find_disk_suffix_sidecar(video: Path):
        stem = video.stem
        for cf_name, orig_name in disk_entries(video.parent).items():
            if not cf_name.endswith(QB_INCOMPLETE_SUFFIX):
                continue
            stripped_name = orig_name[: -len(QB_INCOMPLETE_SUFFIX)]
            if stripped_name.casefold() == video.name.casefold():
                continue
            if is_sequel_bundle_sidecar(stem, Path(stripped_name)):
                return video.parent / stripped_name
        return None

    def rel_key(path):
        rel = qb_local_path_to_relative(path, local_root)
        return strip_qb_incomplete_suffix(rel).casefold() if rel else None

    changed = 0
    for item in items:
        if item.src_video is None:
            continue
        hit = None
        for path in [item.src_video, *item.src_subs, *item.src_assets]:
            if path is None:
                continue
            key = rel_key(path)
            if key is not None and key in incomplete:
                hit = (path, incomplete[key])
                break
            if has_disk_suffix(path):
                hit = (path, dict(relative=qb_local_path_to_relative(path, local_root) or path.name,
                                  progress=None, suffix_signal=True))
                break
        if hit is None:
            # 最终名尚未出现的同集外挂字幕/附件：qB API 报告或磁盘只存在 <名>.!qB 时也归属该视频条目
            video = item.src_video
            video_rel = qb_local_path_to_relative(video, local_root)
            if video_rel:
                clean_video_rel = strip_qb_incomplete_suffix(video_rel)
                parent_rel, _, video_name = clean_video_rel.rpartition("/")
                video_stem = Path(video_name).stem
                for _key, rel, info in incomplete_by_parent.get(parent_rel.casefold(), []):
                    other_name = rel.rsplit("/", 1)[-1]
                    if is_video_file(other_name):
                        continue
                    if is_sequel_bundle_sidecar(video_stem, Path(other_name)):
                        hit = (None, info)
                        break
                if hit is None:
                    suffix_path = find_disk_suffix_sidecar(video)
                    if suffix_path is not None:
                        hit = (suffix_path, dict(
                            relative=qb_local_path_to_relative(suffix_path, local_root) or suffix_path.name,
                            progress=None, suffix_signal=True,
                        ))
        if hit is None:
            continue
        path, info = hit
        if path is not None:
            rel = str(info.get("relative") or qb_local_path_to_relative(path, local_root) or path.name)
        else:
            rel = str(info.get("relative") or "")
        rel = strip_qb_incomplete_suffix(rel)
        if info.get("progress") is not None:
            label = f"下载未完成（qB 进度 {format_qb_progress_percent(info['progress'])}）"
        elif info.get("suffix_signal"):
            label = "下载未完成（磁盘有 .!qB）"
        else:
            label = "下载未完成（qB 未给出进度）"
        original_action, original_reason = item.action, item.reason
        if original_action == "needs_review" and str(original_reason or "").startswith("qB 未下载完"):
            continue
        item.action = "needs_review"
        reason = f"qB 未下载完，不自动处理（{rel}：{label}）"
        if original_action != "needs_review" or original_reason:
            reason += f"；原计划: {original_action}" + (f"；{original_reason}" if original_reason else "")
        item.reason = reason
        changed += 1
    if changed and log is not None:
        log(f"qB 未下载完：已将 {changed} 个来源条目标为待确认（不自动新增/替换）")


def plan_upgrade(src_root, dst_root, *args, **kwargs):
    """清单出错时按失败即停处理；审核跨目录目标与同轮重复写入。"""
    qb_cli_overrides = kwargs.pop("qb_cli_overrides", None)
    try:
        items = _plan_upgrade_impl(src_root, dst_root, *args, **kwargs)
        log = kwargs.get("log")
        compute_hashes = kwargs.get("compute_hashes", True)
        _progress(log, "正在审核同名目标冲突与同轮重复写入…")
        families = defaultdict(list)
        for folder in list_series_dirs(Path(dst_root)):
            families[_compact_title(compare_core_title(folder.name))].append(folder)
        indexes = {}
        signatures = {}
        for it in items:
            if not it.dst_series or not it.episode or it.episode.key is None or it.action not in {'add','replace','keep','skip_same'}:
                continue
            peers = families.get(_compact_title(compare_core_title(it.dst_series.name)), [])
            for peer in peers:
                sy, py = series_title_and_year(it.src_series.name)[1], series_title_and_year(peer.name)[1]
                if sy and py and sy != py:
                    continue
                if peer not in indexes:
                    indexes[peer] = _index_episodes(peer)
                    if compute_hashes:
                        signatures[peer] = inventory_signature(peer)
                if compute_hashes:
                    it.target_inventory[str(peer)] = signatures[peer]
                if peer != it.dst_series and (indexes[peer][0].get(it.episode.key) or indexes[peer][1]):
                    it.action = 'needs_review'
                    it.reason = f"其他同名目标目录含该集或未识别视频，不能由标点偏好隐藏目标冲突: {peer.name}"
            if compute_hashes and str(it.dst_series) not in it.target_inventory:
                it.target_inventory[str(it.dst_series)] = inventory_signature(it.dst_series) if it.dst_series.exists() else ()
        destinations = defaultdict(list)
        episodes = defaultdict(list)
        for it in items:
            if it.auto_ok and it.dest_final:
                destinations[str(it.dest_final).casefold()].append(it)
                if it.episode and it.dst_series:
                    episodes[(str(it.dst_series).casefold(), it.episode.key)].append(it)
        for group in list(destinations.values()) + list(episodes.values()):
            if len(group) > 1:
                reason = _same_run_conflict_reason(group)
                for it in group:
                    it.action, it.reason = 'needs_review', reason
        _audit_filename_series_identity(items, src_root)
        for item in items:
            if item.auto_ok and item.dest_final is not None:
                try:
                    validate_destination(Path(dst_root), item.dest_final)
                    for sidecar in [*item.src_subs, *item.src_assets]:
                        validate_destination(Path(dst_root), item.dest_final.parent / dest_sidecar_name(sidecar, item.src_video, item.dest_final))
                except UnsafeComponentError as exc:
                    item.action = "needs_review"
                    item.reason = str(exc)

        _audit_new_target_identities(items)
        _audit_sequel_mark_identity(items, src_root, dst_root)
        _apply_upgrade_qb_review(items, src_root, qb_cli_overrides=qb_cli_overrides, log=log)
        _progress(log, "审核结束")
        return _attach_group_source_inventory(items, src_root)
    except OSError as exc:
        items = [UpgradeItem('needs_review', Path(src_root), None, reason=f"清单扫描失败，未能完整读取来源/目标；本轮不自动操作: {exc}")]
        return _attach_group_source_inventory(items, src_root, original_scan_failed=True)


def _validate_plan_item(item):
    for video, declared, declared_assets in (
        (item.src_video, item.src_subs, item.src_assets),
        (item.dst_video, item.dst_subs, item.dst_assets),
    ):
        if video is not None:
            allowed = set(sidecar_subtitles(video))
            allowed_assets = set(sidecar_archives(video))
            if not set(declared).issubset(allowed):
                raise OSError("sidecar_owner_ambiguous: planned subtitle no longer belongs to this video")
            if not set(declared_assets).issubset(allowed_assets):
                raise OSError("asset_owner_ambiguous: planned attachment no longer belongs to this video")
    for video in (item.src_video, item.dst_video):
        if video is not None:
            issue = multi_episode_review_issue(Path(video).name)
            if issue:
                raise OSError(issue)
    if item.dst_series is not None:
        issue = named_part_identity_review_issue(Path(item.src_series).name, Path(item.dst_series).name)
        if issue:
            raise OSError(issue)
    if not item.plan_stats:
        raise OSError('缺少规划时文件状态，不允许执行脱离规划的条目')
    for name, expected in item.plan_stats.items():
        p = Path(name)
        current = file_stamp(p) if p.exists() else None
        if current != expected:
            raise OSError(f'文件自规划后变化或消失: {p}')
        if expected is not None and expected[0] <= 0:
            raise OSError(f'文件为空: {p}')
    for name, expected in item.target_inventory.items():
        if (inventory_signature(Path(name)) if Path(name).exists() else ()) != expected:
            raise OSError(f'目标目录清单自规划后变化: {name}')
    if item.src_hash and file_sha256(item.src_video) != item.src_hash:
        raise OSError('来源内容哈希自规划后变化')
    if item.dst_hash and file_sha256(item.dst_video) != item.dst_hash:
        raise OSError('目标内容哈希自规划后变化')


class _StagedRecorder:
    """复用现有可逆日志操作，但只复制预先校验过的 staging 文件。"""
    def __init__(self, recorder, stages):
        self.base, self.stages = recorder, stages
        self.dry_run = False
    def __getattr__(self, name):
        return getattr(self.base, name)
    def copy(self, src, dst, kind, extra=None):
        stage, digest = self.stages[str(src)]
        if file_sha256(stage) != digest:
            self.base.record('copy', kind, src, dst, ok=False, error='staging hash changed')
            return False
        return self.base.copy(stage, dst, kind,
                              extra={**dict(extra or {}), 'source_original': str(src), 'staging_path': str(stage)})


def _execute_guarded(item, dst_root, archive_root, recorder):
    """在归档任何旧原始文件前先校验全部待写入文件；失败时保留 staging。"""
    start = len(recorder.ops)
    try:
        validate_destination(Path(dst_root), item.dest_final or item.dst_video)
        final = item.dest_final or item.dst_video
        for sidecar in [*item.src_subs, *item.src_assets]:
            validate_destination(Path(dst_root), final.parent / dest_sidecar_name(sidecar, item.src_video, final))
        _validate_plan_item(item)
        staging = Path(archive_root) / '.staging' / uuid.uuid4().hex
        staging.mkdir(parents=True)
        stages = {}
        for i, src in enumerate([item.src_video, *item.src_subs, *item.src_assets]):
            if is_partial_video(src):
                raise OSError(f'未完成文件: {src}')
            before = file_stamp(src)
            if before[0] <= 0:
                raise OSError(f'文件为空: {src}')
            stage = staging / f'{i}_{src.name}'
            digest = file_sha256(src)
            if file_stamp(src) != before:
                raise OSError('来源在哈希期间变化')
            if not recorder.copy(src, stage, "upgrade_staging", extra={"recovery_action": True}):
                raise OSError("exclusive verified staging copy failed")
            if file_sha256(stage) != digest or file_stamp(src) != before:
                raise OSError('来源在复制期间变化，或 staging 校验失败')
            stages[str(src)] = (stage, digest)
        # 包含视频、全部字幕与同名附件、当前原始文件及目录清单；此时尚未归档任何原始文件。
        _validate_plan_item(item)
        proxy = _StagedRecorder(recorder, stages)
        if item.action == 'replace':
            _execute_replace(item, dst_root, archive_root, proxy)
        else:
            _execute_add(item, dst_root, archive_root, proxy)
        for src in [item.src_video, *item.src_subs, *item.src_assets]:
            if file_stamp(src) != item.plan_stats[str(src)]:
                raise OSError('来源在最终提交期间变化，尝试补偿')
        if any(not r.get('ok') for r in recorder.ops[start:]):
            raise OSError('提交视频、字幕或附件失败，尝试可逆补偿')
    except JournalError:
        raise  # WAL 失败后，连补偿写入也禁止。
    except Exception as exc:
        # 私有临时副本保持私有；绝不移动不归本次操作所有的失败目标。
        if any(r.get('recovery_review') for r in recorder.ops[start:]):
            recorder.record('guard', 'upgrade_preflight', item.src_video, item.dest_final, ok=False,
                            error=str(exc), extra={'recovery_review': True, 'reason': '提交后状态不确定；停止自动补偿，需人工核对持久日志'})
            return
        successful = [r for r in recorder.ops[start:] if r.get('ok') and not r.get('skipped') and r.get('kind') != 'failed_candidate']
        if successful:
            compensation_journal = Path(archive_root) / journal_name('upgrade_compensation')
            try:
                with recovery_session(recorder.journal_path, compensation_journal) as session:
                    results = rollback_from_ops(successful, dry_run=False, recovery_session=session)
                    for rec, status, detail in results:
                        recorder.amend(rec, compensation=status, compensation_detail=detail,
                                       **({'ok': False, 'compensated': True} if status == 'ok' else {}))
            except JournalError:
                recorder.halted=True
                raise
        recorder.record('guard', 'upgrade_preflight', item.src_video, item.dest_final, ok=False,
                        error=str(exc), extra={'reason': '执行守卫拒绝/补偿；保留 staging 以供核查'})


def series_title_and_year(name: str) -> Tuple[str, Optional[int]]:
    parsed = parse_canonical_folder(name or "")
    if parsed:
        return parsed[0], parsed[1]
    core = strip_conflict_suffix(name or "")
    year = extract_year_from_folder_name(name or "")
    title = strip_year_parens(core).strip()
    title = re.sub(r"\s+", " ", title).strip()
    return title or core, year


# 升级匹配用的标题关系：只在「看起来像同一作品，但篇章/外传/续作/重制标记不同」时
# 才判待确认。无关系列即使带 OAD/剧场版，也不得列入理由或挡住新系列。
# 比较时去掉冲突后缀 _1 / 「 1」和标点，但保留「第N季 / 叁之章 / 贰」等篇章标记。
COUR_REMAINDER_RE = re.compile(
    r"^(?:"
    r"[之的]?(?:第)?(?:[一二三四五六七八九十零壹贰叁肆伍陆柒捌玖拾两]+|\d{1,2})(?:[期季章部作话話])?(?:之章)?"
    r"|(?:season|s)\s*\d{1,2}"
    r"|.+篇"
    r")$",
    re.I,
)
SPINOFF_REMAINDER_RE = re.compile(
    r"^(?:汪|外传|外傳|特别篇|特別篇|总集篇|總集篇|番外|sp|specials?)$",
    re.I,
)
REVIEW_MATCH_CONFIDENCE = {"ambiguous", "side_work", "distinct"}


WAVE_DASH_RE = re.compile(r"[～〜~]")

# 仅用于「同一位置、相同长度」的单字近音/笔误。不是通用模糊匹配。

# 同一季度的中英副标题对照。未列入的中英副标题仍走系列前缀冲突，不自动合并。
SUBTITLE_TRANSLATION_PAIRS = {frozenset({"觉醒节拍", "beatbreak"})}


def compare_core_title(name: str) -> str:
    """保留篇章/季号词语的部分字形/有损比较键。

    不是显示名转换，也不证明作品身份；原始路径保持不变。
    """
    text = traditional_to_simplified(name or "")
    text = strip_conflict_suffix(text)
    text = strip_year_parens(text)
    text = WAVE_DASH_RE.sub(" ", text)
    text = re.sub(r"[^\w\u4e00-\u9fff]+", " ", text, flags=re.UNICODE)
    return re.sub(r"\s+", " ", text).strip().lower()


def _compact_title(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def _strip_spinoff_markers(name: str) -> str:
    text = compare_core_title(name)
    text = SPINOFF_MARKER_RE.sub(" ", text)
    return re.sub(r"\s+", " ", text).strip()


def titles_related_ignoring_markers(name_a: str, name_b: str) -> bool:
    """去掉外传/OAD/剧场版等标记后，标题是否仍像同一部作品。"""
    left, right = _strip_spinoff_markers(name_a), _strip_spinoff_markers(name_b)
    if not left or not right:
        return False
    if left == right or _compact_title(left) == _compact_title(right):
        return True
    return titles_are_same_work(left, right)


NAMED_PART_RE = re.compile(
    r"^(?:"
    r"第[一二三四五六七八九十百零\d]+部分"
    r"|第[一二三四五六七八九十百零\d]+部(?!分)"
    r"|(?:追忆|追憶|回忆|回憶|总集|總集|特别|特別|纪念|紀念|回顾|回顧)篇"
    r")$",
)
TITLE_TOKEN_RE = re.compile(r"[\u4e00-\u9fff]+|[a-z0-9]+", re.I)


def _is_remake_title(main_core: str, other_core: str) -> bool:
    """other 是否为「新·/新版/新作」或紧挨着的「新」加上 main。无分隔时也保守视为重制关系，不自动合并。"""
    main_c, other_c = _compact_title(main_core), _compact_title(other_core)
    if not main_c or not other_c or main_c == other_c:
        return False
    if other_c.startswith(("新版", "新作", "新编", "新編")) and other_c[2:] == main_c:
        return True
    if re.match(r"^新\s+", other_core) and _compact_title(re.sub(r"^新\s+", "", other_core)) == main_c:
        return True
    # 「新福星小子」这类无分隔前缀：自动合并风险过大，留给待确认。
    if other_c.startswith("新") and other_c[1:] == main_c and len(cjk_chars(main_c)) >= 3:
        return True
    return False


def is_named_part_remainder(remainder: str) -> bool:
    """「第N部分」「追忆篇」等具名篇章，不能默认并进未带该标记的主目录。"""
    rem = (remainder or "").strip()
    if not rem:
        return False
    compact = _compact_title(rem)
    return bool(NAMED_PART_RE.fullmatch(compact) or NAMED_PART_RE.fullmatch(rem))


_TRAILING_NAMED_PART_RE = re.compile(
    r"(?:"
    r"\s*第[一二三四五六七八九十百零\d]+部分"
    r"|\s*第[一二三四五六七八九十百零\d]+部(?!分)"
    r"|\s*(?:追忆|追憶|回忆|回憶|总集|總集|特别|特別|纪念|紀念|回顾|回顧)篇"
    r")+$"
)


def strip_trailing_named_part(title: str) -> str:
    """去掉标题末尾连续的「第N部分」「追忆篇」等具名篇章，保留前面的作品名。"""
    core = compare_core_title(title)
    if not core:
        return core
    stripped = _TRAILING_NAMED_PART_RE.sub("", core).strip()
    return stripped


def classify_title_remainder(remainder: str) -> str:
    """把较长标题多出来的部分归类为 cour / named_part / spinoff / sequel / other。"""
    rem = (remainder or "").strip()
    if not rem:
        return "empty"
    compact = _compact_title(rem)
    if SPINOFF_REMAINDER_RE.fullmatch(compact) or SPINOFF_REMAINDER_RE.fullmatch(rem):
        return "spinoff"
    if is_named_part_remainder(rem) or is_named_part_remainder(compact):
        return "named_part"
    if COUR_REMAINDER_RE.fullmatch(compact) or COUR_REMAINDER_RE.fullmatch(rem):
        return "cour"
    if re.fullmatch(r"[a-z][a-z0-9' \-]{1,40}", rem, re.I) or re.fullmatch(r"[a-z][a-z0-9' \-]{1,40}", compact, re.I):
        return "sequel"
    if re.fullmatch(r"[\u4e00-\u9fff]{1,3}", compact):
        return "spinoff"
    return "other"


def _title_tokens(core: str) -> List[str]:
    return [t.lower() for t in TITLE_TOKEN_RE.findall(core or "")]


EXACT_WORK_ALIASES = {frozenset({"我回来了欢迎回家", "我回来了欢迎回来"})}


def typo_alias_titles(src_title: str, dst_title: str) -> bool:
    """仅登记完整作品名，不把 家/来 推广成任意标题单字替换许可。"""
    a = _compact_title(compare_core_title(src_title))
    b = _compact_title(compare_core_title(dst_title))
    return a != b and frozenset({a, b}) in EXACT_WORK_ALIASES


def _remainder_pair_keys(src_title: str, dst_title: str) -> List[frozenset]:
    """取出共享系列前缀后的两侧余量，用于查中英副标题对照表。"""
    src, dst = compare_core_title(src_title), compare_core_title(dst_title)
    pairs: List[frozenset] = []
    if not src or not dst or src == dst:
        return pairs
    ta, tb = _title_tokens(src), _title_tokens(dst)
    i = 0
    while i < len(ta) and i < len(tb) and ta[i] == tb[i]:
        i += 1
    if i >= 1 and ta[i:] and tb[i:]:
        ra = _compact_title(" ".join(ta[i:])).lower()
        rb = _compact_title(" ".join(tb[i:])).lower()
        if ra and rb:
            pairs.append(frozenset({ra, rb}))
    cjk_a, cjk_b = cjk_chars(src), cjk_chars(dst)
    for short, long_, other in ((cjk_a, cjk_b, src), (cjk_b, cjk_a, dst)):
        if not short or not long_ or not long_.startswith(short) or len(long_) - len(short) < 2:
            continue
        rem_cjk = long_[len(short):].lower()
        other_lat = _compact_title(" ".join(t for t in _title_tokens(other) if re.fullmatch(r"[a-z0-9]+", t))).lower()
        if rem_cjk and other_lat and cjk_chars(other) == short:
            pairs.append(frozenset({rem_cjk, other_lat}))
    return pairs


def remainders_are_translation_pair(src_title: str, dst_title: str) -> bool:
    """只允许完整的数码宝贝季度别名，不把副标题翻译推广到其他系列。"""
    pair = frozenset({_compact_title(compare_core_title(src_title)), _compact_title(compare_core_title(dst_title))})
    return len(pair) == 2 and pair == frozenset({"数码宝贝觉醒节拍", "数码宝贝beatbreak"})


def titles_are_equivalent_for_upgrade(src_title: str, dst_title: str) -> bool:
    """标点/全角年份相同、或极窄笔误、或已登记的中英副标题对照。"""
    src, dst = compare_core_title(src_title), compare_core_title(dst_title)
    if not src or not dst:
        return False
    if src == dst or _compact_title(src) == _compact_title(dst):
        return True
    if typo_alias_titles(src_title, dst_title):
        return True
    if remainders_are_translation_pair(src_title, dst_title):
        return True
    return False


def _title_without_year_and_suffix(name: str) -> str:
    text = traditional_to_simplified(strip_conflict_suffix(name or ""))
    text = strip_year_parens(text)
    return re.sub(r"\s+", " ", text).strip()


def dests_differ_only_by_punctuation(names: Sequence[str]) -> bool:
    cores = {compare_core_title(n) for n in names if n}
    return len(cores) == 1 and bool(next(iter(cores), ""))


def pick_closer_dest(src_name: str, dests: Sequence[str]) -> Optional[str]:
    """多个目标只差标点或年份括号写法时，选与来源更接近的那个目录。"""
    dests = [d for d in dests if d]
    if len(dests) < 2 or not dests_differ_only_by_punctuation(dests):
        return None
    src_stripped = strip_conflict_suffix(src_name or "").strip()
    exact = [d for d in dests if d == src_name or d == src_stripped]
    if len(exact) == 1:
        return exact[0]
    src_year = series_title_and_year(src_name)[1]
    if src_year:
        year_hits = [d for d in dests if series_title_and_year(d)[1] == src_year]
        if len(year_hits) == 1:
            return year_hits[0]
        if len(year_hits) > 1:
            dests = year_hits
    src_key = _title_without_year_and_suffix(src_name)

    def score(dest: str) -> Tuple[int, int, int, str]:
        dst_key = _title_without_year_and_suffix(dest)
        exact_key = 0 if dst_key == src_key else 1
        length_gap = abs(len(dst_key) - len(src_key))
        dst_year = series_title_and_year(dest)[1]
        year_gap = 0 if src_year and dst_year == src_year else (1 if src_year or dst_year else 0)
        return exact_key, length_gap, year_gap, dest

    ranked = sorted(dests, key=score)
    if len(ranked) == 1:
        return ranked[0]
    if score(ranked[0])[:-1] == score(ranked[1])[:-1]:
        return None
    return ranked[0]


def franchise_or_subtitle_conflict(src_title: str, dst_title: str) -> Optional[str]:
    """
    只共享系列/片商前缀，但后接不同的拉丁标题、中文副标题或「新」前缀时，
    不能当成同一作品自动合并。标点/译名差异或一侧纯英文译名不在此列。
    返回 remake / franchise，或无冲突时为 None。
    """
    src, dst = compare_core_title(src_title), compare_core_title(dst_title)
    if not src or not dst:
        return None
    if src == dst or _compact_title(src) == _compact_title(dst):
        return None
    if typo_alias_titles(src_title, dst_title) or remainders_are_translation_pair(src_title, dst_title):
        return None
    if _is_remake_title(src, dst) or _is_remake_title(dst, src):
        return "remake"

    ta, tb = _title_tokens(src), _title_tokens(dst)
    i = 0
    while i < len(ta) and i < len(tb) and ta[i] == tb[i]:
        i += 1
    shared_chars = sum(len(t) for t in ta[:i])
    if i >= 1 and shared_chars >= 3 and ta[i:] and tb[i:] and ta[i:] != tb[i:]:
        return "franchise"

    cjk_a, cjk_b = cjk_chars(src), cjk_chars(dst)
    if cjk_a and cjk_b and cjk_a == cjk_b:
        lat_a = [t for t in ta if re.fullmatch(r"[a-z0-9]+", t)]
        lat_b = [t for t in tb if re.fullmatch(r"[a-z0-9]+", t)]
        if lat_a and lat_b and set(lat_a) != set(lat_b):
            return "franchise"
        return None

    for short, long_, short_core in ((cjk_a, cjk_b, src), (cjk_b, cjk_a, dst)):
        if not short or not long_ or not long_.startswith(short):
            continue
        if len(short) < 3 or len(long_) - len(short) < 2:
            continue
        extra = long_[len(short):]
        kind = classify_title_remainder(extra)
        if kind in {"cour", "spinoff"} and kind != "named_part":
            continue
        unique_short = [t for t in _title_tokens(short_core) if t not in short]
        if unique_short:
            return "franchise"
    return None


def _suffix_remainder(short: str, long: str) -> Optional[str]:
    """若 long 以 short 为前缀，返回多出来的后缀。"""
    if not short or not long or short == long:
        return None
    if long.startswith(short + " "):
        return long[len(short):].strip()
    short_c, long_c = _compact_title(short), _compact_title(long)
    if long_c.startswith(short_c) and len(long_c) > len(short_c):
        return long_c[len(short_c):]
    return None


def title_extension_kind(src_title: str, dst_title: str) -> Optional[str]:
    """
    判断来源/目标标题是否为「同一词干 + 篇章/外传/续作/重制」关系。
    返回 equal、remake、dest_cour、src_cour、dest_spinoff、src_spinoff、
    dest_sequel、src_sequel、dest_other、src_other，或无法判断时为 None。
    """
    src, dst = compare_core_title(src_title), compare_core_title(dst_title)
    if not src or not dst:
        return None
    if src == dst or _compact_title(src) == _compact_title(dst):
        return "equal"
    if typo_alias_titles(src_title, dst_title) or remainders_are_translation_pair(src_title, dst_title):
        return "equal"
    if _is_remake_title(src, dst) or _is_remake_title(dst, src):
        return "remake"
    dest_rem = _suffix_remainder(src, dst)
    if dest_rem:
        kind = classify_title_remainder(dest_rem)
        if kind in {"cour", "named_part", "spinoff", "sequel", "other"}:
            return f"dest_{kind}"
    src_rem = _suffix_remainder(dst, src)
    if src_rem:
        kind = classify_title_remainder(src_rem)
        if kind in {"cour", "named_part", "spinoff", "sequel", "other"}:
            return f"src_{kind}"
    return None


def _distinct_reason(kind: str) -> str:
    if kind == "remake":
        return "标题像重制版与旧作关系，不自动合并"
    if kind.endswith("_cour") or kind.endswith("_named_part"):
        return "目标或来源标题带有篇章/季度/部分后缀，不是同一文件夹，不自动合并"
    if kind.endswith("_spinoff"):
        return "标题像外传/衍生作，不自动合并"
    if kind.endswith("_sequel"):
        return "标题像续作或副标题关系，不自动合并"
    if kind == "franchise":
        return "标题只共享系列前缀，后接不同作品名，不自动合并"
    return "标题只是词干相近但不是同一目录，不自动合并"


def match_series(src_name: str, dst_names: Sequence[str]) -> Tuple[Optional[str], str, str]:
    """返回 (匹配到的目标目录名, 置信度, 原因)。"""
    if not src_name:
        return None, "none", "空名称"
    if is_anthology_title(src_name):
        return None, "none", "来源目录像合集/系列总名，不自动合并"
    src_title, src_year = series_title_and_year(src_name)
    exact: List[str] = []
    same: List[str] = []
    sides: List[str] = []
    distincts: List[str] = []
    distinct_kind = ""
    year_conflict: List[str] = []

    for dst_name in dst_names:
        dst_title, dst_year = series_title_and_year(dst_name)
        if is_anthology_title(dst_name) and not is_anthology_title(src_name):
            continue
        ext = title_extension_kind(src_title, dst_title)
        conflict = franchise_or_subtitle_conflict(src_title, dst_title)
        side_marked = is_distinct_side_work(src_name, dst_name) or is_distinct_side_work(src_title, dst_title)
        related_markers = titles_related_ignoring_markers(src_name, dst_name) or titles_related_ignoring_markers(src_title, dst_title)

        # 「赛马娘 芦毛灰姑娘 第2部分」对「赛马娘」：去掉篇章后仍比目标多出作品名，
        # 不能把该部分并进更短的系列前缀。对「赛马娘 芦毛灰姑娘」仍按 src_named_part 待确认。
        named_part_of_longer = False
        stripped_src = strip_trailing_named_part(src_title)
        src_core = compare_core_title(src_title)
        if stripped_src and src_core and stripped_src != src_core:
            ext_after = title_extension_kind(stripped_src, dst_title)
            if ext_after in {"src_other", "src_sequel", "src_spinoff"}:
                named_part_of_longer = True
            elif franchise_or_subtitle_conflict(stripped_src, dst_title) in {"remake", "franchise"}:
                named_part_of_longer = True

        # 外传/OAD 等只在「去掉标记后仍像同一部」时生效，无关带标记目录直接忽略。
        if side_marked and related_markers:
            if src_year and dst_year and src_year != dst_year:
                year_conflict.append(dst_name)
                continue
            sides.append(dst_name)
            continue

        shared_part_issue = named_part_identity_review_issue(src_title, dst_title)
        blocked = ext in {
            "remake", "dest_cour", "dest_spinoff", "dest_sequel", "dest_other",
            "dest_named_part", "src_named_part",
            "src_spinoff", "src_sequel",
        } or conflict in {"remake", "franchise"} or named_part_of_longer or bool(shared_part_issue)
        if blocked:
            if src_year and dst_year and src_year != dst_year:
                year_conflict.append(dst_name)
                continue
            distincts.append(dst_name)
            if not distinct_kind:
                distinct_kind = "src_named_part" if named_part_of_longer or shared_part_issue else (conflict or ext or "distinct")
            continue

        is_exact = ext == "equal" or compare_core_title(src_title) == compare_core_title(dst_title)
        is_same = ext == "src_cour" or (
            not is_exact
            and ext in {None, "src_other"}
            and not conflict
            and (
                normalize_title_for_compare(src_title) == normalize_title_for_compare(dst_title)
                or titles_are_same_work(src_title, dst_title)
            )
        )
        if not is_exact and not is_same:
            continue
        if src_year and dst_year and src_year != dst_year:
            year_conflict.append(dst_name)
            continue
        if is_exact:
            exact.append(dst_name)
        else:
            same.append(dst_name)

    collision = name_conversion_collision_issue((name, name) for name in exact + same)
    if collision:
        return None, "ambiguous", collision
    if len(exact) == 1:
        return exact[0], "high", "标题一致（允许缺年份或标点不同）"
    if len(exact) > 1:
        closer = pick_closer_dest(src_name, exact)
        if closer:
            return closer, "high", "标题一致，已在仅标点不同的目标中选择更接近的目录"
        return None, "ambiguous", "多个目标目录标题相同，需人工确认: " + "、".join(exact)
    def _longer_blocked_prefix(winner: str) -> List[str]:
        winner_core = compare_core_title(series_title_and_year(winner)[0])
        stripped_src = strip_trailing_named_part(src_title) or compare_core_title(src_title)
        src_core = compare_core_title(src_title)
        longer: List[str] = []
        for other in distincts + sides:
            other_core = compare_core_title(series_title_and_year(other)[0])
            if not other_core or not _suffix_remainder(winner_core, other_core):
                continue
            if (
                other_core == stripped_src
                or other_core == src_core
                or _suffix_remainder(other_core, stripped_src) is not None
                or _suffix_remainder(other_core, src_core) is not None
            ):
                longer.append(other)
        return longer

    if len(same) == 1:
        longer = _longer_blocked_prefix(same[0])
        if longer:
            return None, "distinct", _distinct_reason(distinct_kind or "src_named_part") + ": " + "、".join(longer)
        return same[0], "medium", "判断为同一作品的不同写法"
    if len(same) > 1:
        closer = pick_closer_dest(src_name, same)
        if closer:
            longer = _longer_blocked_prefix(closer)
            if longer:
                return None, "distinct", _distinct_reason(distinct_kind or "src_named_part") + ": " + "、".join(longer)
            return closer, "medium", "判断为同一作品的不同写法，已在仅标点不同的目标中选择更接近的目录"
        return None, "ambiguous", "多个可能的同一作品目录，需人工确认: " + "、".join(same)
    if year_conflict:
        return None, "none", "标题相近但年份冲突，不自动合并: " + "、".join(year_conflict)
    if sides:
        return None, "side_work", "与带外传/OAD/剧场版标记的目录不是同一部，不自动合并: " + "、".join(sides)
    if distincts:
        return None, "distinct", _distinct_reason(distinct_kind) + ": " + "、".join(distincts)
    return None, "none", "目标库中没有可自动匹配的同名系列"


def list_series_dirs(root: Path) -> List[Path]:
    root = Path(root)
    if not root.is_dir():
        return []
    out: List[Path] = []
    for p in sorted(_upgrade_iter_dir(root), key=lambda x: x.name.casefold()):
        p.stat()  # 已知条目消失或变为不可读时按失败即停处理
        if not p.is_dir():
            continue
        name = p.name
        if name.startswith("."):
            continue
        if is_asset_folder_name(name):
            continue
        if name.lower() in SKIP_DIR_NAMES:
            continue
        if name.lower().endswith("_replaced"):
            continue
        out.append(p)
    return out


def iter_video_files(series_dir: Path) -> List[Path]:
    """递归查找视频。深度 4 以覆盖 BDMV/STREAM 等嵌套，仍跳过 Fonts/Extra 等资源目录。"""
    videos: List[Path] = []

    def walk(folder: Path, depth: int) -> None:
        for child in _upgrade_iter_dir(folder):
            child.stat()  # 消失或不可读的清单不能看起来像空目录
            if child.is_file() and (is_video_file(child.name) or is_partial_video(child)):
                videos.append(child)
            elif child.is_dir() and depth > 0 and not is_asset_folder_name(child.name):
                if child.name.startswith("."):
                    continue
                walk(child, depth - 1)

    walk(Path(series_dir), 4)
    return sorted(videos, key=lambda p: p.as_posix().lower())


def iter_audio_files(series_dir: Path) -> List[Path]:
    """扫描系列目录内的音频（含 Fonts/Extra 同级的专辑子目录），用于判断是否该跳过。"""
    audios: List[Path] = []

    def walk(folder: Path, depth: int) -> None:
        for child in _upgrade_iter_dir(folder):
            if child.is_file() and is_audio_file(child.name):
                audios.append(child)
            elif child.is_dir() and depth > 0:
                if child.name.startswith("."):
                    continue
                walk(child, depth - 1)

    walk(Path(series_dir), 4)
    return audios


def source_series_skip_reason(series_dir: Path) -> str:
    """来源目录没有视频时跳过（纯音频专辑等）。有视频则即使含原声带子目录也不跳过。"""
    if iter_video_files(series_dir):
        return ""
    if iter_audio_files(series_dir):
        return "来源目录没有视频，仅有音频文件，已跳过"
    return "来源目录没有视频文件，已跳过"


def _maybe_sha256(path: Path, compute: bool) -> str:
    if not compute:
        return ""
    return file_sha256(path)


def _progress(log: Optional[Callable[[str], None]], message: str) -> None:
    if log is not None:
        log(message)


def sidecar_subtitles(video: Path) -> List[Path]:
    """共用的严格字幕归属/后缀证据；不确定时由系列级审核处理。"""
    return [src for src, dst, kind in matching_subtitle_plan(video, video)]


def sidecar_archives(video: Path) -> List[Path]:
    """同词干 zip/rar/7z 附件跟随清单；只作附件，不作为有字幕证据。"""
    return [src for src, dst, kind in matching_archive_plan(video, video)]


def sidecar_suffix(src_sub: Path, src_video: Path) -> str:
    """取出字幕相对视频词干的后缀，保留 .chs.ass、.zh-Hans.srt 等语言/格式标记。"""
    name = Path(src_sub).name
    stem = Path(src_video).stem
    if name.startswith(stem + "."):
        return name[len(stem):]
    if name.startswith(stem) and len(name) > len(stem):
        rest = name[len(stem):]
        return rest if rest.startswith(".") else "." + rest
    suffixes = Path(src_sub).suffixes
    if suffixes:
        return "".join(suffixes)
    return Path(src_sub).suffix or ""


def dest_sidecar_name(src_sub: Path, src_video: Path, dest_video: Path) -> str:
    """把来源字幕映射到目标视频词干，保留语言/类型后缀（如 .chs.ass）。"""
    suffix = sidecar_suffix(src_sub, src_video)
    if not suffix.startswith("."):
        suffix = "." + suffix if suffix else ""
    return Path(dest_video).stem + suffix


def series_display_title(folder_name: str) -> str:
    title, _year = series_title_and_year(folder_name)
    return title or folder_name


# ---------------------------------------------------------------------------
# 规划
# ---------------------------------------------------------------------------

def default_archive_root(dst_library: Path, stamp: str) -> Path:
    dst_library = Path(dst_library)
    return dst_library.parent / f"{dst_library.name}_replaced" / stamp


def new_series_layout(dest_layout_flag: str) -> str:
    if dest_layout_flag == "flat":
        return "flat"
    return "season"


def planned_dest_path(dst_series: Path, layout: str, episode: EpisodeRef, src_video: Path, existing: Optional[Path]) -> Path:
    if existing is not None:
        if existing.suffix.lower() == src_video.suffix.lower():
            return existing
        return existing.with_suffix(src_video.suffix)
    title = series_display_title(dst_series.name)
    filename = f"{title} S{episode.season:02d}E{episode.episode:02d}{src_video.suffix.lower()}"
    if layout == "flat":
        return dst_series / filename
    return season_dir_for(dst_series, episode.season) / filename



def canonical_source_folder_name(name: str) -> str:
    """新系列目标名去掉残留冲突后缀，避免建成「一拳超人_1」这样的目录。"""
    stripped = strip_conflict_suffix(name or "").strip()
    return stripped or (name or "")


def _preferred_source_folder(folders: Sequence[Path]) -> Path:
    unsuffixed = [p for p in folders if not is_leftover_suffixed_name(p.name)]
    return unsuffixed[0] if unsuffixed else folders[0]


def _merge_episode_indexes(series_dirs: Sequence[Path]) -> Tuple[Dict[Tuple[int, int], List[Path]], List[Tuple[Path, EpisodeRef]]]:
    by_key: Dict[Tuple[int, int], List[Path]] = {}
    uncertain: List[Tuple[Path, EpisodeRef]] = []
    for series_dir in series_dirs:
        idx, unc = _index_episodes(series_dir)
        for key, videos in idx.items():
            by_key.setdefault(key, []).extend(videos)
        uncertain.extend(unc)
    return by_key, uncertain


def _plan_upgrade_impl(
    src_root: Path,
    dst_root: Path,
    dest_layout_flag: str = "follow",
    probe: Optional[ProbeFunc] = None,
    compute_hashes: bool = True,
    log: Optional[Callable[[str], None]] = None,
) -> List[UpgradeItem]:
    src_root, dst_root = Path(src_root), Path(dst_root)
    items: List[UpgradeItem] = []
    _progress(log, f"正在扫描目标库: {dst_root}")
    dst_series_list = list_series_dirs(dst_root)
    _progress(log, f"目标库系列目录: {len(dst_series_list)} 个")
    _progress(log, f"正在扫描来源: {src_root}")
    raw_src_series = list_series_dirs(src_root)
    src_series_list: List[Path] = []
    skipped = 0
    for folder in raw_src_series:
        reason = source_series_skip_reason(folder)
        if reason:
            skipped += 1
            _progress(log, f"跳过来源目录: {folder.name}（{reason}）")
            continue
        src_series_list.append(folder)
    _progress(log, f"来源系列目录: {len(src_series_list)} 个" + (f"（已跳过 {skipped} 个无视频目录）" if skipped else ""))
    dst_by_name = {p.name: p for p in dst_series_list}
    dst_names = [p.name for p in dst_series_list]

    if not src_series_list:
        if skipped and raw_src_series:
            items.append(UpgradeItem(
                action="needs_review", src_series=src_root, dst_series=None,
                reason=f"来源目录下没有可升级的番剧文件夹（已跳过 {skipped} 个无视频目录）",
            ))
            return items
        items.append(UpgradeItem(
            action="needs_review", src_series=src_root, dst_series=None,
            reason="来源目录下没有可识别的番剧文件夹（根目录散文件需先整理）",
        ))
        return items

    total = len(src_series_list)
    pending_new: Dict[str, List[Path]] = {}
    for index, src_series in enumerate(src_series_list, 1):
        matched, confidence, match_reason = match_series(src_series.name, dst_names)
        _progress(log, f"[{index}/{total}] 匹配系列: {src_series.name} → {matched or '无自动匹配'}（{confidence}）")
        if confidence in REVIEW_MATCH_CONFIDENCE or (confidence == "none" and "年份冲突" in match_reason):
            items.append(UpgradeItem(
                action="needs_review", src_series=src_series,
                dst_series=dst_by_name.get(matched) if matched else None,
                reason=match_reason, layout="unknown",
                candidate_targets=[dst_by_name[n] for n in dst_names if n in match_reason],
            ))
            continue

        if confidence == "none":
            dest_name = canonical_source_folder_name(src_series.name)
            if dest_name in dst_by_name:
                # 残留后缀去掉后目标库其实已有正片目录（保险分支）
                dst_series = dst_by_name[dest_name]
                layout = detect_layout(dst_series)
                if layout == "mixed":
                    items.append(UpgradeItem(
                        action="needs_review", src_series=src_series, dst_series=dst_series,
                        reason="目标系列同时存在 Season 目录和根目录视频（混合结构），不自动执行",
                        layout="mixed",
                    ))
                    continue
                if layout == "empty":
                    layout = new_series_layout(dest_layout_flag)
                items.extend(_plan_new_or_existing_series(
                    src_series, dst_series, layout=layout, existing=True, probe=probe,
                    match_note="去掉残留后缀后与目标目录标题一致",
                    compute_hashes=compute_hashes, log=log,
                ))
                continue
            pending_new.setdefault(dest_name, []).append(src_series)
            continue

        dst_series = dst_by_name[matched]
        layout = detect_layout(dst_series)
        if layout == "mixed":
            items.append(UpgradeItem(
                action="needs_review", src_series=src_series, dst_series=dst_series,
                reason="目标系列同时存在 Season 目录和根目录视频（混合结构），不自动执行",
                layout="mixed",
            ))
            continue
        if layout == "empty":
            layout = new_series_layout(dest_layout_flag)
        items.extend(_plan_new_or_existing_series(
            src_series, dst_series, layout=layout, existing=True, probe=probe,
            match_note=match_reason, compute_hashes=compute_hashes, log=log,
        ))

    layout_new = new_series_layout(dest_layout_flag)
    new_total = len(pending_new)
    if new_total:
        _progress(log, f"开始规划未匹配的新系列: {new_total} 个")
    for idx, (dest_name, folders) in enumerate(pending_new.items(), 1):
        dst_series = dst_root / dest_name
        primary = _preferred_source_folder(folders)
        extras = [p for p in folders if p != primary]
        names = "、".join(p.name for p in folders)
        note = f"（合并来源残留目录 {names}）" if extras else ""
        _progress(log, f"[新系列 {idx}/{new_total}] 规划: {dest_name}{note}")
        items.extend(_plan_new_or_existing_series(
            primary, dst_series, layout=layout_new, existing=False, probe=probe,
            extra_sources=extras, compute_hashes=compute_hashes, log=log,
        ))
    _progress(log, f"系列匹配与规划结束，共 {len(items)} 条")
    return items


def _index_episodes(series_dir: Path) -> Tuple[Dict[Tuple[int, int], List[Path]], List[Tuple[Path, EpisodeRef]]]:
    by_key: Dict[Tuple[int, int], List[Path]] = {}
    uncertain: List[Tuple[Path, EpisodeRef]] = []
    for video in iter_video_files(series_dir):
        ref = identify_episode(video, series_dir)
        if is_partial_video(video):
            ref = EpisodeRef(ref.season, ref.episode, False, "下载临时/未完成扩展名")
        if not ref.certain or ref.key is None:
            uncertain.append((video, ref))
            continue
        by_key.setdefault(ref.key, []).append(video)
    legacy_groups = defaultdict(list)
    for key, videos in by_key.items():
        for video in videos:
            old_s, old_e = _extract_season_and_episode_legacy(video.name)
            if old_s is None and (is_season_dir_name(video.parent.name)
                                  or video.parent.resolve() != Path(series_dir).resolve()):
                old_s = _extract_season_from_folder_legacy(video.parent.name)
            if old_s is None and old_e is not None:
                old_s = 1
            if old_s is not None and old_e is not None:
                ordinal = bool(re.search(r"(?<![A-Za-z0-9])\d+(?:st|nd|rd|th)[ ._\-]+Season(?![A-Za-z0-9])", video.name, re.I))
                legacy_groups[(old_s, old_e)].append((key, video, ordinal))
    blocked = set()
    for old_key, group in legacy_groups.items():
        keys = sorted({key for key, _video, _ordinal in group})
        if len(keys) > 1 and any(ordinal for _key, _video, ordinal in group):
            detail = "、".join(f"S{s:02d}E{e:02d}" for s, e in keys)
            for key, video, _ordinal in group:
                blocked.add(video)
                ref = identify_episode(video, series_dir)
                uncertain.append((video, EpisodeRef(ref.season, ref.episode, False,
                    "序数季数重分桶待确认：旧同集候选现分为 " + detail + "；未核验作品/编号对应，不自动选取")))
    if blocked:
        by_key = {key: [v for v in videos if v not in blocked]
                  for key, videos in by_key.items() if any(v not in blocked for v in videos)}
    return by_key, uncertain


def _plan_series_impl(
    src_series: Path,
    dst_series: Path,
    layout: str,
    existing: bool,
    probe: Optional[ProbeFunc],
    match_note: str = "",
    compute_hashes: bool = True,
    log: Optional[Callable[[str], None]] = None,
    extra_sources: Optional[Sequence[Path]] = None,
) -> List[UpgradeItem]:
    items: List[UpgradeItem] = []
    source_dirs = [src_series, *(extra_sources or ())]
    src_index, src_uncertain = _merge_episode_indexes(source_dirs)
    dst_index, dst_uncertain = _index_episodes(dst_series) if existing and dst_series.is_dir() else ({}, [])
    _progress(
        log,
        f"  识别到来源 {len(src_index)} 集、目标 {len(dst_index)} 集"
        + (f"，来源待确认 {len(src_uncertain)}" if src_uncertain else ""),
    )

    for video, ref in src_uncertain:
        items.append(UpgradeItem(
            action="needs_review", src_series=src_series, dst_series=dst_series,
            src_video=video, episode=ref, layout=layout,
            src_subs=sidecar_subtitles(video),
            reason=f"来源集数无法确定（{ref.reason}），不自动合并: {video.name}",
        ))

    if existing:
        for video, ref in dst_uncertain:
            # 仅作提示，不阻塞已识别集的处理
            items.append(UpgradeItem(
                action="needs_review", src_series=src_series, dst_series=dst_series,
                dst_video=video, episode=ref, layout=layout,
                dst_subs=sidecar_subtitles(video),
                reason=f"目标库有无法识别集数的文件（{ref.reason}），已跳过该文件: {video.name}",
            ))

    # 明确矛盾的目标准季号不能被当作空的
    # 集位；本系列所有已知来源候选都保持只审不执行。
    season_blockers = [(v, ref) for v, ref in dst_uncertain
                       if "季数证据冲突" in ref.reason or "季数标记不支持" in ref.reason or "序数季数重分桶待确认" in ref.reason or "multi_episode" in ref.reason]
    if season_blockers:
        detail = "；".join(f"{v.name}: {ref.reason}" for v, ref in season_blockers)
        for key, src_videos in sorted(src_index.items()):
            for video in src_videos:
                items.append(UpgradeItem(
                    action="needs_review", src_series=src_series, dst_series=dst_series,
                    src_video=video, dst_video=season_blockers[0][0],
                    episode=identify_episode(video, src_series), layout=layout,
                    src_subs=sidecar_subtitles(video),
                    reason=("目标库多集标记待确认（multi_episode），无法排除同集冲突，不自动处理：" if any("multi_episode" in r.reason for _, r in season_blockers) else "目标库季度身份待确认，无法排除同集冲突，不自动处理：") + detail,
                ))
        return items

    for key, src_videos in sorted(src_index.items()):
        ref = identify_episode(src_videos[0], src_series)
        dst_videos = dst_index.get(key, [])
        if len(dst_videos) > 1:
            items.append(UpgradeItem(
                action="needs_review", src_series=src_series, dst_series=dst_series,
                src_video=src_videos[0], dst_video=dst_videos[0], episode=ref, layout=layout,
                reason=f"{ref.label()} 目标库存在多个文件，不自动处理: " + "、".join(p.name for p in dst_videos),
            ))
            continue

        chosen_src, src_choice_note = _choose_src_video(src_videos, probe)
        if chosen_src is None:
            items.append(UpgradeItem(
                action="needs_review", src_series=src_series, dst_series=dst_series,
                src_video=src_videos[0], episode=ref, layout=layout,
                reason=src_choice_note or "来源同一集有多个文件且无法自动取舍",
            ))
            continue

        src_subs = sidecar_subtitles(chosen_src)
        src_assets = sidecar_archives(chosen_src)
        src_hash = ""
        if compute_hashes:
            try:
                src_hash = _maybe_sha256(chosen_src, True)
            except OSError as exc:
                items.append(UpgradeItem(
                    action="needs_review", src_series=src_series, dst_series=dst_series,
                    src_video=chosen_src, episode=ref, layout=layout, src_subs=src_subs,
                    reason=f"无法读取来源文件哈希: {exc}",
                ))
                continue

        if not dst_videos:
            dest_final = planned_dest_path(dst_series, layout, ref, chosen_src, None)
            reason = "目标库尚缺此集，将复制过去"
            if not existing:
                reason = "目标库尚无此系列，将按新系列复制" + (f"（{match_note}）" if match_note else "")
            if src_choice_note:
                reason += f"；{src_choice_note}"
            items.append(UpgradeItem(
                action="add", src_series=src_series, dst_series=dst_series,
                src_video=chosen_src, dest_final=dest_final, episode=ref,
                reason=reason, src_subs=src_subs, src_assets=src_assets, src_hash=src_hash, layout=layout,
            ))
            continue

        dst_video = dst_videos[0]
        dst_subs = sidecar_subtitles(dst_video)
        dst_assets = sidecar_archives(dst_video)
        dst_hash = ""
        if compute_hashes:
            try:
                dst_hash = _maybe_sha256(dst_video, True)
            except OSError as exc:
                items.append(UpgradeItem(
                    action="needs_review", src_series=src_series, dst_series=dst_series,
                    src_video=chosen_src, dst_video=dst_video, episode=ref, layout=layout,
                    src_subs=src_subs, dst_subs=dst_subs, src_hash=src_hash,
                    reason=f"无法读取目标文件哈希: {exc}",
                ))
                continue
            if src_hash and dst_hash and src_hash == dst_hash:
                items.append(UpgradeItem(
                    action="skip_same", src_series=src_series, dst_series=dst_series,
                    src_video=chosen_src, dst_video=dst_video, dest_final=dst_video,
                    episode=ref, reason="来源与目标内容哈希相同，已同步，跳过",
                    src_subs=src_subs, dst_subs=dst_subs, src_hash=src_hash, dst_hash=dst_hash,
                    layout=layout,
                ))
                continue

        if probe is None:
            items.append(UpgradeItem(
                action="needs_review", src_series=src_series, dst_series=dst_series,
                src_video=chosen_src, dst_video=dst_video, episode=ref, layout=layout,
                src_subs=src_subs, dst_subs=dst_subs, src_hash=src_hash, dst_hash=dst_hash,
                reason="未找到 ffprobe，无法比较画质，保留目标库原片",
            ))
            continue

        _progress(log, f"  探测画质: {ref.label()}（{chosen_src.name} / {dst_video.name}）")
        src_info = probe(chosen_src)
        dst_info = probe(dst_video)
        src_score = score_media(src_info, chosen_src.name, src_subs)
        dst_score = score_media(dst_info, dst_video.name, dst_subs)
        action, reason = compare_quality(src_score, dst_score, src_info, dst_info)
        if src_choice_note:
            reason = reason + f"；{src_choice_note}"
        dest_final = planned_dest_path(dst_series, layout, ref, chosen_src, dst_video)
        collision = dest_final != dst_video and dest_final.exists()
        if collision and (not compute_hashes or not src_hash or _maybe_sha256(dest_final, True) != src_hash):
            items.append(UpgradeItem(
                action="needs_review", src_series=src_series, dst_series=dst_series,
                src_video=chosen_src, dst_video=dst_video, dest_final=dest_final,
                episode=ref, layout=layout, src_subs=src_subs, dst_subs=dst_subs,
                src_hash=src_hash, dst_hash=dst_hash, src_score=src_score, dst_score=dst_score,
                reason=f"扩展名变更后的目标路径已存在其他文件: {dest_final.name}",
            ))
            continue
        mapped = "replace" if action == "replace" else "keep"
        if action == "veto":
            mapped = "needs_review" if not src_info.ok or not dst_info.ok else "keep"
        items.append(UpgradeItem(
            action=mapped, src_series=src_series, dst_series=dst_series,
            src_video=chosen_src, dst_video=dst_video, dest_final=dest_final,
            episode=ref, reason=reason, src_score=src_score, dst_score=dst_score,
            src_subs=src_subs, dst_subs=dst_subs, src_assets=src_assets, dst_assets=dst_assets,
            src_hash=src_hash, dst_hash=dst_hash, layout=layout,
        ))
    return items


def _choose_src_video(videos: List[Path], probe: Optional[ProbeFunc]) -> Tuple[Optional[Path], str]:
    if len(videos) == 1:
        return videos[0], ""
    if probe is None:
        return None, "同一集有多个来源文件且无法探测画质，需人工确认: " + "、".join(p.name for p in videos)
    scored: List[Tuple[int, Path]] = []
    failed = []
    for video in videos:
        info = probe(video)
        if not info.ok:
            failed.append(video.name)
            continue
        scored.append((score_media(info, video.name, sidecar_subtitles(video)).total, video))
    if failed:
        return None, "同一集存在探测失败的来源，不能基于不完整证据选片: " + "、".join(failed)
    scored.sort(key=lambda x: x[0], reverse=True)
    if len(scored) > 1 and scored[0][0] - scored[1][0] < REPLACE_MARGIN:
        return None, "同一集有多个来源且分差接近，需人工确认: " + "、".join(p.name for p in videos)
    note = f"同一集多个来源，已选分数更高的 {scored[0][1].name}"
    if failed:
        note += f"（探测失败已忽略: {', '.join(failed)}）"
    return scored[0][1], note


# ---------------------------------------------------------------------------
# 执行与归档（不删除视频）
# ---------------------------------------------------------------------------

def archived_filename(path: Path) -> str:
    return f"{path.stem}.replaced{path.suffix}"


def archive_target(library_file: Path, library_root: Path, archive_root: Path) -> Path:
    try:
        rel = library_file.resolve().relative_to(Path(library_root).resolve())
    except ValueError:
        rel = Path(library_file.name)
    target = Path(archive_root) / rel.parent / archived_filename(library_file)
    return unique_path(target)


def relative_to_library(path: Path, library_root: Path) -> str:
    try:
        return str(path.resolve().relative_to(Path(library_root).resolve()))
    except ValueError:
        return path.name



def _subtitle_extra(item: "UpgradeItem", archive_root: Path, dest_sub: Path, dst_root: Path, **more) -> dict:
    extra = {
        "reason": item.reason,
        "archive_root": str(archive_root),
        "episode": item.episode.label() if item.episode else "",
        "layout": item.layout,
        "role": more.pop("role", "new_copy"),
        "dest_rel": relative_to_library(dest_sub, dst_root),
    }
    extra.update(more)
    return extra


def _rename_planned_original(path, target, kind, item, recorder, extra):
    expected=item.plan_stats.get(str(path))
    if not recorder.dry_run and expected is None:
        recorder.record('rename',kind,path,target,ok=False,error='planned original absent/unbound; refuse newly appeared file',extra=extra)
        return False
    return recorder.rename(path,target,kind,extra=extra,expected_source_stamp=expected,
                           expected_source_hash=item.dst_hash if path==item.dst_video else None)


def _archive_existing_dest(path: Path, dst_root: Path, archive_root: Path, recorder: FileOpRecorder, item: "UpgradeItem", *, kind: str = "replaced_subtitle") -> bool:
    """目标库已有同路径文件时先归档，绝不原地覆盖。预览时若已计划迁走则视为腾空。"""
    path = Path(path)
    if not path.exists():
        return True
    if recorder.dry_run and recorder._planned_vacated(path):
        return True
    target = archive_target(path, dst_root, archive_root)
    old_hash = ""
    if not recorder.dry_run:
        try:
            old_hash = file_sha256(path)
        except OSError:
            pass
    extra = _subtitle_extra(item, archive_root, path, dst_root, role="replaced_original", old_hash=old_hash)
    return _rename_planned_original(path, target, kind, item, recorder, extra)


def _copy_new_sidecars(item: "UpgradeItem", src_video: Path, dest_final: Path, dst_root: Path, archive_root: Path, recorder: FileOpRecorder) -> None:
    """把来源外挂字幕与同名 zip/rar/7z 附件复制到目标库，各自哈希记入日志供回滚。"""
    for sub in item.src_subs:
        dest_sub = dest_final.parent / dest_sidecar_name(sub, src_video, dest_final)
        if not _archive_existing_dest(dest_sub, dst_root, archive_root, recorder, item):
            continue
        extra = _subtitle_extra(item, archive_root, dest_sub, dst_root, role="new_copy")
        recorder.copy(sub, dest_sub, "upgrade_subtitle", extra=extra)
    for asset in item.src_assets:
        dest_asset = dest_final.parent / dest_sidecar_name(asset, src_video, dest_final)
        if not _archive_existing_dest(dest_asset, dst_root, archive_root, recorder, item, kind="replaced_asset"):
            continue
        extra = _subtitle_extra(item, archive_root, dest_asset, dst_root, role="new_asset")
        recorder.copy(asset, dest_asset, "upgrade_asset", extra=extra)


def execute_plan(
    items: Sequence[UpgradeItem],
    dst_root: Path,
    archive_root: Path,
    recorder: FileOpRecorder,
) -> None:
    dst_root = Path(dst_root)
    archive_root = Path(archive_root)
    if not recorder.dry_run:
        recorder.ensure_journal(archive_root / journal_name("upgrade_ops"))
    for item in items:
        if not item.auto_ok:
            continue
        if recorder.dry_run:
            if item.action == "replace":
                _execute_replace(item, dst_root, archive_root, recorder)
            else:
                _execute_add(item, dst_root, archive_root, recorder)
        else:
            before_ops = len(recorder.ops)
            _execute_guarded(item, dst_root, archive_root, recorder)
            if any(not op.get("ok") for op in recorder.ops[before_ops:]):
                break  # 失败即停：一次提交失败后不再继续下一组
            # 只把本进程已记录到日志的写入与随后预期的清单核对。
            for later in items:
                for folder, signature in list(later.target_inventory.items()):
                    expected = dict(signature)
                    for op in recorder.ops[before_ops:]:
                        if not op.get('ok') or op.get('skipped'):
                            continue
                        if op.get('op') == 'rename':
                            expected.pop(op.get('src'), None)
                        dest = op.get('dst')
                        if dest and Path(folder) in Path(dest).parents and is_video_file(Path(dest).name):
                            expected[dest] = file_stamp(Path(dest))
                    later.target_inventory[folder] = tuple(sorted(expected.items(), key=lambda kv: kv[0].lower()))


def _base_extra(item: UpgradeItem, archive_root: Path, dst_root: Path, **more) -> dict:
    extra = {
        "reason": item.reason,
        "archive_root": str(archive_root),
        "episode": item.episode.label() if item.episode else "",
        "layout": item.layout,
    }
    if item.src_hash:
        extra["src_hash"] = item.src_hash
    if item.dst_hash:
        extra["old_hash"] = item.dst_hash
    extra.update(more)
    return extra


def _execute_replace(item: UpgradeItem, dst_root: Path, archive_root: Path, recorder: FileOpRecorder) -> None:
    src_video = item.src_video
    dst_video = item.dst_video
    dest_final = item.dest_final or dst_video
    if src_video is None or dst_video is None or dest_final is None:
        recorder.record("copy", "upgrade_video", src_video, dest_final, ok=False, error="missing path")
        return
    extra = _base_extra(item, archive_root, dst_root, dest_rel=relative_to_library(dest_final, dst_root))

    archive_video = archive_target(dst_video, dst_root, archive_root)
    if item.dst_hash:
        old_hash = item.dst_hash
    elif recorder.dry_run:
        old_hash = ""
    else:
        old_hash = file_sha256(dst_video) if dst_video.exists() else ""
    if not _rename_planned_original(
        dst_video, archive_video, "replaced_video", item, recorder,
        {**extra, "old_hash": old_hash, "role": "replaced_original"},
    ):
        return
    archived_subs = []
    for sub in item.dst_subs:
        sub_arch = archive_target(sub, dst_root, archive_root)
        if _rename_planned_original(sub, sub_arch, "replaced_subtitle", item, recorder, {**extra, "role": "replaced_original"}):
            archived_subs.append((sub, sub_arch))
        else:
            return
    for asset in item.dst_assets:
        asset_arch = archive_target(asset, dst_root, archive_root)
        if not _rename_planned_original(asset, asset_arch, "replaced_asset", item, recorder, {**extra, "role": "replaced_original"}):
            return

    if dest_final.exists() and dest_final.resolve() != dst_video.resolve():
        recorder.record("copy", "upgrade_video", src_video, dest_final, ok=False, error="destination exists", extra=extra)
        return

    if not recorder.copy(src_video, dest_final, "upgrade_video", extra={**extra, "role": "new_copy", "src_hash": item.src_hash}):
        return
    _copy_new_sidecars(item, src_video, dest_final, dst_root, archive_root, recorder)


def _execute_add(item: UpgradeItem, dst_root: Path, archive_root: Path, recorder: FileOpRecorder) -> None:
    src_video = item.src_video
    dest_final = item.dest_final
    if src_video is None or dest_final is None:
        recorder.record("copy", "upgrade_video", src_video, dest_final, ok=False, error="missing path")
        return
    extra = _base_extra(item, archive_root, dst_root, dest_rel=relative_to_library(dest_final, dst_root), role="new_copy")
    if dest_final.exists():
        if not recorder.dry_run:
            try:
                current = file_sha256(dest_final)
                expected = item.src_hash or file_sha256(src_video)
                if current == expected:
                    recorder.record("copy", "upgrade_video", src_video, dest_final, ok=True, extra={**extra, "skipped": "already present"})
                    return
            except OSError:
                pass
        recorder.record("copy", "upgrade_video", src_video, dest_final, ok=False, error="destination exists", extra=extra)
        return
    if not recorder.copy(src_video, dest_final, "upgrade_video", extra=extra):
        return
    _copy_new_sidecars(item, src_video, dest_final, dst_root, archive_root, recorder)


def write_manifest(path: Path, payload: dict) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    return path


# ---------------------------------------------------------------------------
# 预览输出与 CLI
# ---------------------------------------------------------------------------

def _item_scores_line(item: UpgradeItem) -> List[str]:
    lines = []
    if item.src_score:
        lines.append(f"    新: {item.src_score.summary()}")
    if item.dst_score:
        lines.append(f"    旧: {item.dst_score.summary()}")
    return lines


ACTION_LABELS = {
    "replace": "替换",
    "add": "新增",
    "keep": "保留目标",
    "skip_same": "相同跳过",
    "needs_review": "待确认",
}



def _summarize_review_reasons(items: Sequence[UpgradeItem]) -> str:
    """紧凑的预览分类汇总；按首个命中的分类计数，保证合计一致。"""
    buckets = [
        ("同一轮多个来源", "同轮重复写入"),
        ("其他同名目标目录", "同名目标冲突"),
        ("续作季号标记待确认", "续作标记/季号待确认"),
        ("来源集数无法确定", "来源集数不明"),
        ("目标库存在多个文件", "目标多文件同集"),
        ("年份冲突", "年份冲突"),
        ("文件为空", "文件为空"),
        ("未完成", "未完成文件"),
        ("探测失败", "探测失败"),
        ("不自动合并", "标题不自动合并"),
    ]
    tallies = {label: 0 for _, label in buckets}
    other = 0
    for it in items:
        if it.action != "needs_review":
            continue
        reason = it.reason or ""
        hit = next((label for needle, label in buckets if needle in reason), None)
        if hit:
            tallies[hit] += 1
        else:
            other += 1
    parts = [f"{label} {n}" for label, n in tallies.items() if n]
    if other:
        parts.append(f"其他 {other}")
    return "、".join(parts)


def _update_upgrade_preview_pointer(archive_root: Path, manifest_path: Optional[Path] = None, ops_path: Optional[Path] = None) -> Optional[Path]:
    """若归档位于 local_backups 下，则更新最新预览指针；绝不删除旧日志。"""
    archive_root = Path(archive_root)
    parent = archive_root.parent
    if parent.name != "local_backups":
        return None
    pointer = parent / "upgrade_preview_YZ_latest.txt"
    log_path = archive_root.with_name(archive_root.name + ".log")
    lines = [str(log_path), str(archive_root)]
    if manifest_path:
        lines.append(str(manifest_path))
    if ops_path:
        lines.append(str(ops_path))
    pointer.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return pointer


def format_plan(items: Sequence[UpgradeItem], src_root: Path, dst_root: Path, archive_root: Path, dry_run: bool) -> str:
    lines = [
        "=" * 60,
        f"动漫批量重命名工具 {VERSION}",
        "片源质量比对升级",
        "=" * 60,
        f"来源: {src_root}",
        f"目标库: {dst_root}",
        f"归档: {archive_root}" + ("（预览模式不会创建）" if dry_run else ""),
        f"模式: {'预览' if dry_run else '执行'}",
        "说明: 默认只预览；替换会把旧片源迁到库外归档，不删除视频。跨盘复制后校验 SHA-256。",
        "=" * 60,
    ]
    grouped: Dict[str, List[UpgradeItem]] = {}
    order: List[str] = []
    for item in items:
        key = str(item.src_series)
        if key not in grouped:
            grouped[key] = []
            order.append(key)
        grouped[key].append(item)

    counts = {k: 0 for k in ACTION_LABELS}
    for key in order:
        group = grouped[key]
        first = group[0]
        dst_name = first.dst_series.name if first.dst_series is not None else "(无)"
        layout = first.layout or detect_layout(first.dst_series) if first.dst_series else first.layout
        lines.append(f"\n[系列] {first.src_series.name}  →  {dst_name}")
        if layout:
            layout_cn = {"season": "Season 子目录", "flat": "扁平（无 Season）", "mixed": "混合", "new": "新系列", "empty": "空目录"}.get(layout, layout)
            lines.append(f"  布局: {layout_cn}")
        for item in group:
            counts[item.action] = counts.get(item.action, 0) + 1
            label = ACTION_LABELS.get(item.action, item.action)
            ep = item.episode.label() if item.episode else "—"
            lines.append(f"  {ep}  {label}")
            if item.src_video:
                lines.append(f"    来源: {item.src_video}")
            if item.dst_video:
                lines.append(f"    目标: {item.dst_video}")
            if item.dest_final and item.action in {"replace", "add"}:
                lines.append(f"    写入: {item.dest_final}")
            lines.extend(_item_scores_line(item))
            if item.reason:
                lines.append(f"    理由: {item.reason}")
            if item.src_subs and item.action in {"replace", "add"}:
                lines.append("    将随视频复制字幕: " + "、".join(p.name for p in item.src_subs))
            if item.dst_subs and item.action == "replace":
                lines.append("    将归档旧字幕: " + "、".join(p.name for p in item.dst_subs))
            if item.src_assets and item.action in {"replace", "add"}:
                lines.append("    将随视频复制附件: " + "、".join(p.name for p in item.src_assets))
            if item.dst_assets and item.action == "replace":
                lines.append("    将归档旧附件: " + "、".join(p.name for p in item.dst_assets))

    lines.append("\n" + "=" * 60)
    lines.append(
        "  汇总: 替换 {replace}  新增 {add}  保留目标 {keep}  相同跳过 {skip_same}  待确认 {needs_review}".format(**{k: counts.get(k, 0) for k in ACTION_LABELS})
    )
    review_summary = _summarize_review_reasons(items)
    if review_summary:
        lines.append("  待确认构成: " + review_summary)
    auto_n = counts.get("replace", 0) + counts.get("add", 0)
    if dry_run:
        lines.append("  当前是预览，不会复制、归档或修改来源/目标库中的视频。")
        lines.append("  预览不计算整文件哈希，「相同跳过」将在 --execute 时按哈希确认。")
        if auto_n:
            lines.append("  确认后执行: python anime_renamer.py upgrade --from <来源> --to <目标库> --execute")
    else:
        lines.append(f"  将执行 {auto_n} 项复制/归档；待确认与保留项不会改动。")
    lines.append("=" * 60)
    return "\n".join(lines) + "\n"


def _stamp() -> str:
    return time.strftime("%Y%m%d_%H%M%S")


def run_upgrade(
    src: str,
    dst: str,
    archive: str = "",
    ffprobe: str = "",
    dry_run: bool = True,
    yes: bool = False,
    dest_layout: str = "follow",
    probe: Optional[ProbeFunc] = None,
    confirm: bool = True,
    *, input_fn=None, qb_cli_overrides=None,
) -> int:
    src_root = Path(src)
    dst_root = Path(dst)
    if not src_root.is_dir():
        print(f"来源目录不存在或不是文件夹: {src_root}")
        return 2
    if not dst_root.is_dir():
        print(f"目标库目录不存在或不是文件夹: {dst_root}")
        return 2

    ffprobe_path = resolve_ffprobe(ffprobe)
    if probe is None:
        if ffprobe_path is None:
            print("警告: 未找到 ffprobe，无法比较画质；已有集将不会自动替换，仍可规划新增缺失集。")
            print("      可用 --ffprobe 指定路径。")

            def probe(path: Path) -> MediaInfo:  # noqa: F811
                return MediaInfo(ok=False, error="未找到 ffprobe", size=_safe_size(path))
        else:
            def probe(path: Path, _tool=ffprobe_path) -> MediaInfo:  # noqa: F811
                return probe_media(path, _tool)

    def log(message: str) -> None:
        print(message, flush=True)

    log(f"动漫批量重命名工具 {VERSION} — 片源比对升级（{'预览' if dry_run else '执行'}）")
    log(f"来源: {src_root}")
    log(f"目标: {dst_root}")
    if dry_run:
        log("预览模式：规划阶段和记录操作都不会计算整文件哈希，哈希校验留到 --execute。")
    log("开始规划…")
    items = plan_upgrade(
        src_root, dst_root, dest_layout_flag=dest_layout, probe=probe,
        compute_hashes=not dry_run, log=log, qb_cli_overrides=qb_cli_overrides,
    )
    stamp = _stamp()
    archive_root = Path(archive) if archive else default_archive_root(dst_root, stamp)
    log("规划完成，正在汇总…")
    print(format_plan(items, src_root, dst_root, archive_root, dry_run=dry_run), end="", flush=True)

    auto_items = [it for it in items if it.auto_ok]
    if not dry_run and not auto_items:
        print("没有可自动执行的替换或新增。")
        return 0
    if not dry_run and confirm and not _confirm_or_yes(yes, "比对升级（复制新片并归档旧片，不删除视频）", **({"input_fn": input_fn} if input_fn is not None else {})):
        print("已取消")
        return 0

    recorder = FileOpRecorder(dry_run=dry_run, journal_path=archive_root / f"upgrade_ops_{stamp}.jsonl")
    if not dry_run:
        archive_root.mkdir(parents=True, exist_ok=True)
        log(f"开始执行 {len(auto_items)} 项复制/归档（将计算并校验 SHA-256）…")
    elif auto_items:
        log(f"预览模式记录 {len(auto_items)} 项计划操作（不计算哈希、不改文件）…")
    execute_plan(auto_items, dst_root, archive_root, recorder)

    ops_path = None
    if not dry_run or archive:
        # 预览只有在明确指定了 --archive 时才写日志，避免在目标库同级自动建目录。
        log_dir = archive_root if (not dry_run or archive) else None
        if log_dir is not None:
            if dry_run:
                Path(log_dir).mkdir(parents=True, exist_ok=True)
            ops_path = Path(log_dir) / f"upgrade_ops_{stamp}.jsonl"
            log("正在写入操作日志和清单…")
            if not dry_run and recorder.journal_path is not None:
                ops_path = recorder.journal_path
            recorder.save_jsonl(ops_path)
            from upgrade_review import item_audit_fields
            manifest = {
                "version": VERSION,
                "created": time.strftime("%Y-%m-%d %H:%M:%S"),
                "src": str(src_root),
                "dst": str(dst_root),
                "archive_root": str(archive_root),
                "mode": "preview" if dry_run else "execute",
                "ffprobe": str(ffprobe_path) if ffprobe_path else "",
                "counts": {
                    key: sum(1 for it in items if it.action == key)
                    for key in ACTION_LABELS
                },
                "items": [
                    {
                        **item_audit_fields(it),
                        "action": it.action,
                        "episode": it.episode.label() if it.episode else "",
                        "src_video": str(it.src_video) if it.src_video else "",
                        "dst_video": str(it.dst_video) if it.dst_video else "",
                        "dest_final": str(it.dest_final) if it.dest_final else "",
                        "reason": it.reason,
                        "src_hash": it.src_hash,
                        "dst_hash": it.dst_hash,
                        "layout": it.layout,
                        "plan_stats": {} if dry_run else it.plan_stats,
                        "target_inventory": {} if dry_run else it.target_inventory,
                    }
                    for it in items
                ],
            }
            man_path = Path(log_dir) / f"upgrade_manifest_{stamp}.json"
            write_manifest(man_path, manifest)
            from upgrade_review import write_review_exports
            for review_path in write_review_exports(log_dir, stamp, manifest):
                print(f"审核导出: {review_path}")
            pointer = _update_upgrade_preview_pointer(archive_root, man_path, ops_path)
            print(f"操作日志（用于回滚）已保存到: {ops_path}")
            print(f"清单: {man_path}")
            if pointer:
                print(f"最新预览指针: {pointer}（未删除旧日志）")
            print(f"回滚预览: python anime_renamer.py --rollback \"{ops_path}\"")
            if not dry_run:
                print(f"确认后执行回滚: python anime_renamer.py --rollback \"{ops_path}\" --execute")
    return 1 if not dry_run and any(not op.get("ok") for op in recorder.ops) else 0


def build_upgrade_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="anime_renamer.py upgrade",
        description=f"动漫批量重命名工具 {VERSION} — 片源质量比对升级（默认只预览，不改文件）",
    )
    parser.add_argument("--from", dest="src", required=True, help="新下载 / 来源目录")
    parser.add_argument("--to", dest="dst", required=True, help="已归档的目标库目录")
    parser.add_argument(
        "--archive", default="",
        help="旧片源归档根目录（默认在目标库同级的 <库名>_replaced/<时间戳>，位于刮削根目录外）",
    )
    parser.add_argument("--ffprobe", default="", help="ffprobe 可执行文件路径（默认自动查找）")
    parser.add_argument(
        "--dest-layout", choices=["follow", "season", "flat"], default="follow",
        help="仅影响目标库尚不存在的新系列：follow/season=标准 Season NN，flat=扁平；已有系列始终跟随其现有布局",
    )
    parser.add_argument("--qb-url", type=str, default=None,
                        help="可选：qBittorrent Web 地址（也可设环境变量 QB_URL）；提供后未下载完的来源视频及其条目保持待确认，不自动新增/替换")
    parser.add_argument("--qb-username", type=str, default=None,
                        help="qBittorrent Web 用户名（可选；环境变量 QB_USERNAME；免认证局域网可不填）")
    parser.add_argument("--qb-password", type=str, default=None,
                        help="qBittorrent Web 密码（可选；建议用环境变量 QB_PASSWORD；不会写入日志或清单）")
    parser.add_argument("--qb-save-path", type=str, default=None,
                        help="qB 容器内的保存根（如 /downloads；环境变量 QB_SAVE_PATH）")
    parser.add_argument("--qb-local-root", type=str, default=None,
                        help="本机看到的、与 qB 保存根对应的来源目录（环境变量 QB_LOCAL_ROOT）；留空＝本次 --from 目录")
    parser.add_argument("--execute", action="store_true", help="实际执行复制与归档（默认只预览）")
    parser.add_argument("--yes", "-y", action="store_true", help="与 --execute 一起使用时跳过确认提示")
    parser.add_argument("--test", "-t", action="store_true", help="预览模式（默认就是预览，保留此参数以兼容习惯）")
    return parser


def run_upgrade_cli(argv: Optional[Sequence[str]] = None, *, input_fn=None, upgrade_runner=None) -> int:
    """共享 CLI/界面适配器；依赖是内部接缝，不是 CLI 开关。"""
    parser = build_upgrade_parser()
    args = parser.parse_args(list(argv) if argv is not None else sys.argv[2:])
    if args.test and args.execute:
        parser.error("不能同时使用 --test 和 --execute")
    dry_run = not args.execute
    runner = run_upgrade if upgrade_runner is None else upgrade_runner
    kwargs = dict(
        src=args.src,
        dst=args.dst,
        archive=args.archive,
        ffprobe=args.ffprobe,
        dry_run=dry_run,
        yes=args.yes,
        dest_layout=args.dest_layout,
    )
    if input_fn is not None:
        kwargs["input_fn"] = input_fn
    qb_values = dict(
        url=args.qb_url, username=args.qb_username, password=args.qb_password,
        save_path=args.qb_save_path, local_root=args.qb_local_root,
    )
    if any(v is not None and str(v).strip() for v in qb_values.values()):
        kwargs["qb_cli_overrides"] = qb_values
    return runner(**kwargs)


if __name__ == "__main__":
    sys.exit(run_upgrade_cli(sys.argv[1:]))
