"""Opt-in N032 source-control evidence reuse. No transport or publisher authentication.

Expected invocation/custody hashes MUST come from an independently trusted caller.
An artifact's self-asserted hashes/booleans do not establish that authority.
"""
import argparse
import ast
import copy
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import stat
import sys
import types

CORE_SHA = 'b56594c653e8b14332e7eede3ea51d1930650ce65217732e5867d87e0b0d7c32'
_core_path = Path(__file__).with_name('source_control_reuse_core.py')
_core_bytes = _core_path.read_bytes()
if hashlib.sha256(_core_bytes).hexdigest() != CORE_SHA:
    raise ValueError('pinned source-control verifier differs')
C = types.ModuleType('source_control_reuse_core')
C.__file__ = str(_core_path)
exec(compile(_core_bytes, str(_core_path), 'exec'), C.__dict__)
CID = 'NEURAL-032.command-04'
COUNT = 85
AUTHENTICATED_SOURCE_SHA256 = None  # Set by the byte-authenticating launcher loader.


class IntegrationError(ValueError):
    """Authenticated actual integration facts contradict the required merge."""


def collect_runtime():
    return {'implementation': sys.implementation.name, 'python': platform.python_version(),
            'architecture': 'x64' if platform.machine().lower() in ('x86_64', 'amd64') else platform.machine(),
            'image_os': os.environ.get('ImageOS'), 'image_version': os.environ.get('ImageVersion'),
            'repository': os.environ.get('GITHUB_REPOSITORY'), 'checkout': os.environ.get('GITHUB_SHA'),
            'event': os.environ.get('GITHUB_EVENT_NAME'), 'run_id': os.environ.get('GITHUB_RUN_ID'),
            'attempt': os.environ.get('GITHUB_RUN_ATTEMPT')}


def authenticated(path, expected):
    C.need(C.digest(expected), 'caller-provided expected SHA256 required')
    return C.bound(C.read_regular(Path(path)), expected)


def identity(row):
    return {k: row[k] for k in ('path', 'mode', 'bytes', 'sha256')}


