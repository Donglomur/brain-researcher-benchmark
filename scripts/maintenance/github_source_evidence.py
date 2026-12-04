"""Bounded, read-only GitHub delivery for the opt-in N032 source-test witness.

No returned delivery grants publication authority by itself. The caller supplies
the independently checked current normal-merge base/source/tree and reviewed
workflow/producer/member selection, then feeds the returned prior to the live
source/runtime/selector verifier. Every delivery failure means original tests.
"""
from __future__ import annotations

import datetime
import hashlib
import http.client
import io
import json
import os
import re
import stat
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile
import zlib

CID = 'NEURAL-032.command-04'
META_CAP = 1024 * 1024
ZIP_CAP = 8 * 1024 * 1024
LOG_CAP = 2 * 1024 * 1024
MEMBER_CAP = 1024 * 1024
CALL_CAP = 11


class Unavailable(ValueError):
    """Safe fixed-code rejection; never embed token, response or signed URL."""


def require(condition, code):
    if not condition:
        raise Unavailable(code)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), ensure_ascii=False).encode()


def strict_json(raw):
    def pairs(items):
        out = {}
        for key, value in items:
            require(key not in out, 'duplicate-json-key')
            out[key] = value
        return out
    return json.loads(raw, object_pairs_hook=pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(Unavailable('nonfinite-json')))


def oid(value, n=40):
    return type(value) is str and re.fullmatch('[0-9a-f]{%d}' % n, value) is not None


def posint(value):
    return type(value) is int and value > 0


def member_name(value):
    return (type(value) is str and 0 < len(value) <= 1024 and not value.startswith('/')
            and '\\' not in value and '\x00' not in value
            and all(p not in ('', '.', '..') for p in value.split('/')))


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


class GitHubTransport:
    """At most eleven HTTPS requests, 90-second cooperative aggregate deadline.

    A per-request socket timeout and bounded reads apply. This is not a hard OS
    deadline. Tokens are sent only to api.github.com; signed storage redirects
    are fetched without credentials and never copied into receipts/errors.
    """
    def __init__(self, token=None, *, opener=None, clock=time.monotonic):
        self._token = token if token is not None else os.environ.get('GH_TOKEN', os.environ.get('GITHUB_TOKEN'))
        require(type(self._token) is str and bool(self._token), 'authentication-unavailable')
        self._opener = opener or urllib.request.build_opener(NoRedirect())
        self._clock = clock
        self._deadline = clock() + 90
        self._calls = 0
        self.receipts = []

    def _request(self, url, cap, *, api):
        require(self._calls < CALL_CAP and self._clock() < self._deadline, 'delivery-budget')
        parsed = urllib.parse.urlsplit(url)
        require(parsed.scheme == 'https' and not parsed.username and not parsed.password
                and parsed.port in (None, 443) and not parsed.fragment, 'unsupported-transport-url')
        if api:
            require(parsed.netloc == 'api.github.com', 'unsupported-api-host')
        else:
            host = parsed.hostname or ''
            require(host.endswith('.blob.core.windows.net') and host != '.blob.core.windows.net', 'unsupported-storage-host')
        headers = {'Accept': 'application/vnd.github+json', 'X-GitHub-Api-Version': '2022-11-28',
                   'User-Agent': 'source-control-evidence-delivery'}
        if api:
            headers['Authorization'] = 'Bearer ' + self._token
        self._calls += 1
        request = urllib.request.Request(url, headers=headers, method='GET')
        try:
            response = self._opener.open(request, timeout=max(0.01, min(10, self._deadline-self._clock())))
        except urllib.error.HTTPError as error:
            if api and error.code in (301, 302, 303, 307, 308):
                location = error.headers.get('Location')
                error.close()
                require(type(location) is str, 'archive-location-unavailable')
                return None, location
            error.close()
            raise Unavailable('http-unavailable') from None
        except (OSError, ValueError):
            raise Unavailable('transport-unavailable') from None
        with response:
            require(response.status == 200, 'http-status')
            size = response.headers.get('Content-Length')
            if size is not None:
                require(size.isdigit() and int(size) <= cap, 'http-size-cap')
            chunks = []
            used = 0
            while True:
                require(self._clock() < self._deadline, 'delivery-deadline')
                chunk = response.read(min(65536, cap + 1 - used))
                if not chunk:
                    break
                used += len(chunk)
                require(used <= cap, 'http-body-cap')
                chunks.append(chunk)
            raw = b''.join(chunks)
        self.receipts.append({'request_number': self._calls, 'kind': 'github-api' if api else 'signed-storage',
                              'bytes': len(raw), 'sha256': sha(raw)})
        return raw, None

    def json(self, path):
        require(type(path) is str and path.startswith('/repos/') and not path.startswith('//'), 'api-path')
        raw, redirect = self._request('https://api.github.com' + path, META_CAP, api=True)
        require(redirect is None, 'metadata-redirect')
        return strict_json(raw)

    def binary(self, path, cap):
        require(type(path) is str and path.startswith('/repos/') and type(cap) is int and 0 < cap <= ZIP_CAP, 'binary-path')
        raw, redirect = self._request('https://api.github.com' + path, cap, api=True)
        if redirect is not None:
            raw, second = self._request(redirect, cap, api=False)
            require(second is None, 'second-redirect')
        return raw


