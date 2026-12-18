import os,csv,json,tempfile,unittest,hashlib
from pathlib import Path
from unittest.mock import patch
import anime_renamer as a
import quality_upgrade as q
import upgrade_review as u

class SubtitleInventoryTests(unittest.TestCase):
 def setUp(self):
  self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.r=Path(self.t.name);self.s=self.r/'source';self.d=self.r/'target';self.s.mkdir();self.d.mkdir()
 def put(self,rel,root=None):
  p=(root or self.s)/rel;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'synthetic only');return p
 def video(self,ep=1,series='星际旅程',root=None):return self.put(f'{series}/星际旅程 S01E{ep:02}.mkv',root)
 def plan(self):return q.plan_upgrade(self.s,self.d,probe=None,compute_hashes=False)
 def stopped(self):
  v=self.video();w=self.video(2);self.put('星际旅程/星际旅程 S01E01.v2.ass');return v,w,self.plan()[0]
 def test_01_common_latin_aliases_preserve_spelling(self):
  v=self.video()
  for tag in ['sc','SC','tc','TC','JPSC','jptc']:
   with self.subTest(tag=tag):
    sub=v.with_suffix('.'+tag+'.ass');sub.write_bytes(b'x');self.assertEqual(a.matching_subtitle_plan(v,v)[0][1].name,sub.name);sub.unlink()
 def test_02_common_chinese_labels(self):
  v=self.video()
  for tag in ['简体','簡體','繁体','繁體','简体中文','簡體中文','繁体中文','繁體中文','简日','簡日','繁日','简日双语','簡日雙語','繁日双语','繁日雙語']:
   with self.subTest(tag=tag):
    sub=v.with_suffix('.'+tag+'.ass');sub.write_bytes(b'x');self.assertEqual(a.matching_subtitle_plan(v,v)[0][0],sub);sub.unlink()
 def test_03_iso_and_existing_combinations(self):
  v=self.video()
  for tag in ['zh-Hans-CN.forced','chs&jpn','ja+en.sdh','SC&TC','SC+ja','JPSC.forced','简体.default','zh-Hans.简日双语']:
   with self.subTest(tag=tag):
    sub=v.with_suffix('.'+tag+'.ass');sub.write_bytes(b'x');self.assertEqual(a.matching_subtitle_plan(v,v)[0][0],sub);sub.unlink()
 def test_04_unknown_version_malformed_rejected(self):
  v=self.video()
  for tag in ['v2','01','unknown','sc-v2','sc+unknown','chs..forced','forced+sc','[SC]','jpsc&jptc','sc_ja']:
   with self.subTest(tag=tag):
    sub=v.with_suffix('.'+tag+'.ass');sub.write_bytes(b'x')
    with self.assertRaisesRegex(a.UnsafeComponentError,'sidecar_tag_ambiguous'):a.matching_subtitle_plan(v,v)
    sub.unlink()
 def test_05_owner_ambiguity_not_whitelisted(self):
  v=self.video();self.put('星际旅程/星际旅程 S01E01.SC.mkv');self.put('星际旅程/星际旅程 S01E01.SC.ass')
  with self.assertRaisesRegex(a.UnsafeComponentError,'sidecar_owner_ambiguous'):a.matching_subtitle_plan(v,v)
 def test_06_casefold_sidecar_collision_blocked(self):
  if os.name == 'nt': self.skipTest('requires case-sensitive filesystem for SC/sc sidecars');
  v=self.video();self.put('星际旅程/星际旅程 S01E01.SC.ass');self.put('星际旅程/星际旅程 S01E01.sc.ass')
  with self.assertRaisesRegex(a.UnsafeComponentError,'bundle_collision'):a.matching_subtitle_plan(v,v)
 def test_07_prefix_not_stolen(self):
  v=self.video();other=self.video(10);sub=other.with_suffix('.SC.ass');sub.write_bytes(b'x');self.assertEqual(a.matching_subtitle_plan(v,v),[])
 def test_08_common_alias_new_series_plans_normally(self):
  v=self.video();sub=v.with_suffix('.SC.ass');sub.write_bytes(b'x');items=self.plan();self.assertEqual([i.action for i in items],['add']);self.assertEqual(items[0].src_subs,[sub])
 def test_09_source_stop_lists_all_videos_no_action_inflation(self):
  v,w,it=self.stopped();self.assertEqual(it.action,'needs_review');self.assertIsNone(it.src_video);inv=it.source_inventory;self.assertEqual(inv['status'],'complete');self.assertEqual({f['path'] for f in inv['files']},{str(v),str(w)});self.assertEqual(len(self.plan()),1)
 def test_10_merged_origin_provenance(self):
  v=self.video();w=self.video(2,'星际旅程_2');w.with_suffix('.v2.ass').write_bytes(b'x');it=self.plan()[0];inv=it.source_inventory;self.assertEqual(set(inv['source_roots']),{str(v.parent),str(w.parent)});self.assertEqual({f['origin_source_dir'] for f in inv['files']},{str(v.parent),str(w.parent)})
 def test_11_target_error_detail_and_source_inventory(self):
  v=self.video();w=self.video(2);target=self.video(root=self.d);sub=target.with_suffix('.v2.ass');sub.write_bytes(b'x');it=self.plan()[0];inv=it.source_inventory;self.assertEqual({f['path'] for f in inv['files']},{str(v),str(w)});self.assertEqual(inv['stop_detail']['location'],'target');self.assertEqual(inv['stop_detail']['subtitle_path'],str(sub))
 def test_12_identity_stop_before_episode_index(self):
  v=self.video(series='星际旅程 苍蓝篇 第2部分');self.video(root=self.d);it=self.plan()[0];self.assertIsNone(it.src_video);self.assertEqual([f['path'] for f in it.source_inventory['files']],[str(v)])
 def test_13_mixed_layout_stop(self):
  v=self.video();self.video(root=self.d);self.put('星际旅程/Season 02/星际旅程 S02E01.mkv',self.d);it=self.plan()[0];self.assertEqual(it.layout,'mixed');self.assertIn(str(v),[f['path'] for f in it.source_inventory['files']])
 def test_14_inventory_respects_filters_and_depth(self):
  v,w,it=self.stopped();self.put('星际旅程/SP/extra S00E01.mkv');self.put('星际旅程/.hidden/hidden S01E01.mkv');self.put('星际旅程/a/b/c/d/e/deep S01E01.mkv');it=self.plan()[0];self.assertEqual({f['path'] for f in it.source_inventory['files']},{str(v),str(w)})
 def test_15_stable_identifiers(self):
  v,w,it=self.stopped();other=self.plan()[0];self.assertEqual(it.source_inventory,other.source_inventory);self.assertEqual(len({f['source_id'] for f in it.source_inventory['files']}),2)
 def test_16_partial_collection_keeps_known_paths(self):
  v=self.video();self.put('星际旅程/bad/星际旅程 S01E02.mkv');native=q._upgrade_iter_dir
  def fail(p):
   if Path(p).name=='bad':raise PermissionError('synthetic denied')
   return native(p)
  with patch.object(q,'_upgrade_iter_dir',side_effect=fail):inv=q._group_source_inventory([v.parent],'original stop')
  self.assertEqual(inv['status'],'incomplete');self.assertEqual(inv['files'][0]['path'],str(v));self.assertTrue(inv['errors']);self.assertEqual(inv['stop_reason'],'original stop')
 def test_17_failed_collection_truthful(self):
  with patch.object(q,'_upgrade_iter_dir',side_effect=OSError('synthetic EIO')):inv=q._group_source_inventory([self.s/'missing'],'original stop')
  self.assertEqual(inv['status'],'failed');self.assertFalse(inv['files']);self.assertTrue(inv['errors'])
 def test_18_root_scan_failure_preserves_reason_and_partial_scope(self):
  v=self.video();self.put('坏的旅程/E01.mkv');native=q._upgrade_iter_dir
  def fail(p):
   if Path(p).name=='坏的旅程':raise PermissionError('original scan failure')
   return native(p)
  with patch.object(q,'_upgrade_iter_dir',side_effect=fail):it=self.plan()[0]
  self.assertIn('original scan failure',it.reason);self.assertEqual(it.source_inventory['status'],'incomplete');self.assertIn(str(v),[f['path'] for f in it.source_inventory['files']])
 def test_19_root_failure_does_not_include_root_loose_or_SP(self):
  self.put('SP/excluded S01E01.mkv');self.put('loose S01E01.mkv');native=q._upgrade_iter_dir
  def fail(p):
   if Path(p)==self.d:raise PermissionError('target unavailable')
   return native(p)
  with patch.object(q,'_upgrade_iter_dir',side_effect=fail):it=self.plan()[0]
  self.assertFalse(it.source_inventory['files']);self.assertNotEqual(it.source_inventory['status'],'complete')
 def test_20_csv_md_json_visible_without_review_row_duplication(self):
  v,w,it=self.stopped();row=dict(u.item_audit_fields(it),action=it.action,reason=it.reason,src_video='',dst_video='',dest_final='',episode='');u.write_review_exports(self.r,'sample',{'items':[row]})
  with (self.r/'upgrade_reviews_sample.csv').open(encoding='utf-8-sig',newline='') as f:rows=list(csv.DictReader(f))
  self.assertEqual(len(rows),1);self.assertEqual(set(json.loads(rows[0]['source_files'])),{str(v),str(w)});self.assertEqual(rows[0]['source_coverage'],'complete');md=(self.r/'upgrade_review_sample.md').read_text();self.assertIn(str(v),md);self.assertIn(str(w),md);self.assertIn('不是文件完整性',md)
 def test_21_target_error_visible_in_md(self):
  self.video();target=self.video(root=self.d);sub=target.with_suffix('.v2.ass');sub.write_bytes(b'x');it=self.plan()[0];row=dict(u.item_audit_fields(it),action=it.action,reason=it.reason,src_video='',dst_video='',dest_final='',episode='');u.write_review_exports(self.r,'target',{'items':[row]});self.assertIn(str(sub),(self.r/'upgrade_review_target.md').read_text())
 def test_22_empty_compatible_field_on_single_file_plan(self):
  self.video();it=self.plan()[0];self.assertEqual(it.source_inventory,{});self.assertEqual(u.item_audit_fields(it)['source_coverage'],'not_collected')
 def test_23_same_episode_representation_not_claimed_complete(self):
  self.video();self.video(series='星际旅程_2');items=self.plan();self.assertEqual(len(items),1);self.assertIsNotNone(items[0].src_video);self.assertEqual(u.item_audit_fields(items[0])['source_coverage'],'not_collected')
 def test_24_casefold_collision_is_group_review_with_all_paths(self):
  if os.name == 'nt': self.skipTest('requires case-sensitive filesystem for SC/sc sidecars');
  v=self.video();self.put('星际旅程/星际旅程 S01E01.SC.ass');self.put('星际旅程/星际旅程 S01E01.sc.ass');it=self.plan()[0];self.assertEqual(it.action,'needs_review');self.assertIn('bundle_collision',it.reason);self.assertEqual([f['path'] for f in it.source_inventory['files']],[str(v)])
 def test_25_collection_failure_does_not_replace_stop(self):
  v,w,it=self.stopped();reason=it.reason
  with patch.object(q,'_upgrade_iter_dir',side_effect=PermissionError('new metadata collection error')):inv=q._group_source_inventory([v.parent],reason)
  self.assertEqual(inv['stop_reason'],reason);self.assertEqual(inv['status'],'failed')
 def test_26_inventory_does_not_hash_or_probe(self):
  v,w,it=self.stopped()
  with patch.object(q,'_maybe_sha256',side_effect=AssertionError('no hashes')):inv=q._group_source_inventory([v.parent],it.reason)
  self.assertEqual(len(inv['files']),2)
 def test_27_casefold_owner_negative_evidence(self):
  v=self.video();self.put('星际旅程/星际旅程 s01e01.mp4');v.with_suffix('.chs.ass').write_bytes(b'x')
  with self.assertRaisesRegex(a.UnsafeComponentError,'sidecar_owner_ambiguous'):a.matching_subtitle_plan(v,v)
 def test_28_readonly_collection_and_plan(self):
  v,w,it=self.stopped();before={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in self.s.rglob('*') if p.is_file()};self.plan();after={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in self.s.rglob('*') if p.is_file()};self.assertEqual(before,after)

 def test_29_empty_root_groups_have_distinct_identifiers(self):
  one=q._attach_group_source_inventory([q.UpgradeItem('needs_review',self.s,None,reason='empty')],self.s)[0]
  two=q._attach_group_source_inventory([q.UpgradeItem('needs_review',self.d,None,reason='empty')],self.d)[0]
  self.assertNotEqual(one.source_inventory['group_id'],two.source_inventory['group_id']);self.assertEqual(one.source_inventory['scope'],'library_root')
 def test_30_secondary_enumeration_EIO_preserves_target_stop(self):
  v=self.video();target=self.video(root=self.d);target.with_suffix('.v2.ass').write_bytes(b'x');native=q._upgrade_iter_dir;calls=[]
  def fail(p):
   if Path(p)==v.parent:
    calls.append(p)
    if len(calls)>2:raise OSError('secondary enumeration EIO')
   return native(p)
  with patch.object(q,'_upgrade_iter_dir',side_effect=fail):it=self.plan()[0]
  self.assertIn('sidecar_tag_ambiguous',it.reason);self.assertNotIn('secondary enumeration',it.reason);self.assertEqual(it.source_inventory['status'],'failed');self.assertIn('secondary enumeration EIO',str(it.source_inventory['errors']))

 def test_31_relative_inputs_have_absolute_logical_inventory_paths(self):
  v=self.video();old_cwd=os.getcwd();self.addCleanup(os.chdir,old_cwd);os.chdir(self.r);relative=Path(os.path.relpath(v.parent));inv=q._group_source_inventory([relative],'stop');self.assertEqual(inv['files'][0]['path'],str(relative.absolute()/v.name));self.assertTrue(Path(inv['files'][0]['path']).is_absolute());self.assertTrue(Path(inv['files'][0]['path']).samefile(v));self.assertEqual(inv['source_roots'],[str(relative.absolute())])
 def test_32_observed_stat_is_metadata_not_hash(self):
  v=self.video();inv=q._group_source_inventory([v.parent],'stop');file=inv['files'][0];self.assertEqual(file['observed_size'],v.stat().st_size);self.assertEqual(file['observed_mtime_ns'],v.stat().st_mtime_ns);self.assertNotIn('sha256',file)

 def test_33_logical_dotdot_does_not_retarget_symlink_ancestry(self):
  if os.name == 'nt': self.skipTest('POSIX symlink .. semantics required');
  outer=self.r/'outer';(outer/'inner').mkdir(parents=True);(self.r/'alias').symlink_to(outer/'inner',target_is_directory=True);real=self.put('source/actual S01E01.mkv',outer);self.video();logical=self.r/'alias'/'..'/'source';inv=q._group_source_inventory([logical],'stop');self.assertEqual(len(inv['files']),1);self.assertTrue(Path(inv['files'][0]['path']).samefile(real));self.assertIn('alias/../source',inv['files'][0]['path'])

 def test_34_unknown_tag_has_readable_reason(self):
  v,w,it=self.stopped();self.assertIn('字幕标签',it.reason);self.assertEqual(it.source_inventory['stop_detail']['observed_tag'],'v2')
 def test_35_unexpected_collection_failure_does_not_obscure_stop(self):
  v=self.video()
  with patch.object(q,'_upgrade_iter_dir',side_effect=RuntimeError('synthetic diagnostic failure')):inv=q._group_source_inventory([v.parent],'original refusal')
  self.assertEqual(inv['stop_reason'],'original refusal');self.assertEqual(inv['status'],'failed');self.assertIn('RuntimeError',str(inv['errors']))

 def test_36_new_alias_cannot_bypass_existing_destination_case_alias(self):
  v=self.video();v.with_suffix('.SC.ass').write_bytes(b'x');planned=self.plan()[0].dest_final;foreign=planned.with_suffix('.sc.ass');foreign.parent.mkdir(parents=True,exist_ok=True);foreign.write_bytes(b'foreign subtitle');it=self.plan()[0];self.assertEqual(it.action,'needs_review');self.assertIn('unsafe_component_collision',it.reason);self.assertEqual(it.src_video,v);self.assertEqual(foreign.read_bytes(),b'foreign subtitle')
 def test_37_alias_does_not_bypass_multiepisode_guard(self):
  v=self.put('星际旅程/星际旅程 S01E01-E02.mkv');v.with_suffix('.SC.ass').write_bytes(b'x');it=self.plan()[0];self.assertEqual(it.action,'needs_review');self.assertIn('multi_episode',it.reason);self.assertEqual(it.src_video,v)
 def test_38_alias_does_not_bypass_named_part_guard(self):
  v=self.video(series='星际旅程 苍蓝篇 第2部分');v.with_suffix('.JPSC.ass').write_bytes(b'x');self.video(root=self.d);it=self.plan()[0];self.assertEqual(it.action,'needs_review');self.assertIsNone(it.src_video);self.assertIn(str(v),[f['path'] for f in it.source_inventory['files']])
 def test_39_carried_suffix_preserves_case_without_actual_rename(self):
  v=self.video();sub=v.with_suffix('.sC.forced.ass');sub.write_bytes(b'x');plan=a.matching_subtitle_plan(v,v.with_name('新的作品 S01E01.mkv'));self.assertEqual(plan[0][1].name,'新的作品 S01E01.sC.forced.ass');self.assertTrue(sub.exists())

if __name__=='__main__':unittest.main(verbosity=2)