def source_bytes(root, row):
    name = row['path']; p = PurePosixPath(name)
    C.need(type(name) is str and not p.is_absolute() and str(p) == name
           and all(x not in ('', '.', '..') for x in p.parts), 'normalized source path required')
    path = root.joinpath(*p.parts)
    for parent in (path, *path.parents):
        if parent == root.parent:
            break
        C.need(not parent.is_symlink(), 'source path symlink')
    with path.open('rb') as stream:
        before = os.fstat(stream.fileno())
        C.need(stat.S_ISREG(before.st_mode) and before.st_nlink == 1
               and type(row['bytes']) is int and 0 <= row['bytes'] <= 1024 * 1024
               and before.st_size == row['bytes'], 'bounded regular source required')
        body = stream.read(row['bytes'] + 1)
        after = os.fstat(stream.fileno())
    C.need((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
           (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns), 'source changed during collection')
    mode = '100755' if before.st_mode & 0o111 else '100644'
    C.need(mode == row['mode'] and len(body) == row['bytes'] and C.sha(body) == row['sha256'], 'source body/mode changed')
    return body


def discovered_methods(root, template, bodies):
    start = root / template['discovery_root']
    C.need(start.is_dir() and not start.is_symlink(), 'discovery directory required')
    # Discovery inserts this exact root on sys.path. -B prevents cache writes,
    # not cache reads, so unknown providers (including bytecode) refuse reuse.
    for name in bodies:
        C.need((root / name).is_relative_to(start), 'closure outside reviewed import root')
    pending = [start]; inventory = []; visited = 0
    while pending:
        directory = pending.pop()
        with os.scandir(directory) as entries:
            for entry in entries:
                visited += 1; C.need(visited <= 128, 'bounded import-provider inventory')
                C.need(not entry.is_symlink(), 'import-provider symlink')
                path = Path(entry.path); rel = path.relative_to(root).as_posix()
                if entry.is_dir(follow_symlinks=False):
                    pending.append(path)
                else:
                    C.need(entry.is_file(follow_symlinks=False), 'nonregular import provider')
                    suffix = path.suffix.lower()
                    C.need(suffix not in ('.pyc', '.pyo', '.so', '.pyd', '.dylib'), 'unreviewed bytecode/native provider')
                    if suffix == '.py':
                        C.need(rel in bodies, 'unreviewed Python import provider')
                        inventory.append(rel)
    C.need(set(inventory) == set(bodies), 'complete local import inventory required')
    stack = [(start, '')]; found = []; visited = 0
    while stack:
        directory, module_prefix = stack.pop()
        names = sorted(directory.iterdir(), key=lambda p: p.name)
        visited += len(names)
        C.need(visited <= 128, 'bounded discovery required')
        for path in names:
            C.need(not path.is_symlink(), 'discovery symlink')
            if path.is_dir():
                if path.name == '__pycache__':
                    continue
                if (path / '__init__.py').is_file():
                    stack.append((path, module_prefix + path.name + '.'))
            elif path.name.startswith('test_') and path.suffix == '.py':
                rel = path.relative_to(root).as_posix()
                C.need(rel in bodies, 'unreviewed discovered test source')
                found.append((module_prefix + path.stem, rel))
    methods = []
    for module, rel in sorted(found):
        tree = ast.parse(bodies[rel], filename=rel)
        C.need(not any(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and n.name == 'load_tests'
                       for n in ast.walk(tree)), 'custom discovery unsupported')
        for cls in sorted((n for n in tree.body if isinstance(n, ast.ClassDef)), key=lambda n: n.name):
            C.need([ast.unparse(n) for n in cls.bases] == ['unittest.TestCase'] and not cls.decorator_list,
                   'unreviewed class loader')
            tests = sorted((n for n in cls.body if isinstance(n, ast.FunctionDef) and n.name.startswith('test')),
                           key=lambda n: n.name)
            C.need(all(not n.decorator_list for n in tests), 'unreviewed test decorator')
            methods.extend(module + '.' + cls.name + '.' + n.name for n in tests)
    C.need(methods == template['methods'], 'discovered methods changed')
    return methods


def exact_pass_methods(raw, expected):
    C.need(type(raw) is bytes and len(raw) <= 4 * 1024 * 1024, 'bounded original log')
    text = raw.decode('utf-8'); methods = []; phase = 0; counts = []; endings = []
    for line in text.splitlines():
        match = re.fullmatch(r'([A-Za-z_][A-Za-z0-9_]*) \(([A-Za-z_][A-Za-z0-9_.]*)\) \.\.\. ok', line)
        if match:
            C.need(phase == 0 and match[2].rsplit('.', 1)[-1] == match[1], 'method identity/order')
            methods.append(match[2])
        elif re.fullmatch(r'Ran [0-9]{1,5} tests? in [0-9.]+s', line):
            C.need(phase == 0, 'summary order'); counts.append(int(line.split()[1])); phase = 1
        elif line == 'OK':
            C.need(phase == 1, 'conclusion order'); endings.append(line); phase = 2
        else:
            C.need(not line.strip() or re.fullmatch('-+', line), 'nonpassing/unclassified transcript')
    C.need(methods == expected and counts == [len(expected)] and endings == ['OK'], 'incomplete original methods')
    return methods


def validate_coverage(report, *, final=True, expected=None):
    C.need(type(report) is dict and report.get('schema') == 'source-control-coverage/v2', 'versioned coverage required')
    C.need(report.get('scope') == 'generated_software_controls_only' and report.get('scientific_qualification') is False, 'software-control scope required')
    if expected is not None:
        C.keys(expected, ('required_ids', 'required_tests', 'manifest_sha256', 'actual_commit', 'current_binding_sha256'))
        C.need(expected['required_ids'] == report['required_ids'] and set(expected['required_tests']) == set(report['required_ids']) and expected['manifest_sha256'] == report['manifest']['sha256']
               and expected['actual_commit'] == report['actual_commit']
               and expected['current_binding_sha256'] == report['current_binding_sha256'], 'external coverage obligations differ')
    required = report['required_ids']; completed = report['completed']; reused = report['reused']; failed = report['failed']
    C.need(type(required) is list and required and len(set(required)) == len(required), 'unique obligations required')
    ids = [r['id'] for r in completed] + [r['id'] for r in reused] + [r['id'] for r in failed]
    C.need(len(ids) == len(set(ids)) and set(ids) <= set(required), 'disjoint selected coverage required')
    for row in completed:
        C.need(type(row['tests']) is int and row['tests'] > 0 and type(row['skips']) is int and row['skips'] == 0, 'fresh control count')
    if expected is not None:
        C.need(all(type(expected['required_tests'][r['id']]) is int and r['tests'] == expected['required_tests'][r['id']] for r in completed), 'fresh tests differ from trusted obligations')
    for row in reused:
        C.need(row['id'] == CID and row['execution_kind'] == 'reused'
               and row['label'] == 'REUSED_PRIOR_SOURCE_CONTROL_PASS'
               and type(row['accepted_tests']) is int and row['accepted_tests'] == COUNT
               and row['actual_commit'] == report['actual_commit'], 'typed reused count')
    if expected is not None:
        C.need(all(expected['required_tests'][r['id']] == r['accepted_tests'] for r in reused), 'reused tests differ from trusted obligations')
    values = {'attempted': len(completed) + len(failed), 'executed_tests': sum(r['tests'] for r in completed),
              'reused_tests': sum(r['accepted_tests'] for r in reused)}
    values['accepted_control_coverage'] = values['executed_tests'] + values['reused_tests']
    for name, expected in values.items():
        C.need(type(report[name]) is int and report[name] == expected, 'coverage count differs: ' + name)
    complete = not failed and set(ids) == set(required)
    expected = 'source_coverage_failed' if failed else ('source_coverage_passed' if complete else 'source_coverage_running')
    C.need(report['status'] == expected, 'coverage status differs')
    if final:
        C.need(complete, 'incomplete/failed coverage is not a PASS')
    return report


def consume_coverage(raw, expected_report_sha256, expected):
    """External caller authenticates BOTH this report digest and current binding.

    validate_coverage alone is structural validation for in-process custody; it
    cannot grant authenticity to untrusted reused labels or self-supplied hashes.
    """
    C.need(C.digest(expected.get('current_binding_sha256')), 'trusted current invocation binding required')
    report = C.bound(raw, expected_report_sha256)
    return validate_coverage(report, expected=expected)


def reject_context_contradictions(context):
    """Known false integration facts fail; absent/untyped facts fall back later."""
    C.need(type(context) is dict, 'current context unavailable')
    base = context.get('base'); source = context.get('source')
    typed_parents = C.digest(base, 40) and C.digest(source, 40)
    objects = []
    for kind, event in (('synthetic', 'pull_request'), ('actual', 'push')):
        obj = context.get(kind)
        if type(obj) is not dict:
            continue
        objects.append(obj)
        parents = obj.get('parents')
        if typed_parents and type(parents) is list and all(C.digest(x, 40) for x in parents) and parents != [base, source]:
            raise IntegrationError('authenticated ordered parents contradict normal merge')
        if type(obj.get('merge_kind')) is str and obj['merge_kind'] != 'normal':
            raise IntegrationError('authenticated merge route is not normal')
        if type(obj.get('event')) is str and obj['event'] != event:
            raise IntegrationError('authenticated event contradicts publication context')
    if len(objects) == 2:
        if all(C.digest(o.get('tree'), 40) for o in objects) and objects[0]['tree'] != objects[1]['tree']:
            raise IntegrationError('authenticated actual tree differs from synthetic tree')
        ids = [source] + [o.get('commit') for o in objects]
        if all(C.digest(x, 40) for x in ids) and len(set(ids)) != 3:
            raise IntegrationError('authenticated source/synthetic/actual identities overlap')
    checks = context.get('checks')
    if type(checks) is dict and any(checks.get(k) is False for k in C.CHECKS):
        raise IntegrationError('authenticated current integration check failed')


def check_current_ci_identity(context, mode, runtime):
    """Available ACTUAL contradictions precede optional eligibility fallbacks."""
    C.need(type(context) is dict and type(runtime) is dict, 'CI context unavailable')
    actual = context.get('actual')
    checkout = actual.get('commit') if mode == 'actual' and type(actual) is dict else context.get('synthetic')
    expected = {'repository': context.get('repository'), 'checkout': checkout,
                'event': 'push' if mode == 'actual' else 'pull_request'}
    mismatch = any(type(value) is str and runtime.get(key) is not None and runtime[key] != value
                   for key, value in expected.items())
    if mismatch and mode == 'actual':
        raise IntegrationError('current CI checkout/repository/event contradicts authenticated context')
    C.need(not mismatch, 'optional HEAD CI context unavailable')


class Session:
    """One serial launcher session. A valid actual context is checked before reuse."""
    def __init__(self, root, output, invocation_path, expected_invocation_sha256, *, producer_sha256,
                 runtime_reader=collect_runtime):
        self.root = Path(root).resolve(); self.output = Path(output)
        self.producer = producer_sha256; self.runtime_reader = runtime_reader
        self.invocation = None; self.reused = []; self.pre = {}; self.head_records = {}
        self.fallbacks = {}; self.seen = set(); self.finished = False; self.mode = None; self.invocation_sha256 = None
        try:
            invocation = authenticated(invocation_path, expected_invocation_sha256)
            C.keys(invocation, ('schema', 'mode', 'template', 'context', 'prior', 'expected_origin', 'head_conclusion', 'coverage_consumer'))
            C.need(invocation['schema'] == 'source-control-reuse-invocation/v1' and invocation['mode'] in ('head', 'actual'),
                   'supported invocation required')
            template = invocation['template']
            C.keys(template, ('candidate', 'closure', 'methods', 'discovery_root', 'runtime', 'import_recipe', 'context_recipe'))
            C.need(template['candidate'] == CID and type(template['closure']) is list and 0 < len(template['closure']) <= 32,
                   'bounded N032 policy required')
            C.roster(template['methods']); C.need(len(template['methods']) == COUNT, 'N03285 policy required')
            if invocation['mode'] == 'head':
                head = invocation['context']
                C.keys(head, ('repository', 'base', 'source', 'synthetic', 'tree'))
                C.need(type(head['repository']) is str and bool(head['repository'])
                       and all(C.digest(head[k], 40) for k in ('base', 'source', 'synthetic', 'tree'))
                       and head['source'] != head['synthetic'], 'flat authenticated HEAD witness context required')
            C.need(C.digest(producer_sha256), 'producer source identity required')
            self.invocation = invocation; self.mode = invocation['mode']; self.invocation_sha256 = expected_invocation_sha256
        except (OSError, ValueError, TypeError, KeyError):
            self.fallbacks[CID] = 'missing or unauthenticated opt-in inputs'

    def configure(self, manifest_identity, shard, selected_rows):
        self.manifest = copy.deepcopy(manifest_identity); self.shard = copy.deepcopy(shard)
        self.rows = {r['id']: copy.deepcopy(r) for r in selected_rows}
        C.need(len(self.rows) == len(selected_rows) and list(self.rows) == shard['assigned_ids'], 'exact serial obligations')
        if self.invocation and self.mode == 'actual':
            try:
                fresh = copy.deepcopy(self.invocation['context'])
                reject_context_contradictions(fresh)
                check_current_ci_identity(fresh, 'actual', self.runtime_reader())
                fresh['required'] = [{'id': CID, 'contract': {k: None for k in C.DIGESTS}}]
                binding = self._binding(fresh, b'', b'')
                C.fresh_facts(binding, C.canonical(fresh))
            except IntegrationError:
                raise
            except (OSError, ValueError, TypeError, KeyError) as error:
                # Unavailable optional metadata is not proof of a false merge.
                self.fallbacks[CID] = 'current context unavailable: ' + str(error)
                self.invocation = None; self.mode = None

        if self.invocation:
            try:
                consumer = self.invocation['coverage_consumer']
                C.keys(consumer, ('schema', 'implementation_sha256', 'context_sha256', 'manifest_sha256', 'required_ids', 'required_tests'))
                C.need(consumer['schema'] == 'source-control-coverage-consumer/v2'
                       and C.digest(AUTHENTICATED_SOURCE_SHA256)
                       and consumer['implementation_sha256'] == AUTHENTICATED_SOURCE_SHA256
                       and consumer['context_sha256'] == C.sha(C.canonical(self.invocation['context']))
                       and consumer['manifest_sha256'] == self.manifest['sha256']
                       and type(consumer['required_tests']) is dict
                       and consumer['required_ids'] == list(self.rows)
                       and set(consumer['required_tests']) == set(self.rows)
                       and all(type(consumer['required_tests'][k]) is int
                               and consumer['required_tests'][k] == row['expected_tests'] for k,row in self.rows.items()),
                       'unsupported or differently bound coverage consumer')
            except (OSError, ValueError, TypeError, KeyError) as error:
                self.fallbacks[CID] = 'v2 coverage consumer unavailable: ' + str(error)
                self.invocation = None; self.mode = None

    def _binding(self, fresh, policy_raw, prior_raw):
        return {'schema': 'publisher-reuse-binding/v1', 'fresh_sha256': C.sha(C.canonical(fresh)),
                'policy_sha256': C.sha(policy_raw), 'prior_sha256': C.sha(prior_raw),
                'expected_origin': self.invocation['expected_origin'], 'publication': {
                    'repository': fresh['repository'], 'actual_commit': fresh['actual']['commit'], 'required_ids': [CID]},
                'verifier_sha256': CORE_SHA, 'selected_head_conclusion': self.invocation['head_conclusion']}

    def _metadata(self, row, argv, cwd, environment):
        t = self.invocation['template']; context = self.invocation['context']; runtime = self.runtime_reader()
        check_current_ci_identity(context, self.mode, runtime)
        C.need(row == self.rows[CID] and row['expected_tests'] == COUNT and row['expected_skips'] == 0
               and row.get('fixtures', []) == [] and row.get('environment', {}) == {}, 'selected N032 command changed')
        C.need(argv[1:5] == ['-u', '-I', '-S', '-B'] and Path(cwd).resolve() == self.root, 'isolated root command required')
        for key in ('implementation', 'python', 'architecture', 'image_os', 'image_version'):
            C.need(runtime.get(key) is not None and runtime[key] == t['runtime'][key], 'runtime unknown/changed: ' + key)
        C.keys(t['runtime'], ('implementation', 'python', 'architecture', 'image_os', 'image_version'))
        C.need(all(runtime.get(k) is not None for k in ('repository', 'checkout', 'event', 'run_id', 'attempt')), 'current CI identity unavailable')
        C.need(type(t['import_recipe']) is dict and type(t['import_recipe'].get('native_loader_environment')) is dict,
               'reviewed native-loader environment required')
        native = {k: v for k, v in environment.items()
                  if (k.startswith(('LD_', 'DYLD_')) or k in ('LIBPATH', 'SHLIB_PATH')) and v}
        C.need(all(type(k) is str and type(v) is str for k, v in native.items())
               and set(native) <= {'LD_LIBRARY_PATH'}
               and set(t['import_recipe']['native_loader_environment']) <= {'LD_LIBRARY_PATH'}
               and native == t['import_recipe']['native_loader_environment'], 'native-loader environment unknown/changed')
        bodies = {}; closure = []
        for pin in t['closure']:
            C.need(pin['path'] not in bodies, 'duplicate closure source'); bodies[pin['path']] = source_bytes(self.root, pin); closure.append(identity(pin))
        methods = discovered_methods(self.root, t, bodies)
        normalized_argv = ['${PYTHON}'] + argv[1:]
        C.need(normalized_argv == ['${PYTHON}', '-u'] + row['argv'][1:], 'effective command differs')
        C.need(normalized_argv == ['${PYTHON}', '-u', '-I', '-S', '-B', '-m', 'unittest', 'discover',
                                  '-s', t['discovery_root'], '-p', 'test_*.py', '-v']
               and row['runner'] == 'unittest', 'finite reviewed N032 discovery invocation required')
        effective_runtime = {k: runtime[k] for k in t['runtime']}
        selector = {'manifest': self.manifest, 'shard': self.shard, 'row': row}
        environment_recipe = {'startup': ['-I', '-S', '-B', '-u'], 'row_overrides': {},
                              'reviewed_nonconsumed_inherited_environment': True, 'imports': t['import_recipe'],
                              'native_loader_environment': native, 'local_import_provider_inventory': sorted(bodies)}
        contract = {'source': C.sha(C.canonical(closure)), 'runtime': C.sha(C.canonical(effective_runtime)),
                    'command': C.sha(C.canonical({'argv': normalized_argv, 'cwd': '${CHECKOUT_ROOT}'})),
                    'selector': C.sha(C.canonical(selector)), 'environment': C.sha(C.canonical(environment_recipe)),
                    'dependency': C.sha(C.canonical({'runtime': effective_runtime, 'imports': t['import_recipe']})),
                    'context': C.sha(C.canonical(t['context_recipe']))}
        policy = {'schema': 'source-test-reuse-policy/v1', 'candidates': [{'id': CID, 'enabled': True,
                  'qualification': 'reviewed', 'eligibility_class': 'unchanged-source-test-contract', 'contract': contract,
                  'methods': methods, 'producer_sha256': self.producer, 'fresh_trial_required': False}]}
        return {'contract': contract, 'policy': policy, 'methods': methods, 'source': closure,
                'runtime': effective_runtime, 'selector': selector, 'command': normalized_argv,
                'metadata_phase': 'before_candidate_command', 'actual_outcomes_consumed': False,
                'ci_identity': {k: runtime[k] for k in ('repository', 'checkout', 'event', 'run_id', 'attempt')}}

    def before(self, row, argv, cwd, environment):
        C.need(not self.finished and row['id'] not in self.seen, 'one decision per serial command')
        self.seen.add(row['id'])
        if row['id'] != CID or not self.invocation:
            return None
        try:
            metadata = self._metadata(row, argv, cwd, environment); self.pre[CID] = metadata
            if self.mode == 'head':
                return None  # HEAD always executes the original command.
            descriptor = self.invocation['prior']; C.keys(descriptor, ('path', 'sha256'))
            raw = C.read_regular(Path(descriptor['path'])); C.need(C.sha(raw) == descriptor['sha256'], 'authenticated HEAD prior differs')
            fresh = copy.deepcopy(self.invocation['context']); fresh['required'] = [{'id': CID, 'contract': metadata['contract']}]
            policy_raw = C.canonical(metadata['policy']); binding = self._binding(fresh, policy_raw, raw)
            decision = C.plan(binding, C.canonical(fresh), policy_raw, raw)
            accepted = C.consume(C.canonical(decision), C.sha(C.canonical(decision)), binding, C.canonical(fresh))
            if accepted['reused']:
                C.need(len(accepted['reused']) == 1 and accepted['accepted_control_coverage'] == COUNT, 'exact N032 coverage')
                record = accepted['reused'][0]; self.reused.append(record); return record
            self.fallbacks[CID] = accepted['reason']
        except IntegrationError:
            raise
        except (OSError, ValueError, TypeError, KeyError, UnicodeError) as error:
            self.fallbacks[CID] = 'original execution required: ' + str(error)
        return None

    def after(self, row, successful_record, log_path):
        if self.mode != 'head' or row['id'] != CID or CID not in self.pre:
            return
        try:
            C.need(successful_record['tests'] == COUNT and successful_record['skips'] == 0, 'exact original count')
            path = Path(log_path); C.need(path.stat().st_size <= 4 * 1024 * 1024 and not path.is_symlink(), 'bounded original capture')
            with path.open('rb') as stream: raw = stream.read(4 * 1024 * 1024 + 1)
            methods = exact_pass_methods(raw, self.pre[CID]['methods'])
            for pin in self.invocation['template']['closure']:
                source_bytes(self.root, pin)
            self.head_records[CID] = {'record': copy.deepcopy(successful_record), 'methods': methods,
                'log': {'name': Path(log_path).name, 'bytes': len(raw), 'sha256': C.sha(raw)}}
        except (OSError, ValueError, TypeError, KeyError, UnicodeError) as error:
            self.fallbacks[CID] = 'HEAD witness unavailable: ' + str(error)

    def report(self, group, manifest, shard, completed, failed):
        accepted_ids = {r['id'] for r in completed + failed + self.reused}
        status = 'source_coverage_failed' if failed else ('source_coverage_passed' if accepted_ids == set(self.rows) else 'source_coverage_running')
        report = {'schema': 'source-control-coverage/v2', 'scope': 'generated_software_controls_only',
                  'scientific_qualification': False, 'group': group, 'manifest': manifest, 'shard': shard,
                  'status': status, 'current_binding_sha256': self.invocation_sha256, 'actual_commit': self.invocation['context']['actual']['commit'] if self.invocation and self.mode == 'actual' else None, 'required_ids': list(self.rows), 'completed': copy.deepcopy(completed),
                  'failed': copy.deepcopy(failed), 'reused': copy.deepcopy(self.reused),
                  'attempted': len(completed) + len(failed), 'executed_tests': sum(r['tests'] for r in completed),
                  'reused_tests': sum(r['accepted_tests'] for r in self.reused),
                  'accepted_control_coverage': sum(r['tests'] for r in completed) + sum(r['accepted_tests'] for r in self.reused),
                  'fallback_reasons': copy.deepcopy(self.fallbacks), 'metadata': copy.deepcopy(self.pre)}
        expected = {'required_ids': list(self.rows), 'required_tests': {cid: row['expected_tests'] for cid,row in self.rows.items()},
                    'manifest_sha256': manifest['sha256'], 'actual_commit': report['actual_commit'],
                    'current_binding_sha256': self.invocation_sha256}
        return validate_coverage(report, final=False, expected=expected)

    def finish(self, completed, failed):
        C.need(not self.finished, 'session finalization is single-use'); self.finished = True
        if self.mode != 'head' or failed or CID not in self.head_records or [r['id'] for r in completed] != list(self.rows):
            return None
        raw = (self.output / 'results.json').read_bytes(); results = C.decode(raw)
        C.need(results['status'] == 'passed' and results['failed'] == [] and results['completed'] == completed,
               'witness waits for complete original group PASS')
        context = self.invocation['context']; record = self.head_records[CID]
        witness = {'schema': 'head-source-control-witness/v1', 'context': context,
                   'metadata': self.pre[CID], 'producer_sha256': self.producer,
                   'group_results': results, 'results_capture': {'name': 'results.json', 'bytes': len(raw), 'sha256': C.sha(raw)},
                   'candidate': record, 'scope': 'generated_source_control', 'execution_kind': 'executed',
                   'complete_original_group': True, 'fresh_tests': COUNT, 'reused_tests': 0}
        path = self.output / 'head-witness.json'
        with path.open('xb') as stream:
            stream.write(C.canonical(witness))
        return witness


def bind_head_witness(witness_raw, expected_witness_sha256, authority_raw, expected_authority_sha256):
    """Publisher-side custody consumer; hashes are externally authenticated inputs."""
    witness = C.bound(witness_raw, expected_witness_sha256); authority = C.bound(authority_raw, expected_authority_sha256)
    C.keys(authority, ('schema', 'origin', 'context', 'complete_head', 'witness_sha256', 'member_prefix'))
    C.need(authority['schema'] == 'authenticated-head-artifact-custody/v1' and authority['complete_head'] is True
           and authority['witness_sha256'] == expected_witness_sha256, 'complete authoritative HEAD custody required')
    origin = authority['origin']; C.origin(origin); C.need(origin['kind'] == 'uploaded_artifact', 'generic witness artifact required')
    C.need(witness['schema'] == 'head-source-control-witness/v1' and witness['context'] == authority['context']
           and witness['scope'] == 'generated_source_control' and witness['execution_kind'] == 'executed'
           and witness['complete_original_group'] is True and witness['fresh_tests'] == COUNT and witness['reused_tests'] == 0,
           'original executed HEAD witness required')
    context = witness['context']; metadata = witness['metadata']; candidate = witness['candidate']; results = witness['group_results']
    C.need(str(origin['run_id']) == metadata['ci_identity']['run_id'] and str(origin['attempt']) == metadata['ci_identity']['attempt'], 'official origin differs from recorded HEAD run/attempt')
    C.need(origin['producer_sha256'] == witness['producer_sha256'] and origin['repository'] == context['repository'], 'producer/repository differs')
    prefix = authority['member_prefix']; C.need(type(prefix) is str and all(x not in ('', '.', '..') for x in prefix.split('/')) and '\\' not in prefix, 'artifact member prefix')
    C.need(results['status'] == 'passed' and results['failed'] == [] and results['attempted'] == len(results['shard']['assigned_ids'])
           and [r['id'] for r in results['completed']] == results['shard']['assigned_ids'], 'complete original group required')
    row = candidate['record']; C.need(row in results['completed'] and row['id'] == CID and row['tests'] == COUNT and row['skips'] == 0,
                                   'candidate completed row required')
    item = metadata['policy']['candidates'][0]; C.need(item['methods'] == candidate['methods'] and len(candidate['methods']) == COUNT,
                                                   'source-selected original methods differ')
    p = {'kind': 'generic_launcher_completed_record', 'artifact_id': origin['artifact_id'], 'artifact_sha256': origin['artifact_sha256'],
         'log_member': prefix + '/' + candidate['log']['name'], 'log_bytes': candidate['log']['bytes'],
         'results_member': prefix + '/results.json', 'results_sha256': witness['results_capture']['sha256'],
         'manifest_sha256': results['manifest']['sha256'], 'selector_contract_sha256': metadata['contract']['selector'],
         'producer_source_path': 'scripts/maintenance/run_parallel_source_controls.py', 'producer_source_sha256': witness['producer_sha256'],
         'source_sha': context['source'], 'completion_receipt_sha256': expected_authority_sha256,
         'result_status': 'passed', 'assigned_ids': results['shard']['assigned_ids'],
         'completed_ids': [r['id'] for r in results['completed']], 'attempted': results['attempted'], 'failed': [],
         'completed_record': row, 'completed_record_sha256': C.sha(C.canonical(row)), 'guarded_returncode': 0}
    record = {'id': CID, 'evidence_kind': 'generated_source_control', 'execution_kind': 'executed',
              'eligibility_class': 'unchanged-source-test-contract', 'contract': metadata['contract'],
              'methods': candidate['methods'], 'outcomes': ['pass'] * COUNT, 'exit_code': 0, 'complete': True,
              'captures': {'kind': 'combined_stdout_stderr', 'combined_sha256': candidate['log']['sha256'], 'complete': True, 'provenance': p},
              'original_wall_seconds': row['wall_seconds']}
    prior = {'schema': 'prior-source-test-evidence/v1', 'origin': origin, 'base': context['base'], 'source': context['source'],
             'synthetic': context['synthetic'], 'tree': context['tree'], 'policy_sha256': C.sha(C.canonical(metadata['policy'])),
             'complete_head': True, 'records': [record]}
    C.capture_proof(record['captures'], record, item, prior)
    return prior


def main():
    parser = argparse.ArgumentParser(description='Validate explicit versioned coverage; never reinterpret legacy completed rows.')
    parser.add_argument('coverage', type=Path)
    parser.add_argument('--coverage-sha256', required=True, help='externally authenticated producer report digest')
    parser.add_argument('--expected', type=Path, required=True, help='independently trusted coverage obligations')
    parser.add_argument('--expected-sha256', required=True, help='trusted caller digest, never copied from coverage')
    args = parser.parse_args()
    consume_coverage(C.read_regular(args.coverage), args.coverage_sha256, authenticated(args.expected, args.expected_sha256))
    print('source-control coverage accepted; fresh and reused counts remain distinct')


if __name__ == '__main__':
    main()
