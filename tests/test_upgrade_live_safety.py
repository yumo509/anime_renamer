# -*- coding: utf-8 -*-
"""v3.12.5 fault injection, sandbox only; no X:/W: access."""
import json, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import quality_upgrade as q
from anime_renamer import FileOpRecorder, rollback_from_ops, file_sha256

class LiveSafetyTests(unittest.TestCase):
 def setUp(self):
  self.temp=tempfile.TemporaryDirectory(); self.addCleanup(self.temp.cleanup)
  self.base=Path(self.temp.name);self.src=self.base/'src';self.dst=self.base/'dst';self.arc=self.base/'arc'
  self.src.mkdir();self.dst.mkdir()
 def put(self,p,b=b'new_video_bytes_123456'):
  p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b);return p
 def video(self,root,name='演示番',ep='01',suffix='.mkv'):
  return self.put(root/name/(name+' S01E'+ep+suffix))
 def probe(self,p):
  return q.MediaInfo(ok=True,height=1080,width=1920,video_codec='hevc' if self.src in p.parents else 'avc',bit_depth=10 if self.src in p.parents else 8,embedded_subs=['chi'] if self.src in p.parents else [],size=200000000,duration=1440,audio_codecs=['aac'])
 def plan(self):return q.plan_upgrade(self.src,self.dst,probe=self.probe)
 def execute(self,items):
  r=FileOpRecorder(False);q.execute_plan(items,self.dst,self.arc,r);return r
 def pair(self):
  s=self.video(self.src);d=self.video(self.dst);d.write_bytes(b'old_video_bytes_654321');return s,d
 def test_partial_extension_explicit_review(self):
  self.video(self.src,suffix='.mkv.!qB')
  it=self.plan();self.assertTrue(it);self.assertTrue(all(i.action=='needs_review' for i in it));self.assertIn('未完成',it[0].reason)
 def test_partial_does_not_look_like_empty_folder(self):
  v=self.video(self.src,suffix='.mp4.part');self.assertEqual(q.source_series_skip_reason(v.parent),'')
 def test_disappears_during_probe_review(self):
  s,d=self.pair()
  def probe(p):
   if p==s:s.unlink()
   return self.probe(p)
  it=q.plan_upgrade(self.src,self.dst,probe=probe)
  self.assertTrue(all(i.action=='needs_review' for i in it));self.assertTrue(d.exists())
 def test_changes_during_probe_review(self):
  s,d=self.pair()
  def probe(p):
   if p==s:s.write_bytes(b'changed bytes longer')
   return self.probe(p)
  it=q.plan_upgrade(self.src,self.dst,probe=probe)
  self.assertTrue(all(i.action=='needs_review' for i in it))
 def test_probe_exception_explicit_review(self):
  self.pair()
  with patch.object(self,'probe',side_effect=PermissionError('unreadable')):
   self.assertTrue(all(i.action=='needs_review' for i in self.plan()))
 def test_inventory_permission_error_not_empty_library(self):
  self.pair();orig=q._upgrade_iter_dir
  def listing(p):
   if Path(p)==self.dst:raise PermissionError('library unavailable')
   return orig(p)
  with patch.object(q,'_upgrade_iter_dir',side_effect=listing):it=self.plan()
  self.assertEqual([i.action for i in it],['needs_review']);self.assertIn('扫描失败',it[0].reason)
 def test_failed_alternative_cannot_be_ignored(self):
  a=self.video(self.src);b=self.put(a.with_name('alternative S01E01.mkv'))
  chosen,note=q._choose_src_video([a,b],lambda p: q.MediaInfo(ok=False) if p==b else self.probe(p))
  self.assertIsNone(chosen);self.assertIn('不完整证据',note)
 def test_source_changed_after_plan_old_intact(self):
  s,d=self.pair();it=self.plan();s.write_bytes(b'changed')
  r=self.execute(it);self.assertEqual(d.read_bytes(),b'old_video_bytes_654321');self.assertTrue(any(not o['ok'] for o in r.ops))
 def test_source_missing_after_plan_old_intact(self):
  s,d=self.pair();it=self.plan();s.unlink();self.execute(it);self.assertEqual(d.read_bytes(),b'old_video_bytes_654321')
 def test_destination_changed_after_plan_not_archived(self):
  s,d=self.pair();it=self.plan();d.write_bytes(b'EXTERNAL CHANGE');r=self.execute(it)
  self.assertEqual(d.read_bytes(),b'EXTERNAL CHANGE');self.assertFalse(list(self.arc.rglob('*.replaced.mkv')))
 def test_source_changes_during_stage_old_intact(self):
  s,d=self.pair();it=self.plan()
  def checkpoint(rec,phase,op):
   if phase=='temp_written' and op.get('kind')=='upgrade_staging' and Path(op['read_src'])==s:s.write_bytes(b'changed while staging')
  with patch.object(FileOpRecorder,'checkpoint',new=checkpoint):r=self.execute(it)
  self.assertEqual(d.read_bytes(),b'old_video_bytes_654321');self.assertTrue(any(not x['ok'] for x in r.ops))
 def test_source_unreadable_during_stage_old_intact(self):
  s,d=self.pair();it=self.plan()
  def checkpoint(rec,phase,op):
   if phase=='temp_created' and op.get('kind')=='upgrade_staging':raise PermissionError('denied')
  with patch.object(FileOpRecorder,'checkpoint',new=checkpoint):self.execute(it)
  self.assertEqual(d.read_bytes(),b'old_video_bytes_654321')
 def test_subtitle_staging_failure_old_pair_intact(self):
  s,d=self.pair();sub=self.put(s.with_suffix('.chs.ass'),b'newsub');oldsub=self.put(d.with_suffix('.ass'),b'oldsub');it=self.plan()
  def checkpoint(rec,phase,op):
   if phase=='temp_created' and op.get('kind')=='upgrade_staging' and Path(op['read_src'])==sub:raise OSError('subtitle staging fault')
  with patch.object(FileOpRecorder,'checkpoint',new=checkpoint):self.execute(it)
  self.assertEqual(d.read_bytes(),b'old_video_bytes_654321');self.assertEqual(oldsub.read_bytes(),b'oldsub')
 def test_subtitle_commit_failure_compensates_video(self):
  s,d=self.pair();self.put(s.with_suffix('.chs.ass'),b'newsub');oldsub=self.put(d.with_suffix('.ass'),b'oldsub');it=self.plan()
  def checkpoint(rec,phase,op):
   if phase=='temp_written' and op.get('kind')=='upgrade_subtitle':raise OSError('private partial-copy fault')
  with patch.object(FileOpRecorder,'checkpoint',new=checkpoint):r=self.execute(it)
  self.assertEqual(d.read_bytes(),b'old_video_bytes_654321');self.assertEqual(oldsub.read_bytes(),b'oldsub')
  self.assertFalse(d.with_suffix('.chs.ass').exists());self.assertTrue(any(o.get('compensated') for o in r.ops))
 def test_late_new_target_same_episode_different_extension(self):
  s=self.video(self.src);it=self.plan();self.video(self.dst,suffix='.mp4');r=self.execute(it)
  self.assertTrue(any(not o['ok'] for o in r.ops));self.assertFalse((self.dst/'演示番'/'Season 01'/'演示番 S01E01.mkv').exists())
 def test_punctuation_dest_overlap_is_review_even_exact_folder(self):
  self.video(self.src,name='为丑女献上花束。');self.video(self.dst,name='为丑女献上花束。');self.video(self.dst,name='为丑女献上花束')
  it=self.plan();self.assertTrue(all(i.action=='needs_review' for i in it));self.assertIn('标点',it[0].reason)
 def test_peer_episode_only_also_review(self):
  self.video(self.src,name='为丑女献上花束。');self.video(self.dst,name='为丑女献上花束。',ep='02');self.video(self.dst,name='为丑女献上花束',ep='01')
  self.assertTrue(all(i.action=='needs_review' for i in self.plan()))
 def test_peer_nonoverlap_allows_exact_preference(self):
  self.video(self.src,name='为丑女献上花束。');self.video(self.dst,name='为丑女献上花束。',ep='02');self.video(self.dst,name='为丑女献上花束',ep='03')
  self.assertEqual([i.action for i in self.plan()],['add'])
 def test_year_conflict_stays_blocked(self):
  self.assertIsNone(q.match_series('我回来了，欢迎回家 (2024)',['我回来了，欢迎回来 (2023)'])[0])
 def test_typos_full_work_alias_only(self):
  self.assertTrue(q.typo_alias_titles('我回来了，欢迎回家','我回来了，欢迎回来'))
  self.assertFalse(q.typo_alias_titles('另一个长作品标题回家','另一个长作品标题回来'))
  self.assertFalse(q.remainders_are_translation_pair('其他系列 觉醒节拍','其他系列 BEATBREAK'))
 def test_same_run_write_collisions_all_review(self):
  self.video(self.src);self.video(self.src,name='演示番_1');self.video(self.dst,ep='02')
  it=self.plan();self.assertTrue(all(i.action=='needs_review' for i in it));self.assertIn('同一轮',it[0].reason)
 def test_new_series_casefold_collision_all_review(self):
  self.video(self.src,name='CaseTitle');self.video(self.src,name='casetitle_1')
  self.assertTrue(all(i.action=='needs_review' for i in self.plan()))
 def test_two_adds_execute_then_idempotent_then_rollback(self):
  self.video(self.src,ep='01');self.video(self.src,ep='02');it=self.plan();r=self.execute(it)
  self.assertFalse([o for o in r.ops if not o['ok']],r.ops)
  self.assertEqual([i.action for i in self.plan()],['skip_same','skip_same'])
  out=rollback_from_ops(r.ops,dry_run=False);self.assertTrue(all(s=='ok' for _,s,_ in out))
  self.assertFalse(list(self.dst.rglob('*.mkv')))
 def test_preview_does_not_write_media(self):
  s,d=self.pair();before=(s.read_bytes(),d.read_bytes());it=self.plan();r=FileOpRecorder(True)
  q.execute_plan(it,self.dst,self.arc,r);self.assertEqual((s.read_bytes(),d.read_bytes()),before);self.assertFalse(self.arc.exists())


 def test_empty_source_needs_review(self):
  self.put(self.src/'演示番'/'演示番 S01E01.mkv', b'')
  it=self.plan();self.assertTrue(it);self.assertTrue(all(i.action=='needs_review' for i in it));self.assertIn('文件为空',it[0].reason)
 def test_target_changes_during_staging_old_not_archived(self):
  s,d=self.pair();it=self.plan()
  def checkpoint(rec,phase,op):
   if phase=='temp_written' and op.get('kind')=='upgrade_staging' and Path(op['read_src'])==s:d.write_bytes(b'TARGET MUTATED DURING STAGING')
  with patch.object(FileOpRecorder,'checkpoint',new=checkpoint):r=self.execute(it)
  self.assertEqual(d.read_bytes(),b'TARGET MUTATED DURING STAGING')
  self.assertFalse(list(self.arc.rglob('*.replaced.mkv')));self.assertTrue(any(not x['ok'] for x in r.ops))
 def test_source_changes_during_hash_old_intact(self):
  s,d=self.pair();it=self.plan();orig=q.file_sha256
  def hasher(p):
   digest=orig(p)
   if Path(p)==s:s.write_bytes(b'changed during hash')
   return digest
  with patch.object(q,'file_sha256',side_effect=hasher):r=self.execute(it)
  self.assertEqual(d.read_bytes(),b'old_video_bytes_654321');self.assertTrue(any(not x['ok'] for x in r.ops))
 def test_two_replacements_reconcile_own_inventory(self):
  s1=self.video(self.src,ep='01');s2=self.video(self.src,ep='02')
  d1=self.video(self.dst,ep='01');d2=self.video(self.dst,ep='02')
  d1.write_bytes(b'old1');d2.write_bytes(b'old2')
  it=self.plan();self.assertEqual([i.action for i in it],['replace','replace'])
  r=self.execute(it);self.assertFalse([o for o in r.ops if not o['ok']],r.ops)
  self.assertEqual(d1.read_bytes(),s1.read_bytes());self.assertEqual(d2.read_bytes(),s2.read_bytes())
 def test_partial_before_video_extension(self):
  self.video(self.src,suffix='.part.mkv')
  it=self.plan();self.assertTrue(it);self.assertTrue(all(i.action=='needs_review' for i in it));self.assertIn('未完成',it[0].reason)
 def test_planning_is_deterministic(self):
  self.video(self.src,ep='01');self.video(self.src,ep='02');self.video(self.dst,ep='01')
  key=lambda items:[(i.action,i.reason,str(i.dest_final) if i.dest_final else '',i.episode.label() if i.episode else '') for i in items]
  self.assertEqual(key(self.plan()),key(self.plan()))


 def test_preview_manifest_omits_heavy_fields(self):
  s,d=self.pair();arc=self.base/'local_backups'/'preview'
  from quality_upgrade import run_upgrade
  rc=run_upgrade(str(self.src),str(self.dst),archive=str(arc),dry_run=True,yes=False,probe=self.probe,confirm=False)
  self.assertEqual(rc,0)
  mans=list(arc.glob('upgrade_manifest_*.json'))
  self.assertTrue(mans)
  data=json.loads(mans[0].read_text(encoding='utf-8'))
  self.assertEqual(data.get('mode'),'preview')
  self.assertTrue(data.get('items'))
  self.assertTrue(all(not (it.get('plan_stats') or it.get('target_inventory')) for it in data['items']))
 def test_execute_manifest_keeps_inventories(self):
  s,d=self.pair()
  from quality_upgrade import run_upgrade
  rc=run_upgrade(str(self.src),str(self.dst),archive=str(self.arc),dry_run=False,yes=True,probe=self.probe,confirm=False)
  self.assertEqual(rc,0)
  mans=list(self.arc.glob('upgrade_manifest_*.json'))
  self.assertTrue(mans)
  data=json.loads(mans[0].read_text(encoding='utf-8'))
  self.assertEqual(data.get('mode'),'execute')
  self.assertTrue(any(it.get('plan_stats') for it in data['items'] if it.get('action') in {'replace','add'}))
 def test_same_run_collision_reason_lists_sources(self):
  self.video(self.src);self.video(self.src,name='演示番_1');self.video(self.dst,ep='02')
  it=self.plan()
  self.assertTrue(all(i.action=='needs_review' for i in it))
  self.assertTrue(any('演示番/' in (i.reason or '') and '演示番_1/' in (i.reason or '') for i in it), it[0].reason)
 def test_preview_skips_inventory_signature_but_keeps_conflict_audit(self):
  self.video(self.src,name='为丑女献上花束。');self.video(self.dst,name='为丑女献上花束。');self.video(self.dst,name='为丑女献上花束')
  with patch.object(q,'inventory_signature',side_effect=AssertionError('should not stamp in preview')):
   it=q.plan_upgrade(self.src,self.dst,probe=self.probe,compute_hashes=False)
  self.assertTrue(all(i.action=='needs_review' for i in it));self.assertIn('标点',it[0].reason)
 def test_latest_pointer_updated_under_local_backups(self):
  s,d=self.pair();lb=self.base/'local_backups';arc=lb/'upgrade_preview_YZ_testrun'
  from quality_upgrade import run_upgrade
  rc=run_upgrade(str(self.src),str(self.dst),archive=str(arc),dry_run=True,yes=False,probe=self.probe,confirm=False)
  self.assertEqual(rc,0)
  pointer=lb/'upgrade_preview_YZ_latest.txt'
  self.assertTrue(pointer.exists())
  text=pointer.read_text(encoding='utf-8')
  self.assertIn(str(arc),text)
  self.assertIn('upgrade_manifest_',text)
 def test_pointer_not_written_outside_local_backups(self):
  s,d=self.pair()
  from quality_upgrade import run_upgrade
  rc=run_upgrade(str(self.src),str(self.dst),archive=str(self.arc),dry_run=True,yes=False,probe=self.probe,confirm=False)
  self.assertEqual(rc,0)
  self.assertFalse((self.arc.parent/'upgrade_preview_YZ_latest.txt').exists())
 def test_format_plan_review_breakdown(self):
  self.video(self.src);self.video(self.src,name='演示番_1');self.video(self.dst,ep='02')
  from quality_upgrade import format_plan
  text=format_plan(self.plan(),self.src,self.dst,self.arc,True)
  self.assertIn('待确认构成',text);self.assertIn('同轮重复写入',text)

if __name__=='__main__':unittest.main()
