"""NAS-6 F4/F5 only. Isolated files/process crashes; never real media/network."""
import json, os, subprocess, sys, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import anime_renamer as ar
import file_safety as fs

class DurableSafetyTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.src=self.root/'源 file.mkv';self.dst=self.root/'目标 file.mkv';self.src.write_bytes(b'OWN-VIDEO')
    def recorder(self,name='journal.jsonl'):
        return ar.FileOpRecorder(False,journal_path=self.root/name)
    def test_hash_callback_race_does_not_overwrite(self):
        original=ar.file_sha256
        def race(p):
            if Path(p)==self.src and not self.dst.exists():self.dst.write_bytes(b'THIRD-PARTY')
            return original(p)
        with patch.object(ar,'file_sha256',side_effect=race):
            rec=self.recorder();self.assertFalse(rec.copy(self.src,self.dst,'video'))
        self.assertEqual(self.dst.read_bytes(),b'THIRD-PARTY');self.assertEqual(self.src.read_bytes(),b'OWN-VIDEO')
    def test_publish_race_keeps_third_party_and_private_copy(self):
        rec=self.recorder()
        def checkpoint(phase,op):
            if phase=='before_publish':self.dst.write_bytes(b'CONCURRENT')
        rec.checkpoint=checkpoint
        self.assertFalse(rec.copy(self.src,self.dst,'video'));self.assertEqual(self.dst.read_bytes(),b'CONCURRENT')
        self.assertTrue(list(self.root.glob('.anime_renamer_partial_*')))
        self.assertFalse(any(x.get('dest_identity') for x in rec.ops))
    def test_rename_race_no_clobber(self):
        rec=self.recorder()
        def checkpoint(phase,op):
            if phase=='before_rename':self.dst.write_bytes(b'CONCURRENT')
        rec.checkpoint=checkpoint
        self.assertFalse(rec.rename(self.src,self.dst,'video'));self.assertEqual(self.src.read_bytes(),b'OWN-VIDEO');self.assertEqual(self.dst.read_bytes(),b'CONCURRENT')
    def test_directory_race_no_replace(self):
        src=self.root/'dir';dst=self.root/'other';src.mkdir();(src/'a').write_bytes(b'OWN')
        rec=self.recorder()
        def checkpoint(phase,op):
            if phase=='before_rename':dst.mkdir();(dst/'b').write_bytes(b'THIRD')
        rec.checkpoint=checkpoint;self.assertFalse(rec.rename(src,dst,'folder'))
        self.assertEqual((src/'a').read_bytes(),b'OWN');self.assertEqual((dst/'b').read_bytes(),b'THIRD')
    def test_broken_symlink_rejected(self):
        try:self.dst.symlink_to(self.root/'absent')
        except (OSError,NotImplementedError):self.skipTest('symlink creation privilege unavailable')
        self.assertFalse(self.recorder().copy(self.src,self.dst,'video'));self.assertTrue(self.dst.is_symlink());self.assertFalse((self.root/'absent').exists())
    def test_parent_symlink_rejected(self):
        other=self.root/'real';other.mkdir();link=self.root/'link'
        try:link.symlink_to(other,target_is_directory=True)
        except (OSError,NotImplementedError):self.skipTest('symlink creation privilege unavailable')
        self.assertFalse(self.recorder().copy(self.src,link/'x','video'));self.assertFalse((other/'x').exists())
    def test_cross_device_no_unsafe_fallback(self):
        with patch.object(fs,'rename_noreplace',side_effect=OSError(18,'cross-device')):
            self.assertFalse(self.recorder().rename(self.src,self.dst,'video'))
        self.assertEqual(self.src.read_bytes(),b'OWN-VIDEO');self.assertFalse(self.dst.exists())
    def test_partial_stream_remains_private(self):
        def fail(source,out,*args):out.write(b'PARTIAL');raise OSError('write failure')
        with patch.object(fs.shutil,'copyfileobj',side_effect=fail):
            rec=self.recorder();self.assertFalse(rec.copy(self.src,self.dst,'video'))
        self.assertFalse(self.dst.exists());self.assertEqual(self.src.read_bytes(),b'OWN-VIDEO');self.assertEqual(next(self.root.glob('.anime_renamer_partial_*')).read_bytes(),b'PARTIAL')
    def test_source_mutation_not_published(self):
        rec=self.recorder()
        rec.checkpoint=lambda phase,op:self.src.write_bytes(b'CHANGED') if phase=='temp_written' else None
        self.assertFalse(rec.copy(self.src,self.dst,'video'));self.assertFalse(self.dst.exists())
    def test_write_ahead_and_append_only_save(self):
        rec=self.recorder();observed=[]
        def checkpoint(phase,op):
            if phase=='before_rename':
                raw=[json.loads(x) for x in rec.journal_path.read_text(encoding='utf-8').splitlines()]
                observed.append(any(x.get('event')=='intent' for x in raw));self.assertTrue(self.src.exists())
        rec.checkpoint=checkpoint;self.assertTrue(rec.rename(self.src,self.dst,'video'));self.assertEqual(observed,[True])
        before=rec.journal_path.read_bytes();rec.save_jsonl(rec.journal_path);self.assertEqual(rec.journal_path.read_bytes(),before)
        records=ar.load_ops_file(rec.journal_path);self.assertEqual(len(records),1);self.assertTrue(records[0]['ok'])
    def test_no_journal_no_mutation_and_no_second_op(self):
        rec=self.recorder()
        with patch.object(fs,'DurableJournal',side_effect=PermissionError('no location')):
            with self.assertRaises(fs.JournalError):rec.rename(self.src,self.dst,'video')
        self.assertTrue(self.src.exists());self.assertFalse(self.dst.exists())
        with self.assertRaises(fs.JournalError):rec.copy(self.src,self.dst,'video')
    def test_existing_journal_never_overwritten(self):
        p=self.root/'journal.jsonl';p.write_bytes(b'OLDER LOG')
        with self.assertRaises(fs.JournalError):self.recorder().rename(self.src,self.dst,'video')
        self.assertEqual(p.read_bytes(),b'OLDER LOG');self.assertTrue(self.src.exists())
    def test_journal_flush_failure_halts_before_operation(self):
        rec=self.recorder();rec.ensure_journal();journal=rec.journal
        with patch.object(journal,'append',side_effect=OSError('fsync failed')):
            with self.assertRaises(fs.JournalError):rec.rename(self.src,self.dst,'video')
        self.assertTrue(self.src.exists());self.assertFalse(self.dst.exists());self.assertTrue(rec.halted)
    def test_rollback_idempotent_and_owned(self):
        rec=self.recorder();self.assertTrue(rec.copy(self.src,self.dst,'video',extra={'archive_root':str(self.root/'arc')}))
        first=ar.rollback_from_ops(ar.load_ops_file(rec.journal_path),False);self.assertTrue(all(x[1]=='ok' for x in first));self.assertFalse(self.dst.exists())
        second=ar.rollback_from_ops(ar.load_ops_file(rec.journal_path),False);self.assertTrue(all(x[1]=='skip' for x in second));self.assertTrue(self.src.exists())
    def test_rollback_does_not_move_unrelated_identical_bytes(self):
        rec=self.recorder();self.assertTrue(rec.copy(self.src,self.dst,'video'));self.dst.rename(self.root/'owned_away');self.dst.write_bytes(b'OWN-VIDEO')
        result=ar.rollback_from_ops(rec.ops,False);self.assertEqual(result[0][1],'skip');self.assertEqual(self.dst.read_bytes(),b'OWN-VIDEO')
    def test_rollback_race_never_overwrites(self):
        rec=self.recorder();self.assertTrue(rec.rename(self.src,self.dst,'video'));real=fs.rename_noreplace
        def race(a,b):
            if Path(b)==self.src:self.src.write_bytes(b'THIRD')
            return real(a,b)
        with patch.object(fs,'rename_noreplace',side_effect=race):result=ar.rollback_from_ops(rec.ops,False)
        self.assertEqual(result[0][1],'error');self.assertEqual(self.src.read_bytes(),b'THIRD');self.assertEqual(self.dst.read_bytes(),b'OWN-VIDEO')
    def test_old_logs_readable_but_unproven_ownership_not_guessed(self):
        self.dst.write_bytes(b'THIRD');rec={'op':'copy','kind':'video','src':str(self.src),'dst':str(self.dst),'dry_run':False,'ok':True}
        p=self.root/'old.jsonl';p.write_text(json.dumps(rec)+'\n',encoding='utf-8');self.assertEqual(ar.load_ops_file(p),[rec]);result=ar.rollback_from_ops([rec],False);self.assertEqual(result[0][1],'review');self.assertEqual(self.dst.read_bytes(),b'THIRD')
    def test_corrupt_or_unfinished_journal_never_autoreplays(self):
        p=self.root/'bad.jsonl';p.write_text('{"event":"intent","op_id":"x","op":"copy"}\n{"partial":',encoding='utf-8');ops=ar.load_ops_file(p);self.assertTrue(any(x.get('recovery_review') for x in ops));self.assertTrue(all(x[1]=='review' for x in ar.rollback_from_ops(ops,False)));self.assertFalse(self.dst.exists())
    def test_directory_reverse_membership_guard(self):
        src=self.root/'dir';dst=self.root/'newdir';src.mkdir();(src/'own').write_bytes(b'OWN');rec=self.recorder();self.assertTrue(rec.rename(src,dst,'folder'));(dst/'unrelated').write_bytes(b'THIRD')
        self.assertEqual(ar.rollback_from_ops(rec.ops,False)[0][1],'skip');self.assertTrue((dst/'unrelated').exists())
    def test_directory_roundtrip(self):
        src=self.root/'dir';dst=self.root/'newdir';src.mkdir();(src/'own').write_bytes(b'OWN');rec=self.recorder();self.assertTrue(rec.rename(src,dst,'folder'));self.assertEqual(ar.rollback_from_ops(rec.ops,False)[0][1],'ok');self.assertTrue((src/'own').exists())
    def test_copy_preserves_mtime(self):
        os.utime(self.src,ns=(1700000000123456700,1700000000123456700));rec=self.recorder();self.assertTrue(rec.copy(self.src,self.dst,'video'));self.assertEqual(self.src.stat().st_mtime_ns,self.dst.stat().st_mtime_ns)
    def test_fallback_not_frozen_temp(self):
        with patch.object(sys,'frozen',True,create=True),patch.object(sys,'_MEIPASS',str(self.root/'extract'),create=True):
            p=fs.persistent_journal_dir();self.assertNotIn(str(self.root/'extract'),str(p))
    def test_real_child_crash_boundaries_persist_intent_and_refuse_inference(self):
        rootcode=str(Path(ar.__file__).resolve().parent)
        code="""import sys,os;from pathlib import Path;sys.path.insert(0,sys.argv[1]);import anime_renamer as a
p=Path(sys.argv[2]);mode,phase=sys.argv[3:5];src=p/'source.bin';src.write_bytes(b'FIXTURE');r=a.FileOpRecorder(False,journal_path=p/'journal.jsonl')
def stop(where,rec):
 if where==phase:os._exit(77)
r.checkpoint=stop
getattr(r,mode)(src,p/'dest.bin','fixture')
"""
        for mode,phases in [('copy',['intent','temp_created','temp_written','before_publish','published_before_result']),('rename',['intent','before_rename','renamed_before_result'])]:
            for phase in phases:
                with self.subTest(mode=mode,phase=phase):
                    p=self.root/(mode+'_'+phase);p.mkdir();cp=subprocess.run([sys.executable,'-c',code,rootcode,str(p),mode,phase],capture_output=True,timeout=30);self.assertEqual(cp.returncode,77,cp.stderr)
                    journal=p/'journal.jsonl';self.assertTrue(journal.exists());ops=ar.load_ops_file(journal);self.assertTrue(any(x.get('recovery_review') for x in ops));before={str(f):f.read_bytes() for f in p.iterdir() if f.is_file()};out=ar.rollback_from_ops(ops,False);self.assertTrue(all(x[1]=='review' for x in out));after={str(f):f.read_bytes() for f in p.iterdir() if f.is_file()};self.assertEqual(before,after)

if __name__=='__main__':unittest.main()
