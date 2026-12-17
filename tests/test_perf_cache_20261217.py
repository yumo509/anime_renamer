# -*- coding: utf-8 -*-
"""2026-12-17 回归：元数据响应缓存与计划实体路径按处理根解析（仅临时目录/假响应）。"""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import requests

import anime_renamer as a
import quality_upgrade as q


class _FakeResponse:
    def __init__(self, data):
        self._data = data

    def raise_for_status(self):
        return None

    def json(self):
        return self._data


class _FakeSession:
    def __init__(self, data=None, error=None):
        self.data = data
        self.error = error
        self.calls = []

    def get(self, url, params=None, timeout=None):
        self.calls.append((url, dict(params or {})))
        if self.error is not None:
            raise self.error
        return _FakeResponse(self.data)


class MetadataCacheAndPlanPathTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.cache_dir = self.root / "cache"
        self.env = mock.patch.dict(
            os.environ,
            {"ANIME_RENAMER_CACHE_DIR": str(self.cache_dir), "ANIME_RENAMER_CACHE_TTL": "3600"},
        )
        self.env.start()
        self.addCleanup(self.env.stop)

    def _client(self, cls, fake_session, *args):
        client = cls(*args)
        client.session = fake_session
        return client

    def test_tmdb_cache_reuses_success_across_clients_and_hides_key(self):
        payload = {"name": "示例", "original_name": "Sample", "seasons": [{"season_number": 1, "episode_count": 12}]}
        session1 = _FakeSession(payload)
        client1 = self._client(a.TMDBClient, session1, "supersecretKEY123")
        params = {"api_key": "supersecretKEY123", "language": "zh-CN", "query": "サンプル"}
        first = client1._make_request("https://example.test/search/tv", params)
        self.assertEqual(first["name"], "示例")
        self.assertEqual(len(session1.calls), 1)
        # 修改返回值不得污染内存缓存/磁盘缓存
        first["name"] = "CHANGED"
        again = client1._make_request("https://example.test/search/tv", params)
        self.assertEqual(again["name"], "示例")
        self.assertEqual(len(session1.calls), 1)
        # 新客户端（模拟下一次预览/执行）直接命中磁盘缓存
        session2 = _FakeSession({"should": "not-be-used"})
        client2 = self._client(a.TMDBClient, session2, "supersecretKEY123")
        third = client2._make_request("https://example.test/search/tv", params)
        self.assertEqual(third["name"], "示例")
        self.assertEqual(len(session2.calls), 0)
        # 缓存文件不得含 Key 或请求参数原文
        files = list(self.cache_dir.rglob("*.json"))
        self.assertTrue(files)
        blob = "\n".join(p.read_text(encoding="utf-8") for p in files)
        self.assertNotIn("supersecretKEY123", blob)
        self.assertNotIn("サンプル", blob)
        self.assertNotIn("query", blob)

    def test_bangumi_cache_separate_scope_and_no_key(self):
        session1 = _FakeSession({"name": "示例", "eps": 12})
        client1 = self._client(a.BangumiClient, session1)
        url = "https://example.test/search/subject/test"
        first = client1._make_request(url, {"type": 2, "responseGroup": "small"})
        self.assertEqual(first["eps"], 12)
        self.assertEqual(len(session1.calls), 1)
        session2 = _FakeSession({"name": "不应请求"})
        client2 = self._client(a.BangumiClient, session2)
        second = client2._make_request(url, {"type": 2, "responseGroup": "small"})
        self.assertEqual(second["name"], "示例")
        self.assertEqual(len(session2.calls), 0)
        # 同 URL 不同 scope 不共享缓存
        session3 = _FakeSession({"other": True})
        tmdb = self._client(a.TMDBClient, session3, "k")
        third = tmdb._make_request(url, {"type": 2, "responseGroup": "small"})
        self.assertEqual(third, {"other": True})
        self.assertEqual(len(session3.calls), 1)

    def test_cache_expiry_corruption_and_disable(self):
        payload = {"name": "OK"}
        session = _FakeSession(payload)
        client = self._client(a.TMDBClient, session, "k")
        client._make_request("https://example.test/a", {"api_key": "k"})
        cache_file = next(self.cache_dir.rglob("*.json"))
        # 过期：新客户端应重新请求
        data = json.loads(cache_file.read_text(encoding="utf-8"))
        data["ts"] = time.time() - 999999
        cache_file.write_text(json.dumps(data), encoding="utf-8")
        session2 = _FakeSession({"name": "NEW"})
        client2 = self._client(a.TMDBClient, session2, "k")
        self.assertEqual(client2._make_request("https://example.test/a", {"api_key": "k"})["name"], "NEW")
        self.assertEqual(len(session2.calls), 1)
        # 损坏：回退到网络请求并可重建缓存
        cache_file.write_text("{broken", encoding="utf-8")
        session3 = _FakeSession({"name": "REBUILT"})
        client3 = self._client(a.TMDBClient, session3, "k")
        self.assertEqual(client3._make_request("https://example.test/a", {"api_key": "k"})["name"], "REBUILT")
        self.assertEqual(len(session3.calls), 1)
        # TTL=0 禁用缓存
        session4 = _FakeSession({"name": "NOCACHE"})
        client4 = self._client(a.TMDBClient, session4, "k")
        with mock.patch.dict(os.environ, {"ANIME_RENAMER_CACHE_TTL": "0"}):
            client4._make_request("https://example.test/a", {"api_key": "k"})
            client4._make_request("https://example.test/a", {"api_key": "k"})
        self.assertEqual(len(session4.calls), 2)

    def test_failed_request_is_not_cached(self):
        boom = requests.exceptions.ConnectionError("network down supersecretKEY123")
        session = _FakeSession(error=boom)
        client = self._client(a.TMDBClient, session, "supersecretKEY123")
        with mock.patch.object(a, "MAX_RETRIES", 1):
            with self.assertRaises(requests.exceptions.ConnectionError):
                client._make_request("https://example.test/fail", {"api_key": "supersecretKEY123"})
        self.assertFalse(list(self.cache_dir.rglob("*.json")))
        # 后续恢复后重新请求成功
        session2 = _FakeSession({"ok": True})
        client2 = self._client(a.TMDBClient, session2, "supersecretKEY123")
        self.assertEqual(client2._make_request("https://example.test/fail", {"api_key": "supersecretKEY123"}), {"ok": True})
        self.assertEqual(len(session2.calls), 1)

    def test_plan_entities_relative_paths_resolve_against_root_not_cwd(self):
        media = self.root / "media"
        media.mkdir()
        other_cwd = self.root / "other_cwd"
        other_cwd.mkdir()
        old_cwd = os.getcwd()
        os.chdir(other_cwd)
        try:
            r = object.__new__(a.AnimeRenamer)
            r.root_path = media
            r._legacy_context = None
            r.recorder = SimpleNamespace(ops=[])
            r.changes = [
                "无变更: root-file.mkv（同路径，不计更名）",
                "待确认: root-review.mkv（title_mismatch）",
            ]
            r.errors = 0
            r.dry_run = True
            r.preflight_plan = None
            plan = r.complete_preflight_plan(export=False)
        finally:
            os.chdir(old_cwd)
        originals = {e["original"]: e for e in plan["entities"]}
        self.assertIn(str(media / "root-file.mkv"), originals)
        self.assertIn(str(media / "root-review.mkv"), originals)
        for key, ent in originals.items():
            self.assertTrue(Path(key).is_relative_to(media), key)
            self.assertFalse(str(ent["original"]).startswith(str(other_cwd)), ent)
            if ent["final"] is not None:
                self.assertTrue(Path(ent["final"]).is_relative_to(media), ent)
        self.assertEqual(originals[str(media / "root-file.mkv")]["status"], "noop")
        self.assertEqual(originals[str(media / "root-review.mkv")]["status"], "review")


