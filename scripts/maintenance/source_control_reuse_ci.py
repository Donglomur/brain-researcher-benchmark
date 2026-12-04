"""Automatic opt-in N032 HEAD producer / ACTUAL prior-PASS route.

Only the CLI installs production Git/HTTPS adapters. Injection is for generated
controls. Local two-parent structure is never called official merge authority.
External completed-job/source acceptance remains the publisher's responsibility.
"""
import argparse
import copy
import hashlib
import http.client
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import stat
import sys
import types

CID = 'NEURAL-032.command-04'
CAP = 1024 * 1024
OID = re.compile(r'[0-9a-f]{40}\Z')
DIGEST = re.compile(r'[0-9a-f]{64}\Z')
WORKFLOW = '.github/workflows/parallel-source-controls.yml'
MANIFEST = 'benchmarks/integrity/parallel-source-controls.v1.json'
LAUNCHER = 'scripts/maintenance/run_parallel_source_controls.py'


class Unavailable(ValueError):
    pass


class Contradiction(ValueError):
    pass


def require(value, code, fatal=False):
    if not value:
        raise (Contradiction if fatal else Unavailable)(code)


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def decode(raw):
    require(type(raw) is bytes and len(raw) <= CAP, 'json-cap')
    def pairs(items):
        out = {}
        for key, value in items:
            require(key not in out, 'duplicate-key'); out[key] = value
        return out
    return json.loads(raw, object_pairs_hook=pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(Unavailable('nonfinite-json')))


