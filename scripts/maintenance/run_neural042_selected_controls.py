#!/usr/bin/env python3
"""Run the exact registry-selected NEURAL-042 generated suite; no scientific run."""
import argparse
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import stat
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
PACKAGE = 'benchmarks/neural/NEURAL-042/implementations/programme-runtime-v2'
EXPECTED_IDS = ['neural042_registry_selection_controls.RegistrySelectionTests.test_maintained_consumer_selects_current_captured_role', 'neural042_selected_role_controls.SelectedEntryTests.test_complete_score_cap_still_refuses', 'neural042_selected_role_controls.SelectedEntryTests.test_current_launcher_rejects_predecessor_selection', 'neural042_selected_role_controls.SelectedEntryTests.test_frozen_source_and_execute_body_preserved', 'neural042_selected_role_controls.SelectedEntryTests.test_group_ci_and_p_change_secondary_not_primary', 'neural042_selected_role_controls.SelectedEntryTests.test_inactive_authority_refuses_before_targets', 'neural042_selected_role_controls.SelectedEntryTests.test_incomplete_original_capture_refused_before_targets', 'neural042_selected_role_controls.SelectedEntryTests.test_independent_reference_group_disagreement_refused', 'neural042_selected_role_controls.SelectedEntryTests.test_malformed_candidate_support_refused_before_targets', 'neural042_selected_role_controls.SelectedEntryTests.test_malformed_target_support_refused', 'neural042_selected_role_controls.SelectedEntryTests.test_matching_reports_through_captured_grade_role', 'neural042_selected_role_controls.SelectedEntryTests.test_real_producer_admission_refuses_generated_shortcut', 'neural042_selected_role_controls.SelectedEntryTests.test_real_selected_launcher_bounds_large_finite_secondary_mean', 'neural042_selected_role_controls.SelectedEntryTests.test_real_selected_launcher_group_error_preserves_primary', 'neural042_selected_role_controls.SelectedEntryTests.test_real_selected_launcher_matches_full_generated_producer', 'neural042_selected_role_controls.SelectedEntryTests.test_real_selected_launcher_preserves_subnormal_primary_mae', 'neural042_selected_role_controls.SelectedEntryTests.test_real_selected_launcher_refuses_malformed_generated_support', 'neural042_selected_role_controls.SelectedEntryTests.test_required_gate_refusal_precedes_targets', 'neural042_selected_role_controls.SelectedEntryTests.test_selected_launch_reaches_real_producer_refusal_without_target_read']


def need(ok, message):
    if not ok: raise ValueError(message)


def body(path, cap=1 << 20):
    for parent in reversed(path.parents): need(stat.S_ISDIR(parent.lstat().st_mode), 'ordinary source ancestors')
    before = path.lstat()
    need(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and before.st_size <= cap, 'bounded ordinary source')
    with path.open('rb') as stream: raw = stream.read(cap + 1)
    after = path.lstat()
    stamp = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns)
    need(len(raw) == before.st_size and stamp(before) == stamp(after), 'stable source bytes')
    return raw


def verify_source(root, expected_bytes, expected_sha256):
    package = root / PACKAGE
    raw = body(package / 'CURRENT_SOURCE.json')
    need(len(raw) == expected_bytes and hashlib.sha256(raw).hexdigest() == expected_sha256, 'reviewed current-source pin')
    current = json.loads(raw)
    need(current['task_id'] == 'NEURAL-042' and current['execution_authority'] is False and current['scientific_qualification'] is False, 'source-only current selection')
    files = current['files']; need(type(files) is dict and len(files) == 56, 'complete reviewed package census')
    actual = set()
    for directory, dirs, names in os.walk(package, followlinks=False):
        for name in dirs: need(not (Path(directory) / name).is_symlink(), 'no package directory aliases')
        for name in names: actual.add((Path(directory) / name).relative_to(package).as_posix())
    need(actual == set(files) | {'CURRENT_SOURCE.json'}, 'exact package membership')
    total = len(raw)
    for name, pin in files.items():
        need(not Path(name).is_absolute() and '..' not in Path(name).parts and str(Path(name)) == name, 'canonical source member')
        raw = body(package / name); total += len(raw)
        need(total <= 1 << 20 and pin == {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}, 'complete bounded source pin')
    return total


def flatten(suite):
    for item in suite:
        if type(item) is unittest.TestSuite: yield from flatten(item)
        elif isinstance(item, unittest.TestCase): yield item
        else: raise ValueError('ordinary exact unittest suite required')


class StrictResult(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs); self.started = []; self.stopped = []; self.successful = []
    def startTest(self, test): self.started.append(test.id()); super().startTest(test)
    def stopTest(self, test): self.stopped.append(test.id()); super().stopTest(test)
    def addSuccess(self, test): self.successful.append(test.id()); super().addSuccess(test)


def run(root, source_bytes, source_sha256, expected_count):
    need(expected_count == len(EXPECTED_IDS) == 19 and len(set(EXPECTED_IDS)) == 19, 'exact reviewed19-method census')
    total = verify_source(root, source_bytes, source_sha256)
    spec = importlib.util.spec_from_file_location('neural042_registry_selection_controls', root / PACKAGE / 'tests/test_registry_selection.py')
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    loader = unittest.TestLoader(); suite = loader.loadTestsFromModule(module)
    ids = [test.id() for test in flatten(suite)]
    need(not loader.errors and ids == EXPECTED_IDS, 'selected suite differs from reviewed ordered census')
    result = unittest.TextTestRunner(verbosity=2, failfast=True, resultclass=StrictResult).run(suite)
    report = {'schema': 'neural042-selected-controls/v1', 'source_bytes': total, 'discovered_ids': ids,
              'tests_run': result.testsRun, 'started_ids': result.started, 'stopped_ids': result.stopped,
              'successful_ids': result.successful, 'failures': len(result.failures), 'errors': len(result.errors),
              'skips': len(result.skipped), 'expected_failures': len(result.expectedFailures),
              'unexpected_successes': len(result.unexpectedSuccesses), 'scientific_qualification': False}
    print(json.dumps(report, sort_keys=True))
    need(result.testsRun == 19 and result.started == result.stopped == result.successful == EXPECTED_IDS
         and not (result.errors or result.failures or result.skipped or result.expectedFailures or result.unexpectedSuccesses)
         and result.wasSuccessful(), 'all19 selected methods must start, stop and succeed exactly once')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-bytes', type=int, required=True)
    parser.add_argument('--source-sha256', required=True)
    parser.add_argument('--expected-count', type=int, required=True)
    args = parser.parse_args()
    run(ROOT, args.source_bytes, args.source_sha256, args.expected_count)
