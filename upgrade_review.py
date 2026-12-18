# 只读审核序列化：不决定、也不执行任何媒体操作。
import csv
import hashlib
import json
from collections import Counter, defaultdict
from pathlib import Path, PureWindowsPath


def path_name(value):
    text = str(value or "")
    return (PureWindowsPath(text) if "\\" in text else Path(text)).name if text else ""


def reason_code(action, reason):
    for token, code in [("conversion_identity_collision", "conversion_identity_collision"), ("unsafe_component_collision", "unsafe_component_collision"), ("bundle_collision", "bundle_collision"), ("sidecar_tag_ambiguous", "sidecar_tag_ambiguous"), ("sidecar_owner_ambiguous", "sidecar_owner_ambiguous"), ("unsafe_component", "unsafe_component"), ("序数季数重分桶待确认", "season_repartition_review"), ("季数证据冲突", "season_evidence_conflict"), ("季数标记不支持", "season_marker_unsupported"), ("multi_episode", "multi_episode"), ("named_part_identity", "named_part_identity"), ("续作季号标记待确认", "sequel_mark_guard"), ("文件标题与系列身份冲突", "filename_series_conflict"), ("新系列多目标身份待确认", "new_target_identity_conflict"), ("同一轮多个来源", "same_run_collision"), ("其他同名目标目录", "peer_target_conflict"), ("来源集数无法确定", "source_episode_unknown"), ("目标库存在多个文件", "target_episode_multiple"), ("年份冲突", "year_conflict"), ("探测失败", "probe_failed"), ("不自动合并", "title_review"), ("分差接近", "source_quality_tie"), ("无法识别集数", "target_episode_unknown"), ("混合结构", "mixed_layout"), ("未完成", "partial_download"), ("文件为空", "empty_file"), ("新系列", "new_series_current_name"), ("尚缺此集", "missing_episode")]:
        if token in reason:
            return code
    return {"replace": "quality_replace", "keep": "quality_keep", "skip_same": "same_bytes"}.get(action, "manual_review_other")


def item_audit_fields(item):
    source, target = str(item.src_series or ""), str(item.dst_series or "")
    candidates = sorted(set(str(p) for p in item.candidate_targets if p))
    scope = "new_series_current_name" if "目标库尚无此系列" in item.reason else ("existing_series" if target else "unresolved")
    identity = [item.action, source, target, str(item.src_video or ""), str(item.dst_video or ""), str(item.dest_final or ""), item.episode.label() if item.episode else "", item.reason]
    digest = hashlib.sha256(json.dumps(identity, ensure_ascii=False, separators=(",", ":")).encode("utf-8")).hexdigest()[:24]
    inventory = item.source_inventory
    return {"source_inventory": inventory,
            "source_group_id": inventory.get("group_id", ""),
            "source_coverage": inventory.get("status", "not_collected"),
            "source_files": [f["path"] for f in inventory.get("files", [])],
            "identity_evidence": item.identity_evidence, "audit_id": digest, "src_series": source, "src_series_name": path_name(source), "dst_series": target, "dst_series_name": path_name(target), "candidate_targets": candidates, "assignment_scope": scope, "reason_code": reason_code(item.action, item.reason), "src_subs": [str(p) for p in item.src_subs], "dst_subs": [str(p) for p in item.dst_subs], "src_quality": item.src_score.summary() if item.src_score else "", "dst_quality": item.dst_score.summary() if item.dst_score else "", "src_score": item.src_score.total if item.src_score else None, "dst_score": item.dst_score.total if item.dst_score else None}


COLUMNS = ["audit_id", "action", "src_series", "dst_series", "candidate_targets", "assignment_scope", "episode", "reason_code", "reason", "src_video", "dst_video", "dest_final", "src_score", "dst_score", "src_quality", "dst_quality", "src_subs", "dst_subs", "identity_evidence", "source_group_id", "source_coverage", "source_files", "source_inventory"]


def _cell(value):
    text = json.dumps(value, ensure_ascii=False) if isinstance(value, (list, dict)) else str(value if value is not None else "")
    return "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text


def _csv(path, rows, fields):
    with path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows({k: _cell(row.get(k, "")) for k in fields} for row in rows)


