#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""v3.12.4 安全层沙盒测试：只在临时目录操作，不访问 X:/W:，不依赖外部 API。"""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from anime_renamer import (
    file_sha256,  # noqa: E402
    VERSION,
    AnimeRenamer,
    FileOpRecorder,
    TMDBClient,
    _pause_before_exit,
    _redact,
    _register_secret,
    rollback_from_ops,
)


def run_cli(args, timeout=60, input_text=None, extra_env=None):
    """以 UTF-8 捕获输出，避免 Windows 默认 GBK 解码失败。"""
    env = os.environ.copy()
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONUTF8"] = "1"
    if extra_env:
        env.update(extra_env)
        for k, v in list(env.items()):
            if v is None:
                env.pop(k, None)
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


class RecorderTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.base = Path(self.td.name)
        self.addCleanup(self.td.cleanup)

    def test_version(self):
        self.assertEqual(VERSION, "v3.13.2")

    def test_dry_run_does_not_move(self):
        src = self.base / "a.mkv"
        dst = self.base / "b.mkv"
        src.write_bytes(b"video")
        rec = FileOpRecorder(dry_run=True)
        self.assertTrue(rec.rename(src, dst, "file"))
        self.assertTrue(src.exists())
        self.assertFalse(dst.exists())
        self.assertTrue(rec.ops[0]["dry_run"])
        self.assertTrue(rec.ops[0]["ok"])

    def test_dry_run_copy_does_not_full_hash(self):
        src = self.base / "a.mkv"
        dst = self.base / "b.mkv"
        src.write_bytes(b"video-bytes")
        calls = []
        import anime_renamer as ar
        orig = ar.file_sha256

        def wrapped(path, *args, **kwargs):
            calls.append(Path(path).name)
            return orig(path, *args, **kwargs)

        ar.file_sha256 = wrapped
        try:
            rec = FileOpRecorder(dry_run=True)
            self.assertTrue(rec.copy(src, dst, "file"))
        finally:
            ar.file_sha256 = orig
        self.assertEqual(calls, [])
        self.assertTrue(src.exists())
        self.assertFalse(dst.exists())
        op = rec.ops[0]
        self.assertTrue(op["ok"])
        self.assertTrue(op["dry_run"])
        self.assertEqual(op.get("hash_skipped"), "dry_run")
        self.assertFalse(op.get("src_hash"))
        self.assertFalse(op.get("dest_hash"))

    def test_execute_copy_still_hashes_and_verifies(self):
        src = self.base / "a.mkv"
        dst = self.base / "b.mkv"
        src.write_bytes(b"video-bytes-for-hash")
        rec = FileOpRecorder(dry_run=False)
        self.assertTrue(rec.copy(src, dst, "file"))
        self.assertTrue(dst.exists())
        self.assertEqual(rec.ops[0].get("src_hash"), file_sha256(src))
        self.assertEqual(rec.ops[0].get("dest_hash"), file_sha256(dst))
        self.assertNotIn("hash_skipped", rec.ops[0])

    def test_execute_and_rollback_restores_bytes(self):
        src = self.base / "show" / "ep.mkv"
        dst = self.base / "动漫 (2020)" / "Season 01" / "动漫 S01E01.mkv"
        src.parent.mkdir()
        payload = b"VIDEO-CONTENT-SAFE-TEST"
        src.write_bytes(payload)
        rec = FileOpRecorder(dry_run=False)
        self.assertTrue(rec.rename(src, dst, "file"))
        self.assertFalse(src.exists())
        self.assertTrue(dst.exists())
        self.assertEqual(dst.read_bytes(), payload)

        preview = rollback_from_ops(rec.ops, dry_run=True)
        self.assertEqual(preview[0][1], "preview")
        self.assertFalse(src.exists())
        self.assertTrue(dst.exists())

        results = rollback_from_ops(rec.ops, dry_run=False)
        self.assertEqual(results[0][1], "ok")
        self.assertTrue(src.exists())
        self.assertFalse(dst.exists())
        self.assertEqual(src.read_bytes(), payload)

    def test_refuse_overwrite_on_rename(self):
        src = self.base / "a.mkv"
        dst = self.base / "b.mkv"
        src.write_bytes(b"AAA")
        dst.write_bytes(b"BBB")
        rec = FileOpRecorder(dry_run=False)
        self.assertFalse(rec.rename(src, dst, "file"))
        self.assertEqual(src.read_bytes(), b"AAA")
        self.assertEqual(dst.read_bytes(), b"BBB")
        self.assertFalse(rec.ops[0]["ok"])

    def test_rollback_refuses_to_overwrite_existing_source(self):
        src = self.base / "a.mkv"
        dst = self.base / "b.mkv"
        # 模拟：已经改名为 b.mkv，但原路径又出现了新文件
        dst.write_bytes(b"MOVED")
        src.write_bytes(b"NEW")
        rec = {
            "op": "rename",
            "kind": "file",
            "src": str(src),
            "dst": str(dst),
            "dry_run": False,
            "ok": True,
        }
        results = rollback_from_ops([rec], dry_run=False)
        self.assertEqual(results[0][1], "skip")
        self.assertEqual(src.read_bytes(), b"NEW")
        self.assertEqual(dst.read_bytes(), b"MOVED")

    def test_rmdir_does_not_delete_video(self):
        folder = self.base / "keep"
        folder.mkdir()
        video = folder / "show.mkv"
        video.write_bytes(b"KEEP-ME")
        rec = FileOpRecorder(dry_run=False)
        self.assertFalse(rec.rmdir_empty(folder))
        self.assertTrue(video.exists())
        self.assertEqual(video.read_bytes(), b"KEEP-ME")

    def test_rollback_rmdir_recreates_dir_only(self):
        folder = self.base / "empty_dir"
        rec = FileOpRecorder(dry_run=False)
        folder.mkdir()
        self.assertTrue(rec.rmdir_empty(folder))
        self.assertFalse(folder.exists())
        results = rollback_from_ops(rec.ops, dry_run=False)
        self.assertEqual(results[0][1], "ok")
        self.assertTrue(folder.is_dir())
        self.assertEqual(list(folder.iterdir()), [])


