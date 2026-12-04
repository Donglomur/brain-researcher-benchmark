#!/usr/bin/env python3
"""Generated integration controls; never execute benchmark/control source.

The launcher callback is a Python mock that writes invented unittest transcripts.
The tiny candidate module is inspected as source/AST only. Helper/launcher code is
loaded from the selected repository or explicitly supplied source root.
"""
import contextlib
import argparse
import copy
import hashlib
import io
import itertools
import json
from pathlib import Path
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock


SOURCE_ROOT = Path(__file__).resolve().parents[2]
CORE_SHA = 'b56594c653e8b14332e7eede3ea51d1930650ce65217732e5867d87e0b0d7c32'
CID = 'NEURAL-032.command-04'
OTHER = 'GENERATED-FRESH.command-01'


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()


def load_source(path, name):
    raw = path.read_bytes()
    module = types.ModuleType(name)
    module.__file__ = str(path)
    exec(compile(raw, str(path), 'exec'), module.__dict__)
    module.AUTHENTICATED_SOURCE_SHA256 = sha(raw)
    return module


class LiveReuseControls(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        after = SOURCE_ROOT / 'scripts/maintenance'
        cls.launcher = load_source(after / 'run_parallel_source_controls.py', 'generated_test_launcher')
        cls.helper = load_source(after / 'source_control_reuse_live.py', 'generated_test_live_helper')
        cls.temporary = tempfile.TemporaryDirectory(prefix='generated-source-reuse-controls-')
        cls.scratch = Path(cls.temporary.name).resolve()
        cls.root = cls.scratch / 'root'
        cls.root.mkdir()
        cls.numbers = itertools.count(1)
        cls.cached_prior = None
        cls.cached_prior_error = None
        maintenance = cls.root / 'scripts/maintenance'
        maintenance.mkdir(parents=True)
        for name in ('source_control_reuse_live.py', 'source_control_reuse_core.py'):
            raw = (after / name).read_bytes()
            if name == 'source_control_reuse_core.py' and sha(raw) != CORE_SHA:
                raise AssertionError('fixture core pin differs')
            (maintenance / name).write_bytes(raw)
        cls.producer = sha((after / 'run_parallel_source_controls.py').read_bytes())
        cls.test_path = cls.root / 'candidate/test_generated.py'
        cls.test_path.parent.mkdir()
        cls.test_body = ('import unittest\nclass Controls(unittest.TestCase):\n' + ''.join(
            '    def test_%03d(self):\n        pass\n' % n for n in range(85))).encode()
        cls.fresh_path = cls.root / 'fresh/test_fresh.py'
        cls.fresh_path.parent.mkdir()
        cls.fresh_body = b'import unittest\nclass Fresh(unittest.TestCase):\n    def test_one(self): pass\n    def test_two(self): pass\n'
        cls.methods = ['test_generated.Controls.test_%03d' % n for n in range(85)]
        cls.verbose = ''.join('test_%03d (%s) ... ok\n' % (n, method)
                              for n, method in enumerate(cls.methods))
        cls.verbose += '\n----------------------------------------------------------------------\nRan 85 tests in 0.125s\n\nOK\n'
        cls.fresh_log = 'test_one (test_fresh.Fresh.test_one) ... ok\ntest_two (test_fresh.Fresh.test_two) ... ok\n\n----------------------------------------------------------------------\nRan 2 tests in 0.125s\n\nOK\n'
        cls.manifest_path = cls.root / 'benchmarks/integrity/controls.json'
        cls.manifest_path.parent.mkdir(parents=True)
        cls.inventory_path = cls.manifest_path.with_name('source-ownership.json')
        cls.base = 'a' * 40
        cls.source = 'b' * 40
        cls.synthetic = 'c' * 40
        cls.tree = 'd' * 40
        cls.actual = 'e' * 40
        cls.head_context = {'repository': 'generated/fixture', 'base': cls.base,
                            'source': cls.source, 'synthetic': cls.synthetic, 'tree': cls.tree}
        cls.origin = {'kind': 'uploaded_artifact', 'repository': 'generated/fixture',
                      'workflow': '.github/workflows/generated.yml', 'workflow_sha': 'f' * 40,
                      'run_id': 11, 'job_id': 12, 'attempt': 1, 'producer_sha256': cls.producer,
                      'event': 'pull_request', 'artifact_id': 13, 'artifact_sha256': '9' * 64}

    @classmethod
    def tearDownClass(cls):
        cls.temporary.cleanup()

    def setUp(self):
        self.test_path.write_bytes(self.test_body)
        self.test_path.chmod(0o644)
        self.fresh_path.write_bytes(self.fresh_body)
        self.fresh_path.chmod(0o644)
        for extra in self.test_path.parent.iterdir():
            if extra != self.test_path:
                if extra.is_dir() and not extra.is_symlink():
                    shutil.rmtree(extra)
                else:
                    extra.unlink()
        self.rows = [
            {'id': CID, 'task_id': 'NEURAL-032', 'group': 'stdlib-b', 'runner': 'unittest',
             'argv': ['${PYTHON}', '-I', '-S', '-B', '-m', 'unittest', 'discover',
                      '-s', 'candidate', '-p', 'test_*.py', '-v'],
             'cwd': '.', 'expected_tests': 85, 'expected_skips': 0, 'timeout_seconds': 180,
             'test_paths': ['candidate/test_generated.py'], 'fixtures': [], 'environment': {}},
            {'id': OTHER, 'task_id': 'GENERATED-FRESH', 'group': 'stdlib-b', 'runner': 'unittest',
             'argv': ['${PYTHON}', '-I', '-S', '-B', 'fresh/test_fresh.py', '-v'],
             'cwd': '.', 'expected_tests': 2, 'expected_skips': 0, 'timeout_seconds': 180,
             'test_paths': ['fresh/test_fresh.py'], 'fixtures': [], 'environment': {}},
        ]
        self.document = {'schema': 'parallel-source-controls/v1', 'commands': self.rows,
                         'groups': {'stdlib-b': {'python': sys.version.split()[0], 'packages': {}}},
                         'fixtures': {}}
        self.write_manifest()
        self.inventory_path.write_bytes(canonical({'files': [
            self.pin('candidate/test_generated.py', self.test_body),
            self.pin('fresh/test_fresh.py', self.fresh_body)]}))
        self.runtime = self.runtime_for('head')
        self.template = {'candidate': CID, 'closure': [self.pin('candidate/test_generated.py', self.test_body)],
                         'methods': list(self.methods), 'discovery_root': 'candidate',
                         'runtime': {k: self.runtime[k] for k in ('implementation', 'python', 'architecture', 'image_os', 'image_version')},
                         'import_recipe': {'startup': ['-I', '-S', '-B'], 'project_source': 'explicit generated fixture',
                                           'native_loader_environment': {}},
                         'context_recipe': {'reviewed_inputs': 'source-only generated fixture'}}
        self.calls = []
        self.sessions = []
        if type(self).cached_prior is None:
            if type(self).cached_prior_error is not None:
                raise AssertionError('generated HEAD bootstrap already failed; no retry') from type(self).cached_prior_error
            try:
                type(self).cached_prior = self.make_prior()
            except BaseException as error:
                type(self).cached_prior_error = error
                raise
        self.calls = []
        self.sessions = []

    @staticmethod
    def pin(path, body):
        return {'path': path, 'mode': '100644', 'bytes': len(body), 'sha256': sha(body)}

    def write_manifest(self):
        self.manifest_path.write_bytes(canonical(self.document))

    def runtime_for(self, mode):
        return {'implementation': 'cpython', 'python': sys.version.split()[0], 'architecture': 'x64',
                'image_os': 'generated-linux', 'image_version': 'fixture-version-1',
                'repository': 'generated/fixture', 'checkout': self.synthetic if mode == 'head' else self.actual,
                'event': 'pull_request' if mode == 'head' else 'push',
                'run_id': '11' if mode == 'head' else '21', 'attempt': '1'}

    def fresh_context(self):
        return {'schema': 'fresh-actual-source-context/v1', 'repository': 'generated/fixture',
                'base': self.base, 'source': self.source,
                'synthetic': {'commit': self.synthetic, 'tree': self.tree, 'parents': [self.base, self.source],
                              'event': 'pull_request', 'merge_kind': 'normal'},
                'actual': {'commit': self.actual, 'tree': self.tree, 'parents': [self.base, self.source],
                           'event': 'push', 'merge_kind': 'normal'},
                'checks': {k: True for k in self.helper.C.CHECKS},
                'changed_paths_digest': '1' * 64, 'source_integrity_digest': '2' * 64,
                'workflow_integrity_digest': '3' * 64}

    def invocation(self, mode):
        prior = None if mode == 'head' else {'path': str(type(self).cached_prior['path']),
                                            'sha256': type(self).cached_prior['sha256']}
        return {'schema': 'source-control-reuse-invocation/v1', 'mode': mode,
                'template': copy.deepcopy(self.template),
                'context': copy.deepcopy(self.head_context) if mode == 'head' else self.fresh_context(),
                'prior': prior, 'expected_origin': copy.deepcopy(self.origin), 'head_conclusion': 'success',
                'coverage_consumer': {'schema': 'source-control-coverage-consumer/v2',
                    'implementation_sha256': self.helper.AUTHENTICATED_SOURCE_SHA256,
                    'context_sha256': sha(canonical(self.head_context if mode == 'head' else self.fresh_context())),
                    'manifest_sha256': sha(self.manifest_path.read_bytes()),
                    'required_ids': [CID, OTHER], 'required_tests': {CID:85, OTHER:2}}}

    def write_invocation(self, value):
        path = self.scratch / ('invocation-%03d.json' % next(self.numbers))
        raw = canonical(value)
        path.write_bytes(raw)
        return path, sha(raw)

    def module_with_runtime(self, root):
        module = self.launcher.source_reuse_module_original(root)
        original = module.Session
        case = self
        class InjectedRuntimeSession(original):
            def __init__(self, *args, **kwargs):
                kwargs['runtime_reader'] = lambda: copy.deepcopy(case.runtime)
                super().__init__(*args, **kwargs)
                case.sessions.append(self)
        module.Session = InjectedRuntimeSession
        return module

    def run_launcher(self, invocation=None, *, expected_digest=None, fail_other=False,
                     candidate_log=None, check_deferred=False):
        output = self.scratch / ('output-%03d' % next(self.numbers))
        self.last_output = output
        self.calls = []
        kwargs = {}
        if invocation is not None:
            path, digest = self.write_invocation(invocation)
            self.last_invocation_digest = digest
            kwargs = {'source_reuse_inputs': path, 'source_reuse_sha256': digest if expected_digest is None else expected_digest}
        original_loader = self.launcher.source_reuse_module
        self.launcher.source_reuse_module_original = original_loader
        def original_callback(argv, cwd, environment, log, seconds):
            self.calls.append({'argv': list(argv), 'cwd': cwd, 'environment': dict(environment),
                               'log': log, 'seconds': seconds})
            if check_deferred:
                self.assertFalse((output / 'head-witness.json').exists())
            if log.stem == OTHER and fail_other:
                log.write_text('generated original callback failure\n')
                raise self.launcher.ControlFailure('generated original callback failure')
            text = (self.verbose if candidate_log is None else candidate_log) if log.stem == CID else self.fresh_log
            log.write_text(text)
            return text, 0.125
        try:
            with (mock.patch.object(self.launcher, 'source_reuse_module', side_effect=self.module_with_runtime) as loader,
                 mock.patch.object(self.launcher, 'run_command', side_effect=original_callback),
                 mock.patch.dict(self.launcher.os.environ, {}, clear=True),
                 contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO())):
                result = self.launcher.run(self.root, self.manifest_path, 'stdlib-b', output, **kwargs)
                self.loader_calls = loader.call_count
        finally:
            del self.launcher.source_reuse_module_original
        return output, result

    def make_prior(self):
        self.runtime = self.runtime_for('head')
        output, _ = self.run_launcher(self.invocation('head'))
        self.assertTrue((output / 'head-witness.json').exists(),
                        (output / 'source-reuse-coverage.json').read_text() if (output / 'source-reuse-coverage.json').exists() else 'no optional session')
        raw = (output / 'head-witness.json').read_bytes()
        authority = {'schema': 'authenticated-head-artifact-custody/v1', 'origin': copy.deepcopy(self.origin),
                     'context': copy.deepcopy(self.head_context), 'complete_head': True,
                     'witness_sha256': sha(raw), 'member_prefix': 'generated-original-member'}
        authority_raw = canonical(authority)
        prior = self.helper.bind_head_witness(raw, sha(raw), authority_raw, sha(authority_raw))
        path = self.scratch / 'original-head-prior.json'
        prior_raw = canonical(prior)
        path.write_bytes(prior_raw)
        return {'path': path, 'sha256': sha(prior_raw), 'witness': raw,
                'authority': authority, 'prior': prior}

    def actual_run(self, *, invocation=None, **kwargs):
        self.runtime = self.runtime_for('actual')
        return self.run_launcher(self.invocation('actual') if invocation is None else invocation, **kwargs)

    def read_result(self, output):
        return json.loads((output / 'results.json').read_bytes())

    def expectations(self):
        return {'required_ids': [CID, OTHER], 'required_tests': {CID: 85, OTHER: 2}, 'manifest_sha256': sha(self.manifest_path.read_bytes()),
                'actual_commit': self.actual, 'current_binding_sha256': self.last_invocation_digest}

    def direct_session(self, invocation=None):
        self.runtime = self.runtime_for('actual')
        invocation = self.invocation('actual') if invocation is None else invocation
        path, digest = self.write_invocation(invocation)
        session = self.helper.Session(self.root, self.scratch / ('unused-%03d' % next(self.numbers)), path, digest,
                                      producer_sha256=self.producer, runtime_reader=lambda: copy.deepcopy(self.runtime))
        raw = self.manifest_path.read_bytes()
        shard = {'index': 0, 'count': 1, 'group_commands': 2, 'assigned_ids': [CID, OTHER], 'expected_tests': 87}
        session.configure({'bytes': len(raw), 'sha256': sha(raw)}, shard, self.rows)
        return session

    def before_candidate(self, session, *, environment=None, argv=None):
        row = self.rows[0]
        return session.before(row, [sys.executable, '-u'] + row['argv'][1:] if argv is None else argv,
                              self.root, {} if environment is None else environment)

    def test_default_launcher_retains_original_callback_and_legacy_output(self):
        output, result = self.run_launcher()
        report = self.read_result(output)
        self.assertNotIn('schema', report)
        self.assertEqual(report['status'], 'passed')
        self.assertEqual(report['attempted'], 2)
        self.assertEqual([r['id'] for r in result], [CID, OTHER])
        self.assertEqual(self.loader_calls, 0)
        self.assertEqual(len(self.calls), 2)
        self.assertFalse((output / 'source-reuse-coverage.json').exists())
        self.assertFalse((output / 'head-witness.json').exists())
        self.assertEqual(self.calls[0]['argv'], [sys.executable, '-u'] + self.rows[0]['argv'][1:])
        self.assertEqual(self.calls[0]['cwd'], self.root)
        self.assertEqual(self.calls[0]['seconds'], 180)

    def test_head_executes_originals_and_seals_only_after_whole_group_pass(self):
        self.runtime = self.runtime_for('head')
        output, result = self.run_launcher(self.invocation('head'), check_deferred=True)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.read_result(output)['status'], 'passed')
        witness = json.loads((output / 'head-witness.json').read_bytes())
        self.assertEqual(witness['candidate']['methods'], self.methods)
        self.assertEqual(witness['group_results']['completed'], result)
        self.assertEqual(witness['execution_kind'], 'executed')
        self.assertEqual((witness['fresh_tests'], witness['reused_tests']), (85, 0))

    def test_head_other_command_failure_prevents_witness(self):
        self.runtime = self.runtime_for('head')
        with self.assertRaisesRegex(ValueError, 'authenticated commands failed'):
            self.run_launcher(self.invocation('head'), fail_other=True, check_deferred=True)
        self.assertFalse((self.last_output / 'head-witness.json').exists())
        self.assertEqual(self.read_result(self.last_output)['status'], 'failed')

    def test_head_count_only_or_duplicate_method_capture_cannot_seal(self):
        logs = ['Ran 85 tests in 0.125s\n\nOK\n',
                self.verbose.replace('test_001 (test_generated.Controls.test_001)',
                                     'test_000 (test_generated.Controls.test_000)')]
        for log in logs:
            with self.subTest(log='counts' if log.startswith('Ran') else 'duplicate'):
                self.runtime = self.runtime_for('head')
                output, _ = self.run_launcher(self.invocation('head'), candidate_log=log)
                self.assertEqual(self.read_result(output)['status'], 'passed')
                self.assertFalse((output / 'head-witness.json').exists())
                coverage = json.loads((output / 'source-reuse-coverage.json').read_bytes())
                self.assertIn('HEAD witness unavailable', coverage['fallback_reasons'][CID])

    def test_actual_reuses_before_any_completed_actual_artifact_exists(self):
        output, completed = self.actual_run()
        report = self.read_result(output)
        self.assertEqual([r['id'] for r in completed], [OTHER])
        self.assertEqual([c['log'].stem for c in self.calls], [OTHER])
        self.assertEqual(report['status'], 'source_coverage_passed')
        self.assertEqual((report['attempted'], report['executed_tests'], report['reused_tests'],
                          report['accepted_control_coverage']), (1, 2, 85, 87))
        self.assertEqual(report['reused'][0]['execution_kind'], 'reused')
        self.assertEqual(report['reused'][0]['actual_commit'], self.actual)
        self.assertEqual(report['reused'][0]['origin']['synthetic'], self.synthetic)
        self.assertEqual(report['metadata'][CID]['metadata_phase'], 'before_candidate_command')
        self.assertIs(report['metadata'][CID]['actual_outcomes_consumed'], False)
        self.assertFalse((output / (CID + '.log')).exists())
        self.assertFalse((output / 'head-witness.json').exists())
        self.helper.validate_coverage(report, expected=self.expectations())
        raw = (output / 'results.json').read_bytes()
        self.helper.consume_coverage(raw, sha(raw), self.expectations())

    def test_actual_other_command_failure_is_not_hidden_by_reuse(self):
        with self.assertRaisesRegex(ValueError, 'authenticated commands failed'):
            self.actual_run(fail_other=True)
        report = self.read_result(self.last_output)
        self.assertEqual(report['status'], 'source_coverage_failed')
        self.assertEqual((report['attempted'], report['executed_tests'], report['reused_tests']), (1, 0, 85))
        with self.assertRaises(ValueError):
            self.helper.validate_coverage(report, expected=self.expectations())

    def test_missing_or_untrusted_invocation_uses_original_execution(self):
        output, result = self.actual_run(expected_digest='0' * 64)
        self.assertEqual([r['id'] for r in result], [CID, OTHER])
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.read_result(output)['status'], 'passed')
        self.assertNotIn('schema', self.read_result(output))

    def test_canonical_json_preserves_explicit_obligation_order(self):
        invocation = self.invocation('actual')
        invocation['coverage_consumer']['required_tests'] = {OTHER:2, CID:85}
        roundtrip = json.loads(canonical(invocation))
        self.assertEqual(roundtrip['coverage_consumer']['required_ids'], [CID, OTHER])
        output, completed = self.actual_run(invocation=roundtrip)
        self.assertEqual([r['id'] for r in completed], [OTHER])
        expected = json.loads(canonical(self.expectations()))
        raw = (output/'results.json').read_bytes()
        accepted = self.helper.consume_coverage(raw, sha(raw), expected)
        self.assertEqual((accepted['executed_tests'], accepted['reused_tests']), (2, 85))

    def test_missing_unknown_or_foreign_consumer_runs_all_originals(self):
        for kind in ('absent', 'legacy', 'foreign-implementation'):
            with self.subTest(kind=kind):
                invocation = self.invocation('actual')
                if kind == 'absent': del invocation['coverage_consumer']
                elif kind == 'legacy': invocation['coverage_consumer']['schema'] = 'legacy/v1'
                else: invocation['coverage_consumer']['implementation_sha256'] = '0' * 64
                output, result = self.actual_run(invocation=invocation)
                self.assertEqual([r['id'] for r in result], [CID, OTHER])
                self.assertEqual(len(self.calls), 2)
                self.assertEqual(self.read_result(output)['status'], 'passed')
                self.assertNotIn('schema', self.read_result(output))

    def test_missing_head_prior_falls_back_without_using_actual_outcomes(self):
        invocation = self.invocation('actual')
        invocation['prior']['path'] = str(self.scratch / 'never-created-prior.json')
        output, result = self.actual_run(invocation=invocation)
        self.assertEqual([r['id'] for r in result], [CID, OTHER])
        self.assertEqual(len(self.calls), 2)
        coverage = json.loads((output / 'source-reuse-coverage.json').read_bytes())
        self.assertEqual((coverage['executed_tests'], coverage['reused_tests']), (87, 0))
        self.assertIs(coverage['metadata'][CID]['actual_outcomes_consumed'], False)

    def test_unknown_or_changed_runtime_falls_back(self):
        for version in (None, 'different-image-version'):
            with self.subTest(version=version):
                self.runtime = self.runtime_for('actual')
                self.runtime['image_version'] = version
                output, _ = self.run_launcher(self.invocation('actual'))
                self.assertEqual(len(self.calls), 2)
                self.assertEqual(self.read_result(output)['status'], 'passed')
                self.assertEqual(json.loads((output / 'source-reuse-coverage.json').read_bytes())['reused_tests'], 0)

    def test_changed_import_recipe_or_manifest_selector_falls_back(self):
        invocation = self.invocation('actual')
        invocation['template']['import_recipe']['project_source'] = 'changed contract'
        output, _ = self.actual_run(invocation=invocation)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.read_result(output)['status'], 'passed')
        self.rows[0]['timeout_seconds'] = 179
        self.write_manifest()
        output, _ = self.actual_run()
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.read_result(output)['status'], 'passed')
        self.assertEqual(self.calls[0]['seconds'], 179)
        self.assertEqual(self.calls[0]['argv'], [sys.executable, '-u'] + self.rows[0]['argv'][1:])
        self.assertEqual(self.calls[0]['cwd'], self.root)
        self.assertEqual(self.calls[0]['environment']['PYTHONNOUSERSITE'], '1')
        self.assertEqual(self.calls[0]['environment']['PYTHONDONTWRITEBYTECODE'], '1')

    def test_mode_or_discovery_change_falls_back(self):
        self.test_path.chmod(0o755)
        output, _ = self.actual_run()
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.read_result(output)['status'], 'passed')
        self.test_path.chmod(0o644)
        extra = self.test_path.with_name('test_unreviewed.py')
        extra.write_text('import unittest\nclass Extra(unittest.TestCase):\n    def test_extra(self): pass\n')
        output, _ = self.actual_run()
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.read_result(output)['status'], 'passed')

    def test_registered_source_pin_failure_keeps_existing_preflight_failure(self):
        self.test_path.write_bytes(self.test_body + b'# changed\n')
        with self.assertRaisesRegex(ValueError, 'source (size|pin) mismatch'):
            self.actual_run()
        self.assertEqual(self.calls, [])

    def test_false_actual_facts_hard_fail_before_any_callback(self):
        mutations = [lambda c: c['checks'].__setitem__('tree', False),
                     lambda c: c['actual'].__setitem__('parents', [self.source, self.base]),
                     lambda c: c['actual'].__setitem__('tree', '8' * 40)]
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                invocation = self.invocation('actual')
                mutate(invocation['context'])
                with self.assertRaisesRegex(ValueError, 'authenticated'):
                    self.actual_run(invocation=invocation)
                self.assertEqual(self.calls, [])
                self.assertFalse((self.last_output / 'results.json').exists())

    def test_missing_current_context_field_uses_legacy_fresh_route(self):
        invocation = self.invocation('actual')
        del invocation['context']['actual']
        output, result = self.actual_run(invocation=invocation)
        report = self.read_result(output)
        self.assertEqual([r['id'] for r in result], [CID, OTHER])
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(report['status'], 'passed')
        self.assertNotIn('schema', report)
        self.assertFalse((output / 'head-witness.json').exists())

    def test_missing_or_unknown_current_integrity_receipt_uses_legacy_fresh_route(self):
        for missing in (True, False):
            with self.subTest(missing=missing):
                invocation = self.invocation('actual')
                if missing:
                    del invocation['context']['source_integrity_digest']
                else:
                    invocation['context']['source_integrity_digest'] = None
                output, result = self.actual_run(invocation=invocation)
                self.assertEqual([r['id'] for r in result], [CID, OTHER])
                self.assertEqual(len(self.calls), 2)
                self.assertEqual(self.read_result(output)['status'], 'passed')
                self.assertNotIn('schema', self.read_result(output))

    def test_actual_ci_identity_contradiction_is_not_a_fallback(self):
        for key, value in [('checkout', '8' * 40), ('event', 'pull_request'), ('repository', 'wrong/repository')]:
            with self.subTest(key=key):
                self.runtime = self.runtime_for('actual')
                self.runtime[key] = value
                with self.assertRaisesRegex(ValueError, 'contradicts authenticated context'):
                    self.run_launcher(self.invocation('actual'))
                self.assertEqual(self.calls, [])

    def test_ci_identity_mode_and_cross_condition_routing(self):
        for key in ('checkout', 'repository', 'event'):
            with self.subTest(mode='head', key=key):
                self.runtime = self.runtime_for('head')
                self.runtime[key] = 'stale-optional-value'
                output, result = self.run_launcher(self.invocation('head'))
                self.assertEqual([r['id'] for r in result], [CID, OTHER])
                self.assertEqual([call['log'].stem for call in self.calls], [CID, OTHER])
                self.assertEqual(self.read_result(output)['status'], 'passed')
                self.assertNotIn('schema', self.read_result(output))
                self.assertFalse((output/'head-witness.json').exists())
        for bad in ('image_version', 'attempt', 'consumer'):
            with self.subTest(mode='actual', bad=bad):
                self.runtime = self.runtime_for('actual')
                self.runtime['checkout'] = '8'*40
                invocation = self.invocation('actual')
                if bad == 'consumer': invocation['coverage_consumer']['schema'] = 'legacy/v1'
                else: self.runtime[bad] = None
                with self.assertRaisesRegex(ValueError, 'contradicts authenticated context'):
                    self.run_launcher(invocation)
                self.assertEqual(self.calls, [])
        self.runtime = self.runtime_for('actual'); self.runtime['checkout'] = None
        output, result = self.run_launcher(self.invocation('actual'))
        self.assertEqual([r['id'] for r in result], [CID, OTHER])
        self.assertEqual(self.read_result(output)['status'], 'passed')
        self.assertNotIn('schema', self.read_result(output))

    def test_failed_selected_head_conclusion_cannot_reuse(self):
        invocation = self.invocation('actual')
        invocation['head_conclusion'] = 'failure'
        output, _ = self.actual_run(invocation=invocation)
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.read_result(output)['status'], 'passed')

    def test_custody_requires_external_hash_context_and_original_attempt(self):
        packet = type(self).cached_prior
        with self.assertRaises(ValueError):
            self.helper.bind_head_witness(packet['witness'], '0' * 64,
                                          canonical(packet['authority']), sha(canonical(packet['authority'])))
        for change in ('self_assertion', 'incomplete', 'wrong_attempt'):
            with self.subTest(change=change):
                authority = copy.deepcopy(packet['authority'])
                if change == 'self_assertion': authority['trusted'] = True
                if change == 'incomplete': authority['complete_head'] = False
                if change == 'wrong_attempt': authority['origin']['attempt'] = 2
                raw = canonical(authority)
                with self.assertRaises(ValueError):
                    self.helper.bind_head_witness(packet['witness'], sha(packet['witness']), raw, sha(raw))

    def test_fallback_does_not_modify_caller_row_argv_or_environment(self):
        self.runtime = self.runtime_for('actual')
        self.runtime['image_version'] = None
        invocation = self.invocation('actual')
        path, digest = self.write_invocation(invocation)
        session = self.helper.Session(self.root, self.scratch / 'unused-output', path, digest,
                                      producer_sha256=self.producer, runtime_reader=lambda: copy.deepcopy(self.runtime))
        raw = self.manifest_path.read_bytes()
        shard = {'index': 0, 'count': 1, 'group_commands': 2, 'assigned_ids': [CID, OTHER], 'expected_tests': 87}
        session.configure({'bytes': len(raw), 'sha256': sha(raw)}, shard, self.rows)
        row = copy.deepcopy(self.rows[0])
        argv = [sys.executable, '-u'] + row['argv'][1:]
        environment = {'UNRELATED': 'preserve'}
        before = copy.deepcopy((row, argv, environment))
        self.assertIsNone(session.before(row, argv, self.root, environment))
        self.assertEqual((row, argv, environment), before)
        def unavailable_runtime(): raise OSError('generated runtime unavailable')
        unavailable = self.helper.Session(self.root, self.scratch/'unavailable-runtime', path, digest,
            producer_sha256=self.producer, runtime_reader=unavailable_runtime)
        unavailable.configure({'bytes':len(raw), 'sha256':sha(raw)}, shard, self.rows)
        self.assertIsNone(unavailable.before(row, argv, self.root, environment))
        self.assertIsNone(unavailable.invocation)

    def test_partial_report_is_running_and_session_finalization_is_single_use(self):
        path, digest = self.write_invocation(self.invocation('head'))
        session = self.helper.Session(self.root, self.scratch / 'unused-head-output', path, digest,
                                      producer_sha256=self.producer, runtime_reader=lambda: copy.deepcopy(self.runtime))
        raw = self.manifest_path.read_bytes()
        manifest = {'bytes': len(raw), 'sha256': sha(raw)}
        shard = {'index': 0, 'count': 1, 'group_commands': 2, 'assigned_ids': [CID, OTHER], 'expected_tests': 87}
        session.configure(manifest, shard, self.rows)
        report = session.report('stdlib-b', manifest, shard, [], [])
        self.assertEqual(report['status'], 'source_coverage_running')
        with self.assertRaises(ValueError): self.helper.validate_coverage(report)
        self.assertIsNone(session.finish([], []))
        with self.assertRaisesRegex(ValueError, 'single-use'): session.finish([], [])

    def test_coverage_requires_external_obligations_and_disjoint_counts(self):
        output, _ = self.actual_run()
        report = self.read_result(output)
        expected = self.expectations()
        mutations = [lambda r: r.__setitem__('attempted', True),
                     lambda r: r.__setitem__('executed_tests', 87),
                     lambda r: r.__setitem__('reused_tests', 0),
                     lambda r: r['completed'].append(copy.deepcopy(r['completed'][0])),
                     lambda r: r['required_ids'].reverse()]
        for mutate in mutations:
            with self.subTest(mutate=mutate):
                changed = copy.deepcopy(report); mutate(changed)
                with self.assertRaises(ValueError): self.helper.validate_coverage(changed, expected=expected)
        for field, value in [('manifest_sha256', '0' * 64), ('actual_commit', '8' * 40),
                             ('current_binding_sha256', '7' * 64),
                             ('required_tests', {CID: 85, OTHER: 3})]:
            with self.subTest(field=field):
                changed = copy.deepcopy(expected); changed[field] = value
                with self.assertRaises(ValueError): self.helper.validate_coverage(report, expected=changed)

    def test_coverage_rejects_reused_row_claiming_another_actual_commit(self):
        output, _ = self.actual_run()
        report = self.read_result(output)
        report['reused'][0]['actual_commit'] = '8' * 40
        with self.assertRaises(ValueError):
            self.helper.validate_coverage(report, expected=self.expectations())

    def test_coverage_cannot_be_relabelled_as_scientific_qualification(self):
        output, _ = self.actual_run()
        report = self.read_result(output)
        for field, value in [('scope', 'scientific_benchmark_results'), ('scientific_qualification', True)]:
            with self.subTest(field=field):
                changed = copy.deepcopy(report); changed[field] = value
                with self.assertRaises(ValueError):
                    self.helper.validate_coverage(changed, expected=self.expectations())

    def test_external_coverage_requires_the_independently_expected_report_digest(self):
        output, _ = self.actual_run()
        raw = (output / 'results.json').read_bytes()
        expected = self.expectations()
        with self.assertRaises(ValueError):
            self.helper.consume_coverage(raw, '0' * 64, expected)
        forged = json.loads(raw)
        forged['reused'][0]['origin']['run_id'] += 1
        # Structural obligations alone cannot authenticate a report. The external
        # consumer must reject changed provenance against the original digest.
        with self.assertRaises(ValueError):
            self.helper.consume_coverage(canonical(forged), sha(raw), expected)

    def test_unreviewed_import_providers_fall_back_without_deletion(self):
        for name in ('fractions.py', 'legacy.pyc', 'unreviewed.so',
                     '__pycache__/test_generated.cpython-fixture.pyc'):
            with self.subTest(name=name):
                extra = self.test_path.parent / name
                extra.parent.mkdir(exist_ok=True)
                body = b'generated inert provider bytes; never imported\n'
                extra.write_bytes(body)
                try:
                    session = self.direct_session()
                    self.assertIsNone(self.before_candidate(session))
                    self.assertEqual(extra.read_bytes(), body)
                    self.assertEqual(session.reused, [])
                finally:
                    extra.unlink()
                    if extra.parent != self.test_path.parent:
                        extra.parent.rmdir()

    def test_native_loader_unknown_or_changed_inputs_fall_back(self):
        for environment in ({'LD_PRELOAD': '/generated/not-loaded.so'},
                            {'DYLD_INSERT_LIBRARIES': '/generated/not-loaded.dylib'},
                            {'LD_UNREVIEWED_FLAG': '1'}, {'LD_LIBRARY_PATH': '/generated/changed'}):
            with self.subTest(environment=environment):
                session = self.direct_session()
                self.assertIsNone(self.before_candidate(session, environment=environment))
                self.assertEqual(session.reused, [])

    def test_preload_cannot_be_self_admitted_by_a_template(self):
        for name in ('LD_PRELOAD', 'DYLD_INSERT_LIBRARIES', 'LD_UNREVIEWED_FLAG'):
            with self.subTest(name=name):
                invocation = self.invocation('head')
                invocation['template']['import_recipe']['native_loader_environment'] = {name: 'generated-inert-value'}
                path, digest = self.write_invocation(invocation)
                self.runtime = self.runtime_for('head')
                session = self.helper.Session(self.root, self.scratch / ('unused-head-%03d' % next(self.numbers)), path, digest,
                                              producer_sha256=self.producer, runtime_reader=lambda: copy.deepcopy(self.runtime))
                raw = self.manifest_path.read_bytes()
                shard = {'index': 0, 'count': 1, 'group_commands': 2, 'assigned_ids': [CID, OTHER], 'expected_tests': 87}
                session.configure({'bytes': len(raw), 'sha256': sha(raw)}, shard, self.rows)
                self.assertIsNone(self.before_candidate(session, environment={name: 'generated-inert-value'}))
                self.assertNotIn(CID, session.pre)

    def test_unsupported_candidate_argv_cannot_emit_head_metadata(self):
        self.rows[0]['argv'] = ['${PYTHON}', '-I', '-S', '-B', '-c', 'pass']
        self.write_manifest()
        invocation = self.invocation('head')
        path, digest = self.write_invocation(invocation)
        self.runtime = self.runtime_for('head')
        session = self.helper.Session(self.root, self.scratch / 'unused-script-output', path, digest,
                                      producer_sha256=self.producer, runtime_reader=lambda: copy.deepcopy(self.runtime))
        raw = self.manifest_path.read_bytes()
        shard = {'index': 0, 'count': 1, 'group_commands': 2, 'assigned_ids': [CID, OTHER], 'expected_tests': 87}
        session.configure({'bytes': len(raw), 'sha256': sha(raw)}, shard, self.rows)
        self.assertIsNone(self.before_candidate(session))
        self.assertNotIn(CID, session.pre)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(add_help=False)
    parser.add_argument('--source-root', type=Path)
    options, remaining = parser.parse_known_args()
    if options.source_root is not None:
        SOURCE_ROOT = options.source_root.resolve()
    sys.argv = [sys.argv[0]] + remaining
    unittest.main(verbosity=2)