def _md(value):
    return str(value if value is not None else "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("|", "\\|").replace("\r", " ").replace("\n", "<br>")


def write_review_exports(directory, stamp, manifest):
    directory = Path(directory)
    rows = manifest["items"]
    files = []
    for label, subset in [("plan", rows), ("reviews", [r for r in rows if r["action"] == "needs_review"]), ("replacements", [r for r in rows if r["action"] == "replace"])]:
        p = directory / f"upgrade_{label}_{stamp}.csv"
        _csv(p, subset, COLUMNS)
        files.append(p)
    groups = defaultdict(list)
    for row in rows:
        if row["action"] == "add":
            groups[(row["src_series"], row["dst_series"], row["assignment_scope"])].append(row)
    grouped = []
    for (src, dst, scope), members in sorted(groups.items()):
        grouped.append({"src_series": src, "dst_series": dst, "assignment_scope": scope, "count": len(members), "episodes": [m["episode"] for m in members], "reasons": sorted(set(m["reason"] for m in members)), "source_video_parents": sorted(set(str(PureWindowsPath(m["src_video"]).parent if "\\" in m["src_video"] else Path(m["src_video"]).parent) for m in members))})
    p = directory / f"upgrade_add_groups_{stamp}.csv"
    _csv(p, grouped, ["src_series", "dst_series", "assignment_scope", "count", "episodes", "reasons", "source_video_parents"])
    files.append(p)
    lines = ["# 执行前人工审核（不是执行许可）", "", "预览不能证明 qB 下载完成、视频内容完整或作品身份。新系列仅沿用当前目录/发布名，不是 TMDB 官方重命名。", "", "CSV 为 UTF-8 BOM，可能的公式单元格加单引号；JSON 保留原文。audit_id 为描述摘要，不是文件哈希或完成证明。", "", "计数: " + json.dumps(dict(Counter(r["action"] for r in rows)), ensure_ascii=False), "", "## 替换逐项", "", "| 来源系列 / 视频 | 目标系列 / 视频 | 集 | 新/旧画质 | 理由 |", "|---|---|---|---|---|"]
    for row in rows:
        if row["action"] == "replace":
            lines.append("| " + " | ".join(_md(v) for v in [row["src_series"] + " / " + row["src_video"], row["dst_series"] + " / " + row["dst_video"], row["episode"], row["src_quality"] + " / " + row["dst_quality"], row["reason"]]) + " |")
    lines += ["", "## 新增分组（全部）", "", "| 来源 | 目标 | 类型 | 数量 |", "|---|---|---|---|"]
    for g in grouped:
        lines.append("| " + " | ".join(_md(g[k]) for k in ["src_series", "dst_series", "assignment_scope", "count"]) + " |")
    lines += ["", "## 待确认逐项", "", "| ID | 来源系列 / 视频 | 目标 / 候选 | 集 | 原因码 / 具体理由 |", "|---|---|---|---|---|"]
    for row in rows:
        if row["action"] == "needs_review":
            lines.append("| " + " | ".join(_md(v) for v in [row["audit_id"], row["src_series"] + " / " + row["src_video"], row["dst_series"] or json.dumps(row["candidate_targets"], ensure_ascii=False), row["episode"], row["reason_code"] + " / " + row["reason"]]) + " |")
    lines += ["", "## 整组待确认的来源文件明细（不是新增动作）", "",
              "complete 仅表示按现有扫描过滤/深度完成本次枚举，不是文件完整性、原子快照或执行许可。"
              "incomplete/failed 表示范围不完整/枚举失败；not_collected 不承诺来源库存覆盖。", ""]
    for row in rows:
        inventory = row.get("source_inventory") or {}
        if not inventory:
            continue
        lines += ["### " + _md(row["audit_id"]), "",
                  "来源组 ID: " + _md(inventory["group_id"]),
                  "覆盖状态: " + _md(inventory["status"]),
                  "来源目录: " + _md(json.dumps(inventory["source_roots"], ensure_ascii=False)),
                  "原留审原因: " + _md(inventory["stop_reason"]), "",
                  "| 文件 ID | 原始来源目录 | 视频完整路径 | 相对路径 |",
                  "|---|---|---|---|"]
        for file in inventory["files"]:
            lines.append("| " + " | ".join(_md(file[k]) for k in
                ["source_id", "origin_source_dir", "path", "relative_path"]) + " |")
        if not inventory["files"]:
            lines.append("按本次范围未列得视频；这不是物理目录无媒体的证明。")
        if inventory.get("stop_detail"):
            lines += ["", "触发字幕/归属详情: " + _md(json.dumps(inventory["stop_detail"], ensure_ascii=False))]
        if inventory["errors"]:
            lines += ["", "枚举错误（不替代原留审原因）: " + _md(json.dumps(inventory["errors"], ensure_ascii=False))]
    p = directory / f"upgrade_review_{stamp}.md"
    p.write_text("\n".join(lines) + "\n", encoding="utf-8")
    files.append(p)
    return files
