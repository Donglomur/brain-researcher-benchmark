"""Generated CI glue controls: no native Git, HTTP, or original benchmark execution."""
import argparse
import copy
import contextlib
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import sys
import types
import unittest
import zipfile
from unittest.mock import patch

SOURCE_ROOT = Path(__file__).resolve().parents[2]
DRIVER = SOURCE_ROOT/'scripts/maintenance/source_control_reuse_ci.py'
DELIVERY = SOURCE_ROOT/'scripts/maintenance/github_source_evidence.py'
FIXTURE = SOURCE_ROOT/'tests/maintenance/test_source_control_reuse_live.py'

def load(path, name):
    m=types.ModuleType(name); m.__file__=str(path)
    exec(compile(path.read_bytes(),str(path),'exec'),m.__dict__); return m

def canonical(x):return json.dumps(x,sort_keys=True,separators=(',',':'),allow_nan=False).encode()
def sha(x):return hashlib.sha256(x).hexdigest()
def blob(x):return hashlib.sha1(b'blob '+str(len(x)).encode()+b'\0'+x).hexdigest()

class GitFixture:
    def __init__(self, case, mode):
        self.case=case; self.mode=mode; self.error=None
        self.identity=case.f.synthetic if mode=='head' else case.f.actual
        self.objects={}
    def head(self):
        if self.error:raise self.error
        return self.identity
    def commit(self, value):
        return {'commit':value,'tree':self.case.f.tree,
                'parents':[self.case.f.base,self.case.f.source],'raw_sha256':'1'*64}
    def blob(self, tree, path):
        raw=self.objects[path] if path in self.objects else (self.case.f.root/path).read_bytes()
        return raw,blob(raw)
    def changes(self, base, actual):return {'base':base,'actual':actual,'paths':[], 'raw_sha256':sha(b'')}

class TransportFixture:
    """Full delivery protocol fixture, including genuine HEAD witness bytes."""
    def __init__(self, case, head_output=None):
        self.case=case; self.calls=[]; self.bad_pr=False;self.ambiguous=False;self.api_error=None
        self.archive=None
        if head_output is not None:
            prefix='parallel-source-stdlib-b-0-11-1'; out=io.BytesIO()
            with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
                for name in ('head-witness.json','results.json',case.D.CID+'.log'):
                    z.writestr(prefix+'/'+name,(head_output/name).read_bytes())
            self.archive=out.getvalue(); self.digest=sha(self.archive)
    def json(self,path):
        self.calls.append(path)
        if self.api_error:raise self.api_error
        f=self.case.f; repo='generated/fixture'
        if '/commits/' in path and '/pulls?' in path:
            r={'number':9,'merge_commit_sha':f.actual};return [r,r] if self.ambiguous else [r]
        if path.endswith('/pulls/9'):
            return {'number':9,'merged':True,'state':'closed','merge_commit_sha':f.actual,
                    'head':None if self.bad_pr else {'sha':f.source,'repo':{'full_name':repo}},
                    'base':{'sha':'0'*40,'ref':'reviewed-default','repo':{'full_name':repo}}}
        run={'id':11,'run_attempt':1,'workflow_id':17,'head_sha':f.source,'event':'pull_request',
             'status':'completed','conclusion':'success','path':self.case.D.WORKFLOW,
             'repository':{'full_name':repo},'head_repository':{'full_name':repo}}
        if '/actions/workflows/' in path:return {'total_count':1,'workflow_runs':[run]}
        if path.endswith('/actions/runs/11'):return run
        if '/attempts/1/jobs?' in path:
            return {'total_count':1,'jobs':[{'id':23,'run_id':11,'head_sha':f.source,
              'name':'Generated controls (stdlib-b, shard 0/2)','status':'completed','conclusion':'success',
              'steps':[{'name':'Preserve generated-control results and acquisition accounting','number':9,
               'status':'completed','conclusion':'success','started_at':'2026-12-03T00:00:00Z','completed_at':'2026-12-03T00:00:02Z'}]}]}
        art={'id':31,'name':'parallel-source-stdlib-b-0-11-1','expired':False,
             'size_in_bytes':len(self.archive or b''),'digest':'sha256:'+getattr(self,'digest','0'*64),
             'workflow_run':{'id':11,'head_sha':f.source}}
        if '/artifacts?per_page' in path:return {'total_count':1,'artifacts':[art]}
        if path.endswith('/actions/artifacts/31'):return art
        if '/git/commits/' in path:return {'sha':f.synthetic,'tree':{'sha':f.tree},'parents':[{'sha':f.base},{'sha':f.source}]}
        raise AssertionError('unexpected mocked API request '+path)
    def binary(self,path,cap):
        self.calls.append(path)
        if path.endswith('/jobs/23/logs'):
            return ('2026-12-03T00:00:00Z ##[group]Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02\n'
                    '2026-12-03T00:00:00Z ##[endgroup]\n2026-12-03T00:00:01Z Artifact ID: 31\n'
                    '2026-12-03T00:00:01Z SHA256 digest of uploaded artifact zip is '+self.digest+'\n').encode()
        if path.endswith('/artifacts/31/zip'):return self.archive
        raise AssertionError('unexpected mocked binary request')

class DriverControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.D=load(DRIVER,'generated_ci_driver');cls.delivery=load(DELIVERY,'generated_ci_delivery')
        fixture=load(FIXTURE,'generated_ci_helper_fixture');fixture.SOURCE_ROOT=SOURCE_ROOT
        cls.F=fixture.LiveReuseControls
        cls.F.make_prior=lambda self: {}  # This suite constructs its own full HEAD through the driver.
        cls.F.setUpClass(); cls.f=cls.F('test_default_launcher_retains_original_callback_and_legacy_output')
        cls.f.setUp()
        launcher=(SOURCE_ROOT/'scripts/maintenance/run_parallel_source_controls.py').read_bytes()
        (cls.f.root/cls.D.LAUNCHER).write_bytes(launcher)
        (cls.f.root/cls.D.WORKFLOW).parent.mkdir(parents=True)
        (cls.f.root/cls.D.WORKFLOW).write_bytes(b'name: generated-only-fixture\n')
        fixtures=cls.f.scratch/'fixtures';fixtures.mkdir()
        cls.receipt=canonical({'schema':'source-fixture-acquisition/v1','group':'stdlib-b',
                              'status':'succeeded','scientific_qualification':False,'files':[]})
        (fixtures/'acquisition-receipt.json').write_bytes(cls.receipt)
        cls.serial=0;cls.cached_head=None;cls.base_rows=copy.deepcopy(cls.f.rows)
    @classmethod
    def tearDownClass(cls):cls.F.tearDownClass()
    def setUp(self):
        self.D=self.__class__.D;self.f.rows=copy.deepcopy(type(self).base_rows)
        self.f.calls=[];self.f.sessions=[]
        self.f.rows[1]['task_id']='NEURAL-032'
        spare=copy.deepcopy(self.f.rows[1]);spare.update(id='SPARE.command-01',task_id='SPARE',expected_tests=2)
        self.f.document['commands']=self.f.rows+[spare]
        self.f.write_manifest()
        (self.f.root/self.D.MANIFEST).write_bytes(self.f.manifest_path.read_bytes())
        self.f.manifest_path=self.f.root/self.D.MANIFEST
        mods={}
        for key,name in [('launcher','run_parallel_source_controls.py'),('live','source_control_reuse_live.py'),('core','source_control_reuse_core.py')]:
            path='scripts/maintenance/'+name; raw=(self.f.root/path).read_bytes()
            mods[key]={'path':path,'bytes':len(raw),'sha256':sha(raw),'mode':'100644'}
        self.config={'schema':'n032-ci-reuse-driver/v1','enabled':True,'repository':'generated/fixture',
                     'branch':'reviewed-default','profile_path':'scripts/maintenance/generated-profile.json',
                     'modules':mods,'template':copy.deepcopy(self.f.template),
                     'external_consumer':{'schema':'n032-external-owner-consumer-recipe/v1',
                       'coverage_schema':'source-control-coverage/v2','implementation_sha256':'9'*64,
                       'publisher_selection_required':True}}
        self.config_raw=canonical(self.config);self.config_sha=sha(self.config_raw)
        (self.f.root/self.config['profile_path']).write_bytes(self.config_raw)
        self.recorded=[]
    def env(self, mode):
        identity=self.f.synthetic if mode=='head' else self.f.actual
        event={'repository':{'full_name':'generated/fixture'}}
        if mode=='head':event['pull_request']={'base':{'sha':self.f.base,'ref':'reviewed-default','repo':{'full_name':'generated/fixture'}},'head':{'sha':self.f.source,'repo':{'full_name':'generated/fixture'}}}
        else:event.update(after=identity,deleted=False)
        path=self.f.scratch/('event-'+mode+'.json');path.write_bytes(canonical(event))
        return {'GITHUB_REPOSITORY':'generated/fixture','GITHUB_SHA':identity,
                'GITHUB_EVENT_NAME':'pull_request' if mode=='head' else 'push','GITHUB_REF':'refs/heads/reviewed-default',
                'GITHUB_RUN_ID':'11' if mode=='head' else '21','GITHUB_RUN_ATTEMPT':'1',
                'GITHUB_EVENT_PATH':str(path),'PARALLEL_CONTROL_GROUP':'stdlib-b',
                'PARALLEL_CONTROL_SHARD':'0','PARALLEL_CONTROL_SHARDS':'2'}
    def work(self):
        type(self).serial+=1;return self.f.scratch/('ci-'+str(type(self).serial))
    def prepare(self, mode, *, transport=None, env=None, git=None):
        env=self.env(mode) if env is None else env; git=GitFixture(self,mode) if git is None else git
        transport=TransportFixture(self) if transport is None else transport;work=self.work()
        self.f.runtime=self.f.runtime_for(mode)
        self.delivery_failures=[]
        original_require=self.delivery.require
        def observe_require(value,code):
            if not value:self.delivery_failures.append(code)
            return original_require(value,code)
        with (patch.object(self.D,'measured_template',return_value=copy.deepcopy(self.f.template)),
              patch.object(self.delivery,'require',side_effect=observe_require)):
            route,descriptor=self.D.prepare_route(self.f.root,work,self.config,self.config_sha,env,
                git=git,transport_factory=lambda:transport,loaded=(self.f.launcher,self.f.helper,self.delivery))
        return route,descriptor,env,git
    def callback(self, argv, cwd, environment):
        self.assertNotIn('GH_TOKEN',environment);self.assertNotIn('GITHUB_TOKEN',environment)
        self.recorded.append(list(argv));out=Path(argv[argv.index('--output')+1])
        inv=Path(argv[argv.index('--source-reuse-inputs')+1]) if '--source-reuse-inputs' in argv else None
        kwargs={} if inv is None else {'source_reuse_inputs':inv,'source_reuse_sha256':argv[argv.index('--source-reuse-sha256')+1]}
        launcher=self.f.launcher;original_loader=launcher.source_reuse_module
        launcher.source_reuse_module_original=original_loader
        def original(command,root,env,log,seconds):
            text=self.f.verbose if log.stem==self.D.CID else self.f.fresh_log
            log.write_text(text);return text,0.125
        try:
            with (patch.object(launcher,'source_reuse_module',side_effect=self.f.module_with_runtime),
                  patch.object(launcher,'run_command',side_effect=original),
                  patch.dict(os.environ,{},clear=True),contextlib.redirect_stdout(io.StringIO())):
                launcher.run(self.f.root,self.f.manifest_path,'stdlib-b',out,shard_index=0,shard_count=2,**kwargs)
        finally:del launcher.source_reuse_module_original
        return 0
    def execute(self, state):
        route,desc,env,git=state;output=self.work()
        self.D.execute_route(self.f.root,output,self.f.scratch/'fixtures',self.config,self.config_sha,
            desc['path'],desc['sha256'],env,git=git,run_original=self.callback,live=self.f.helper)
        return output
    def head(self):
        if type(self).cached_head is not None:return type(self).cached_head
        state=self.prepare('head');self.assertEqual(state[0]['mode'],'head');output=self.execute(state)
        self.assertTrue((output/'head-witness.json').is_file());type(self).cached_head=output;return output
    def test_000_head_to_official_delivery_genuine_binder_to_mixed_actual(self):
        head=self.head();transport=TransportFixture(self,head)
        state=self.prepare('actual',transport=transport);self.assertEqual(state[0]['mode'],'actual',self.delivery_failures)
        output=self.execute(state);r=json.loads((output/'results.json').read_bytes())
        self.assertEqual((r['executed_tests'],r['reused_tests']),(2,85))
        self.assertFalse((output/(self.D.CID+'.log')).exists())
        self.assertEqual(len(r['reused']),1)
        m=json.loads((output/'source-reuse-members.json').read_bytes())['members'];self.assertEqual(len(m),9)
        for name,pin in m.items():self.assertEqual({'bytes':len((output/name).read_bytes()),'sha256':sha((output/name).read_bytes())},pin)
        self.assertEqual(json.loads((output/'source-reuse-local-coverage-acceptance.json').read_bytes())['official_owner_completed'],False)
        self.assertTrue(any('/pulls/9' in p for p in transport.calls))
    def test_head_needs_no_future_artifact_or_api(self):
        state=self.prepare('head');inv=json.loads(Path(state[0]['invocation']['path']).read_bytes())
        self.assertIsNone(inv['prior']);self.assertIsNone(inv['expected_origin']);self.assertIsNone(inv['head_conclusion'])
    def test_fork_and_other_branch_head_fall_back(self):
        for change in ('fork','branch'):
            env=self.env('head');path=Path(env['GITHUB_EVENT_PATH']);e=json.loads(path.read_bytes())
            if change=='fork':e['pull_request']['head']['repo']['full_name']='foreign/fork'
            else:e['pull_request']['base']['ref']='other'
            path.write_bytes(canonical(e));state=self.prepare('head',env=env)
            self.assertEqual(state[0]['mode'],'original');self.execute(state)
            self.assertNotIn('--source-reuse-inputs',self.recorded[-1])
    def test_unknown_git_prepare_still_executes_original(self):
        git=GitFixture(self,'head');git.error=self.D.Unavailable('missing objects')
        state=self.prepare('head',git=git);self.assertEqual(state[0]['mode'],'original');self.execute(state)
        self.assertNotIn('--source-reuse-inputs',self.recorded[-1])
    def test_current_checkout_contradiction_refuses_before_original(self):
        git=GitFixture(self,'actual');git.identity='0'*40
        with self.assertRaises(self.D.Contradiction):self.prepare('actual',git=git)
        self.assertEqual(self.recorded,[])
    def test_ambiguous_or_null_official_metadata_falls_back(self):
        for attr in ('ambiguous','bad_pr'):
            transport=TransportFixture(self);setattr(transport,attr,True)
            state=self.prepare('actual',transport=transport);self.assertEqual(state[0]['mode'],'original')
    def test_official_http_protocol_failure_is_sanitized(self):
        transport=TransportFixture(self);transport.api_error=http.client.IncompleteRead(b'PRIVATE_TOKEN')
        state=self.prepare('actual',transport=transport);self.assertEqual(state[0]['mode'],'original')
        self.assertNotIn('PRIVATE_TOKEN',Path(state[1]['path']).read_text())
    def test_mutable_pr_base_sha_is_not_parent_authority(self):
        t=TransportFixture(self);r=self.D.official_merge(t,'generated/fixture',self.f.actual,self.f.base,self.f.source,'reviewed-default')
        self.assertEqual(r['immutable_parent_base'],self.f.base);self.assertFalse(r['mutable_pr_base_sha_used_as_parent_proof'])
    def test_stale_optional_head_parent_context_executes_original(self):
        env=self.env('head');p=Path(env['GITHUB_EVENT_PATH']);e=json.loads(p.read_bytes())
        e['pull_request']['base']['sha']='0'*40;p.write_bytes(canonical(e))
        state=self.prepare('head',env=env);self.assertEqual(state[0]['mode'],'original');self.execute(state)
    def test_actual_wrong_checkout_refuses_even_with_missing_optional_module(self):
        env=self.env('actual');git=GitFixture(self,'actual');git.identity='0'*40
        with self.assertRaises(self.D.Contradiction):
            self.D.prepare_route(self.f.root,self.work(),{'enabled':True},self.config_sha,env,git=git)
        self.assertEqual(self.recorded,[])
    def test_cross_step_route_digest_tamper_refuses(self):
        state=list(self.prepare('head'));Path(state[1]['path']).write_bytes(b'{}')
        with self.assertRaises(self.D.Contradiction):self.execute(state)
        self.assertEqual(self.recorded,[])
    def test_cross_step_launcher_tamper_refuses(self):
        state=self.prepare('head');p=self.f.root/self.D.LAUNCHER;raw=p.read_bytes();p.write_bytes(raw+b'\n')
        try:
            with self.assertRaises(self.D.Contradiction):self.execute(state)
        finally:p.write_bytes(raw)
        self.assertEqual(self.recorded,[])
    def test_tokens_never_reach_original_child(self):
        git=GitFixture(self,'head');git.error=self.D.Unavailable('generated unavailable metadata')
        state=self.prepare('head',git=git);state[2].update(GITHUB_TOKEN='PRIVATE',GH_TOKEN='PRIVATE2')
        output=self.execute(state)
        for p in output.glob('source-reuse-*.json'):self.assertNotIn(b'PRIVATE',p.read_bytes())
    def test_runtime_profile_mismatch_is_unavailable(self):
        with patch.object(self.f.helper,'collect_runtime',return_value=self.f.runtime_for('head')):
            with self.assertRaises(self.D.Unavailable):self.D.measured_template(self.config,self.f.helper,{})
    def test_local_git_disables_replacements_and_network(self):
        completed=types.SimpleNamespace(returncode=0,stdout=b'a'*40+b'\n',stderr=b'')
        with patch.object(self.D.subprocess,'run',return_value=completed) as run:
            self.D.LocalGit(self.f.root).head()
        argv=run.call_args.args[0];env=run.call_args.kwargs['env']
        self.assertIn('--no-replace-objects',argv);self.assertEqual(env['GIT_NO_REPLACE_OBJECTS'],'1')
        self.assertEqual(env['GIT_ALLOW_PROTOCOL'],'');self.assertNotIn('GITHUB_TOKEN',env)
    def test_source_mode_mismatch_refuses_reuse(self):
        pin=self.config['template']['closure'][0];path=self.f.root/pin['path'];path.chmod(0o755)
        try:
            state=self.prepare('head');self.assertEqual(state[0]['mode'],'original')
        finally:path.chmod(0o644)
    def test_current_profile_body_differs_from_git_refuses(self):
        git=GitFixture(self,'head');git.objects[self.config['profile_path']]=b'{}'
        with self.assertRaises(self.D.Contradiction):self.prepare('head',git=git)
    def test_acquisition_copy_and_changed_receipt_refusal(self):
        state=self.prepare('actual',transport=TransportFixture(self,self.head()));output=self.execute(state)
        self.assertEqual((output/'acquisition-receipt.json').read_bytes(),type(self).receipt)
        handoff=json.loads((output/'source-reuse-publisher-handoff.json').read_bytes())
        pair=handoff['acquisition_custody']
        self.assertEqual(pair['copy']['sha256'],pair['original']['sha256'])
        self.assertEqual(pair['copy']['bytes'],len(type(self).receipt))
        receipt=self.f.scratch/'fixtures/acquisition-receipt.json'
        state=self.prepare('actual',transport=TransportFixture(self,self.head()));original_callback=self.callback
        def mutate(*args):
            result=original_callback(*args);receipt.write_bytes(type(self).receipt+b' ');return result
        try:
            with patch.object(self,'callback',side_effect=mutate):
                with self.assertRaises(self.D.Contradiction):self.execute(state)
        finally:receipt.write_bytes(type(self).receipt)
    def test_actual_runtime_change_retains_original_candidate(self):
        head=self.head();state=self.prepare('actual',transport=TransportFixture(self,head))
        self.assertEqual(state[0]['mode'],'actual',self.delivery_failures)
        self.f.runtime['image_version']='different-image';output=self.execute(state)
        report=json.loads((output/'results.json').read_bytes())
        if report.get('schema')=='source-control-coverage/v2':
            self.assertEqual((report['executed_tests'],report['reused_tests']),(87,0))
        else:
            self.assertEqual(self.D.legacy_pass(report,state[0]['expected']),87)
        self.assertTrue((output/(self.D.CID+'.log')).is_file())

if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--source-root',type=Path);parser.add_argument('--driver',type=Path)
    parser.add_argument('--delivery',type=Path);parser.add_argument('--fixture',type=Path)
    args,remaining=parser.parse_known_args()
    if args.source_root:SOURCE_ROOT=args.source_root
    if args.driver:DRIVER=args.driver
    if args.delivery:DELIVERY=args.delivery
    if args.fixture:FIXTURE=args.fixture
    unittest.main(argv=[sys.argv[0],*remaining],verbosity=2)
