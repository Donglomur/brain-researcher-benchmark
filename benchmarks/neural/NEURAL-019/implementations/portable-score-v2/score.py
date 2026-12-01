"""Portable trusted artifact scorer for the unchanged NEURAL-019 endpoint.

Explicit operator paths replace historical mounts. Only prediction data is read;
this is not a candidate-code sandbox or a participant programme lifecycle.
"""
from pathlib import Path
import hashlib
import argparse
import importlib.util
import io
import stat
import tempfile
import json
import math
import os
import platform
import resource
import sys
import time
sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
import numpy as np
import scipy

LEGACY = HERE.parent / 'registered-runtime'
_LAUNCHER_PATH = Path(__file__).resolve()
MAX_LAUNCHER_BYTES = 262144
SOURCE_PINS = {
    'io_contract.py': '6498192c2621cb6bb904e11d1c8b17addf172a1c89021adbb0245f4ab89ee849',
    'reference_core.py': '68593eb7b48498e74763e150ef84c07a1cbfea573016cd49add682a5e28cc647',
    'assets.json': '9ea00068637bd7a3fc18e28bb149c55863188bf6c1724d147cd1d1b683423b95',
}


def verified_source(name):
    path = LEGACY / name
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != SOURCE_PINS[name]:
        raise ValueError('Historical source pin changed: ' + name)
    return raw


def load_module(name):
    path = LEGACY / (name + '.py')
    raw = verified_source(name + '.py')
    spec = importlib.util.spec_from_file_location('_neural019_v2_' + name, path)
    module = importlib.util.module_from_spec(spec)
    exec(compile(raw, str(path), 'exec'), module.__dict__)
    return module


contract = load_module('io_contract')
metric = load_module('reference_core')
ASSETS = json.loads(verified_source('assets.json'))

ARMS = ('phase_only', 'raw137', 'pca10', 'random10')
REFERENCE_FREEZE = '4d004f6bc17b0b26713759ed9b6bb20a53ddfef7e25f90ca56586ac2e8698555'
REFERENCE_FILES = {'selection.json', 'phase_only.npz', 'raw137.npz', 'pca10.npz',
                   'random10.npz', 'raw137_model.npz', 'pca10_model.npz', 'random10_model.npz'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha256_text(value):
    return type(value) is str and len(value) == 64 and all(c in '0123456789abcdef' for c in value)


def pinned(path, pin, cap):
    require(type(pin['bytes']) is int and 0 < pin['bytes'] <= cap and sha256_text(pin['sha256']),
            'Invalid bounded asset pin')
    path = contract.regular(path, cap)
    # Parse only this bounded, immutable capture, never a later path read.
    # In particular, private assets are still captured only after validation.
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as source:
        opened = os.fstat(source.fileno())
        require(stat.S_ISREG(opened.st_mode) and opened.st_nlink == 1
                and opened.st_size == pin['bytes'], 'Bounded pinned asset required')
        raw = source.read(pin['bytes'] + 1)
    require(len(raw) == pin['bytes'] and hashlib.sha256(raw).hexdigest() == pin['sha256'],
            'Pinned operator/public asset changed: ' + str(path))
    return raw



def observe_launcher_source():
    """Bounded file observation, not an attestation of the interpreter's code."""
    try:
        with _LAUNCHER_PATH.open('rb') as source:
            before = os.fstat(source.fileno())
            require(stat.S_ISREG(before.st_mode) and 0 < before.st_size <= MAX_LAUNCHER_BYTES,
                    'Bounded portable launcher source required')
            raw = source.read(MAX_LAUNCHER_BYTES + 1)
            after = os.fstat(source.fileno())
    except OSError as exc:
        raise ValueError('Portable launcher source unavailable for observation') from exc
    fields = ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns')
    require(len(raw) == before.st_size
            and all(getattr(before, key) == getattr(after, key) for key in fields),
            'Portable launcher source changed during observation')
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest()}


try:
    _INITIAL_LAUNCHER_OBSERVATION = observe_launcher_source()
except ValueError:
    # Keep evaluate's ordinary error receipt available when observation failed.
    _INITIAL_LAUNCHER_OBSERVATION = None


def execution_provenance():
    return {
        'schema': 'neural019-portable-execution-observation/v1',
        'launcher_source_at_module_initialization':
            None if _INITIAL_LAUNCHER_OBSERVATION is None else dict(_INITIAL_LAUNCHER_OBSERVATION),
        'launcher_source_checks': {'before_evaluation': None, 'after_evaluation': None},
        'observed_environment': {
            'python_implementation': sys.implementation.name,
            'python_version': platform.python_version(),
            'numpy_version': np.__version__,
            'scipy_version': scipy.__version__,
            'os': sys.platform,
            'machine': platform.machine(),
        },
        'observation_scope': 'trusted_host_file_and_version_observations',
        'executed_bytes_attested': False,
        'environment_isolation_attested': False,
        'authentic_parity_attested': False,
    }


