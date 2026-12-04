"""Generated selected-launch and isolated grade-role controls.

Full-launch controls execute the actual selected subprocess with complete
448-phase generated metadata and real producer admission, without test hooks.
No native process, provider request or scientific computation is performed.
Smaller role-level controls explicitly double producer admission for focused
read-order/refusal assertions; they are not full-launch acceptance evidence.
"""
import ast
import contextlib
import copy
import io
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import sys
import subprocess
import tempfile
import time
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parents[1]
RUNTIME = HERE / 'runtime'
MANIFEST = RUNTIME / 'CURRENT_RUNTIME_SOURCE.json'
PREDECESSOR = HERE.parent / 'programme-source' / 'implementation-v1'
ROSTER = [f'{i:024x}' for i in range(36)]
# Post-registration consumer test replaces this with runtime_manifests output.
LAUNCH_ARGV = json.loads((HERE / 'manifest.json').read_text())['entrypoints']['captured_role']['argv']


def pin(raw):
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


def module(path, name):
    spec = importlib.util.spec_from_file_location(name, path)
    value = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(value)
    return value


def generated_report(contracts):
    rows = [{'patient': p, 'design': d, 'contrast': c, 'n_sessions': 1,
             'n_channels': 1, 'metrics': dict.fromkeys(contracts.METRICS, 0.0)}
            for p in ROSTER for d in contracts.DESIGNS for c in contracts.CONTRASTS]
    groups = [{'design': d, 'contrast': c, 'n_patients': 36, 'mean': 0.0,
               'ci95': [0.0, 0.0], 'sign_flip_p': 1.0}
              for d in contracts.DESIGNS for c in contracts.CONTRASTS]
    return {'schema': 'neural042_report_v1', 'claim_scope': contracts.CLAIM,
            'patients': rows, 'groups': groups}


