"""Normal concurrency/failure regressions; synthetic files only."""
import errno,json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import anime_renamer as ar
import file_safety as fs
import quality_upgrade as q
import test_upgrade_live_safety as live

class V2FailureTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.src=self.root/'source';self.dst=self.root/'destination';self.src.write_bytes(b'OWN')
    def recorder(self):return ar.FileOpRecorder(False,journal_path=self.root/'parent.jsonl')
    def test_eio_timeout_unchanged_source_is_unknown_and_halts(self):
        for mode in ('copy','rename'):
            for number in (errno.EIO,errno.ETIMEDOUT,errno.ECONNRESET):
                with self.subTest(mode=mode,number=number):
                    rec=ar.FileOpRecorder(False,journal_path=self.root/f'{mode}_{number}.jsonl')
                    with patch.object(fs,'rename_noreplace',side_effect=OSError(number,'uncertain remote outcome')):
                        with self.assertRaises(fs.JournalError):getattr(rec,mode)(self.src,self.dst,'video')
                    self.assertTrue(rec.halted);self.assertEqual(self.src.read_bytes(),b'OWN')
                    self.assertTrue(any(r.get('recovery_review') for r in ar.load_ops_file(rec.journal_path)))
    def test_incomplete_missing_corrupt_related_child_blocks(self):
        for state in ('pending','missing','corrupt'):
            with self.subTest(state=state):
                root=self.root/state;root.mkdir();src=root/'src';dst=root/'dst';src.write_bytes(b'OWN')
                rec=ar.FileOpRecorder(False,journal_path=root/'parent.jsonl');self.assertTrue(rec.copy(src,dst,'video'))
                child=root/'child.jsonl'
                if state=='pending':child.write_text('{"event":"intent","op_id":"unfinished"}\n')
                if state=='corrupt':child.write_bytes(b'{bad')
                rec.record('guard','upgrade_compensation_start',src,dst,ok=False,extra={'compensation_journal':str(child)})
                results=ar.rollback_from_ops(ar.load_ops_file(rec.journal_path),False)
                self.assertTrue(results);self.assertTrue(all(s=='review' for _,s,_ in results),results)
                self.assertEqual(dst.read_bytes(),b'OWN')
    def test_completed_child_tamper_blocks_restart(self):
        rec=self.recorder();self.assertTrue(rec.copy(self.src,self.dst,'video'))
        self.assertEqual(ar.run_rollback(str(rec.journal_path),False),0)
        children=list(self.root.glob('rollback_ops*.jsonl'));self.assertEqual(len(children),1)
        with children[0].open('ab') as stream:stream.write(b'{bad')
        before={p.name:p.read_bytes() for p in self.root.iterdir() if p.is_file()}
        self.assertEqual(ar.run_rollback(str(rec.journal_path),False),1)
        self.assertEqual(before,{p.name:p.read_bytes() for p in self.root.iterdir() if p.is_file()})
    def test_cross_drive_commonpath_failure_is_not_unhandled(self):
        rec=self.recorder();self.assertTrue(rec.copy(self.src,self.dst,'video'))
        with patch.object(fs.os.path,'commonpath',side_effect=ValueError('different drives')):
            results=ar.rollback_from_ops(rec.ops,False)
        self.assertTrue(all(s=='ok' for _,s,_ in results),results)
    def plan_fixture(self):
        t=live.LiveSafetyTests();t.base=self.root;t.src=self.root/'src';t.dst=self.root/'dst';t.arc=self.root/'archive';t.src.mkdir();t.dst.mkdir();s,d=t.pair()
        newsub=t.put(s.with_suffix('.chs.ass'),b'NEW-SUB');oldsub=t.put(d.with_suffix('.ass'),b'OLD-SUB')
        return t,s,d,oldsub,t.plan()
    def test_planned_video_cannot_adopt_replaced_target_at_recorder_entry(self):
        t,s,d,sub,items=self.plan_fixture();native=ar.FileOpRecorder.rename
        def swap(rec,source,dest,kind,**kw):
            if kind=='replaced_video':d.rename(self.root/'preserved_original');d.write_bytes(b'FOREIGN-VIDEO')
            return native(rec,source,dest,kind,**kw)
        with patch.object(ar.FileOpRecorder,'rename',swap):r=t.execute(items)
        self.assertEqual(d.read_bytes(),b'FOREIGN-VIDEO')
        self.assertFalse(any(op.get('ok') and op.get('kind')=='replaced_video' for op in r.ops))
    def test_planned_subtitle_cannot_adopt_replaced_target_at_recorder_entry(self):
        t,s,d,sub,items=self.plan_fixture();native=ar.FileOpRecorder.rename
        def swap(rec,source,dest,kind,**kw):
            if kind=='replaced_subtitle':sub.rename(self.root/'preserved_sub');sub.write_bytes(b'FOREIGN-SUB')
            return native(rec,source,dest,kind,**kw)
        with patch.object(ar.FileOpRecorder,'rename',swap):r=t.execute(items)
        self.assertEqual(sub.read_bytes(),b'FOREIGN-SUB');self.assertEqual(d.read_bytes(),b'old_video_bytes_654321')
    def test_network_fault_never_enters_automatic_compensation(self):
        t,src,dst,sub,items=self.plan_fixture()
        rec=ar.FileOpRecorder(False,journal_path=self.root/'parent.jsonl')
        with patch.object(fs,'rename_noreplace',side_effect=TimeoutError(errno.ETIMEDOUT,'uncertain')):
            with self.assertRaises(fs.JournalError):q.execute_plan(items,t.dst,t.arc,rec)
        self.assertEqual(dst.read_bytes(),b'old_video_bytes_654321')
        self.assertFalse(list(self.root.rglob('upgrade_compensation*.jsonl')))
        self.assertTrue(any(r.get('recovery_review') for r in ar.load_ops_file(rec.journal_path)))
    def test_windows_network_error_mapped_to_einval_is_still_unknown(self):
        rec=self.recorder();error=OSError(errno.EINVAL,'network name deleted');error.winerror=64
        with patch.object(fs,'rename_noreplace',side_effect=error):
            with self.assertRaises(fs.JournalError):rec.rename(self.src,self.dst,'video')
        self.assertTrue(rec.halted)
    def test_recovery_gate_excludes_second_cooperating_session(self):
        rec=self.recorder();self.assertTrue(rec.copy(self.src,self.dst,'video'))
        with ar.recovery_session(rec.journal_path,self.root/'first_child.jsonl'):
            before=self.dst.read_bytes()
            with self.assertRaises(fs.JournalError):
                with ar.recovery_session(rec.journal_path,self.root/'second_child.jsonl'):pass
            self.assertEqual(self.dst.read_bytes(),before)
        self.assertFalse(fs.recovery_lock_path(rec.journal_path).exists())
        self.assertFalse(any(x.get('recovery_review') for x in ar.load_ops_file(rec.journal_path)))
    def test_parent_completion_failure_retains_review_on_restart(self):
        rec=self.recorder();self.assertTrue(rec.copy(self.src,self.dst,'video'))
        with self.assertRaises(fs.JournalError):
            with ar.recovery_session(rec.journal_path,self.root/'child.jsonl') as session:
                out=ar.rollback_from_ops(rec.ops,False,recovery_session=session)
                self.assertTrue(all(status=='ok' for _,status,_ in out))
                append=session.parent_writer.append
                def fail_result(row):
                    if row.get('event')=='result':raise OSError('parent fsync failure')
                    append(row)
                session.parent_writer.append=fail_result
        self.assertTrue(fs.recovery_lock_path(rec.journal_path).exists())
        before={str(p.relative_to(self.root)):p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        self.assertEqual(ar.run_rollback(str(rec.journal_path),False),1)
        self.assertEqual(before,{str(p.relative_to(self.root)):p.read_bytes() for p in self.root.rglob('*') if p.is_file()})
    def test_complete_child_replaced_with_same_bytes_is_not_trusted(self):
        rec=self.recorder();self.assertTrue(rec.copy(self.src,self.dst,'video'));self.assertEqual(ar.run_rollback(str(rec.journal_path),False),0)
        child=next(self.root.glob('rollback_ops*.jsonl'));content=child.read_bytes();child.rename(self.root/'preserved_child');child.write_bytes(content)
        self.assertEqual(ar.run_rollback(str(rec.journal_path),False),1)
    def test_copied_journal_cannot_drop_original_recovery_context(self):
        rec=self.recorder();self.assertTrue(rec.copy(self.src,self.dst,'video'))
        copied=self.root/'copied.jsonl';copied.write_bytes(rec.journal_path.read_bytes())
        rec.journal.append({'event':'intent','op_id':'pending_recovery','op':'recovery_session','origin_journal':str(rec.journal_path)})
        self.assertEqual(ar.run_rollback(str(copied),False),1)
        self.assertEqual(self.dst.read_bytes(),b'OWN')
    def test_unanchored_result_list_requires_original_journal(self):
        rec=self.recorder();self.assertTrue(rec.copy(self.src,self.dst,'video'))
        detached=[{k:v for k,v in row.items() if k!='origin_journal'} for row in rec.ops]
        with self.assertRaises(fs.JournalError):ar.rollback_from_ops(detached,False)
        self.assertEqual(self.dst.read_bytes(),b'OWN')
    def test_rmdir_eio_retains_unknown_state(self):
        directory=self.root/'empty';directory.mkdir();rec=self.recorder()
        if sys.platform.startswith('linux'):
            native=fs.os.rmdir
            def fail(path,*args,**kwargs):
                if os.fsdecode(path)=='empty':raise OSError(errno.EIO,'ambiguous rmdir')
                return native(path,*args,**kwargs)
            patcher=patch.object(fs.os,'rmdir',fail)
        else:
            native=Path.rmdir
            def fail(path,*args,**kwargs):
                if path==directory:raise OSError(errno.EIO,'ambiguous rmdir')
                return native(path,*args,**kwargs)
            patcher=patch.object(Path,'rmdir',fail)
        with patcher:
            with self.assertRaises(fs.JournalError):rec.rmdir_empty(directory)
        self.assertTrue(rec.halted);self.assertTrue(directory.exists())

    def test_explicit_parent_cannot_redirect_recovery_context(self):
        rec=self.recorder();self.assertTrue(rec.copy(self.src,self.dst,'video'))
        other=ar.FileOpRecorder(False,journal_path=self.root/'other.jsonl');other.ensure_journal()
        results=ar.rollback_from_ops(rec.ops,False,parent_journal=other.journal_path)
        self.assertTrue(all(status=='review' for _,status,_ in results))
        self.assertEqual(self.dst.read_bytes(),b'OWN')
    def test_completed_child_missing_blocks_restart(self):
        rec=self.recorder();self.assertTrue(rec.copy(self.src,self.dst,'video'));self.assertEqual(ar.run_rollback(str(rec.journal_path),False),0)
        child=next(self.root.glob('rollback_ops*.jsonl'));child.unlink()
        self.assertEqual(ar.run_rollback(str(rec.journal_path),False),1)
    def test_crash_equivalent_after_parent_completion_retains_gate(self):
        rec=self.recorder();self.assertTrue(rec.copy(self.src,self.dst,'video'))
        native=Path.unlink
        def fail_lock(path,*args,**kwargs):
            if path==fs.recovery_lock_path(rec.journal_path):raise PermissionError('gate cleanup interrupted')
            return native(path,*args,**kwargs)
        with patch.object(Path,'unlink',fail_lock):
            with self.assertRaises(fs.JournalError):ar.rollback_from_ops(rec.ops,False)
        self.assertEqual(ar.run_rollback(str(rec.journal_path),False),1)

    def test_parent_recorder_cannot_mutate_while_recovery_active(self):
        rec=self.recorder();self.assertTrue(rec.copy(self.src,self.dst,'video'))
        with ar.recovery_session(rec.journal_path,self.root/'child.jsonl'):
            with self.assertRaises(fs.JournalError):rec.copy(self.src,self.root/'unwanted','video')
        self.assertFalse((self.root/'unwanted').exists())

    def test_planned_video_hash_is_not_ignored_when_stamp_is_preserved(self):
        t,src,dst,sub,items=self.plan_fixture();native=ar.FileOpRecorder.rename
        self.assertTrue(items[0].dst_hash)
        def edit(rec,source,target,kind,**kw):
            if kind=='replaced_video':
                stamp=dst.stat();dst.write_bytes(b'X'*stamp.st_size);os.utime(dst,ns=(stamp.st_atime_ns,stamp.st_mtime_ns))
            return native(rec,source,target,kind,**kw)
        with patch.object(ar.FileOpRecorder,'rename',edit):r=t.execute(items)
        self.assertEqual(dst.read_bytes(),b'X'*len(b'old_video_bytes_654321'))
        self.assertFalse(any(op.get('ok') and op.get('kind')=='replaced_video' for op in r.ops))

    def test_interrupted_recovery_blocks_original_log_on_restart(self):
        code=r'''import sys,os
from pathlib import Path
sys.path.insert(0,sys.argv[1]);sys.path.insert(0,str(Path(sys.argv[1])/'tests'))
import anime_renamer as ar,file_safety as fs,quality_upgrade as q
import test_upgrade_live_safety as live
p=Path(sys.argv[2]);mode=sys.argv[3]
if mode=='rollback':
 s=p/'src';s.write_bytes(b'OWN');r=ar.FileOpRecorder(False,journal_path=p/'parent.jsonl');r.copy(s,p/'dst','video')
else:
 t=live.LiveSafetyTests();t.base=p;t.src=p/'src';t.dst=p/'dst';t.arc=p/'archive';t.src.mkdir();t.dst.mkdir();s,d=t.pair();t.put(s.with_suffix('.chs.ass'),b'NEW-SUB');t.put(d.with_suffix('.ass'),b'OLD-SUB');items=t.plan();r=ar.FileOpRecorder(False,journal_path=p/'parent.jsonl')
def checkpoint(self,phase,op):
 if mode!='rollback' and op.get('kind')=='upgrade_subtitle' and phase=='temp_written':raise OSError('synthetic definite prepublication failure')
 if mode in ('rollback','compensate') and op.get('kind','').startswith('rollback_') and phase=='renamed_before_result':os._exit(83)
fs.SafeRecorder.checkpoint=checkpoint
if mode=='after_child':
 def stop_amend(*a,**kw):os._exit(83)
 ar.FileOpRecorder.amend=stop_amend
if mode=='rollback':ar.run_rollback(str(r.journal_path),False)
else:q.execute_plan(items,t.dst,t.arc,r)
raise AssertionError('hook not reached')
'''
        for mode in ('rollback','compensate','after_child'):
            with self.subTest(mode=mode):
                root=self.root/mode;root.mkdir()
                cp=subprocess.run([sys.executable,'-c',code,str(Path(ar.__file__).parent),str(root),mode],capture_output=True,timeout=30)
                self.assertEqual(cp.returncode,83,cp.stderr)
                before={str(p.relative_to(root)):p.read_bytes() for p in root.rglob('*') if p.is_file()}
                self.assertEqual(ar.run_rollback(str(root/'parent.jsonl'),False),1)
                self.assertEqual(before,{str(p.relative_to(root)):p.read_bytes() for p in root.rglob('*') if p.is_file()})

if __name__=='__main__':unittest.main()
