"""BOX-only noarg UI/argv/encoding fixtures; no Windows or live-media operations."""
import ast,contextlib,functools,io,json,os,subprocess,sys,tempfile,unittest
from pathlib import Path
from unittest import mock
import anime_renamer as a
import quality_upgrade as q

class TTY(io.StringIO):
    def isatty(self): return True
class Script:
    def __init__(self,values): self.values=iter(values);self.prompts=[]
    def __call__(self,prompt):
        self.prompts.append(prompt)
        value=next(self.values,EOFError())
        if isinstance(value,BaseException): raise value
        return value

def menu(values,**kwargs):
    out=kwargs.pop('stdout',TTY());read=kwargs.pop('input_fn',Script(values))
    return a.run_interactive(stdin=kwargs.pop('stdin',TTY()),stdout=out,input_fn=read,**kwargs)

def files(root):
    return {str(p.relative_to(root)):p.read_bytes() if p.is_file() else None for p in root.rglob('*')}

class InteractiveUpgradeTests(unittest.TestCase):
    def test_actual_noarg_pipe_is_nonblocking_cancel_not_legacy_prompt(self):
        with tempfile.TemporaryDirectory() as t:
            result=subprocess.run([sys.executable,a.__file__],input='',text=True,encoding='utf-8',capture_output=True,cwd=t,timeout=5,env={**os.environ,'PYTHONIOENCODING':'utf-8'})
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
            self.assertNotIn('API Key（回车',result.stdout)
            self.assertEqual(files(Path(t)),{})

    def test_headless_does_not_consume_even_scripted_input(self):
        def forbidden(prompt): self.fail('headless input consumed')
        self.assertEqual(menu([],stdin=io.StringIO(),input_fn=forbidden),0)
        self.assertEqual(menu([],stdout=io.StringIO(),input_fn=forbidden),0)

    def test_cancel_blank_zero_eof_and_ctrlc(self):
        for values,code in [([''],0),(['0'],0),([EOFError()],0),([KeyboardInterrupt()],130)]:
            with self.subTest(values=values): self.assertEqual(menu(values),code)

    def test_invalid_menu_never_selects_a_destructive_default(self):
        self.assertEqual(menu(['unexpected']),2)

    def test_upgrade_minimum_default_is_preview_with_no_yes(self):
        calls=[]
        def runner(argv,**deps): calls.append((argv,deps));return 7
        result=menu(['2','/synthetic source','/synthetic target','',''],upgrade_runner=runner)
        self.assertEqual(result,7)
        ns=q.build_upgrade_parser().parse_args(calls[0][0])
        self.assertEqual((ns.src,ns.dst,ns.archive,ns.ffprobe,ns.dest_layout,ns.execute,ns.yes),('/synthetic source','/synthetic target','','','follow',False,False))
        self.assertIn('input_fn',calls[0][1])

    def test_raw_nonascii_space_backslash_quote_and_option_like_paths(self):
        paths=[r'C:\合成 目录\source & literal', '--execute', '/synthetic/中文 "quoted" $x;still-data']
        for path in paths:
            with self.subTest(path=path):
                got=[]
                def runner(argv,**deps): got.append(q.build_upgrade_parser().parse_args(argv));return 0
                self.assertEqual(menu(['2',path,'/synthetic target','',''],upgrade_runner=runner),0)
                self.assertEqual(got[0].src,path)
                self.assertFalse(got[0].execute)

    def test_one_balanced_outer_quote_pair_is_removed_without_shlex(self):
        got=[]
        def runner(argv,**deps):got.append(q.build_upgrade_parser().parse_args(argv));return 0
        self.assertEqual(menu(['2','"/synthetic 中文 source"',"'/synthetic target'",'',''],upgrade_runner=runner),0)
        self.assertEqual((got[0].src,got[0].dst),('/synthetic 中文 source','/synthetic target'))

    def test_missing_unmatched_control_and_invalid_choices_never_dispatch(self):
        def forbidden(*args,**kwargs):self.fail('invalid input dispatched')
        for values in (['2',''],['2','"unmatched','/target'],['2','/source','/target','9'],['2','/source','/target','','9'],['2','bad\x00name','/target']):
            with self.subTest(values=values):self.assertIn(menu(values,upgrade_runner=forbidden),(0,2))

    def test_eof_or_interrupt_at_each_upgrade_prompt_has_no_dispatch(self):
        base=['2','/source','/target','2','/archive','/ffprobe','1','1']
        def forbidden(*args,**kwargs):self.fail('unfinished input dispatched')
        for i in range(len(base)):
            for exc,code in ((EOFError(),0),(KeyboardInterrupt(),130)):
                with self.subTest(i=i,exc=type(exc).__name__):self.assertEqual(menu(base[:i]+[exc],upgrade_runner=forbidden),code)

    def test_advanced_options_and_explicit_execute_still_no_auto_yes(self):
        got=[]
        def runner(argv,**deps):got.append(q.build_upgrade_parser().parse_args(argv));return 0
        self.assertEqual(menu(['2','/source','/target','2','/archive 中文','/tool path/ffprobe','3','2'],upgrade_runner=runner),0)
        ns=got[0];self.assertEqual((ns.archive,ns.ffprobe,ns.dest_layout),('/archive 中文','/tool path/ffprobe','flat'))
        self.assertTrue(ns.execute);self.assertFalse(ns.yes)

    def test_menu_does_not_mutate_argv_cwd_or_spawn_another_python(self):
        before=(list(sys.argv),os.getcwd());calls=[]
        self.assertEqual(menu(['2','/source','/target','',''],upgrade_runner=lambda *args,**kwargs:calls.append(args) or 0),0)
        self.assertEqual((list(sys.argv),os.getcwd()),before)
        module=ast.parse(Path(a.__file__).read_text())
        ui=[n for n in module.body if isinstance(n,ast.FunctionDef) and n.name in {'run_interactive','_run_upgrade_interactive'}]
        for n in ui:
            for call in ast.walk(n):
                if isinstance(call,ast.Call):self.assertNotIn(ast.unparse(call.func),{'os.system','subprocess.run','subprocess.Popen','os.chdir'})

    def test_shared_parser_runner_seam_preserves_defaults_and_exitcode(self):
        calls=[]
        def runner(**kwargs):calls.append(kwargs);return 6
        self.assertEqual(q.run_upgrade_cli(['--from=/source','--to=/target'],upgrade_runner=runner),6)
        self.assertEqual(calls[0],dict(src='/source',dst='/target',archive='',ffprobe='',dry_run=True,yes=False,dest_layout='follow'))

    def test_structured_menu_and_cli_produce_identical_plans_without_media_mutation(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=root/'来源 space';series=src/'合成作品';series.mkdir(parents=True);video=series/'合成作品 S01E01.mkv';video.write_bytes(b'SYNTHETIC');dst=root/'目标 space';dst.mkdir();before=files(root);captured=[]
            def collect(**kwargs):
                items=q.plan_upgrade(Path(kwargs['src']),Path(kwargs['dst']),dest_layout_flag=kwargs['dest_layout'],compute_hashes=not kwargs['dry_run'])
                captured.append([(i.action,str(i.src_series),str(i.src_video),str(i.dest_final),i.reason,i.episode.label() if i.episode else '') for i in items]);return 0
            def cli(argv,**deps):return q.run_upgrade_cli(argv,upgrade_runner=collect,**deps)
            self.assertEqual(menu(['2',str(src),str(dst),'',''],upgrade_runner=cli),0)
            self.assertEqual(q.run_upgrade_cli(['--from='+str(src),'--to='+str(dst)],upgrade_runner=collect),0)
            self.assertEqual(captured[0],captured[1]);self.assertTrue(captured[0]);self.assertEqual(files(root),before)

    def test_shared_actual_preview_and_execute_decline_leave_synthetic_tree_unchanged(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);src=root/'来源';series=src/'合成作品';series.mkdir(parents=True);(series/'合成作品 S01E01.mkv').write_bytes(b'V');dst=root/'目标';dst.mkdir();before=files(root)
            def runner(**kwargs):return q.run_upgrade(**kwargs,probe=lambda p:q.MediaInfo(ok=True,width=1920,height=1080,duration=24,video_codec='h264'))
            def cli(argv,**deps):return q.run_upgrade_cli(argv,upgrade_runner=runner,**deps)
            for mode,tail in (('1',[]),('2',['n']),('2',[EOFError()]),('2',[KeyboardInterrupt()])):
                with self.subTest(mode=mode,tail=tail),contextlib.redirect_stdout(io.StringIO()):
                    result=menu(['2',str(src),str(dst),'',mode]+tail,upgrade_runner=cli)
                    self.assertIn(result,(0,130));self.assertEqual(files(root),before)

    def test_upgrade_execution_confirmation_callback_is_shared_and_mandatory(self):
        reader=Script(['n']);out=[]
        self.assertFalse(a._confirm_or_yes(False,'synthetic',input_fn=reader,output_fn=lambda *args,**kwargs:out.append(args)))
        self.assertEqual(len(reader.prompts),1)
        self.assertTrue(a._confirm_or_yes(True,'synthetic',input_fn=lambda p:self.fail('yes read')))

    def test_legacy_choice_uses_same_config_and_cancel_is_noop(self):
        with tempfile.TemporaryDirectory() as t:
            captured=[]
            class Fake:
                def __init__(self,**kwargs):captured.append(kwargs)
                def run(self):captured.append('run')
            legacy=functools.partial(a._run_legacy_interactive,renamer_factory=Fake)
            answers=['1','',t,'3','1','1','1','2','1','1','n']
            self.assertEqual(menu(answers,rename_runner=legacy),0);self.assertEqual(captured,[])
            answers[-1]='y';self.assertEqual(menu(answers,rename_runner=legacy),0)
            self.assertTrue(captured[0]['dry_run']);self.assertEqual(captured[0]['root_path'],t);self.assertEqual(captured[0]['data_source'],'bangumi');self.assertEqual(captured[-1],'run')

    def test_legacy_execute_blank_final_confirmation_does_not_run(self):
        with tempfile.TemporaryDirectory() as t:
            def forbidden(**kwargs):self.fail('blank execute confirmed')
            legacy=functools.partial(a._run_legacy_interactive,renamer_factory=forbidden)
            self.assertEqual(menu(['1','',t,'3','1','2','1','1','1','1',''],rename_runner=legacy),0)

    def test_legacy_missing_path_or_invalid_input_never_uses_a_live_default(self):
        self.assertEqual(menu(['1','','']),0)
        with tempfile.TemporaryDirectory() as t:
            self.assertEqual(menu(['1','',t,'invalid']),2)

    def test_legacy_toggles_are_temporary_and_cancel_does_not_change_globals(self):
        with tempfile.TemporaryDirectory() as t:
            before=(a.RECOGNIZE_TRAILING_NUMBER_AS_SEASON,a.ENABLE_SINGLE_EPISODE_FOLDER_MERGE,a.TMDB_API_KEY);seen=[]
            class Fake:
                def __init__(self,**kwargs):pass
                def run(self):seen.append((a.RECOGNIZE_TRAILING_NUMBER_AS_SEASON,a.ENABLE_SINGLE_EPISODE_FOLDER_MERGE))
            self.assertEqual(menu(['1','',t,'3','1','1','2','2','1','1','y'],rename_runner=functools.partial(a._run_legacy_interactive,renamer_factory=Fake)),0)
            self.assertEqual(seen,[(True,False)]);self.assertEqual((a.RECOGNIZE_TRAILING_NUMBER_AS_SEASON,a.ENABLE_SINGLE_EPISODE_FOLDER_MERGE,a.TMDB_API_KEY),before)

    def test_cp936_stream_errors_escape_unrepresentable_without_reencoding_or_env_change(self):
        raw=io.BytesIO();out=io.TextIOWrapper(raw,encoding='cp936',errors='strict');before=os.environ.get('PYTHONIOENCODING')
        a._configure_stdio(streams=[out]);out.write('中文 😀');out.flush();text=raw.getvalue().decode('cp936')
        self.assertEqual(out.encoding,'cp936');self.assertTrue(text.startswith('中文 '));self.assertIn('\\U0001f600',text);self.assertEqual(os.environ.get('PYTHONIOENCODING'),before)

    def test_utf8_redirect_encoding_preserved(self):
        raw=io.BytesIO();out=io.TextIOWrapper(raw,encoding='utf-8');a._configure_stdio(streams=[out]);out.write('中文 😀');out.flush();self.assertEqual(raw.getvalue().decode('utf-8'),'中文 😀')

    def test_missing_stream_or_stream_without_reconfigure_is_safe(self):
        a._configure_stdio(streams=[None,io.StringIO()])

    def test_frozen_metadata_uses_same_process_dispatch_without_executable_launch(self):
        got=[];before=(os.getcwd(),list(sys.argv))
        with mock.patch.object(sys,'frozen',True,create=True), mock.patch.object(sys,'executable','/synthetic/app space/renamer.exe'):
            self.assertEqual(menu(['2','/source','/target','',''],upgrade_runner=lambda argv,**deps:got.append(q.build_upgrade_parser().parse_args(argv)) or 0),0)
        self.assertEqual(len(got),1);self.assertFalse(got[0].execute);self.assertEqual((os.getcwd(),list(sys.argv)),before)

    def test_cp936_menu_input_and_output_roundtrip_uses_host_text_wrappers(self):
        class Stream:
            def __init__(self,wrapped):self.wrapped=wrapped
            def __getattr__(self,name):return getattr(self.wrapped,name)
            def isatty(self):return True
        text='2\n/synthetic/中文 space\n/synthetic/目标\n\n\n';raw=io.BytesIO();got=[]
        inp=io.TextIOWrapper(io.BytesIO(text.encode('cp936')),encoding='cp936')
        out=io.TextIOWrapper(raw,encoding='cp936');a._configure_stdio(streams=[out])
        self.assertEqual(a.run_interactive(stdin=Stream(inp),stdout=Stream(out),upgrade_runner=lambda argv,**deps:got.append(q.build_upgrade_parser().parse_args(argv)) or 0),0)
        out.flush();self.assertIn('升级',raw.getvalue().decode('cp936'));self.assertEqual(got[0].src,'/synthetic/中文 space');self.assertEqual(got[0].dst,'/synthetic/目标');self.assertEqual(inp.encoding,'cp936');self.assertEqual(out.encoding,'cp936')

    def test_legacy_eof_and_interrupt_during_configuration_do_not_dispatch(self):
        with tempfile.TemporaryDirectory() as t:
            answers=['1','',t,'3','1','1','1','2','1','1','y']
            for i in range(1,len(answers)):
                for exc,code in ((EOFError(),0),(KeyboardInterrupt(),130)):
                    with self.subTest(i=i,exc=type(exc).__name__):
                        before=(a.RECOGNIZE_TRAILING_NUMBER_AS_SEASON,a.ENABLE_SINGLE_EPISODE_FOLDER_MERGE,a.TMDB_API_KEY)
                        legacy=functools.partial(a._run_legacy_interactive,renamer_factory=lambda **kwargs:self.fail('interrupted legacy dispatched'))
                        self.assertEqual(menu(answers[:i]+[exc],rename_runner=legacy),code)
                        self.assertEqual((a.RECOGNIZE_TRAILING_NUMBER_AS_SEASON,a.ENABLE_SINGLE_EPISODE_FOLDER_MERGE,a.TMDB_API_KEY),before)

    def test_source_cli_help_and_invalid_flag_exitcodes_unchanged(self):
        for argv,code in [(['--help'],0),(['upgrade','--help'],0),(['--not-a-real-flag'],2),(['upgrade','--from=/missing','--to=/missing','--test','--execute'],2)]:
            result=subprocess.run([sys.executable,a.__file__,*argv],text=True,encoding='utf-8',capture_output=True,timeout=5,env={**os.environ,'PYTHONIOENCODING':'utf-8'})
            self.assertEqual(result.returncode,code,result.stdout+result.stderr)

if __name__=='__main__':unittest.main()