def check_launcher_source(provenance, phase):
    provenance['launcher_source_checks'][phase] = False
    require(_INITIAL_LAUNCHER_OBSERVATION is not None,
            'Portable launcher source observation unavailable at module initialization')
    require(observe_launcher_source() == _INITIAL_LAUNCHER_OBSERVATION,
            'Portable launcher source changed after module initialization')
    provenance['launcher_source_checks'][phase] = True


def score_value(value, name):
    require(value is None or (type(value) in (int, float) and math.isfinite(value)),
            'Nonfinite or invalid score: ' + name)
    return None if value is None else float(value)


def difference(candidate, reference, name):
    if candidate is None or reference is None:
        return None
    return score_value(candidate - reference, name)


def close_reference_value(value, independent, name):
    value = score_value(value, name)
    independent = score_value(independent, 'independent ' + name)
    if value is None or independent is None:
        require(value is None and independent is None, 'Reference undefined-state mismatch: ' + name)
    else:
        require(abs(value - independent) <= 1e-10 + 1e-10 * abs(independent),
                'Reference arithmetic receipt mismatch: ' + name)
    return value


def qualified_reference(assets, reference_grade, reference_commit):
    """Read only pinned reference evidence, after the candidate validation gate."""
    grade_raw = pinned(reference_grade, assets['private']['reference_grade'], 2000000)
    commit_raw = pinned(reference_commit, assets['private']['reference_commit'], 262144)
    grade = json.loads(grade_raw)
    commit = json.loads(commit_raw)
    require(assets['reference_source_freeze'] == REFERENCE_FREEZE
            and commit['source_freeze_sha256'] == REFERENCE_FREEZE
            and commit['status'] == 'predictions_frozen_before_private_grade'
            and commit['producer_removed_and_absent'] is True
            and sha256_text(commit['producer_execution_sha256'])
            and set(commit['files']) == REFERENCE_FILES, 'Exact stopped/frozen four-stream reference lineage required')
    for pin in commit['files'].values():
        require(type(pin['bytes']) is int and 0 < pin['bytes'] <= 3000000
                and sha256_text(pin['sha256']), 'Invalid committed reference output identity')
    require(grade['status'] == 'scored_with_independent_arithmetic_check'
            and grade['scientific_score_computed'] is True
            and grade['all_public_submissions_validated_before_targets'] is True
            and grade['target_loader_invocations'] == 1 and grade['new_fits'] == 0
            and grade['pass_threshold'] is None and grade['trial_count'] == 126
            and grade['groups'] == 8 and grade['units'] == 'm/s'
            and set(grade['metrics']) == set(ARMS) and set(grade['validations']) == set(ARMS),
            'Qualified complete four-arm reference grade required')
    independent = grade['independent_arithmetic']
    require(independent['passed'] is True and independent['checks'] == 704
            and independent['trials'] == 126 and independent['groups'] == 8
            and independent['fits_performed_by_auditor'] == 0
            and independent['reference_core_imported_by_auditor'] is False
            and independent['tolerance'] == {'absolute': 1e-10, 'relative_to_independent_value': 1e-10}
            and set(independent['metrics']) == set(ARMS), 'Pinned scalar-arithmetic qualification required')
    held = assets['held_trial_types']
    require(type(held) is list and len(held) == 8 and all(type(value) is int for value in held)
            and len(set(held)) == 8, 'Exactly eight frozen assessment groups required')
    values = {}
    group_counts = None
    for arm in ARMS:
        validation = grade['validations'][arm]
        require(validation['status'] == 'public_submission_valid' and validation['cases'] == 126
                and validation['bins'] == 140 and validation['axes'] == ['x', 'y']
                and validation['units'] == 'm/s' and validation['target_loader_invocations'] == 0,
                'Reference public-submission qualification missing: ' + arm)
        row = grade['metrics'][arm]
        scalar_row = independent['metrics'][arm]
        entries = row['per_type']
        require(len(entries) == 8 and all(type(item['trial_type']) is int
                and type(item['trials']) is int and item['trials'] > 0 for item in entries),
                'Reference group identities/counts invalid')
        counts = {item['trial_type']: item['trials'] for item in entries}
        require(set(counts) == set(held) and sum(counts.values()) == 126,
                'Reference omitted or duplicated an assessment group')
        require(group_counts is None or counts == group_counts, 'Reference group counts differ across arms')
        group_counts = counts
        macro = close_reference_value(row['macro_r2'], scalar_row['macro_r2'], arm + ' macro')
        pooled = close_reference_value(row['pooled']['uniform_axis_r2'],
                                       scalar_row['pooled']['uniform_axis_r2'], arm + ' pooled')
        require(type(row['defined']) is bool and row['defined'] == (macro is not None),
                'Reference defined-state mismatch')
        values[arm] = {'macro_r2': macro, 'pooled_uniform_axis_r2': pooled}
    return values, group_counts


