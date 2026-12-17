"""Exit-status and existing SP scan boundaries; synthetic BOX-only, no network."""
import contextlib,functools,hashlib,io,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
import anime_renamer as a
import quality_upgrade as q

class ExitStatusTests(unittest.TestCase):
 def setUp(self):self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.root=Path(self.t.name)
 def cli(self,*args):
  r=subprocess.run([sys.executable,a.__file__,*map(str,args)],stdin=subprocess.DEVNULL,capture_output=True,cwd=self.root,timeout=8)
  return r
 def runner(self,root=None,**kwargs):return a.AnimeRenamer(str(root or self.root),data_source='bangumi',**kwargs)
 def quiet(self,r):
  for name in ['merge_single_episode_folders','process_root_video_files','cleanup_duplicate_suffixes','save_log','save_tree']:setattr(r,name,Mock())
  return r
 def test_missing_legacy_root_is_configuration_error(self):self.assertEqual(self.cli('--path',self.root/'不存在 中文','--source','bangumi').returncode,2)
 def test_file_root_is_configuration_error(self):
  p=self.root/'不是目录.txt';p.write_text('KEEP');self.assertEqual(self.cli('--path',p,'--source','bangumi').returncode,2);self.assertEqual(p.read_text(),'KEEP')
 def test_legacy_flags_without_root_are_configuration_error(self):self.assertEqual(self.cli('--source','bangumi').returncode,2)
 def test_invalid_root_run_refuses_before_journal(self):
  r=self.runner(self.root/'absent',dry_run=False)
  with patch.object(r.recorder,'ensure_journal',side_effect=AssertionError('journal before valid root')),contextlib.redirect_stdout(io.StringIO()):self.assertEqual(r.run(),2)
  self.assertEqual(list(self.root.iterdir()),[])
 def test_successful_empty_preview_returns_zero(self):
  with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(self.runner(dry_run=True).run(),0)
 def test_recorded_operation_failure_returns_one(self):
  r=self.quiet(self.runner(dry_run=True));r.errors=1
  with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(r.run(),1)
 def test_review_without_operation_failure_is_not_runtime_error(self):
  r=self.quiet(self.runner(dry_run=True));r.changes.append('待确认: multi_episode')
  with contextlib.redirect_stdout(io.StringIO()):self.assertEqual(r.run(),0)
 def test_legacy_menu_propagates_run_status_but_preserves_none_helpers(self):
  for status,expected in [(None,0),(0,0),(1,1),(2,2)]:
   class Fake:
    def __init__(self,**kwargs):pass
    def run(self):return status
   answers=iter(['',str(self.root),'3','1','1','1','2','1','1','y'])
   with contextlib.redirect_stdout(io.StringIO()):code=a._run_legacy_interactive(input_fn=lambda p:next(answers),output_fn=lambda *x,**k:None,renamer_factory=Fake)
   self.assertEqual(code,expected)
 def test_help_non_tty_eof_and_upgrade_errors_unchanged(self):
  self.assertEqual(self.cli('--help').returncode,0);self.assertEqual(self.cli('upgrade','--help').returncode,0);self.assertEqual(self.cli().returncode,0)
  self.assertEqual(self.cli('upgrade','--from',self.root/'missing','--to',self.root).returncode,2)
 def test_unreadable_existing_root_reports_runtime_error(self):
  if not hasattr(os,'geteuid') or os.geteuid()==0:self.skipTest('POSIX non-root required')
  p=self.root/'unreadable';p.mkdir();p.chmod(0)
  try:self.assertEqual(self.cli('--path',p,'--source','bangumi').returncode,1)
  finally:p.chmod(0o700)

