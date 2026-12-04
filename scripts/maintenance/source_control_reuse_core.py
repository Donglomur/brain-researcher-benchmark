#!/usr/bin/env python3
"""Private prototype: plan reuse of prior source-test evidence, never execute tests.

The caller MUST independently authenticate the publisher binding and supply its
trusted SHA256. Matching a caller-supplied hash is not independent authentication.
This module validates that binding's payloads; it does not query GitHub/Git,
authenticate a publisher, establish runtime closure, or authorize publication.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import sys

LIMIT = 1024 * 1024
DIGESTS = ('source', 'runtime', 'command', 'selector', 'environment', 'dependency', 'context')
CHECKS = ('commit', 'parents', 'tree', 'changed_paths', 'source_integrity', 'workflow_integrity')
CLASSES = {'closed-functional-inputs', 'unchanged-source-test-contract'}
ORIGIN_COMMON = {'kind', 'repository', 'workflow', 'workflow_sha', 'run_id', 'job_id', 'attempt', 'producer_sha256', 'event'}
ARTIFACT_ORIGIN = ORIGIN_COMMON | {'artifact_id', 'artifact_sha256'}
JOB_LOG_ORIGIN = ORIGIN_COMMON | {'endpoint', 'source_sha', 'raw_log_sha256', 'custody_receipt_sha256'}


class Refusal(ValueError):
    pass


def need(value, reason):
    if not value:
        raise Refusal(reason)


def keys(value, expected):
    need(type(value) is dict and set(value) == set(expected), 'unknown or missing schema field')


def unique_pairs(pairs):
    result = {}
    for key, value in pairs:
        need(key not in result, 'duplicate JSON key')
        result[key] = value
    return result


def bounded_integer(value):
    need(len(value.lstrip('-')) <= 128, 'bounded JSON integer required')
    return int(value)


def bounded_float(value):
    number = float(value)
    need(math.isfinite(number), 'finite JSON float required')
    return number


def decode(raw):
    need(type(raw) is bytes and 0 < len(raw) <= LIMIT, 'bounded JSON bytes required')
    try:
        return json.loads(raw.decode('utf-8'), object_pairs_hook=unique_pairs, parse_int=bounded_integer, parse_float=bounded_float,
                          parse_constant=lambda _: (_ for _ in ()).throw(Refusal('nonfinite JSON')))
    except (ValueError, RecursionError) as error:
        raise Refusal('invalid JSON') from error


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def digest(value, length=64):
    return type(value) is str and re.fullmatch('[0-9a-f]{%d}' % length, value) is not None


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def identifier(value):
    need(type(value) is str and re.fullmatch(r'[A-Za-z0-9_.-]{1,200}', value), 'invalid command ID')


def roster(value):
    need(type(value) is list and 0 < len(value) <= 10000, 'bounded nonempty roster required')
    need(all(type(x) is str and re.fullmatch(r'[A-Za-z0-9_.]{1,400}', x) for x in value), 'invalid method ID')
    need(len(set(value)) == len(value), 'duplicate method ID')


def rows(value):
    need(type(value) is list and 0 < len(value) <= 1000, 'bounded nonempty command list required')
    found = {}
    for row in value:
        need(type(row) is dict and 'id' in row, 'command row required')
        identifier(row['id'])
        need(row['id'] not in found, 'duplicate command ID')
        found[row['id']] = row
    return found


def contract(value):
    keys(value, DIGESTS)
    need(all(v is None or digest(v) for v in value.values()), 'invalid contract digest')


def origin(value):
    need(type(value) is dict, 'typed original evidence origin required')
    kind = value.get('kind')
    need(kind in ('uploaded_artifact', 'official_job_log'), 'explicit supported evidence origin required')
    keys(value, ARTIFACT_ORIGIN if kind == 'uploaded_artifact' else JOB_LOG_ORIGIN)
    need(type(value['repository']) is str and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', value['repository']), 'repository identity required')
    path = value['workflow']
    need(type(path) is str and path.startswith('.github/workflows/') and '\\' not in path
         and all(x not in ('', '.', '..') for x in path.split('/')), 'normalized workflow path required')
    need(digest(value['workflow_sha'], 40) and digest(value['producer_sha256']), 'origin digests required')
    need(all(type(value[x]) is int and value[x] > 0 for x in ('run_id', 'job_id', 'attempt')), 'positive integer origin IDs required')
    if kind == 'uploaded_artifact':
        need(type(value['artifact_id']) is int and value['artifact_id'] > 0 and digest(value['artifact_sha256']), 'official artifact identity required')
    else:
        need(value['endpoint'] == 'repos/' + value['repository'] + '/actions/jobs/' + str(value['job_id']) + '/logs', 'exact official job-log endpoint required')
        need(digest(value['source_sha'], 40) and digest(value['raw_log_sha256']) and digest(value['custody_receipt_sha256']), 'job-log source, full capture and custody digests required')
    need(value['event'] == 'pull_request', 'original PR execution required')


def capture_proof(captures, record, item, prior):
    """Validate explicitly typed combined provenance or unchanged split capture.

    The caller authenticates original artifact/member/result/source/selection
    joins and its completion receipt. This does not authenticate a publisher or
    infer test success from retrieval-process completion.
    """
    if type(captures) is dict and set(captures) == {'stdout_sha256', 'stderr_sha256', 'complete'}:
        need(captures['complete'] is True and all(digest(captures[x]) for x in ('stdout_sha256','stderr_sha256')), 'incomplete split captures')
        return
    keys(captures, ('kind','combined_sha256','complete','provenance'))
    need(captures['kind']=='combined_stdout_stderr' and captures['complete'] is True and digest(captures['combined_sha256']), 'complete combined capture required')
    p=captures['provenance']
    keys(p, ('kind','artifact_id','artifact_sha256','log_member','log_bytes','results_member','results_sha256',
        'manifest_sha256','selector_contract_sha256','producer_source_path','producer_source_sha256','source_sha',
        'completion_receipt_sha256','result_status','assigned_ids','completed_ids','attempted','failed',
        'completed_record','completed_record_sha256','guarded_returncode'))
    need(p['kind']=='generic_launcher_completed_record' and prior['origin']['kind']=='uploaded_artifact', 'combined generic logs require their own uploaded artifact')
    need(type(p['artifact_id']) is int and p['artifact_id']==prior['origin']['artifact_id']
         and p['artifact_sha256']==prior['origin']['artifact_sha256'], 'combined artifact identity differs')
    need(p['producer_source_path']=='scripts/maintenance/run_parallel_source_controls.py'
         and p['producer_source_sha256']==prior['origin']['producer_sha256']
         and p['source_sha']==prior['source'], 'original combined producer/source differs')
    need(all(digest(p[x]) for x in ('results_sha256','manifest_sha256','completion_receipt_sha256','completed_record_sha256'))
         and p['selector_contract_sha256']==item['contract']['selector'], 'combined result/selector/custody binding absent')
    for key in ('log_member','results_member'):
        path=p[key]
        need(type(path) is str and 0<len(path)<=1024 and not path.startswith('/') and '\\' not in path and '\x00' not in path
             and all(x not in ('','.','..') for x in path.split('/')), 'normalized original member required')
    need(p['log_member'].rsplit('/',1)[-1]==record['id']+'.log'
         and p['results_member']==p['log_member'][:-len(record['id']+'.log')]+'results.json', 'combined command/result member differs')
    need(type(p['log_bytes']) is int and 0<p['log_bytes']<=64*1024*1024, 'bounded complete combined member required')
    ids=p['assigned_ids']
    need(type(ids) is list and 0<len(ids)<=1000 and all(type(x) is str for x in ids)
         and len(set(ids))==len(ids) and record['id'] in ids, 'exact selected command roster required')
    for name in ids:identifier(name)
    need(p['completed_ids']==ids and type(p['attempted']) is int and p['attempted']==len(ids)
         and p['failed']==[] and p['result_status']=='passed', 'original generic result incomplete')
    need(type(p['guarded_returncode']) is int and p['guarded_returncode']==0, 'original source-guarded test exit required')
    row=p['completed_record'];fields={'id','task_id','tests','skips','runner','wall_seconds'}
    if type(row) is dict and 'artifact_directory' in row:fields.add('artifact_directory');identifier(row['artifact_directory'])
    keys(row,fields)
    need(sha(canonical(row))==p['completed_record_sha256'] and row['id']==record['id']
         and type(row['task_id']) is str and row['runner']=='unittest'
         and type(row['tests']) is int and row['tests']==len(record['methods'])
         and type(row['skips']) is int and row['skips']==0
         and type(row['wall_seconds']) in (int,float) and row['wall_seconds']==record['original_wall_seconds'], 'original completed row differs')


def bound(raw, expected):
    need(digest(expected) and type(raw) is bytes and sha(raw) == expected, 'publisher payload digest mismatch')
    return decode(raw)


def fresh_facts(binding, raw):
    keys(binding, ('schema', 'fresh_sha256', 'policy_sha256', 'prior_sha256', 'expected_origin',
                   'publication', 'verifier_sha256', 'selected_head_conclusion'))
    need(binding['schema'] == 'publisher-reuse-binding/v1', 'unknown publisher binding')
    need(digest(binding['verifier_sha256']), 'trusted verifier identity required')
    keys(binding['publication'], ('repository', 'actual_commit', 'required_ids'))
    fresh = bound(raw, binding['fresh_sha256'])
    keys(fresh, ('schema', 'repository', 'base', 'source', 'synthetic', 'actual', 'checks',
                 'changed_paths_digest', 'source_integrity_digest', 'workflow_integrity_digest', 'required'))
    need(fresh['schema'] == 'fresh-actual-source-context/v1', 'unknown fresh facts')
    need(digest(fresh['base'], 40) and digest(fresh['source'], 40), 'base/source OIDs required')
    need(type(fresh['repository']) is str, 'repository required')
    for kind in ('synthetic', 'actual'):
        obj = fresh[kind]
        keys(obj, ('commit', 'tree', 'parents', 'event', 'merge_kind'))
        need(digest(obj['commit'], 40) and digest(obj['tree'], 40), 'commit/tree OIDs required')
        need(obj['parents'] == [fresh['base'], fresh['source']], 'ordered current parents mismatch')
        need(obj['merge_kind'] == 'normal', 'normal merge required')
        need(obj['event'] == ('pull_request' if kind == 'synthetic' else 'push'), 'fresh event mismatch')
    need(len({fresh['source'], fresh['synthetic']['commit'], fresh['actual']['commit']}) == 3, 'source/synthetic/actual identities must stay distinct')
    need(fresh['synthetic']['tree'] == fresh['actual']['tree'], 'actual tree mismatch')
    keys(fresh['checks'], CHECKS)
    need(all(v is True for v in fresh['checks'].values()), 'fresh integration check failed')
    need(all(digest(fresh[x]) for x in ('changed_paths_digest', 'source_integrity_digest', 'workflow_integrity_digest')), 'fresh integrity receipts required')
    required = rows(fresh['required'])
    for row in required.values():
        keys(row, ('id', 'contract'))
        contract(row['contract'])
    need(binding['publication'] == {'repository': fresh['repository'], 'actual_commit': fresh['actual']['commit'],
                                    'required_ids': list(required)}, 'selected publication obligations mismatch')
    return fresh, required


def plan(binding, fresh_raw, policy_raw, prior_raw):
    """Binding authentication is a caller precondition; malformed fresh facts fail hard."""
    fresh, required = fresh_facts(binding, fresh_raw)
    result = {'schema': 'source-test-reuse-decision/v1', 'publication_authorized': False,
              'repository': fresh['repository'], 'required_ids': list(required),
              'fresh_sha256': binding['fresh_sha256'], 'policy_sha256': binding['policy_sha256'],
              'verifier_sha256': binding['verifier_sha256'],
              'publisher_binding_sha256': sha(canonical(binding)),
              'actual_commit': fresh['actual']['commit'], 'actual_tree': fresh['actual']['tree'],
              'executed_count': 0, 'executed_tests': 0, 'reused': [],
              'pending_execute': list(required), 'accepted_control_coverage': 0, 'reason': 'full execution fallback'}
    try:
        need(binding['selected_head_conclusion'] == 'success', 'authoritative HEAD attempt not successful')
        policy = bound(policy_raw, binding['policy_sha256'])
        keys(policy, ('schema', 'candidates'))
        need(policy['schema'] == 'source-test-reuse-policy/v1', 'unknown reuse policy')
        candidates = rows(policy['candidates'])
        prior = bound(prior_raw, binding['prior_sha256'])
        keys(prior, ('schema', 'origin', 'base', 'source', 'synthetic', 'tree', 'policy_sha256', 'complete_head', 'records'))
        need(prior['schema'] == 'prior-source-test-evidence/v1', 'unknown evidence schema')
        origin(binding['expected_origin']); origin(prior['origin'])
        need(prior['origin'] == binding['expected_origin'], 'original run/artifact provenance mismatch')
        if prior['origin']['kind'] == 'official_job_log':
            need(prior['origin']['source_sha'] == prior['source'], 'original job-log source differs')
        need(prior['origin']['repository'] == fresh['repository'], 'repository mismatch')
        need(prior['complete_head'] is True, 'prior HEAD set incomplete')
        need(prior['base'] == fresh['base'] and prior['source'] == fresh['source']
             and prior['synthetic'] == fresh['synthetic']['commit'] and prior['tree'] == fresh['actual']['tree'], 'original source context mismatch')
        need(prior['policy_sha256'] == binding['policy_sha256'], 'original policy mismatch')
        records = rows(prior['records'])
    except (Refusal, TypeError, KeyError) as error:
        result['reason'] = str(error)
        return result
    for name in required:
        if name not in candidates or name not in records:
            continue
        try:
            item, record = candidates[name], records[name]
            keys(item, ('id', 'enabled', 'qualification', 'eligibility_class', 'contract', 'methods', 'producer_sha256', 'fresh_trial_required'))
            need(item['enabled'] is True and item['qualification'] == 'reviewed', 'candidate not qualified')
            need(item['eligibility_class'] in CLASSES and item['fresh_trial_required'] is False, 'fresh trial or unknown class')
            contract(item['contract']); roster(item['methods'])
            need(all(digest(x) for x in item['contract'].values()), 'unknown effective input')
            need(item['contract'] == required[name]['contract'], 'current contract changed')
            need(item['producer_sha256'] == prior['origin']['producer_sha256'], 'producer changed')
            keys(record, ('id', 'evidence_kind', 'execution_kind', 'eligibility_class', 'contract', 'methods', 'outcomes', 'exit_code', 'complete', 'captures', 'original_wall_seconds'))
            need(record['evidence_kind'] == 'generated_source_control' and record['execution_kind'] == 'executed', 'not an original source-test execution')
            need(record['eligibility_class'] == item['eligibility_class'], 'policy class changed')
            contract(record['contract']); roster(record['methods'])
            need(record['contract'] == item['contract'] and record['methods'] == item['methods'], 'original contract or roster mismatch')
            need(type(record['outcomes']) is list and record['outcomes'] == ['pass'] * len(item['methods']), 'incomplete or nonpassing methods')
            need(type(record['exit_code']) is int and record['exit_code'] == 0 and record['complete'] is True, 'incomplete/failed command')
            capture_proof(record['captures'], record, item, prior)
            wall = record['original_wall_seconds']
            need(type(wall) in (int, float) and 0 <= wall <= 86400, 'invalid or unbounded historical timing')
            result['reused'].append({'id': name, 'execution_kind': 'reused', 'label': 'REUSED_PRIOR_SOURCE_CONTROL_PASS',
                'eligibility_class': item['eligibility_class'], 'accepted_tests': len(item['methods']),
                'actual_commit': fresh['actual']['commit'], 'origin': {**prior['origin'],
                'source': prior['source'], 'synthetic': prior['synthetic'], 'evidence_sha256': binding['prior_sha256'],
                'record_sha256': sha(canonical(record)), 'captures': record['captures'], 'original_wall_seconds': wall}})
        except (Refusal, TypeError, KeyError):
            continue
    admitted = {x['id'] for x in result['reused']}
    result['pending_execute'] = [x for x in required if x not in admitted]
    result['accepted_control_coverage'] = sum(x['accepted_tests'] for x in result['reused'])
    result['reason'] = 'prior evidence admitted; pending commands must execute' if admitted else 'full execution fallback'
    return result


def consume(decision_raw, expected_decision_sha256, binding, fresh_raw):
    """Validate an externally authenticated decision for this selected publication.

    The caller must authenticate BOTH the current binding and decision digest;
    neither value may come from an untrusted artifact's self-assertion.
    This only returns a plan. It does not mark pending execution as passed.
    """
    fresh, required = fresh_facts(binding, fresh_raw)
    value = bound(decision_raw, expected_decision_sha256)
    keys(value, ('schema', 'publication_authorized', 'repository', 'required_ids', 'fresh_sha256', 'policy_sha256',
                 'verifier_sha256', 'publisher_binding_sha256', 'actual_commit', 'actual_tree', 'executed_count', 'executed_tests',
                 'reused', 'pending_execute', 'accepted_control_coverage', 'reason'))
    need(value['schema'] == 'source-test-reuse-decision/v1' and value['publication_authorized'] is False,
         'decision cannot authorize publication')
    for field, expected in [('repository', fresh['repository']), ('required_ids', list(required)),
        ('actual_commit', fresh['actual']['commit']), ('actual_tree', fresh['actual']['tree']),
        ('fresh_sha256', binding['fresh_sha256']), ('policy_sha256', binding['policy_sha256']),
        ('verifier_sha256', binding['verifier_sha256']), ('publisher_binding_sha256', sha(canonical(binding)))]:
        need(value[field] == expected, 'stale decision context: ' + field)
    need(type(value['executed_count']) is int and value['executed_count'] == 0
         and type(value['executed_tests']) is int and value['executed_tests'] == 0, 'reused evidence is not fresh execution')
    need(type(value['reused']) is list and type(value['pending_execute']) is list, 'coverage lists required')
    reused = []
    total = 0
    for row in value['reused']:
        keys(row, ('id', 'execution_kind', 'label', 'eligibility_class', 'accepted_tests', 'actual_commit', 'origin'))
        identifier(row['id'])
        need(row['execution_kind'] == 'reused' and row['label'] == 'REUSED_PRIOR_SOURCE_CONTROL_PASS', 'incorrect reuse label')
        need(row['eligibility_class'] in CLASSES and row['actual_commit'] == fresh['actual']['commit'], 'incorrect reused context')
        need(type(row['accepted_tests']) is int and 0 < row['accepted_tests'] <= 10000, 'integer accepted test coverage required')
        reused.append(row['id']); total += row['accepted_tests']
    pending = value['pending_execute']
    need(all(type(x) is str for x in pending), 'pending IDs required')
    need(len(set(reused)) == len(reused) and len(set(pending)) == len(pending)
         and not set(reused) & set(pending) and set(reused) | set(pending) == set(required), 'exact disjoint obligations required')
    need(type(value['accepted_control_coverage']) is int and value['accepted_control_coverage'] == total, 'accepted coverage mismatch')
    return value


def read_regular(path):
    with os.fdopen(os.open(path, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW), 'rb') as stream:
        before = os.fstat(stream.fileno())
        need(stat.S_ISREG(before.st_mode) and 0 < before.st_size <= LIMIT, 'bounded regular input required')
        data = stream.read(LIMIT + 1)
        after = os.fstat(stream.fileno())
        need((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
             (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns), 'input changed during read')
    need(len(data) == before.st_size, 'input size changed')
    return data


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('binding', 'fresh', 'policy', 'prior'):
        parser.add_argument('--' + name, required=True, type=Path)
    parser.add_argument('--binding-sha256', required=True, help='digest from independently authenticated publisher, NOT artifact self-assertion')
    args = parser.parse_args(argv)
    try:
        binding = bound(read_regular(args.binding), args.binding_sha256)
        need(type(binding) is dict, 'publisher binding object required')
        need(sha(read_regular(Path(__file__))) == binding.get('verifier_sha256'), 'selected verifier source mismatch')
        fresh = read_regular(args.fresh)
        try:
            policy, prior = read_regular(args.policy), read_regular(args.prior)
        except (OSError, Refusal):
            policy, prior = b'', b''
        decision = plan(binding, fresh, policy, prior)
    except (OSError, Refusal, TypeError, KeyError) as error:
        print(json.dumps({'schema': 'source-test-reuse-decision/v1', 'publication_authorized': False,
                          'hard_failure': str(error), 'executed_count': 0, 'reused': []}, sort_keys=True))
        return 2
    print(json.dumps(decision, sort_keys=True, allow_nan=False))
    return 0  # Decision generation only; never publication authorization.


if __name__ == '__main__':
    raise SystemExit(main())