def read(path, cap=CAP):
    path = Path(path)
    require(path.is_file() and not path.is_symlink(), 'ordinary-file-required')
    before = path.stat(); require(before.st_size <= cap and before.st_nlink == 1, 'file-cap-or-alias')
    with path.open('rb') as stream: raw = stream.read(cap + 1)
    after = path.stat()
    require((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
            (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns)
            and len(raw) == before.st_size, 'changed-file')
    return raw


def relative(value):
    path = PurePosixPath(value)
    require(type(value) is str and not path.is_absolute() and str(path) == value
            and all(p not in ('', '.', '..') for p in path.parts), 'relative-path')
    return value


def save(directory, name, value):
    raw = canonical(value); path = directory / name
    require(len(raw) <= CAP, 'receipt-cap')
    with path.open('xb') as stream: stream.write(raw)
    return {'path': str(path), 'sha256': sha(raw)}


def module(root, pin, name):
    path = root / relative(pin['path']); raw = read(path)
    require(len(raw) == pin['bytes'] and sha(raw) == pin['sha256'], 'module-pin')
    result = types.ModuleType(name); result.__file__ = str(path)
    exec(compile(raw, str(path), 'exec'), result.__dict__)
    return result


class LocalGit:
    """Read-only bounded commands; no fetch, refs, index or configuration writes."""
    def __init__(self, root):
        self.root = root; self.calls = 0

    def run(self, argv):
        self.calls += 1; require(self.calls <= 64, 'git-call-cap')
        env = {'PATH': '/usr/bin:/bin', 'LANG': 'C', 'LC_ALL': 'C',
               'GIT_CONFIG_NOSYSTEM': '1', 'GIT_CONFIG_GLOBAL': '/dev/null',
               'GIT_TERMINAL_PROMPT': '0', 'GIT_NO_REPLACE_OBJECTS': '1', 'GIT_NO_LAZY_FETCH': '1', 'GIT_ALLOW_PROTOCOL': ''}
        result = subprocess.run(['git', '--no-replace-objects', '--no-optional-locks', '-c', 'protocol.allow=never',
                                 '-c', 'core.fsmonitor=false', *argv], cwd=self.root,
                                env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=10)
        require(result.returncode == 0 and len(result.stdout) <= CAP
                and len(result.stderr) <= 16384, 'git-read-unavailable')
        return result.stdout

    def head(self):
        value = self.run(['rev-parse', '--verify', 'HEAD']).decode().strip()
        require(OID.fullmatch(value), 'head-oid'); return value

    def commit(self, oid):
        require(OID.fullmatch(oid), 'commit-oid')
        raw = self.run(['cat-file', 'commit', oid])
        require(hashlib.sha1(b'commit ' + str(len(raw)).encode() + b'\0' + raw).hexdigest() == oid,
                'commit-object-digest', True)
        header = raw.split(b'\n\n', 1)[0].decode()
        trees = [x[5:] for x in header.splitlines() if x.startswith('tree ')]
        parents = [x[7:] for x in header.splitlines() if x.startswith('parent ')]
        require(len(trees) == 1 and OID.fullmatch(trees[0]) and all(OID.fullmatch(x) for x in parents),
                'commit-shape', True)
        return {'commit': oid, 'tree': trees[0], 'parents': parents, 'raw_sha256': sha(raw)}

    def blob(self, tree, path):
        require(OID.fullmatch(tree), 'tree-oid'); relative(path)
        spec = tree + ':' + path
        oid = self.run(['rev-parse', '--verify', spec]).decode().strip()
        require(OID.fullmatch(oid), 'blob-oid')
        raw = self.run(['cat-file', 'blob', oid])
        require(hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest() == oid,
                'blob-object-digest', True)
        return raw, oid

    def changes(self, base, actual):
        require(OID.fullmatch(base) and OID.fullmatch(actual), 'diff-oids')
        raw = self.run(['diff-tree', '--no-commit-id', '--raw', '--no-abbrev', '--no-renames', '-r', '-z', base, actual])
        parts = raw.split(b'\0'); require(parts[-1] == b'', 'diff-framing')
        parts.pop(); require(len(parts) % 2 == 0, 'diff-members')
        rows = []
        for index in range(0, len(parts), 2):
            header = parts[index].decode(); path = parts[index + 1].decode('utf-8')
            require(re.fullmatch(r':[0-7]{6} [0-7]{6} [0-9a-f]{40} [0-9a-f]{40} [AMDCTUXB]', header), 'diff-header')
            relative(path); rows.append({'path': path, 'raw_header': header})
        require(len(rows) <= 20000 and len({r['path'] for r in rows}) == len(rows), 'diff-roster')
        return {'base': base, 'actual': actual, 'paths': rows, 'raw_sha256': sha(raw)}


def official_merge(transport, repository, actual, base, source, branch):
    """Two authenticated read-only API joins; PR.base.sha is deliberately unused."""
    prefix = '/repos/' + repository
    candidates = transport.json(prefix + '/commits/' + actual + '/pulls?per_page=100')
    require(type(candidates) is list and len(candidates) < 100, 'associated-pr-ambiguity')
    matches = [r for r in candidates if type(r) is dict and r.get('merge_commit_sha') == actual]
    require(len(matches) == 1 and type(matches[0].get('number')) is int and matches[0]['number'] > 0,
            'associated-pr-ambiguity')
    number = matches[0]['number']; pr = transport.json(prefix + '/pulls/' + str(number))
    require(pr.get('number') == number and pr.get('merged') is True and pr.get('state') == 'closed'
            and pr.get('merge_commit_sha') == actual
            and pr.get('head', {}).get('sha') == source
            and pr.get('head', {}).get('repo', {}).get('full_name') == repository
            and pr.get('base', {}).get('ref') == branch
            and pr.get('base', {}).get('repo', {}).get('full_name') == repository, 'official-merge-join')
    return {'schema': 'official-normal-merge-join/v1', 'repository': repository,
            'pull_request': number, 'actual': actual, 'immutable_parent_base': base,
            'immutable_parent_source': source, 'target_branch': branch,
            'merged': True, 'source': 'GitHub REST authenticated associated-PR plus exact-PR reads',
            'mutable_pr_base_sha_used_as_parent_proof': False}


def checked_sources(root, git, tree, pins):
    rows = []
    for pin in pins:
        path = relative(pin['path']); local = read(root / path)
        mode = '100755' if stat.S_IMODE((root / path).stat().st_mode) & 0o111 else '100644'
        require(mode == pin.get('mode', '100644'), 'reviewed-source-mode')
        require(len(local) == pin['bytes'] and sha(local) == pin['sha256'], 'reviewed-source-pin')
        raw, blob = git.blob(tree, path)
        require(raw == local, 'checkout-source-differs-from-tree', True)
        rows.append({'path': path, 'mode': mode, 'bytes': len(raw), 'sha256': sha(raw), 'blob': blob})
    return rows


def measured_template(config, live, environment):
    template = copy.deepcopy(config['template']); runtime = live.collect_runtime()
    keys = ('implementation', 'python', 'architecture', 'image_os', 'image_version')
    require(runtime['implementation'] == 'cpython' and runtime['python'] == '3.11.18'
            and runtime['architecture'] == 'x64' and runtime['image_os'] == 'ubuntu24'
            and type(runtime['image_version']) is str and bool(runtime['image_version']), 'runtime-profile-unavailable')
    template['runtime'] = {k: runtime[k] for k in keys}
    native = {k: v for k, v in environment.items()
              if (k.startswith(('LD_', 'DYLD_')) or k in ('LIBPATH', 'SHLIB_PATH')) and v}
    expected = str(Path(sys.executable).resolve().parent.parent / 'lib')
    require(native in ({}, {'LD_LIBRARY_PATH': expected}), 'native-loader-profile-unavailable')
    template['import_recipe']['native_loader_environment'] = native
    return template


def prepare(root, work, config, git, transport_factory, environment, launcher, live, delivery):
    """Derive invocation from trusted source config + fresh facts; never caller booleans."""
    event = environment.get('GITHUB_EVENT_NAME'); repository = environment.get('GITHUB_REPOSITORY')
    require(repository == config['repository'] and event in ('pull_request', 'push'), 'event-profile-unavailable')
    require(environment.get('PARALLEL_CONTROL_GROUP') == 'stdlib-b'
            and environment.get('PARALLEL_CONTROL_SHARD') == '0'
            and environment.get('PARALLEL_CONTROL_SHARDS') == '2', 'owner-profile-unavailable')
    checkout = git.head(); require(checkout == environment.get('GITHUB_SHA'), 'checkout-context-mismatch', event == 'push')
    commit = git.commit(checkout); require(len(commit['parents']) == 2, 'two-parent-merge-required')
    base, source = commit['parents']; tree = commit['tree']
    require(base != source and checkout not in (base, source), 'distinct-commit-identities', True)
    event_raw = read(Path(environment['GITHUB_EVENT_PATH'])); payload = decode(event_raw)
    require(payload.get('repository', {}).get('full_name') == repository, 'event-repository-mismatch', True)
    if event == 'pull_request':
        pr = payload['pull_request']
        require(pr['base']['ref'] == config['branch']
                and pr['head']['repo']['full_name'] == repository
                and pr['base']['repo']['full_name'] == repository, 'head-profile-ineligible')
        require(pr['base']['sha'] == base and pr['head']['sha'] == source,
                'head-parent-mismatch')
    else:
        require(environment.get('GITHUB_REF') == 'refs/heads/' + config['branch']
                and payload.get('after') == checkout and payload.get('deleted') is False,
                'actual-event-mismatch', True)
    template = measured_template(config, live, environment)
    source_rows = checked_sources(root, git, tree, template['closure'])
    implementation_rows = checked_sources(root, git, tree, list(config['modules'].values()))
    profile_raw = read(root / relative(config['profile_path']))
    profile_tree, profile_blob = git.blob(tree, config['profile_path'])
    require(profile_raw == canonical(config) and profile_raw == profile_tree, 'profile-tree-mismatch', True)
    implementation_rows.append({'path': config['profile_path'], 'bytes': len(profile_raw),
                                'sha256': sha(profile_raw), 'blob': profile_blob})
    workflow_raw, workflow_blob = git.blob(tree, WORKFLOW)
    require(read(root / WORKFLOW) == workflow_raw, 'workflow-worktree-mismatch', True)
    manifest_raw, manifest_blob = git.blob(tree, MANIFEST)
    require(read(root / MANIFEST) == manifest_raw, 'manifest-worktree-mismatch', True)
    document = decode(manifest_raw); _, group_rows = launcher.validate_document(document, 'stdlib-b')
    rows = launcher.shard_commands(group_rows, 0, 2)
    require(sum(r['id'] == CID for r in rows) == 1, 'candidate-not-selected')
    ids = [r['id'] for r in rows]; tests = {r['id']: r['expected_tests'] for r in rows}
    require(tests[CID] == 85, 'candidate-count-changed')
    changes = git.changes(base, checkout)
    receipts = {'commit': commit, 'changes': changes, 'source': source_rows + implementation_rows,
                'workflow': {'path': WORKFLOW, 'blob': workflow_blob, 'sha256': sha(workflow_raw)},
                'manifest': {'blob': manifest_blob, 'sha256': sha(manifest_raw)}, 'event_sha256': sha(event_raw)}
    prior = None; origin = None; conclusion = None
    if event == 'pull_request':
        context = {'repository': repository, 'base': base, 'source': source,
                   'synthetic': checkout, 'tree': tree}; mode = 'head'
    else:
        official = official_merge(transport_factory(), repository, checkout, base, source, config['branch'])
        selection = {'repository': repository, 'base': base, 'source': source, 'tree': tree,
                     'workflow': WORKFLOW, 'workflow_blob': workflow_blob,
                     'producer_sha256': config['modules']['launcher']['sha256'],
                     'job_name': 'Generated controls (stdlib-b, shard 0/2)',
                     'artifact_prefix': 'parallel-source-stdlib-b-0'}
        delivered = delivery.deliver(selection, transport_factory(), live.bind_head_witness, live.exact_pass_methods)
        require(delivered.get('status') == 'delivered-head-only-pass', 'prior-head-delivery-unavailable')
        donor = delivered['prior']; synthetic = donor['synthetic']
        require(len({checkout, source, synthetic}) == 3 and donor['base'] == base
                and donor['source'] == source and donor['tree'] == tree, 'donor-context-mismatch', True)
        # Delivery authenticated S through the official Git commit endpoint, its
        # ordered parents and T. S need not exist in the ACTUAL checkout object DB.
        context = {'schema': 'fresh-actual-source-context/v1', 'repository': repository,
                   'base': base, 'source': source,
                   'synthetic': {'commit': synthetic, 'tree': tree, 'parents': [base, source],
                                 'event': 'pull_request', 'merge_kind': 'normal'},
                   'actual': {'commit': checkout, 'tree': tree, 'parents': [base, source],
                              'event': 'push', 'merge_kind': 'normal'},
                   'checks': {k: True for k in ('commit', 'parents', 'tree', 'changed_paths', 'source_integrity', 'workflow_integrity')},
                   'changed_paths_digest': sha(canonical(changes)),
                   'source_integrity_digest': sha(canonical(receipts['source'])),
                   'workflow_integrity_digest': sha(canonical(receipts['workflow']))}
        receipts['official_normal_merge'] = official
        receipts['synthetic_identity_authority'] = delivered['authority']
        receipts['changed_path_equivalence'] = 'Same authenticated B and tree T determine the same B-to-tree change set; no independent S diff execution is claimed.'
        prior = save(work, 'prior.json', donor); save(work, 'head-authority.json', delivered['authority'])
        origin = donor['origin']; conclusion = 'success'; mode = 'actual'
    capability = {'schema': 'source-control-coverage-consumer/v2',
                  'implementation_sha256': config['modules']['live']['sha256'],
                  'context_sha256': sha(canonical(context)), 'manifest_sha256': sha(manifest_raw),
                  'required_ids': ids, 'required_tests': tests}
    invocation = {'schema': 'source-control-reuse-invocation/v1', 'mode': mode,
                  'template': template, 'context': context, 'prior': prior,
                  'expected_origin': origin, 'head_conclusion': conclusion, 'coverage_consumer': capability}
    descriptor = save(work, 'invocation.json', invocation)
    expected = {'required_ids': ids, 'required_tests': tests, 'manifest_sha256': sha(manifest_raw),
                'actual_commit': checkout if mode == 'actual' else None,
                'current_binding_sha256': descriptor['sha256']}
    save(work, 'expected-coverage.json', expected); save(work, 'fresh-inputs.json', receipts)
    save(work, 'ordered-rows.json', rows)
    return {'mode': mode, 'invocation': descriptor, 'expected': expected,
            'manifest_sha256': sha(manifest_raw), 'required_ids': ids}


def phase_identity(environment):
    names = ('GITHUB_REPOSITORY', 'GITHUB_SHA', 'GITHUB_EVENT_NAME', 'GITHUB_RUN_ID', 'GITHUB_RUN_ATTEMPT')
    require(all(type(environment.get(k)) is str and environment[k] for k in names), 'phase-identity-unavailable')
    return {k: environment[k] for k in names}


def prepare_route(root, work, config, config_sha256, environment, *, git=None,
                  transport_factory=None, loaded=None):
    """Credential-bearing metadata step. Never starts any benchmark child."""
    root = Path(root).resolve(); work = Path(work)
    require(not work.exists() and not work.is_symlink() and not work.resolve().is_relative_to(root), 'fresh-private-work')
    work.mkdir(mode=0o700, parents=False)
    stamp = phase_identity(environment)
    try:
        git = LocalGit(root) if git is None else git
        if environment.get('GITHUB_EVENT_NAME') == 'push':
            require(git.head() == environment.get('GITHUB_SHA'), 'actual-checkout-mismatch', True)
        require(config.get('enabled') is True and config.get('schema') == 'n032-ci-reuse-driver/v1', 'profile-disabled')
        if loaded is None:
            launcher = module(root, config['modules']['launcher'], 'reuse_ci_launcher')
            live = module(root, config['modules']['live'], 'reuse_ci_live')
            live.AUTHENTICATED_SOURCE_SHA256 = config['modules']['live']['sha256']
            delivery = module(root, config['modules']['delivery'], 'reuse_ci_delivery')
            consumer = config['external_consumer']
            require(consumer.get('schema') == 'n032-external-owner-consumer-recipe/v1'
                    and consumer.get('coverage_schema') == 'source-control-coverage/v2'
                    and DIGEST.fullmatch(consumer.get('implementation_sha256', ''))
                    and consumer.get('publisher_selection_required') is True, 'v2-consumer-unavailable')
        else:
            launcher, live, delivery = loaded
        git = LocalGit(root) if git is None else git
        transport_factory = (lambda: delivery.GitHubTransport()) if transport_factory is None else transport_factory
        route = prepare(root, work, config, git, transport_factory, environment, launcher, live, delivery)
    except Contradiction:
        save(work, 'driver-decision.json', {'status': 'failed-current-integrity', 'execution_kind': 'none'})
        raise
    except (Unavailable, OSError, ValueError, KeyError, TypeError, AttributeError, UnicodeError,
            RecursionError, http.client.HTTPException, subprocess.SubprocessError):
        route = {'mode': 'original', 'reason': 'optional-reuse-input-unavailable'}
    route.update({'schema': 'n032-ci-route/v1', 'phase_identity': stamp, 'config_sha256': config_sha256,
                  'root': str(root), 'work': str(work)})
    descriptor = save(work, 'driver-decision.json', route)
    return route, descriptor


def legacy_pass(report, expected):
    require(report.get('scope') == 'generated_software_controls_only'
            and report.get('scientific_qualification') is False and report.get('status') == 'passed'
            and report.get('failed') == [] and report.get('manifest', {}).get('sha256') == expected['manifest_sha256']
            and report.get('shard', {}).get('assigned_ids') == expected['required_ids'], 'original-result-envelope')
    rows = report.get('completed'); require(type(rows) is list and [r['id'] for r in rows] == expected['required_ids']
            and report.get('attempted') == len(rows), 'original-completion-roster')
    require(all(type(r['tests']) is int and r['tests'] == expected['required_tests'][r['id']]
                and r['skips'] == 0 for r in rows), 'original-counts')
    return sum(r['tests'] for r in rows)


def execute_route(root, output, fixtures, config, config_sha256, route_path, route_sha256,
                  environment, *, git=None, run_original=None, live=None):
    """Credential-free execution step. Authenticates prior-step outputs explicitly."""
    root = Path(root).resolve(); output = Path(output); raw = read(route_path)
    require(DIGEST.fullmatch(route_sha256) and sha(raw) == route_sha256, 'cross-step-route-pin', True)
    route = decode(raw)
    require(route.get('schema') == 'n032-ci-route/v1' and route.get('root') == str(root)
            and route.get('phase_identity') == phase_identity(environment)
            and route.get('config_sha256') == config_sha256
            and route.get('mode') in ('head', 'actual', 'original'), 'cross-step-context', True)
    work = Path(route['work']); require(Path(route_path) == work / 'driver-decision.json', 'route-location', True)
    if route['mode'] != 'original':
        git = LocalGit(root) if git is None else git
        require(git.head() == environment['GITHUB_SHA'], 'execute-checkout-changed', True)
        # A commit identity alone does not authenticate mutable worktree files.
        for pin in config['modules'].values():
            source = read(root / relative(pin['path']))
            require(len(source) == pin['bytes'] and sha(source) == pin['sha256'],
                    'execute-implementation-changed', True)
    acquisition_path = Path(fixtures) / 'acquisition-receipt.json'
    acquisition_raw = None
    if route['mode'] == 'actual':
        try:
            candidate = read(acquisition_path, 512 * 1024)
            acquisition = decode(candidate)
            if (acquisition.get('schema') == 'source-fixture-acquisition/v1'
                    and acquisition.get('group') == 'stdlib-b'
                    and acquisition.get('status') == 'succeeded'
                    and acquisition.get('scientific_qualification') is False):
                acquisition_raw = candidate
        except (Unavailable, OSError, ValueError, TypeError, AttributeError, UnicodeError):
            pass  # This optional capture cannot authorize mixed completion below.
    child_environment = dict(environment)
    for key in ('GITHUB_TOKEN', 'GH_TOKEN'):
        child_environment.pop(key, None)
    require('GITHUB_TOKEN' not in child_environment and 'GH_TOKEN' not in child_environment, 'credential-isolation', True)
    argv = [sys.executable, '-I', '-B', str(root / LAUNCHER), '--root', str(root),
            '--manifest', str(root / MANIFEST), '--group', 'stdlib-b', '--shard-index', '0',
            '--shard-count', '2', '--fixtures', str(fixtures), '--output', str(output)]
    if route['mode'] != 'original':
        inv = route['invocation']; require(sha(read(inv['path'])) == inv['sha256'], 'cross-step-invocation-pin', True)
        argv += ['--source-reuse-inputs', inv['path'], '--source-reuse-sha256', inv['sha256']]
    if run_original is None:
        code = subprocess.run(['timeout', '--signal=TERM', '--kill-after=5s', '1200s', *argv],
                              cwd=root, env=child_environment, timeout=1210).returncode
    else:
        code = run_original(argv, root, child_environment)
    require(type(code) is int and code == 0, 'original-controls-failed', True)
    if route['mode'] != 'original':
        result_raw = read(output / 'results.json'); report = decode(result_raw)
        acquisition_custody = None
        mixed = (route['mode'] == 'actual' and report.get('schema') == 'source-control-coverage/v2'
                 and bool(report.get('reused')))
        if mixed:
            require(acquisition_raw is not None, 'mixed-acquisition-receipt-unavailable', True)
            require(read(acquisition_path, 512 * 1024) == acquisition_raw,
                    'acquisition-receipt-changed', True)
            acquisition_copy = output / 'acquisition-receipt.json'
            with acquisition_copy.open('xb') as stream: stream.write(acquisition_raw)
            acquisition_custody = {
                'original': {'path': str(acquisition_path), 'bytes': len(acquisition_raw), 'sha256': sha(acquisition_raw)},
                'copy': {'path': str(acquisition_copy), 'name': 'acquisition-receipt.json',
                         'bytes': len(acquisition_raw), 'sha256': sha(acquisition_raw)}}
        if report.get('schema') != 'source-control-coverage/v2':
            executed = legacy_pass(report, route['expected'])
            summary = {'executed_tests': executed, 'reused_tests': 0, 'legacy_original_complete': True}
        else:
            if live is None:
                live = module(root, config['modules']['live'], 'reuse_ci_live_consumer')
            coverage_raw = read(output / 'source-reuse-coverage.json')
            require(coverage_raw == result_raw, 'mixed-results-sidecar-mismatch', True)
            accepted = live.consume_coverage(coverage_raw, sha(coverage_raw), route['expected'])
            summary = {'executed_tests': accepted['executed_tests'], 'reused_tests': accepted['reused_tests'],
                       'legacy_original_complete': False}
        save(work, 'local-coverage-acceptance.json', {'schema': 'local-source-coverage-acceptance/v1',
             'report_sha256': sha(result_raw), **summary, 'official_owner_completed': False,
             'external_owner_consumer_required': True})
        # Inventory only: complete current logs still need external original-byte
        # custody and the official completed-owner/source acceptance join.
        required = ['results.json']
        if (output / 'source-reuse-coverage.json').is_file():
            required.append('source-reuse-coverage.json')
        if report.get('schema') == 'source-control-coverage/v2':
            required += [r['id'] + '.log' for r in report['completed']]
        else:
            required += [r['id'] + '.log' for r in report['completed']]
        save(work, 'publisher-handoff.json', {'schema': 'source-reuse-publisher-handoff/v1',
             'current_binding_sha256': route['invocation']['sha256'],
             'current_output_members': required, 'fixture_receipt': str(Path(fixtures) / 'acquisition-receipt.json'),
             'invocation': route['invocation'], 'expected_coverage': route['expected'],
             'prior': decode(read(route['invocation']['path']))['prior'],
             'official_completed_owner_acceptance': 'required-external-not-created-here',
             'external_consumer_recipe': config['external_consumer'],
             'acquisition_custody': acquisition_custody})
        if mixed:
            export_evidence(work, output)
    return route


def export_evidence(work, output):
    """Copy exact bounded provenance bytes into the already uploaded output root."""
    names = ('invocation.json', 'prior.json', 'head-authority.json', 'ordered-rows.json',
             'expected-coverage.json', 'fresh-inputs.json', 'driver-decision.json',
             'local-coverage-acceptance.json', 'publisher-handoff.json')
    members = {}
    for name in names:
        source = work / name
        if not source.exists():
            require(name in ('prior.json', 'head-authority.json'), 'missing-driver-evidence', True)
            continue
        raw = read(source); target = output / ('source-reuse-' + name)
        with target.open('xb') as stream: stream.write(raw)
        members[target.name] = {'bytes': len(raw), 'sha256': sha(raw)}
    save(output, 'source-reuse-members.json', {'schema': 'source-reuse-custody-members/v1',
         'members': members})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('phase', choices=('prepare', 'execute'))
    p.add_argument('--root', type=Path, required=True); p.add_argument('--output', type=Path)
    p.add_argument('--fixtures', type=Path); p.add_argument('--work', type=Path)
    p.add_argument('--config', type=Path, required=True); p.add_argument('--config-sha256', required=True)
    p.add_argument('--route', type=Path); p.add_argument('--route-sha256')
    args = p.parse_args()
    try:
        raw = read(args.config); require(DIGEST.fullmatch(args.config_sha256) and sha(raw) == args.config_sha256, 'config-pin')
        config = decode(raw)
        if args.phase == 'prepare':
            require(args.work is not None, 'work-required')
            route, descriptor = prepare_route(args.root, args.work, config, args.config_sha256, dict(os.environ))
            output = os.environ.get('GITHUB_OUTPUT')
            require(output and '\n' not in descriptor['path'] and '\r' not in descriptor['path'], 'safe-step-output')
            with open(output, 'a', encoding='utf-8') as stream:
                stream.write('route_path=' + descriptor['path'] + '\nroute_sha256=' + descriptor['sha256'] + '\n')
        else:
            require(args.output is not None and args.fixtures is not None and args.route is not None
                    and args.route_sha256 is not None, 'execution-arguments-required')
            execute_route(args.root, args.output, args.fixtures, config, args.config_sha256,
                          args.route, args.route_sha256, dict(os.environ))
        return 0
    except (Unavailable, Contradiction, OSError, ValueError, KeyError, TypeError, UnicodeError, subprocess.SubprocessError):
        print('source reuse CI route refused; no publication acceptance', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