class SPBoundaryTests(unittest.TestCase):
 def setUp(self):self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.root=Path(self.t.name)
 def video(self,p):p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(b'SYNTHETIC');return p
 def inventory(self,r):return {str(p.relative_to(r)):p.read_bytes() if p.is_file() else None for p in r.rglob('*')}
 def test_asset_names_are_exact_normalized_names_not_all_sp_prefixes(self):
  for name in ['SP','sp','Sp','SPS','Fonts','NCOP']:self.assertTrue(a.is_asset_folder_name(name),name)
  for name in ['Specials','Special','Season 00','Season00','S00','SP作品','sp-extra']:self.assertFalse(a.is_asset_folder_name(name),name)
 def test_upgrade_series_enumeration_excludes_sp_child_but_not_root_name(self):
  root=self.root/'SP';self.video(root/'测验作品'/'测验作品 S01E01.mkv');self.video(root/'sp'/'测验作品 S00E01.mkv')
  self.assertEqual([p.name for p in q.list_series_dirs(root)],['测验作品'])
 def test_upgrade_nested_sp_is_excluded_not_reviewed_or_numbered(self):
  src=self.root/'src';dst=self.root/'dst';dst.mkdir();v=self.video(src/'测验作品'/'SP'/'测验作品 S00E01.mkv');before=self.inventory(self.root)
  self.assertEqual(q.iter_video_files(src/'测验作品'),[]);items=q.plan_upgrade(src,dst,compute_hashes=False)
  self.assertEqual(len(items),1);self.assertEqual(items[0].action,'needs_review');self.assertEqual(items[0].src_series,src);self.assertIsNone(items[0].src_video);self.assertIn('无视频',items[0].reason);self.assertEqual(self.inventory(self.root),before)
  self.assertEqual(q.iter_video_files(v.parent),[v]) # helper root is not itself filtered; CLI series boundary is.
 def test_upgrade_root_direct_video_not_indexed(self):
  src=self.root/'SP';dst=self.root/'dst';dst.mkdir();self.video(src/'测验作品 S00E01.mkv')
  self.assertEqual(q.list_series_dirs(src),[]);items=q.plan_upgrade(src,dst,compute_hashes=False)
  self.assertEqual(len(items),1);self.assertEqual(items[0].action,'needs_review');self.assertEqual(items[0].src_series,src);self.assertIsNone(items[0].src_video);self.assertIn('根目录散文件',items[0].reason)
 def test_upgrade_specials_and_explicit_season00_are_scannable(self):
  for directory in ['Specials','Special','Season 00','Season00','S00']:
   with self.subTest(directory=directory):
    series=self.root/directory/'测验作品';v=self.video(series/directory/'测验作品 S00E01.mkv')
    self.assertEqual(q.iter_video_files(series),[v]);ref=q.identify_episode(v,series);self.assertTrue(ref.certain);self.assertEqual(ref.key,(0,1))
 def test_filename_special_marker_still_reviews_even_explicit_s00(self):
  for name in ['特别篇样本 S00E01.mkv','测验作品 SP01.mkv','测验作品 OVA1.mkv']:
   ref=q.identify_episode(Path(name));self.assertFalse(ref.certain);self.assertEqual(ref.reason,'special_or_side')
 def test_upgrade_plain_s00_new_series_add_and_source_no_mutation(self):
  src=self.root/'src';dst=self.root/'dst';dst.mkdir();v=self.video(src/'测验作品'/'Season 00'/'测验作品 S00E01.mkv');before=self.inventory(self.root)
  items=q.plan_upgrade(src,dst,compute_hashes=False);self.assertEqual(len(items),1);self.assertEqual(items[0].action,'add');self.assertEqual(items[0].episode.key,(0,1));self.assertEqual(self.inventory(self.root),before)
 def test_legacy_deep_video_detection_includes_resource_sp(self):
  series=self.root/'测验作品';self.video(series/'SP'/'测验作品 S00E01.mkv');r=a.AnimeRenamer(str(self.root),dry_run=True,data_source='bangumi')
  self.assertTrue(r.has_video_files(series));self.assertEqual(q.iter_video_files(series),[])
 def test_legacy_season_processing_skips_nested_sp_and_fonts(self):
  series=self.root/'测验作品';self.video(series/'SP'/'测验作品 S00E01.mkv');self.video(series/'Fonts'/'测验作品 S00E02.mkv');before=self.inventory(self.root)
  r=a.AnimeRenamer(str(self.root),dry_run=False,data_source='bangumi')
  with contextlib.redirect_stdout(io.StringIO()):r.process_season_folders(series,'测验作品')
  self.assertEqual(self.inventory(self.root),before);self.assertEqual(r.recorder.ops,[])
 def test_legacy_top_level_sp_is_series_candidate_not_asset_global_skip(self):
  folder=self.root/'SP';self.video(folder/'测验作品 S00E01.mkv');r=a.AnimeRenamer(str(self.root),dry_run=True,data_source='bangumi');r.search_chinese_name=Mock(return_value=None)
  with contextlib.redirect_stdout(io.StringIO()):r.process_anime_folder(folder)
  r.search_chinese_name.assert_called_once_with('SP');self.assertEqual(r.folders_processed,1)
 def test_legacy_resource_sp_can_travel_with_parent_no_global_no_move_guarantee(self):
  folder=self.root/'[Group] 测验作品';v=self.video(folder/'SP'/'测验作品 S00E01.mkv');original=self.inventory(folder)
  r=a.AnimeRenamer(str(self.root),dry_run=False,data_source='bangumi');r.search_chinese_name=Mock(return_value=None)
  with contextlib.redirect_stdout(io.StringIO()):r.process_anime_folder(folder)
  dest=self.root/'测验作品';self.assertTrue(dest.is_dir());self.assertFalse(folder.exists());self.assertEqual(self.inventory(dest),original)
  with contextlib.redirect_stdout(io.StringIO()):result=a.rollback_from_ops(a.load_ops_file(r.recorder.journal_path),False)
  self.assertTrue(all(st=='ok' for _,st,_ in result));self.assertEqual(self.inventory(folder),original)

if __name__=='__main__':unittest.main()
