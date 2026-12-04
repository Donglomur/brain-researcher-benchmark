"""Generated delivery controls; all HTTP and witness callbacks are mocked."""
import copy
import hashlib
import http.client
import types
import io
import json
from pathlib import Path
import unittest
import urllib.error
import zipfile
import zlib
from unittest.mock import patch

PATH=Path(__file__).resolve().parents[2]/'scripts/maintenance/github_source_evidence.py'
SOURCE_BYTES=PATH.read_bytes()
D=types.ModuleType('generated_delivery'); D.__file__=str(PATH)
exec(compile(SOURCE_BYTES,str(PATH),'exec'),D.__dict__)


def fixture():
    s={'repository':'owner/fork','base':'b'*40,'source':'c'*40,'tree':'d'*40,
       'workflow':'.github/workflows/parallel-source-controls.yml','workflow_blob':'e'*40,
       'producer_sha256':'f'*64,'job_name':'Generated controls (stdlib-b, shard 0/2)',
       'artifact_prefix':'parallel-source-stdlib-b-0'}
    context={k:s[k] for k in ('repository','base','source','tree')};context['synthetic']='a'*40
    results={'status':'passed','sentinel':'original-executed'}
    rr=D.canonical(results); lr=b'generated full original pass capture\n'
    methods=['module.Controls.test_%03d'%i for i in range(85)]
    witness={'context':context,'metadata':{'ci_identity':{'repository':s['repository'],'checkout':context['synthetic'],'event':'pull_request','run_id':'11','attempt':'2'}},'producer_sha256':s['producer_sha256'],'group_results':results,
             'results_capture':{'name':'results.json','bytes':len(rr),'sha256':D.sha(rr)},
             'candidate':{'methods':methods,'log':{'name':D.CID+'.log','bytes':len(lr),'sha256':D.sha(lr)}}}
    prefix='parallel-source-stdlib-b-0-11-2'
    members={prefix+'/head-witness.json':D.canonical(witness),prefix+'/results.json':rr,prefix+'/'+D.CID+'.log':lr}
    run={'id':11,'run_attempt':2,'workflow_id':17,'head_sha':s['source'],'event':'pull_request',
         'status':'completed','conclusion':'success','path':s['workflow'],
         'repository':{'full_name':s['repository']},'head_repository':{'full_name':s['repository']}}
    job={'id':23,'run_id':11,'head_sha':s['source'],'name':s['job_name'],'status':'completed','conclusion':'success','steps':[{'name':'Preserve generated-control results and acquisition accounting','number':9,'status':'completed','conclusion':'success','started_at':'2026-12-03T00:00:00Z','completed_at':'2026-12-03T00:00:02Z'}]}
    return s,run,job,members


class FakeTransport:
    def __init__(self):
        self.selection,self.run,self.job,self.members=fixture()
        self.calls=[];self.change=None;self.final=None;self.duplicate_run=False
        self.log_bad=False;self.zip_bad=False;self.artifact_bad=False;self.bind_calls=0
        self.build()
    def build(self):
        out=io.BytesIO()
        with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
            for name,body in self.members.items():z.writestr(name,body)
        self.archive=out.getvalue();self.digest=D.sha(self.archive)
        self.artifact={'id':31,'name':'parallel-source-stdlib-b-0-11-2','expired':False,
                       'size_in_bytes':len(self.archive),'digest':'sha256:'+self.digest,
                       'workflow_run':{'id':11,'head_sha':self.selection['source']}}
    def json(self,path):
        self.calls.append(('json',path))
        if '/actions/workflows/' in path:
            rows=[self.run,self.run] if self.duplicate_run else [self.run]
            return copy.deepcopy({'total_count':len(rows),'workflow_runs':rows})
        if path.endswith('/actions/runs/11'):
            prior=sum(p.endswith('/actions/runs/11') for kind,p in self.calls if kind=='json')
            return copy.deepcopy(self.final if prior>1 and self.final else self.run)
        if '/attempts/2/jobs?' in path:return {'total_count':1,'jobs':[copy.deepcopy(self.job)]}
        if '/artifacts?per_page' in path:return {'total_count':1,'artifacts':[copy.deepcopy(self.artifact)]}
        if path.endswith('/actions/artifacts/31'):
            result=copy.deepcopy(self.artifact)
            if self.artifact_bad:result['workflow_run']['head_sha']='0'*40
            return result
        if '/git/commits/' in path:
            result={'sha':'a'*40,'tree':{'sha':self.selection['tree']},'parents':[{'sha':self.selection['base']},{'sha':self.selection['source']}]}
            if self.change: self.change(result)
            return result
        raise AssertionError('unexpected bounded path')
    def binary(self,path,cap):
        self.calls.append(('binary',path))
        if path.endswith('/jobs/23/logs'):
            return ('2026-12-03T00:00:00Z ##[group]Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02\n2026-12-03T00:00:00Z ##[endgroup]\n2026-12-03T00:00:01Z Artifact ID: %d\n2026-12-03T00:00:01Z SHA256 digest of uploaded artifact zip is %s\n'%
                    (99 if self.log_bad else 31,self.digest)).encode()
        if path.endswith('/artifacts/31/zip'):
            return self.archive+b'x' if self.zip_bad else self.archive
        raise AssertionError('unexpected binary path')
    def binder(self,witness,wh,authority,ah):
        self.bind_calls+=1
        assert D.sha(witness)==wh and D.sha(authority)==ah
        a=D.strict_json(authority)
        assert a['origin']['run_id']==11 and a['origin']['attempt']==2 and a['origin']['job_id']==23
        assert a['origin']['artifact_sha256']==self.digest and a['complete_head'] is True
        return {'schema':'generated-binder-result','authority_sha256':ah}
    @staticmethod
    def methods(log,methods):
        assert log==b'generated full original pass capture\n' and len(methods)==85
        return methods


