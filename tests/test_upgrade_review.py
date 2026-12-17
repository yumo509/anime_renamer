import csv
import json
import tempfile
import unittest
from pathlib import Path
from quality_upgrade import UpgradeItem, plan_upgrade, run_upgrade
from upgrade_review import item_audit_fields, path_name, write_review_exports, _cell


class ReviewExportTests(unittest.TestCase):
    def test_cross_platform_names(self):
        self.assertEqual(path_name(r"Z:\anime\中文系列"), "中文系列")
        self.assertEqual(path_name("/anime/中文系列"), "中文系列")

    def test_series_identity_candidates_and_stable_id(self):
        item = UpgradeItem("needs_review", Path("/src/赛马娘 芦毛灰姑娘 第2部分"), None, reason="标题不自动合并", candidate_targets=[Path("/dst/赛马娘")])
        a = item_audit_fields(item)
        self.assertIn("第2部分", a["src_series"])
        self.assertEqual(a["candidate_targets"], [str(Path("/dst/赛马娘"))])
        self.assertEqual(a["reason_code"], "title_review")
        self.assertEqual(a["audit_id"], item_audit_fields(item)["audit_id"])
        item.reason += "（人工检查）"
        self.assertNotEqual(a["audit_id"], item_audit_fields(item)["audit_id"])

    def test_formula_safety(self):
        for value in ["=cmd", " +1", "-1", "@sum", "\t=1"]:
            self.assertTrue(_cell(value).startswith("'"))
        self.assertEqual(_cell("中文标题"), "中文标题")

    def test_new_series_not_official_name(self):
        item = UpgradeItem("add", Path("/src/[组] 某番"), Path("/dst/[组] 某番"), reason="目标库尚无此系列，将按新系列复制")
        self.assertEqual(item_audit_fields(item)["assignment_scope"], "new_series_current_name")

    def test_exports_do_not_mutate_plan_and_are_complete(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp); src=root/"src"; dst=root/"dst"
            (src/"赛马娘 芦毛灰姑娘 第2部分").mkdir(parents=True)
            (src/"赛马娘 芦毛灰姑娘 第2部分"/"S01E14.mkv").write_bytes(b"source")
            (dst/"赛马娘").mkdir(parents=True)
            (dst/"赛马娘 芦毛灰姑娘").mkdir(parents=True)
            items = plan_upgrade(src,dst,compute_hashes=False)
            self.assertTrue(items)
            self.assertTrue(all(i.action == "needs_review" for i in items))
            self.assertEqual(len(items[0].candidate_targets), 2)
            before=[(i.action,i.reason,i.dest_final) for i in items]
            rows=[]
            for i in items:
                rows.append(dict(item_audit_fields(i), action=i.action, reason=i.reason, episode="", src_video="", dst_video="", dest_final=""))
            files=write_review_exports(root,"test",{"items":rows})
            self.assertEqual(len(files),5)
            self.assertEqual(before,[(i.action,i.reason,i.dest_final) for i in items])
            csv_path=root/"upgrade_reviews_test.csv"
            self.assertTrue(csv_path.read_bytes().startswith(b"\xef\xbb\xbf"))
            with csv_path.open(encoding="utf-8-sig",newline="") as f:
                exported=list(csv.DictReader(f))
            self.assertEqual(len(exported),len(items))
            self.assertIn("赛马娘",exported[0]["src_series"])
            md=(root/"upgrade_review_test.md").read_text(encoding="utf-8")
            self.assertIn("第2部分",md)
            self.assertIn("不是 TMDB",md)
            self.assertIn("qB",md)

    def test_cli_manifest_keeps_old_fields_and_adds_traceability(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);src=root/"src";dst=root/"dst";archive=root/"local_backups"/"audit"
            (src/"某个新番").mkdir(parents=True);dst.mkdir()
            (src/"某个新番"/"某个新番 S01E01.mkv").write_bytes(b"sample")
            code=run_upgrade(str(src),str(dst),archive=str(archive),dry_run=True)
            self.assertEqual(code,0)
            row=json.loads(next(archive.glob("upgrade_manifest_*.json")).read_text(encoding="utf-8"))["items"][0]
            for key in ["src_video","dst_video","dest_final","reason","action","plan_stats","target_inventory","src_series","dst_series","candidate_targets","reason_code","audit_id","src_quality","dst_quality","src_subs","dst_subs"]:
                self.assertIn(key,row)
            self.assertEqual(row["assignment_scope"],"new_series_current_name")
            self.assertFalse(any(dst.rglob("*.mkv")))


if __name__ == "__main__":
    unittest.main()