class UpgradeQbReviewTests(unittest.TestCase):
    QB_KEYS = ("QB_URL", "QB_USERNAME", "QB_PASSWORD", "QB_SAVE_PATH", "QB_LOCAL_ROOT")

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.src_root = self.root / "src"
        self.src_root.mkdir()
        self.item_video = self._write("Series A", "Show S01E01.mkv")
        self.item_other = self._write("Series B", "Other S01E01.mkv")
        env = mock.patch.dict(os.environ, {})
        env.start()
        self.addCleanup(env.stop)
        for key in self.QB_KEYS:
            os.environ.pop(key, None)
        for attr in ("QB_WEB_URL", "QB_USERNAME", "QB_PASSWORD", "QB_SAVE_PATH", "QB_LOCAL_ROOT"):
            patcher = mock.patch.object(a, attr, "")
            patcher.start()
            self.addCleanup(patcher.stop)

    def _write(self, series, name):
        folder = self.src_root / series
        folder.mkdir(exist_ok=True)
        path = folder / name
        path.write_bytes(b"VIDEO")
        return path

    def _item(self, src_video, action="add", reason="目标库尚缺此集", src_subs=None, src_assets=None):
        return SimpleNamespace(
            action=action, reason=reason, src_video=src_video,
            src_subs=list(src_subs or []), src_assets=list(src_assets or []),
        )

    def test_incomplete_video_downgrades_only_matching_source_item(self):
        item = self._item(self.item_video)
        other = self._item(self.item_other)
        api_files = [{"relative": "Series A/Show S01E01.mkv", "progress": 0.978, "state": "downloading"}]
        logs = []
        overrides = {"url": "http://qb.local:8080", "save_path": "/downloads", "local_root": str(self.src_root)}
        with mock.patch.object(q, "fetch_qb_incomplete_files", return_value=(api_files, None)) as fetch:
            q._apply_upgrade_qb_review([item, other], self.src_root, qb_cli_overrides=overrides, log=logs.append)
        self.assertEqual(fetch.call_count, 1)
        settings = fetch.call_args.args[0]
        self.assertEqual(settings["url"], "http://qb.local:8080")
        self.assertEqual(settings["save_path"], "/downloads")
        self.assertEqual(item.action, "needs_review")
        self.assertIn("qB 未下载完", item.reason)
        self.assertIn("97.8%", item.reason)
        self.assertIn("原计划: add", item.reason)
        self.assertEqual(other.action, "add")
        self.assertEqual(other.reason, "目标库尚缺此集")
        self.assertTrue(any("qB 报告 1 个未下载完" in line for line in logs))

    def test_incomplete_sidecar_downgrades_replacement_item(self):
        sub = self._write("Series A", "Show S01E01.chs.ass")
        item = self._item(self.item_video, action="replace", reason="来源画质更好", src_subs=[sub])
        api_files = [{"relative": "Series A/Show S01E01.chs.ass", "progress": 0.5, "state": "downloading"}]
        overrides = {"url": "http://qb.local:8080", "save_path": "/downloads", "local_root": str(self.src_root)}
        with mock.patch.object(q, "fetch_qb_incomplete_files", return_value=(api_files, None)):
            q._apply_upgrade_qb_review([item], self.src_root, qb_cli_overrides=overrides)
        self.assertEqual(item.action, "needs_review")
        self.assertIn("Show S01E01.chs.ass", item.reason)
        self.assertIn("replace", item.reason)

    def test_qb_check_failure_downgrades_non_review_items(self):
        add = self._item(self.item_video, action="add")
        replace = self._item(self.item_other, action="replace")
        existing_review = self._item(self.item_other, action="needs_review", reason="人工核对")
        logs = []
        secret = "upgradeTopSecretPw987"
        overrides = {"url": "http://qb.local:8080", "password": secret,
                     "save_path": "/downloads", "local_root": str(self.src_root)}
        with mock.patch.object(q, "fetch_qb_incomplete_files", return_value=([], "连接超时")):
            q._apply_upgrade_qb_review([add, replace, existing_review], self.src_root,
                                       qb_cli_overrides=overrides, log=logs.append)
        for item in (add, replace):
            self.assertEqual(item.action, "needs_review")
            self.assertIn("qB 未完成检查失败", item.reason)
            self.assertNotIn(secret, item.reason)
        self.assertEqual(existing_review.reason, "人工核对")
        self.assertTrue(any("qB 未完成检查失败" in line for line in logs))
        self.assertFalse(any(secret in line for line in logs))

    def test_disk_incomplete_suffix_signal_downgrades(self):
        suffix_file = self.item_video.with_name(self.item_video.name + ".!qB")
        suffix_file.write_bytes(b"partial")
        item = self._item(self.item_video, action="add")
        overrides = {"url": "http://qb.local:8080", "save_path": "/downloads", "local_root": str(self.src_root)}
        with mock.patch.object(q, "fetch_qb_incomplete_files", return_value=([], None)):
            q._apply_upgrade_qb_review([item], self.src_root, qb_cli_overrides=overrides)
        self.assertEqual(item.action, "needs_review")
        self.assertIn("磁盘有 .!qB", item.reason)

    def test_incomplete_sidecar_or_archive_reported_by_qb_without_final_file_downgrades(self):
        for relative, progress in (("Series A/Show S01E01.chs.ass", 0.25),
                                   ("Series A/Show S01E01.fonts.7z", 0.5)):
            with self.subTest(relative=relative):
                item = self._item(self.item_video, action="add")
                other = self._item(self.item_other, action="add")
                api_files = [{"relative": relative, "progress": progress, "state": "downloading"}]
                overrides = {"url": "http://qb.local:8080", "save_path": "/downloads",
                             "local_root": str(self.src_root)}
                with mock.patch.object(q, "fetch_qb_incomplete_files", return_value=(api_files, None)):
                    q._apply_upgrade_qb_review([item, other], self.src_root, qb_cli_overrides=overrides)
                self.assertEqual(item.action, "needs_review")
                self.assertIn(relative.rsplit("/", 1)[-1], item.reason)
                self.assertIn(f"{int(progress * 100)}%", item.reason)
                self.assertEqual(other.action, "add")

    def test_disk_incomplete_sidecar_suffix_without_final_file_downgrades(self):
        suffix_file = self.item_video.with_name("Show S01E01.chs.ass.!qB")
        suffix_file.write_bytes(b"partial")
        item = self._item(self.item_video, action="add")
        overrides = {"url": "http://qb.local:8080", "save_path": "/downloads", "local_root": str(self.src_root)}
        with mock.patch.object(q, "fetch_qb_incomplete_files", return_value=([], None)):
            q._apply_upgrade_qb_review([item], self.src_root, qb_cli_overrides=overrides)
        self.assertEqual(item.action, "needs_review")
        self.assertIn("Show S01E01.chs.ass", item.reason)
        self.assertIn("磁盘有 .!qB", item.reason)

    def test_no_qb_configured_skips_check(self):
        item = self._item(self.item_video, action="add")
        with mock.patch.object(q, "fetch_qb_incomplete_files", side_effect=AssertionError("should not fetch")):
            q._apply_upgrade_qb_review([item], self.src_root)
        self.assertEqual(item.action, "add")
        self.assertEqual(item.reason, "目标库尚缺此集")
        dst = self.root / "dst"
        dst.mkdir()
        with mock.patch.object(q, "fetch_qb_incomplete_files", side_effect=AssertionError("should not fetch")):
            items = q.plan_upgrade(self.src_root, dst, compute_hashes=False)
        self.assertTrue(items)

    def test_env_qb_url_enables_check_and_plan_upgrade_applies_it(self):
        item = self._item(self.item_video, action="add")
        env = {"QB_URL": "http://env-qb:8080", "QB_SAVE_PATH": "/downloads",
               "QB_LOCAL_ROOT": str(self.src_root)}
        api_files = [{"relative": "Series A/Show S01E01.mkv", "progress": 0.4, "state": "downloading"}]
        with mock.patch.dict(os.environ, env, clear=False), \
                mock.patch.object(q, "fetch_qb_incomplete_files", return_value=(api_files, None)) as fetch:
            q._apply_upgrade_qb_review([item], self.src_root)
        self.assertEqual(fetch.call_count, 1)
        self.assertEqual(fetch.call_args.args[0]["url"], "http://env-qb:8080")
        self.assertEqual(item.action, "needs_review")
        # 命令行参数优先于环境变量
        item2 = self._item(self.item_video, action="add")
        cli = {"url": "http://cli-qb:9090", "save_path": "/downloads", "local_root": str(self.src_root)}
        with mock.patch.dict(os.environ, env, clear=False), \
                mock.patch.object(q, "fetch_qb_incomplete_files", return_value=([], None)) as fetch:
            q._apply_upgrade_qb_review([item2], self.src_root, qb_cli_overrides=cli)
        self.assertEqual(fetch.call_args.args[0]["url"], "http://cli-qb:9090")
        # plan_upgrade 在仅设置环境变量时也会应用 qB 检查
        dst = self.root / "dst"
        dst.mkdir()
        planned = q.UpgradeItem("add", self.item_video.parent, dst / "Series A", src_video=self.item_video,
                                reason="目标库尚无此系列，将按新系列复制")
        with mock.patch.dict(os.environ, env, clear=False), \
                mock.patch.object(q, "_plan_upgrade_impl", return_value=[planned]), \
                mock.patch.object(q, "list_series_dirs", return_value=[]), \
                mock.patch.object(q, "fetch_qb_incomplete_files", return_value=(api_files, None)) as fetch:
            result = q.plan_upgrade(self.src_root, dst, log=lambda _msg: None)
        self.assertEqual(result[0].action, "needs_review")
        self.assertIn("qB 未下载完", result[0].reason)
        self.assertEqual(fetch.call_count, 1)

    def test_upgrade_cli_parser_and_overrides_passthrough(self):
        args = q.build_upgrade_parser().parse_args([
            "--from", "src", "--to", "dst", "--qb-url", "http://qb.local:8080",
            "--qb-save-path", "/downloads", "--qb-local-root", "X:\\downloads",
        ])
        self.assertEqual(args.qb_url, "http://qb.local:8080")
        self.assertEqual(args.qb_save_path, "/downloads")
        self.assertEqual(args.qb_local_root, "X:\\downloads")
        seen = {}
        def runner(**kwargs):
            seen.update(kwargs)
            return 0
        with mock.patch.dict(os.environ, {}, clear=True):
            rc = q.run_upgrade_cli(
                ["--from", "src", "--to", "dst", "--qb-url", "http://qb.local:8080",
                 "--qb-save-path", "/downloads", "--qb-local-root", "X:\\downloads"],
                upgrade_runner=runner,
            )
        self.assertEqual(rc, 0)
        self.assertEqual(seen["qb_cli_overrides"]["url"], "http://qb.local:8080")
        self.assertEqual(seen["qb_cli_overrides"]["save_path"], "/downloads")
        self.assertEqual(seen["qb_cli_overrides"]["local_root"], "X:\\downloads")
        seen.clear()
        with mock.patch.dict(os.environ, {}, clear=True):
            q.run_upgrade_cli(["--from", "src", "--to", "dst"], upgrade_runner=runner)
        self.assertNotIn("qb_cli_overrides", seen)


if __name__ == "__main__":
    unittest.main()