class DeliveryControls(unittest.TestCase):
    def setUp(self):self.t=FakeTransport()
    def run_delivery(self):return D.deliver(self.t.selection,self.t,self.t.binder,self.t.methods)
    def fallback(self):
        r=self.run_delivery();self.assertEqual(r['status'],'original-execution-required');self.assertFalse(r['skip_authorized'])
    def test_complete_exact_chain_produces_prior_only(self):
        r=self.run_delivery();self.assertEqual(r['status'],'delivered-head-only-pass');self.assertEqual(r['fresh_tests'],0)
        self.assertEqual(r['reused_tests'],0);self.assertFalse(r['skip_authorized']);self.assertEqual(self.t.bind_calls,1)
        self.assertEqual(len(self.t.calls),9);self.assertIn('/attempts/2/jobs?',self.t.calls[2][1])
    def test_ambiguous_source_run_falls_back(self):self.t.duplicate_run=True;self.fallback()
    def test_fork_run_cannot_supply_witness(self):self.t.run['head_repository']['full_name']='attacker/fork';self.fallback()
    def test_failed_or_skipped_run_job_falls_back(self):
        for value in ('failure','skipped','cancelled'):
            with self.subTest(value=value):
                self.t=FakeTransport();self.t.run['conclusion']=value;self.fallback()
                self.t=FakeTransport();self.t.job['conclusion']=value;self.fallback()
    def test_wrong_workflow_source_or_event_falls_back(self):
        for key,value in (('path','.github/workflows/other.yml'),('head_sha','0'*40),('event','push')):
            with self.subTest(key=key):self.t=FakeTransport();self.t.run[key]=value;self.fallback()
    def test_final_current_attempt_change_falls_back(self):
        self.t.final=copy.deepcopy(self.t.run);self.t.final['run_attempt']=3;self.fallback()
    def test_boolean_identity_and_wrong_job_source_refuse(self):
        self.t.run['id']=True;self.fallback();self.t=FakeTransport();self.t.job['head_sha']='0'*40;self.fallback()
    def test_artifact_run_or_upload_binding_refuses(self):
        self.t.artifact_bad=True;self.fallback();self.t=FakeTransport();self.t.log_bad=True;self.fallback()
    def test_upload_strings_outside_successful_action_do_not_qualify(self):
        raw=('2026-12-03T00:00:00Z Artifact ID: 31\n2026-12-03T00:00:00Z SHA256 digest of uploaded artifact zip is '+self.t.digest+'\n').encode()
        with self.assertRaises(D.Unavailable):D.upload_step_proof(self.t.job,raw,31,self.t.digest)
        self.t.job['steps'][0]['conclusion']='failure';self.fallback()
    def test_upload_output_after_next_step_does_not_qualify(self):
        raw=('2026-12-03T00:00:00Z ##[group]Run actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02\n'
             '2026-12-03T00:00:00Z ##[group]Run echo spoof\n2026-12-03T00:00:01Z Artifact ID: 31\n'
             '2026-12-03T00:00:01Z SHA256 digest of uploaded artifact zip is '+self.t.digest+'\n').encode()
        with self.assertRaises(D.Unavailable):D.upload_step_proof(self.t.job,raw,31,self.t.digest)
    def test_artifact_bytes_corruption_refuses(self):self.t.zip_bad=True;self.fallback()
    def test_synthetic_parent_order_and_tree_refuse(self):
        self.t.change=lambda r:r['parents'].reverse();self.fallback()
        self.t=FakeTransport();self.t.change=lambda r:r['tree'].update(sha='0'*40);self.fallback()
    def test_member_tamper_and_traversal_refuse(self):
        key=next(k for k in self.t.members if k.endswith('/results.json'))
        self.t.members[key]=b'{}';self.t.build();self.fallback()
        self.t=FakeTransport();self.t.members['../escape']=b'x';self.t.build();self.fallback()
    def test_recorded_checkout_event_repository_and_attempt_mismatch_refuse(self):
        for key,value in (('checkout','0'*40),('event','push'),('repository','attacker/fork'),('run_id','12'),('attempt','1')):
            with self.subTest(key=key):
                self.t=FakeTransport();name=next(k for k in self.t.members if k.endswith('/head-witness.json'))
                witness=D.strict_json(self.t.members[name]);witness['metadata']['ci_identity'][key]=value
                self.t.members[name]=D.canonical(witness);self.t.build();self.fallback()
                self.assertEqual(self.t.bind_calls,0)
    def test_absent_member_refuses(self):
        del self.t.members[next(k for k in self.t.members if k.endswith('/head-witness.json'))];self.t.build();self.fallback()
    def test_incomplete_metadata_page_and_unavailable_errors_fall_back(self):
        self.t.json=lambda p:{'total_count':101,'workflow_runs':[]};self.fallback()
        def fail(p):raise OSError('signed-secret-query-must-not-leak')
        self.t.json=fail;self.assertNotIn('secret',str(self.run_delivery()))
    def test_missing_authentication_and_oversized_response_refuse(self):
        with self.assertRaises(D.Unavailable):D.GitHubTransport(token='')
        class Response(io.BytesIO):
            status=200;headers={'Content-Length':'100'}
        class Opener:
            def open(self,request,timeout):return Response(b'x'*100)
        t=D.GitHubTransport(token='SECRET',opener=Opener())
        with self.assertRaises(D.Unavailable):t.binary('/repos/owner/fork/x',10)
    def test_corrupt_deflate_and_http_protocol_failure_fall_back(self):
        with patch.object(D.zipfile.ZipFile, 'open', side_effect=zlib.error('private-corrupt-payload')):
            self.fallback()
        def fail(path):raise http.client.IncompleteRead(b'private-token')
        self.t.json=fail;result=self.run_delivery()
        self.assertEqual(result['status'],'original-execution-required');self.assertNotIn('private',str(result))
    def test_raw_nul_zip_name_is_refused(self):
        out=io.BytesIO()
        with zipfile.ZipFile(out,'w') as z:z.writestr('evilXname',b'x')
        raw=out.getvalue().replace(b'evilXname',b'evil\x00name')
        with self.assertRaises(D.Unavailable):D.selected_members(raw,'unused')
    def test_null_api_members_and_nested_metadata_fall_back(self):
        self.t.json=lambda path:{'total_count':1,'workflow_runs':[None]};self.fallback()
        self.t=FakeTransport();self.t.run['head_repository']=None;self.fallback()
    def test_unavailable_step_timestamp_overflow_falls_back(self):
        self.t.job['steps'][0]['started_at']='9999-12-31T23:59:59Z'
        self.t.job['steps'][0]['completed_at']='9999-12-31T23:59:59Z';self.fallback()
    def test_redirect_strips_auth_and_never_records_signed_query(self):
        requests=[]
        class Response(io.BytesIO):
            status=200;headers={'Content-Length':'2'}
        class Opener:
            def open(self,request,timeout):
                requests.append(request)
                if len(requests)==1:raise urllib.error.HTTPError(request.full_url,302,'moved',{'Location':'https://storage.blob.core.windows.net/a?sig=SECRET'},io.BytesIO(b''))
                return Response(b'ok')
        t=D.GitHubTransport(token='TOKEN',opener=Opener());self.assertEqual(t.binary('/repos/owner/fork/x',10),b'ok')
        self.assertEqual(requests[0].get_header('Authorization'),'Bearer TOKEN')
        self.assertIsNone(requests[1].get_header('Authorization'));self.assertNotIn('SECRET',str(t.receipts))
        self.assertNotIn('TOKEN',str(t.receipts))
    def test_redirect_host_and_budget_are_fail_closed(self):
        class Opener:
            def open(self,request,timeout):
                raise urllib.error.HTTPError(request.full_url,302,'moved',{'Location':'https://attacker.example/a'},io.BytesIO(b''))
        t=D.GitHubTransport(token='TOKEN',opener=Opener())
        with self.assertRaises(D.Unavailable):t.binary('/repos/owner/fork/x',10)
        t=D.GitHubTransport(token='TOKEN',opener=Opener());t._calls=D.CALL_CAP
        with self.assertRaises(D.Unavailable):t.json('/repos/owner/fork/x')


if __name__=='__main__':unittest.main(verbosity=2)