def frozen_submission(source, destination, expected_sha256):
    source = contract.regular(source, contract.MAX_BYTES)
    destination = Path(destination)
    digest = hashlib.sha256()
    total = 0
    with source.open('rb') as incoming, destination.open('xb') as outgoing:
        while block := incoming.read(65536):
            total += len(block)
            require(total <= contract.MAX_BYTES, 'Candidate grew beyond the submission cap')
            digest.update(block)
            outgoing.write(block)
    destination.chmod(0o400)
    require(digest.hexdigest() == expected_sha256, 'Candidate changed after SHA256 binding')
    return destination


def evaluate(action, submission, public_packet, *, private_targets=None,
             reference_grade=None, reference_commit=None):
    """Evaluate explicit files; validate mode never resolves or opens private paths.

    File pins are fixed by the unchanged registration, not caller-supplied input.
    A private temporary copy binds candidate bytes before parsing. The full public
    counts tensor is never materialized; only five public identity fields load.
    """
    start = time.monotonic()
    stage = 'execution_provenance'
    result = {'candidate_id': 'NEURAL-019', 'status': 'started', 'prediction_contract_valid': False,
              'candidate_code_executed': False, 'target_loader_invocations': 0, 'new_fits': 0,
              'implementation': 'portable-score-v2', 'source_pins': SOURCE_PINS,
              'execution_scope': 'trusted_artifact_scoring_no_candidate_programme',
              'scientific_score_computed': False, 'scientific_success': None,
              'scientific_success_threshold': None}
    try:
        result['execution_provenance'] = execution_provenance()
        check_launcher_source(result['execution_provenance'], 'before_evaluation')
        stage = 'operator_inputs'
        require(action in ('score', 'validate'), 'Action must be score or validate')
        assets = ASSETS
        require(assets['candidate_id'] == 'NEURAL-019', 'Exact task asset manifest required')
        public_raw = pinned(public_packet, assets['public']['packet'], 65000000)
        with np.load(io.BytesIO(public_raw), allow_pickle=False) as packet:
            public = {key: packet['assessment_trial_ids' if key == 'trial_ids' else key]
                      for key in ('trial_ids', 'velocity_left_edges_ms', 'velocity_axes',
                                  'velocity_units', 'panel_fingerprint')}
        del public_raw
        stage = 'candidate_validation'
        source = contract.regular(submission, contract.MAX_BYTES)
        expected = contract.sha(source)
        with tempfile.TemporaryDirectory(prefix='neural019-artifact-') as scratch:
            frozen = frozen_submission(source, Path(scratch).resolve() / 'submission.npz', expected)
            prediction, validation = contract.validate_candidate(contract.candidate_npz(frozen), public)
        result.update(prediction_contract_valid=True, validation=validation, submission_sha256=expected)
        if action == 'validate':
            stage = 'execution_provenance'
            check_launcher_source(result['execution_provenance'], 'after_evaluation')
            result.update(status='valid_prediction_contract', units='m/s', private_assets_read=False)
            return result, 0
        stage = 'private_score'
        require(all(path is not None for path in (private_targets, reference_grade, reference_commit)),
                'Score requires explicit private target and reference paths')
        references, reference_counts = qualified_reference(assets, reference_grade, reference_commit)
        gold_raw = pinned(private_targets, assets['private']['targets'], 1000000)
        result['target_loader_invocations'] = 1
        with np.load(io.BytesIO(gold_raw), allow_pickle=False) as archive:
            gold = {key: archive[key] for key in archive.files}
        del gold_raw
        require(set(gold) == {'velocity', 'trial_ids', 'trial_types', 'velocity_left_edges_ms',
                             'velocity_axes', 'velocity_units', 'panel_fingerprint'},
                'Exact private target field allowlist required')
        require(all(np.array_equal(gold[key], value) for key, value in public.items()),
                'Exact private/public trial, axis, clock, unit and fingerprint join required')
        require(gold['velocity'].shape == (126, 140, 2) and gold['velocity'].dtype == np.dtype('float64')
                and np.isfinite(gold['velocity']).all(), 'Exact finite target geometry required')
        groups = gold['trial_types']
        require(groups.shape == (126,) and groups.dtype.kind in 'iu'
                and set(groups.tolist()) == set(assets['held_trial_types']),
                'All eight frozen assessment groups required')
        counts = {int(group): int(np.count_nonzero(groups == group)) for group in np.unique(groups)}
        require(counts == reference_counts, 'Candidate target panel and reference group counts differ')
        metrics = metric.metrics(gold['velocity'], prediction, groups)
        macro = score_value(metrics['macro_r2'], 'candidate macro')
        pooled = score_value(metrics['pooled']['uniform_axis_r2'], 'candidate pooled')
        signed = {'candidate_minus_' + arm:
                  {'macro_r2': difference(macro, values['macro_r2'], arm + ' macro difference'),
                   'pooled_uniform_axis_r2': difference(pooled, values['pooled_uniform_axis_r2'],
                                                       arm + ' pooled difference')}
                  for arm, values in references.items()}
        stage = 'execution_provenance'
        check_launcher_source(result['execution_provenance'], 'after_evaluation')
        result.update(status='scored', scientific_score_computed=True, metrics=metrics,
                      primary_metric=macro, metric_name='equal_group_macro_uniform_axis_r2',
                      higher_is_better=True, reference_values=references, signed_differences=signed,
                      units='m/s', trial_count=126, groups=8,
                      panel_fingerprint=contract.scalar(public['panel_fingerprint']),
                      reference_lineage={'source_freeze_sha256': REFERENCE_FREEZE,
                                         'grade_sha256': assets['private']['reference_grade']['sha256'],
                                         'commit_sha256': assets['private']['reference_commit']['sha256'],
                                         'prior_independent_arithmetic_checks': 704,
                                         'reference_predictions_recomputed': False},
                      reference_scope='Fixed authored development references; no published SOTA or scientific acceptance floor',
                      limits=['One macaque/session; maze groups and trials are not independent animals.',
                              'Historical public MC_Maze source; prior017/018 use and current movement-reference assessment are exposed.',
                              'Retrospective movement-aligned task with symmetric neural and target filters; not causal or online.',
                              'PCA10 versus random10 is the matched reference contrast; raw137 has different feature capacity.',
                              'Prediction accuracy does not establish biological mechanisms, true latent states or native LLM understanding.'])
        return result, 0
    except Exception as exc:
        result.update(status='invalid_submission' if stage == 'candidate_validation' else 'scoring_error',
                      error=type(exc).__name__ + ': ' + str(exc), scientific_score_computed=False)
        return result, 2
    finally:
        usage = resource.getrusage(resource.RUSAGE_SELF)
        result['resources'] = {'elapsed_seconds': time.monotonic() - start,
                               'cpu_seconds_including_imports': usage.ru_utime + usage.ru_stime,
                               'peak_rss_bytes': usage.ru_maxrss * (1 if sys.platform == 'darwin' else 1024)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=('validate', 'score'))
    parser.add_argument('--submission', required=True)
    parser.add_argument('--public-packet', required=True)
    parser.add_argument('--private-targets')
    parser.add_argument('--reference-grade')
    parser.add_argument('--reference-commit')
    parser.add_argument('--output', required=True)
    args = parser.parse_args(argv)
    private_paths = (args.private_targets, args.reference_grade, args.reference_commit)
    if args.action == 'score' and any(path is None for path in private_paths):
        parser.error('score requires --private-targets, --reference-grade and --reference-commit')
    if args.action == 'validate' and any(path is not None for path in private_paths):
        parser.error('validate does not accept private assets')
    output = Path(args.output).absolute()
    # Reserve the destination before any target is read. No overwrite or linked parent.
    require(all(not path.is_symlink() for path in (output, *output.parents)),
            'Linked output path rejected')
    with output.open('x') as destination:
        value, code = evaluate(args.action, args.submission, args.public_packet,
                               private_targets=args.private_targets,
                               reference_grade=args.reference_grade,
                               reference_commit=args.reference_commit)
        json.dump(value, destination, indent=2, allow_nan=False)
        destination.write('\n')
        destination.flush()
        os.fsync(destination.fileno())
    print(json.dumps({'status': value['status'], 'exit_code': code}))
    return code


if __name__ == '__main__':
    raise SystemExit(main())