def selection_checked(s):
    keys = {'repository', 'base', 'source', 'tree', 'workflow', 'workflow_blob', 'producer_sha256',
            'job_name', 'artifact_prefix'}
    require(type(s) is dict and set(s) == keys, 'selection-schema')
    require(type(s['repository']) is str and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', s['repository']), 'repository-selection')
    require(all(oid(s[k]) for k in ('base','source','tree','workflow_blob')) and oid(s['producer_sha256'],64), 'source-selection')
    require(member_name(s['workflow']) and s['workflow'].startswith('.github/workflows/'), 'path-selection')
    require(s['job_name'] == 'Generated controls (stdlib-b, shard 0/2)'
            and s['artifact_prefix'] == 'parallel-source-stdlib-b-0', 'fixed-group-selection')
    return s


def bounded_list(value, key):
    require(type(value) is dict and type(value.get('total_count')) is int
            and 0 <= value['total_count'] <= 100 and type(value.get(key)) is list
            and len(value[key]) == value['total_count'], 'incomplete-list')
    return value[key]


def run_checked(run, s):
    require(type(run) is dict and posint(run.get('id')) and posint(run.get('run_attempt'))
            and posint(run.get('workflow_id')), 'run-identity')
    require(run.get('head_sha') == s['source'] and run.get('event') == 'pull_request'
            and run.get('status') == 'completed' and run.get('conclusion') == 'success'
            and run.get('path') == s['workflow'], 'run-not-eligible')
    require(run.get('repository', {}).get('full_name') == s['repository']
            and run.get('head_repository', {}).get('full_name') == s['repository'], 'fork-mismatch')
    return run


def upload_step_proof(job, raw, artifact_id, digest):
    name = 'Preserve generated-control results and acquisition accounting'
    action = 'actions/upload-artifact@ea165f8d65b6e75b540449e92b4886f43607fa02'
    steps = job.get('steps')
    require(type(steps) is list and len(steps) <= 100, 'job-step-roster')
    selected = [s for s in steps if s.get('name') == name]
    require(len(selected) == 1, 'upload-step-ambiguous')
    step = selected[0]
    require(step.get('status') == 'completed' and step.get('conclusion') == 'success'
            and posint(step.get('number')), 'upload-step-unsuccessful')
    def timestamp(value):
        require(type(value) is str and value.endswith('Z'), 'timestamp-required')
        return datetime.datetime.fromisoformat(value[:-1]+'+00:00')
    begin, end = timestamp(step.get('started_at')), timestamp(step.get('completed_at'))
    require(begin <= end, 'step-time-order')
    # REST step times may be truncated to seconds; require authenticated outer
    # log timestamps and stop at the following native step's group/cleanup.
    limit = end + datetime.timedelta(seconds=1)
    lines = []
    for line in raw.decode('utf-8', errors='strict').splitlines():
        stamp, sep, message = line.partition(' ')
        require(bool(sep), 'job-log-timestamp')
        when = timestamp(stamp)
        lines.append((when,message))
    marker = '##[group]Run ' + action
    indices = [i for i,(when,message) in enumerate(lines) if message == marker and begin <= when < limit]
    require(len(indices) == 1, 'upload-action-marker')
    selected_lines = []
    for when,message in lines[indices[0]+1:]:
        if message.startswith('##[group]Run ') or message.startswith('Post job cleanup.'):
            break
        if not begin <= when < limit:
            break
        selected_lines.append(message)
    require(selected_lines.count('Artifact ID: '+str(artifact_id)) == 1
            and selected_lines.count('SHA256 digest of uploaded artifact zip is '+digest) == 1,
            'upload-job-binding-unavailable')


def selected_members(raw, prefix):
    require(len(raw) <= ZIP_CAP, 'zip-cap')
    with zipfile.ZipFile(io.BytesIO(raw)) as archive:
        infos = archive.infolist()
        require(len(infos) <= 5000 and len({x.filename for x in infos}) == len(infos), 'zip-member-roster')
        index = {}
        for info in infos:
            require(info.orig_filename == info.filename and '\x00' not in info.orig_filename, 'raw-zip-member-path')
            name = info.filename[:-1] if info.is_dir() else info.filename
            require(member_name(name) and not info.flag_bits & 1, 'zip-member-path')
            mode = info.external_attr >> 16
            require(not stat.S_ISLNK(mode), 'zip-symlink')
            index[info.filename] = info
        result = {}
        for leaf in ('head-witness.json','results.json',CID+'.log'):
            name = prefix + '/' + leaf
            info = index.get(name)
            require(info is not None and not info.is_dir() and info.file_size <= MEMBER_CAP
                    and stat.S_IFMT(info.external_attr >> 16) in (0,stat.S_IFREG)
                    and info.compress_type in (zipfile.ZIP_STORED,zipfile.ZIP_DEFLATED), 'selected-member-unavailable')
            with archive.open(info) as stream:
                body = stream.read(MEMBER_CAP+1)
                require(len(body) == info.file_size and not stream.read(1), 'selected-member-size')
            result[leaf] = body
        return result


def deliver(selection, transport, bind_head_witness, exact_pass_methods):
    """Return prior evidence or a fixed-code fallback, never a skip decision.

    bind_head_witness/exact_pass_methods must be authenticated source functions
    from the reviewed live helper. Transport injection is for generated tests;
    production uses GitHubTransport, never an untrusted response provider.
    """
    try:
        s = selection_checked(selection)
        repo = '/repos/' + s['repository']
        workflow = urllib.parse.quote(s['workflow'].rsplit('/',1)[-1],safe='')
        query = urllib.parse.urlencode({'event':'pull_request','head_sha':s['source'],'per_page':100})
        runs = bounded_list(transport.json(repo+'/actions/workflows/'+workflow+'/runs?'+query),'workflow_runs')
        eligible = [r for r in runs if r.get('head_sha') == s['source'] and r.get('event') == 'pull_request']
        require(len(eligible) == 1, 'ambiguous-head-run')
        candidate = run_checked(eligible[0],s)
        run = run_checked(transport.json(repo+'/actions/runs/'+str(candidate['id'])),s)
        require((run['id'],run['run_attempt'],run['workflow_id']) == (candidate['id'],candidate['run_attempt'],candidate['workflow_id']), 'run-attempt-changed')
        run_id, attempt = run['id'],run['run_attempt']
        jobs = bounded_list(transport.json(repo+'/actions/runs/%d/attempts/%d/jobs?per_page=100'%(run_id,attempt)),'jobs')
        selected = [j for j in jobs if j.get('name') == s['job_name']]
        require(len(selected)==1, 'ambiguous-job')
        job=selected[0]
        require(posint(job.get('id')) and job.get('run_id')==run_id and type(job.get('run_id')) is int
                and job.get('head_sha')==s['source'] and job.get('status')=='completed' and job.get('conclusion')=='success', 'job-not-eligible')
        artifacts = bounded_list(transport.json(repo+'/actions/runs/%d/artifacts?per_page=100'%run_id),'artifacts')
        name = '%s-%d-%d'%(s['artifact_prefix'],run_id,attempt)
        matches = [a for a in artifacts if a.get('name')==name]
        require(len(matches)==1, 'ambiguous-artifact')
        listed=matches[0]
        require(posint(listed.get('id')), 'artifact-id')
        artifact=transport.json(repo+'/actions/artifacts/'+str(listed['id']))
        require(artifact.get('id')==listed['id'] and type(artifact.get('id')) is int
                and artifact.get('name')==name and artifact.get('expired') is False
                and type(artifact.get('size_in_bytes')) is int and 0<artifact['size_in_bytes']<=ZIP_CAP, 'artifact-unavailable')
        linkage=artifact.get('workflow_run',{})
        require(linkage.get('id')==run_id and type(linkage.get('id')) is int
                and linkage.get('head_sha')==s['source'], 'artifact-run-mismatch')
        digest=artifact.get('digest')
        require(type(digest) is str and digest.startswith('sha256:') and oid(digest[7:],64), 'artifact-digest-unavailable')
        joblog=transport.binary(repo+'/actions/jobs/%d/logs'%job['id'],LOG_CAP)
        upload_step_proof(job,joblog,artifact['id'],digest[7:])
        zipped=transport.binary(repo+'/actions/artifacts/%d/zip'%artifact['id'],artifact['size_in_bytes'])
        require(len(zipped)==artifact['size_in_bytes'] and sha(zipped)==digest[7:], 'artifact-byte-mismatch')
        members=selected_members(zipped,name)
        witness=strict_json(members['head-witness.json'])
        context=witness['context']
        require(set(context)=={'repository','base','source','synthetic','tree'}
                and all(context[k]==s[k] for k in ('repository','base','source','tree'))
                and oid(context['synthetic']), 'witness-context-mismatch')
        ci = witness['metadata']['ci_identity']
        require(ci['checkout'] == context['synthetic'] and ci['event'] == 'pull_request'
                and ci['repository'] == s['repository'] and ci['run_id'] == str(run_id)
                and ci['attempt'] == str(attempt), 'witness-recorded-ci-mismatch')
        synthetic=transport.json(repo+'/git/commits/'+context['synthetic'])
        require(synthetic.get('sha')==context['synthetic'] and synthetic.get('tree',{}).get('sha')==s['tree']
                and [p.get('sha') for p in synthetic.get('parents',[])]==[s['base'],s['source']], 'synthetic-parent-tree-mismatch')
        results_raw=members['results.json']; log_raw=members[CID+'.log']
        require(witness['results_capture']=={'name':'results.json','bytes':len(results_raw),'sha256':sha(results_raw)}
                and witness['group_results']==strict_json(results_raw), 'results-member-mismatch')
        require(witness['candidate']['log']=={'name':CID+'.log','bytes':len(log_raw),'sha256':sha(log_raw)}, 'log-member-mismatch')
        exact_pass_methods(log_raw,witness['candidate']['methods'])
        require(witness['producer_sha256']==s['producer_sha256'], 'witness-producer-mismatch')
        origin={'kind':'uploaded_artifact','repository':s['repository'],'workflow':s['workflow'],
                'workflow_sha':s['workflow_blob'],'producer_sha256':s['producer_sha256'],
                'run_id':run_id,'job_id':job['id'],'attempt':attempt,'artifact_id':artifact['id'],
                'artifact_sha256':digest[7:],'event':'pull_request'}
        authority={'schema':'authenticated-head-artifact-custody/v1','origin':origin,'context':context,
                   'complete_head':True,'witness_sha256':sha(members['head-witness.json']),'member_prefix':name}
        authority_raw=canonical(authority)
        prior=bind_head_witness(members['head-witness.json'],sha(members['head-witness.json']),authority_raw,sha(authority_raw))
        final=run_checked(transport.json(repo+'/actions/runs/'+str(run_id)),s)
        require((final['id'],final['run_attempt'],final['workflow_id']) == (run_id,attempt,run['workflow_id']), 'final-run-attempt-changed')
        return {'status':'delivered-head-only-pass','prior':prior,'authority':authority,
                'capture':{'zip_bytes':len(zipped),'zip_sha256':sha(zipped),'job_log_bytes':len(joblog),'job_log_sha256':sha(joblog)},
                'fresh_tests':0,'reused_tests':0,'skip_authorized':False}
    except (Unavailable,KeyError,ValueError,TypeError,OSError,UnicodeError,zipfile.BadZipFile,RuntimeError,zlib.error,http.client.HTTPException,AttributeError,OverflowError):
        # Never stringify network/parser exceptions: they may contain signed URLs.
        return {'status':'original-execution-required','reason':'head-delivery-unavailable',
                'fresh_tests':0,'reused_tests':0,'skip_authorized':False}