class SelectedEntryTests(unittest.TestCase):
    def setUp(self):
        # resolve() avoids /var -> /private/var on macOS: original custody refuses
        # symlink parents, including temporary-directory aliases.
        self.temp = tempfile.TemporaryDirectory(prefix='neural042-generated-')
        self.root = Path(self.temp.name).resolve()
        self.modules = set(sys.modules)
        self.finders = list(sys.meta_path)
        self.trace = []
        self.config = {'source_root': str(RUNTIME), 'manifest_path': str(MANIFEST),
                       'manifest': pin(MANIFEST.read_bytes()), 'origin': time.monotonic(),
                       'source_read_cap': 2 << 20, 'role': 'grade'}
        self.config['bootstrap_deadline'] = self.config['origin'] + 25
        self.bootstrap = module(RUNTIME / 'program/bootstrap.py', '_test_bootstrap')
        self.entry = module(RUNTIME / 'program/entry.py', '_test_entry')

    def tearDown(self):
        sys.meta_path[:] = self.finders
        for key in set(sys.modules) - self.modules:
            value = sys.modules.get(key)
            if str(getattr(value, '__file__', '')).startswith(str(RUNTIME)) or getattr(value, '__loader__', None) not in self.finders and key in ('program', 'preparation'):
                sys.modules.pop(key, None)
        self.temp.cleanup()

    def write(self, path, value):
        import core
        raw = value if isinstance(value, bytes) else core.encoded(value)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
        path.chmod(0o444)
        return {'path': str(path), 'pin': pin(raw)}

    def fixture(self, captured, mutation):
        import authority, configuration, contracts, core, grade, outer
        full = mutation is not None and mutation.startswith('full_')
        if full: mutation = mutation[5:]
        generated = module(HERE / 'tests/generated_producer.py', '_generated_producer') if full else None
        self.core, self.grade = core, grade
        roots = {k: str(RUNTIME if k == 'source' else self.root / k) for k in authority.ROOTS}
        for k, path in roots.items():
            if k != 'source': Path(path).mkdir()
        origin = self.config['origin']
        resources = dict.fromkeys(configuration.RESOURCE_KEYS, 1 << 20)
        resources.update(host_read_bytes=64 << 20, host_write_bytes=8 << 20,
                         observer_read_bytes=64 << 20, observer_write_bytes=8 << 20,
                         source_bytes=2 << 20, source_files=48, native_operations=444,
                         whole_native_cpu_ns=2, whole_provider_money=1.0, closure_bytes=2 << 20)
        if mutation == "score_cap": resources["closure_bytes"] = 1 << 20
        phase = dict.fromkeys(('wall_seconds', 'cpu_ns', 'cpu_rate_ns', 'memory_bytes',
                              'pids', 'scratch_bytes', 'retirement_seconds',
                              'qualified_enforcement_lag_seconds', 'native_cpu_ns',
                              'provider_calls', 'tokens', 'per_response_tokens',
                              'request_bytes', 'response_bytes', 'steps', 'analysis_bytes'), 1)
        phase.update(gpu_device_seconds=0, money=0)
        dummy = pin(b'generated metadata only; no scientific/native evidence')
        a = {'active': True, 'schema': 'neural042_root_authority_v1', 'task_id': 'NEURAL-042',
             'source_manifest': captured['pin'], 'roles': {'grade': True}, 'roots': roots,
             'clock': {'origin': origin, 'production_end': origin + 20,
                       'observation_end': origin + 22, 'readback_end': origin + 25},
             'replicate': 'author-01', 'grading': {'selected': False}, 'qualifications': {},
             'resources': resources, 'phase_limits': {k: copy.deepcopy(phase) for k in configuration.PHASES},
             'study_id': 'generated-test-only', 'issuer': 'generated-test-only-not-actual-evidence',
             'provider': {'wire_protocol': 'neural042_chat_json_v1', 'credential_path': roots['secrets'] + '/not-created',
                          'seed_supported': False, 'determinism_qualified': False,
                          'qualified_max_price_per_token': 0, 'qualified_max_fee_per_request': 0,
                          'temperature': 0, 'token_bound_per_utf8_byte': 1, 'token_bound_fixed_overhead': 0},
             'method_admissions': {'generated': 'methods/not-created.json'},
             'host_environment': {'PYTHONHASHSEED': '0'}, 'host_python': sys.executable,
             'preparation': {'clinical_review': {'path': 'not-created.json', 'pin': dummy},
                             'clinical_review_bytes': 1, 'identity_key': 'not-created', 'control_seed': 'not-created',
                             'prestudy_control_seed_commitment': '0' * 64, 'protocol': dummy,
                             'native_limits': dict.fromkeys(('max_axis', 'max_chunk_bytes', 'max_array_elements',
                                                             'total_elements', 'max_text_bytes', 'max_array_bytes'), 1),
                             'planned_working_array_bytes': 1, 'prepared_array_bytes': 1}}
        for role in ('public', 'private'):
            output = roots['output' if role == 'public' else 'private'] + '/native'
            a['native_' + role] = {'api': 'v1.47', 'clock_domain': 'qualified_shared_host_monotonic',
                'image_id': 'sha256:' + '0' * 64, 'socket': str(self.root / 'no-socket'), 'gpu_ids': [],
                'output_root': output, 'whole_output_quota_qualified': True, 'whole_output_quota_root': output,
                'whole_output_quota_bytes': 1, 'enforcement_lag_qualified': True, 'whole_cpu_ns': 1,
                'operations': 222, 'whole_gpu_device_seconds': 0, 'study': a['study_id'] + '/native_' + role, 'uid_gid': '1:1'}
        state = generated.prepare(a, captured, self.write, ROSTER) if full else None
        operator = Path(roots['operator'])
        evidence = self.write(operator / 'GENERATED_ONLY.txt', b'Generated shape fixture; not actual external evidence.\n')
        evidence_relative = {'path': 'GENERATED_ONLY.txt', 'pin': evidence['pin']}
        selected = authority.selection_pin(a)
        assets = json.loads((RUNTIME / 'preparation/SOURCE_ASSETS.json').read_text())['assets']
        for name in authority.GATES:
            doc = {'schema': 'neural042_actual_gate_v1', 'realm': 'actual_external_evidence',
                   'task_id': 'NEURAL-042', 'kind': name, 'issuer': a['issuer'],
                   'source_manifest': captured['pin'], 'selection': selected, 'qualified': True,
                   'evidence': [evidence_relative]}
            if name == 'accuracy_support': doc['criterion'] = 'complete_support_disposition_with_unchanged_floor_and_nullable_primary'
            if name == 'signal_schema':
                doc['electrode_table_identity_by_asset'] = {x['asset_id']: {
                    'source_sha256': x['sha256'], 'lfp_region': '/acquisition/LFPs/electrodes',
                    'unit_region': '/units/electrodes', 'target_table': '/general/extracellular_ephys/electrodes',
                    'independent_reference_resolution': True} for x in assets}
            if mutation == 'missing_gate' and name == 'target_last': doc['qualified'] = False
            d = self.write(operator / (name + '.json'), doc)
            a['qualifications'][name] = {'path': name + '.json', 'pin': d['pin'], 'selection': selected}
        if mutation == 'inactive': a['active'] = False
        self.config['authority'] = self.write(operator / 'AUTHORITY.json', a)
        cap = {**captured, 'authority_pin': self.config['authority']['pin'],
               'authority_descriptor': self.config['authority'], 'manifest_path': str(MANIFEST)}
        target = generated_report(contracts)
        candidate = copy.deepcopy(target)
        if mutation == 'group':
            candidate['groups'][2]['ci95'] = [-.75, .5]
            candidate['groups'][2]['sign_flip_p'] = .001
        if mutation == 'tiny':
            for row in candidate['patients']: row['metrics']['corrected_mi'] = 5e-324
            for group in candidate['groups']: group['mean'] = 5e-324
        if mutation == 'large':
            for row in candidate['patients']: row['metrics']['gamma_power'] = 1e308
        if mutation == 'malformed_candidate': candidate['groups'][2]['n_patients'] = 35
        self.targets = {}
        for key in ('R1/O', 'R2/O', 'R1/D', 'R2/D'):
            value = copy.deepcopy(target)
            if mutation == 'malformed_target' and key == 'R1/O': value['groups'][2]['n_patients'] = 35
            if mutation == 'reference_disagreement' and key == 'R2/O': value['groups'][2]['sign_flip_p'] = .001
            self.targets[key] = self.write(generated.target_path(a, key) if full else Path(roots['private']) / key.replace('/', '-') / 'REPORT.json', value)
        cells = ['F-O-T0', 'F-O-T1', 'F-D-T0', 'F-A-T0', 'I-O-T0', 'I-O-T1', 'I-D-T0', 'I-A-T0']
        reports = {k: copy.deepcopy(candidate) for k in cells}
        if full:
            producer, observed_schedule = generated.build(a, cap, state, reports, self.targets, self.write)
        else:
            producer = self.write(Path(roots['output']) / 'PRODUCER.json', {'schema': 'generated_not_a_full_producer'})
            observed_schedule = {}
        caller = {'argv': outer.command(a, cap), 'cwd': roots['source'], 'exit_code': 0,
                  'mutating_signal_count': 0, 'normal_end': a['clock']['production_end'],
                  'cleanup_end': a['clock']['observation_end'], 'observed_start': origin,
                  'normal_closed_at': origin, 'final_closed_at': origin, 'error_type': None,
                  'cleanup_mode': 'observation_and_bounded_wait_only'}
        for key in ('successful_observation', 'spawn_attempted', 'spawn_returned', 'natural_exit',
                    'process_reaped', 'process_group_absent', 'streams_closed', 'selector_closed',
                    'stdout_eof', 'stderr_eof', 'mutating_signals_disabled', 'no_mutating_signals'):
            caller[key] = True
        for key in ('cleanup_attempted', 'timed_out', 'parent_timer_elapsed', 'cleanup_ownership_unknown',
                    'failed_unknown_child_state', 'spawn_ownership_unknown', 'output_overflow', 'term_attempted',
                    'kill_attempted', 'forced_termination_supported', 'requires_separate_child_inspection'):
            caller[key] = False
        observation = Path(roots['observation'])
        call = self.write(observation / 'CALLER.json', caller)
        streams = {'stdout': self.write(observation / 'stdout.bin', {'status': 'collected', 'producer': producer})['pin'],
                   'stderr': self.write(observation / 'stderr.bin', b'')['pin']}
        obs = self.write(observation / 'OBSERVATION.json', {'status': 'complete', 'source': cap['pin'],
            'authority': cap['authority_pin'], 'caller': caller, 'caller_artifact': call, 'streams': streams,
            'producer': producer, 'schedule': observed_schedule, 'resource_inventory': {'public': {'empty': True}, 'private': {'empty': True}},
            'observed_end': origin})
        outer_doc = {'schema': 'neural042_external_outer_completion_v1', 'realm': 'actual_original_tool_capture',
            'issuer': a['issuer'], 'source': cap['pin'], 'authority': cap['authority_pin'], 'observation': obs,
            'exit_code': 0, 'natural_exit': True, 'streams_complete': True, 'observed_after_outer_return': True,
            'completed_at': origin, 'capture_artifacts': [evidence]}
        if mutation == 'incomplete_capture': outer_doc['streams_complete'] = False
        completion = self.write(operator / 'OUTER.json', outer_doc)
        self.score_path = observation / 'SCORE.json'
        grading = {'observation': obs, 'reference_targets': self.targets, 'output': str(self.score_path), 'outer_completion': completion}
        late = {'schema': 'neural042_actual_grading_v1', 'realm': 'actual_external_evidence', 'qualified': True,
            'issuer': a['issuer'], 'task_id': 'NEURAL-042', 'source_manifest': cap['pin'],
            'production_authority': cap['authority_pin'], 'selection': authority.selection_pin(a),
            'evidence': [evidence_relative], 'grading': grading}
        self.config['grading'] = self.write(operator / 'GRADING.json', late)
        original_capture, original_recheck = grade.capture, grade.source_recheck
        target_paths = {d['path'] for d in self.targets.values()}
        def traced_capture(path, *args, **kwargs):
            if str(path) in target_paths:
                self.assertIn('producer_admitted', self.trace)
                self.assertIn('source_rechecked', self.trace)
                self.trace.append('target:' + str(path))
            return original_capture(path, *args, **kwargs)
        def traced_recheck(*args):
            original_recheck(*args)
            self.trace.append('source_rechecked')
        def admitted_fixture(*args):
            # Only the full producer admission is doubled. The exact public
            # report validator is still required before any protected target.
            for report in reports.values(): contracts.report(report, ROSTER)
            self.trace.append('producer_admitted')
            return {'targets': self.targets, 'projection': {'people': ROSTER},
                    'producer': {'disposition': {}}, 'reports': reports}
        grade.capture, grade.source_recheck = traced_capture, traced_recheck
        if not full and mutation != 'real_producer_refusal': grade.admit = admitted_fixture

    def run_entry(self, mutation=None):
        def captured_loader(*args):
            captured = self.bootstrap.load(*args)
            self.fixture(captured, mutation)
            return captured
        return self.entry.main(self.config, captured_loader, {'reserved': 0, 'observed': 0, 'attempted': []})

    def test_matching_reports_through_captured_grade_role(self):
        result = self.run_entry()
        self.assertEqual(result['status'], 'graded')
        doc = json.loads(self.score_path.read_text())
        self.assertEqual(len(doc['panels']), 8)
        self.assertTrue(doc['independent_references_agree'])
        for p in doc['panels'].values():
            self.assertEqual(p['original_O_reconstruction']['primary_equal_endpoint_mae'], 0.0)
            self.assertTrue(p['original_O_reconstruction']['full_numerical_agreement'])
        self.assertEqual(sum(x.startswith('target:') for x in self.trace), 4)
        self.assertFalse(doc['causal_or_native_understanding_claim'])

    def test_group_ci_and_p_change_secondary_not_primary(self):
        self.run_entry('group')
        doc = json.loads(self.score_path.read_text())
        for p in doc['panels'].values():
            result = p['original_O_reconstruction']
            self.assertEqual(result['primary_equal_endpoint_mae'], 0.0)
            self.assertFalse(result['full_numerical_agreement'])
            self.assertEqual(result['groups'][2]['absolute_error']['ci95'], [.75, .5])
            self.assertAlmostEqual(result['groups'][2]['absolute_error']['sign_flip_p'], .999)

    def assert_refusal(self, mutation, message, *, no_targets):
        with self.assertRaisesRegex(ValueError, message): self.run_entry(mutation)
        self.assertFalse(self.score_path.exists())
        if no_targets: self.assertFalse(any(x.startswith('target:') for x in self.trace))

    def test_malformed_candidate_support_refused_before_targets(self):
        self.assert_refusal('malformed_candidate', 'group/person support equality', no_targets=True)

    def test_malformed_target_support_refused(self):
        self.assert_refusal('malformed_target', 'group/person support equality', no_targets=False)

    def test_independent_reference_group_disagreement_refused(self):
        self.assert_refusal('reference_disagreement', 'independent full report agreement', no_targets=False)

    def test_incomplete_original_capture_refused_before_targets(self):
        self.assert_refusal('incomplete_capture', 'original independent outer completion', no_targets=True)

    def test_required_gate_refusal_precedes_targets(self):
        self.assert_refusal('missing_gate', 'required actual gate unavailable', no_targets=True)

    def test_inactive_authority_refuses_before_targets(self):
        self.assert_refusal('inactive', 'not qualified', no_targets=True)

    def test_real_producer_admission_refuses_generated_shortcut(self):
        self.assert_refusal('real_producer_refusal', 'exact full source/authority/input closure', no_targets=True)

    def test_complete_score_cap_still_refuses(self):
        self.assert_refusal('score_cap', 'complete score/diagnostic publication cap', no_targets=False)

    def test_selected_launch_reaches_real_producer_refusal_without_target_read(self):
        context = {'origin': self.config['origin'], 'deadline': self.config['bootstrap_deadline'],
                   'read_cap': self.config['source_read_cap'], 'read_reserved': 0,
                   'read_observed': 0, 'attempted_paths': []}
        captured = self.bootstrap.load(str(RUNTIME), str(MANIFEST), self.config['manifest'], context)
        self.fixture(captured, 'real_producer_refusal')
        self.config.update(bootstrap_source=captured['manifest']['files']['program/bootstrap.py'],
                           entry_source=captured['manifest']['files']['program/entry.py'],
                           launch_source_read_cap=1 << 20)
        # Release only test-loaded modules before using the real original launcher;
        # its fresh graph must not see duplicate captured modules.
        sys.meta_path[:] = self.finders
        for name in set(sys.modules) - self.modules:
            value = sys.modules.get(name)
            if str(getattr(value, '__file__', '')).startswith(str(RUNTIME)) or name in ('program', 'preparation'):
                sys.modules.pop(name, None)
        launch = module(HERE / 'launch.py', '_selected_launch_actual')
        original_open = os.open
        target_paths = {d['path'] for d in self.targets.values()}
        opened_targets = []
        def observed_open(path, *args, **kwargs):
            if str(path) in target_paths: opened_targets.append(str(path))
            return original_open(path, *args, **kwargs)
        stdout = io.StringIO()
        with patch('os.open', observed_open), contextlib.redirect_stdout(stdout):
            with self.assertRaises(SystemExit) as refused:
                launch.main([json.dumps(self.config)])
        self.assertEqual(refused.exception.code, 1)
        result = json.loads(stdout.getvalue())
        self.assertEqual(result['status'], 'failed')
        self.assertEqual(result['error_type'], 'Refusal')
        self.assertIsNotNone(result['failure']['role_budget'])
        self.assertFalse(opened_targets)
        self.assertFalse(self.score_path.exists())

    def run_complete_selected_launcher(self, mutation):
        context = {'origin': self.config['origin'], 'deadline': self.config['bootstrap_deadline'],
                   'read_cap': self.config['source_read_cap'], 'read_reserved': 0,
                   'read_observed': 0, 'attempted_paths': []}
        captured = self.bootstrap.load(str(RUNTIME), str(MANIFEST), self.config['manifest'], context)
        self.fixture(captured, 'full_' + mutation)
        self.config.update(bootstrap_source=captured['manifest']['files']['program/bootstrap.py'],
                           entry_source=captured['manifest']['files']['program/entry.py'],
                           launch_source_read_cap=1 << 20)
        # Execute the declared selected caller itself in a fresh interpreter.
        # No patches, test hook, admission double or inherited captured module.
        argv = [sys.executable if i == 0 else json.dumps(self.config) if arg == '{original_role_configuration_json}' else arg
                for i, arg in enumerate(LAUNCH_ARGV)]
        self.assertEqual(LAUNCH_ARGV.count('{original_role_configuration_json}'), 1)
        result = subprocess.run(argv, cwd=HERE.parents[4], capture_output=True, text=True, timeout=20)
        self.assertFalse(result.stderr, result.stderr)
        return result, json.loads(result.stdout)

    def test_real_selected_launcher_matches_full_generated_producer(self):
        result, response = self.run_complete_selected_launcher('match')
        self.assertEqual(result.returncode, 0, response)
        self.assertEqual(response['status'], 'graded')
        score = json.loads(self.score_path.read_text())
        self.assertEqual(len(score['panels']), 8)
        for panel in score['panels'].values():
            compared = panel['original_O_reconstruction']
            self.assertEqual(compared['primary_equal_endpoint_mae'], 0.0)
            self.assertTrue(compared['full_numerical_agreement'])
        self.assertFalse(score['causal_or_native_understanding_claim'])

    def test_real_selected_launcher_group_error_preserves_primary(self):
        result, response = self.run_complete_selected_launcher('group')
        self.assertEqual(result.returncode, 0, response)
        score = json.loads(self.score_path.read_text())
        for panel in score['panels'].values():
            compared = panel['original_O_reconstruction']
            self.assertEqual(compared['primary_equal_endpoint_mae'], 0.0)
            self.assertFalse(compared['full_numerical_agreement'])
            self.assertEqual(compared['groups'][2]['absolute_error']['ci95'], [.75, .5])
            self.assertAlmostEqual(compared['groups'][2]['absolute_error']['sign_flip_p'], .999)

    def test_real_selected_launcher_preserves_subnormal_primary_mae(self):
        result, response = self.run_complete_selected_launcher('tiny')
        self.assertEqual(result.returncode, 0, response)
        score = json.loads(self.score_path.read_text())
        for panel in score['panels'].values():
            compared = panel['original_O_reconstruction']
            self.assertEqual(compared['primary_equal_endpoint_mae'], 5e-324)
            self.assertTrue(compared['full_numerical_agreement'])

    def test_real_selected_launcher_bounds_large_finite_secondary_mean(self):
        result, response = self.run_complete_selected_launcher('large')
        self.assertEqual(result.returncode, 0, response)
        score = json.loads(self.score_path.read_text())
        for panel in score['panels'].values():
            compared = panel['original_O_reconstruction']
            self.assertEqual(compared['primary_equal_endpoint_mae'], 0.0)
            self.assertFalse(compared['full_numerical_agreement'])
            for endpoint in compared['endpoints'].values():
                self.assertEqual(endpoint['mae']['gamma_power'], 1e308)

    def test_real_selected_launcher_refuses_malformed_generated_support(self):
        result, response = self.run_complete_selected_launcher('malformed_candidate')
        self.assertEqual(result.returncode, 1)
        self.assertEqual(response['status'], 'failed')
        self.assertEqual(response['error_type'], 'Refusal')
        self.assertFalse(self.score_path.exists())

    def test_current_launcher_rejects_predecessor_selection(self):
        launch = module(HERE / 'launch.py', '_selected_launcher')
        old = module(PREDECESSOR / 'program/launch_code.py', '_historical_launcher')
        self.assertEqual(launch.CODE, old.CODE)
        config = {**self.config, 'source_root': str(PREDECESSOR)}
        with self.assertRaisesRegex(ValueError, 'selected current programme root'):
            launch.main([json.dumps(config)])

    def test_frozen_source_and_execute_body_preserved(self):
        old = json.loads((PREDECESSOR / 'RUNTIME_SOURCE_V3.json').read_text())
        current = json.loads(MANIFEST.read_text())
        for name, desc in old['files'].items():
            self.assertEqual(pin((PREDECESSOR / name).read_bytes()), desc)
            if name != 'program/grade.py': self.assertEqual(current['files'][name], desc)
        self.assertEqual((RUNTIME / 'program/grade.py').read_text().split('def execute(', 1)[1],
                         (PREDECESSOR / 'program/grade.py').read_text().split('def execute(', 1)[1])
        def unchanged_comparison(path):
            tree = ast.parse(path.read_bytes())
            return [ast.dump(node) for node in tree.body if not isinstance(node, ast.FunctionDef) or node.name != '_mean']
        self.assertEqual(unchanged_comparison(RUNTIME / 'program/comparison.py'),
                         unchanged_comparison(HERE.parent / 'report-scoring-v2/comparison.py'))
        self.assertEqual(set(current['files']) - set(old['files']), {'program/comparison.py'})


if __name__ == '__main__':
    unittest.main()