class LogRotationTests(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.base = Path(self.td.name)
        self.addCleanup(self.td.cleanup)

    def test_save_log_rotates_and_writes_jsonl(self):
        old = self.base / "rename_log.txt"
        old.write_text("OLD LOG CONTENT", encoding="utf-8")
        tree = self.base / "tree_log.txt"
        tree.write_text("OLD TREE", encoding="utf-8")

        renamer = AnimeRenamer(
            str(self.base), tmdb_api_key="", dry_run=True, data_source="bangumi"
        )
        src = self.base / "src.mkv"
        dst = self.base / "dst.mkv"
        src.write_bytes(b"x")
        self.assertTrue(renamer.safe_rename(src, dst, "file", "demo rename"))
        self.assertTrue(src.exists())  # dry_run
        self.assertFalse(dst.exists())

        renamer.save_log()
        renamer.save_tree()

        new_log = (self.base / "rename_log.txt").read_text(encoding="utf-8")
        self.assertIn("demo rename", new_log)
        self.assertIn(VERSION, new_log)
        self.assertNotIn("OLD LOG CONTENT", new_log)

        backups = list(self.base.glob("rename_log_*.txt"))
        self.assertTrue(any("OLD LOG CONTENT" in p.read_text(encoding="utf-8") for p in backups))

        tree_backups = list(self.base.glob("tree_log_*.txt"))
        self.assertTrue(any("OLD TREE" in p.read_text(encoding="utf-8") for p in tree_backups))

        ops_files = list(self.base.glob("rename_ops_*.jsonl"))
        self.assertEqual(len(ops_files), 1)
        recs = [json.loads(line) for line in ops_files[0].read_text(encoding="utf-8").splitlines() if line.strip()]
        self.assertEqual(recs[0]["src"], str(src))
        self.assertEqual(recs[0]["dst"], str(dst))
        self.assertTrue(recs[0]["dry_run"])


class CLITests(unittest.TestCase):
    def test_help_mentions_new_flags(self):
        r = run_cli(["--help"])
        out = (r.stdout or "") + (r.stderr or "")
        self.assertEqual(r.returncode, 0, out)
        self.assertIn(VERSION, out)
        self.assertIn("--execute", out)
        self.assertIn("--rollback", out)
        self.assertIn("--yes", out)

    def test_test_and_execute_conflict(self):
        r = run_cli(["--path", "x", "--test", "--execute"])
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("不能同时使用", (r.stderr or "") + (r.stdout or ""))

    def test_execute_without_yes_cancels_on_eof(self):
        with tempfile.TemporaryDirectory() as raw:
            d = Path(raw)
            video = d / "keep.mkv"
            video.write_bytes(b"DO-NOT-TOUCH")
            r = run_cli(["--path", str(d), "--execute"], input_text="")
            self.assertIn("已取消", r.stdout or "")
            self.assertTrue(video.exists())
            self.assertEqual(video.read_bytes(), b"DO-NOT-TOUCH")
            self.assertFalse((d / "rename_log.txt").exists())

    def test_default_cli_is_preview(self):
        with tempfile.TemporaryDirectory() as raw:
            d = Path(raw)
            # 只用空目录，避免测试去访问 Bangumi/TMDB
            marker = d / "keep_me.txt"
            marker.write_text("safe", encoding="utf-8")
            r = run_cli(
                ["--path", str(d), "--source", "bangumi"],
                timeout=30,
                extra_env={"TMDB_API_KEY": None},
            )
            self.assertEqual(r.returncode, 0, (r.stdout or "") + "\n" + (r.stderr or ""))
            self.assertTrue(marker.exists())
            self.assertEqual(marker.read_text(encoding="utf-8"), "safe")
            self.assertIn("预览", r.stdout or "")
            self.assertNotIn("执行模式", r.stdout or "")
            self.assertTrue((d / "rename_log.txt").exists())

    def test_rollback_cli_preview(self):
        with tempfile.TemporaryDirectory() as raw:
            d = Path(raw)
            src = d / "a.mkv"
            dst = d / "b.mkv"
            src.write_bytes(b"XY")
            rec = FileOpRecorder(dry_run=False)
            self.assertTrue(rec.rename(src, dst, "file"))
            ops = d / "ops.jsonl"
            rec.save_jsonl(ops)
            r = run_cli(["--rollback", str(ops)])
            self.assertEqual(r.returncode, 0, (r.stdout or "") + "\n" + (r.stderr or ""))
            self.assertIn("预览", r.stdout or "")
            self.assertTrue(dst.exists())
            self.assertFalse(src.exists())

            r2 = run_cli(["--rollback", str(ops), "--execute", "--yes"])
            self.assertEqual(r2.returncode, 0, (r2.stdout or "") + "\n" + (r2.stderr or ""))
            self.assertTrue(src.exists())
            self.assertFalse(dst.exists())
            self.assertEqual(src.read_bytes(), b"XY")



class PreviewConflictTests(unittest.TestCase):
    """目标文件夹已存在时，预览不得虚构缺失的 _1 路径并崩溃。"""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.base = Path(self.td.name)
        self.addCleanup(self.td.cleanup)

    def _renamer(self, dry_run=True):
        r = AnimeRenamer(str(self.base), tmdb_api_key="", dry_run=dry_run, data_source="bangumi")

        def fake_search(_name):
            return {
                "name": "公主代理人",
                "year": 2017,
                "source": "mock",
                "original_name": "Princess Principal",
                "similarity": 1.0,
            }

        r.search_chinese_name = fake_search
        return r

    def test_preview_existing_target_does_not_invent_suffix_path(self):
        existing = self.base / "公主代理人 (2017)"
        existing.mkdir()
        (existing / "已存在 S01E01.mkv").write_bytes(b"OLD")
        source = self.base / "Princess Principal"
        source.mkdir()
        (source / "Princess Principal - 01.mkv").write_bytes(b"NEW")

        r = self._renamer(dry_run=True)
        r.process_anime_folder(source)

        self.assertTrue(source.exists())
        self.assertTrue((source / "Princess Principal - 01.mkv").exists())
        self.assertEqual((source / "Princess Principal - 01.mkv").read_bytes(), b"NEW")
        self.assertTrue(existing.exists())
        self.assertTrue((existing / "已存在 S01E01.mkv").exists())
        self.assertEqual((existing / "已存在 S01E01.mkv").read_bytes(), b"OLD")
        self.assertFalse((self.base / "公主代理人 (2017)_1").exists())

        dests = [op.get("dst") or "" for op in r.recorder.ops]
        self.assertFalse(any("公主代理人 (2017)_1" in d for d in dests))
        self.assertTrue(
            any("合并到已有目录" in c for c in r.changes),
            msg=f"changes={r.changes}",
        )

    def test_process_season_folders_missing_path_does_not_crash(self):
        missing = self.base / "公主代理人 (2017)_1"
        r = self._renamer(dry_run=True)
        r.process_season_folders(missing, "公主代理人", 1)
        self.assertFalse(missing.exists())

    def test_preview_season_rename_iterates_real_source(self):
        folder = self.base / "公主代理人 (2017)"
        season = folder / "S1"
        season.mkdir(parents=True)
        (season / "Princess Principal - 01.mkv").write_bytes(b"VID")

        r = self._renamer(dry_run=True)
        r.process_season_folders(folder, "公主代理人", 1)

        self.assertTrue(season.exists())
        self.assertTrue((season / "Princess Principal - 01.mkv").exists())
        self.assertEqual((season / "Princess Principal - 01.mkv").read_bytes(), b"VID")
        self.assertFalse((folder / "Season 01").exists())
        planned = [op for op in r.recorder.ops if op.get("ok") and op.get("kind") == "folder"]
        self.assertTrue(any(str(op.get("dst", "")).endswith("Season 01") for op in planned), planned)

    def test_execute_existing_target_does_not_create_suffix_folder(self):
        existing = self.base / "公主代理人 (2017)"
        existing.mkdir()
        (existing / "keep.mkv").write_bytes(b"OLD")
        source = self.base / "Princess Principal"
        source.mkdir()
        (source / "Princess Principal - 01.mkv").write_bytes(b"NEW")

        r = self._renamer(dry_run=False)
        r.process_anime_folder(source)

        self.assertTrue(existing.exists())
        self.assertTrue((existing / "keep.mkv").exists())
        self.assertEqual((existing / "keep.mkv").read_bytes(), b"OLD")
        self.assertFalse((self.base / "公主代理人 (2017)_1").exists())
        # 同一作品合并进已有标准目录，且不覆盖已有文件
        merged = list(existing.rglob("*.mkv"))
        self.assertTrue(any(f.read_bytes() == b"NEW" for f in merged), merged)
        self.assertTrue((existing / "keep.mkv").exists())


class RedactionTests(unittest.TestCase):
    def test_redact_api_key_in_query_string(self):
        raw = "https://api.themoviedb.org/3/search/tv?api_key=supersecretKEY123&query=foo"
        out = _redact(raw)
        self.assertNotIn("supersecretKEY123", out)
        self.assertIn("[REDACTED]", out)
        self.assertIn("query=foo", out)

    def test_redact_registered_secret_outside_url(self):
        _register_secret("supersecretKEY123")
        out = _redact("TMDB failed: supersecretKEY123")
        self.assertNotIn("supersecretKEY123", out)
        self.assertIn("[REDACTED]", out)

    def test_tmdb_error_output_redacts_key(self):
        import contextlib
        import io
        import requests as req

        client = TMDBClient("supersecretKEY123")

        def boom(*_a, **_k):
            raise req.exceptions.ConnectionError(
                "HTTPSConnectionPool(host='api.themoviedb.org', port=443): "
                "Max retries exceeded with url: /3/search/tv?api_key=supersecretKEY123&query=foo"
            )

        client.session.get = boom
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            result = client.search_tv("foo")
        self.assertIsNone(result)
        out = buf.getvalue()
        self.assertNotIn("supersecretKEY123", out)
        self.assertIn("[REDACTED]", out)

    def test_pause_before_exit_on_non_tty(self):
        import io
        old = sys.stdin
        try:
            sys.stdin = io.StringIO("")
            _pause_before_exit()
        finally:
            sys.stdin = old

    def test_cli_crash_exits_cleanly_without_input(self):
        with tempfile.TemporaryDirectory() as raw:
            d = Path(raw)
            # 传入不存在的脚本参数组合不会用到；直接让路径存在但通过环境制造可捕捉的启动。
            # 用 --rollback 指向缺失文件，确认非交互不会卡在 input()。
            missing = d / "no_such_ops.jsonl"
            r = run_cli(["--rollback", str(missing)], input_text="")
            combined = (r.stdout or "") + (r.stderr or "")
            self.assertNotEqual(r.returncode, 0)
            self.assertNotIn("按回车键退出", combined)
            self.assertNotIn("EOFError", combined)

if __name__ == "__main__":
    unittest.main(verbosity=2)
