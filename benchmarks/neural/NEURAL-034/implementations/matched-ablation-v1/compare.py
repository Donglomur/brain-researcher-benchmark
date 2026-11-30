"""Paired existing-endpoint contrasts from explicitly bound grading reports.

This operator component never runs a grader or reads private labels. A selected
grading manifest and its receipts bind report bytes to the sealed submissions;
these are trusted operator consistency records, not independent attestations.
"""
import argparse
import math
from pathlib import Path

import collection as c
import projection as p

MANIFEST_SCHEMA = 'neural034-ablation-grading-manifest/v1'
RECEIPT_SCHEMA = 'neural034-ablation-grading-receipt/v1'
COMPARISON_SCHEMA = 'neural034-ablation-comparison/v1'
METRICS = ('balanced_accuracy', 'log_loss')
CASES_PIN = {'bytes': 10543, 'sha256': '0434344482bf833d27cd1c385daea0449032e6c62920557ffa2b7c665294e0c2'}
GRADER_PIN = {'bytes': 6091, 'sha256': 'e48954a3b0e6ab44fbe4ad393b2716a31151bd8c2362e472bc0fef99bee2b5e6'}
DIRECTIONS = {'balanced_accuracy': 'higher', 'log_loss': 'lower'}
ERRORS = (OSError, ValueError, TypeError, KeyError, IndexError, OverflowError, UnicodeError, RecursionError)


def _metrics(value):
    c.closed(value, METRICS, 'Both unchanged co-primary endpoints required')
    p.need(all(type(value[k]) in (int, float) and math.isfinite(value[k]) for k in METRICS) and
           0 <= value['balanced_accuracy'] <= 1 and value['log_loss'] >= 0,
           'Finite original endpoint ranges required')
    return value


def _grade(body):
    value = p.decode(body)
    c.closed(value, ('status', 'score', 'co_primary_metrics', 'directions', 'per_mouse',
                     'signed_candidate_minus_reference', 'reference_metrics', 'private_targets_decoded',
                     'candidate_program_replayed', 'candidate_code_executed', 'scientific_success_threshold',
                     'scientific_success', 'full_contract_qualified', 'scope'),
             'Exact unchanged registered-grader report fields required')
    p.need(value['status'] == 'scored' and c.same(value['directions'], DIRECTIONS) and
           value['private_targets_decoded'] is True and value['candidate_program_replayed'] is False and
           value['candidate_code_executed'] is False and value['scientific_success_threshold'] is None and
           value['scientific_success'] is None and value['full_contract_qualified'] is False,
           'Original static-scoring report without success/qualification promotion required')
    _metrics(value['score'])
    p.need(c.same(value['score'], value['co_primary_metrics']), 'Both co-primary endpoint copies must agree')
    rows = value['per_mouse']
    p.need(type(rows) is list and len(rows) == 7, 'All seven original per-mouse scores required')
    per_fold = {}
    for row in rows:
        c.closed(row, ('fold', *METRICS), 'Exact per-mouse endpoint fields required')
        fold = row['fold']
        p.need(type(fold) is int and 0 <= fold < 7 and fold not in per_fold,
               'Seven distinct held-mouse fold identities required')
        per_fold[fold] = _metrics({key: row[key] for key in METRICS})
    means = {key: math.fsum(per_fold[fold][key] for fold in range(7)) / 7 for key in METRICS}
    p.need(c.same(value['score'], means), 'Original equal-mouse mean must match all seven scores')
    p.need(type(value['reference_metrics']) is dict and type(value['signed_candidate_minus_reference']) is dict and
           set(value['reference_metrics']) == set(value['signed_candidate_minus_reference']),
           'Retained original fixed-reference fields required')
    for name, reference in value['reference_metrics'].items():
        _metrics(reference)
        expected = {key: value['score'][key] - reference[key] for key in METRICS}
        p.need(c.same(expected, value['signed_candidate_minus_reference'][name]),
               'Original signed fixed-reference differences changed')
    return {'summary': value['score'], 'per_fold': per_fold}


def _file(entry, filename):
    c.closed(entry, ('file', 'bytes', 'sha256'), 'Exact grading artifact descriptor required')
    p.need(entry['file'] == filename, 'Fixed arm-specific grading filename required')
    return c.content_pin({key: entry[key] for key in ('bytes', 'sha256')}, c.METADATA_CAP)


def _manifest(grading_dir, selected_sha256, collection_pin, source_pin):
    root = c.path(grading_dir)
    body = p.read(root / 'GRADING.json', c.METADATA_CAP)
    p.need(type(selected_sha256) is str and p.pin(body)['sha256'] == selected_sha256,
           'Externally selected grading manifest identity required')
    value = p.decode(body)
    c.closed(value, ('schema', 'collection', 'source', 'cases', 'grader', 'arms'),
             'Exact grading manifest fields required')
    p.need(value['schema'] == MANIFEST_SCHEMA and c.same(value['collection'], collection_pin) and
           c.same(value['source'], source_pin) and c.same(value['cases'], CASES_PIN) and
           c.same(value['grader'], GRADER_PIN), 'Grading manifest source/collection/roster/grader binding required')
    rows = value['arms']
    p.need(type(rows) is list and len(rows) == 6, 'Every arm needs a grading disposition')
    filenames = {'GRADING.json'}
    for arm, row in zip(p.ARM_ORDER, rows, strict=True):
        c.closed(row, ('arm', 'receipt', 'report'), 'Exact per-arm grading artifact fields required')
        p.need(row['arm'] == arm, 'Original six-arm grading order required')
        if row['receipt'] is None or row['report'] is None:
            p.need(row['receipt'] is row['report'] is None, 'Missing grade requires both artifact fields absent')
            continue
        _file(row['receipt'], arm + '.receipt.json')
        _file(row['report'], arm + '.report.json')
        filenames.update((row['receipt']['file'], row['report']['file']))
    p.need(root.is_dir() and {item.name for item in root.iterdir()} == filenames,
           'Only selected grading manifest, receipts and reports permitted')
    return root, value, p.pin(body)


def _bound_grade(grading_root, entry, collected, collection_pin, source_pin):
    p.need(collected['status'] == 'complete_unqualified' and collected['submission'] is not None,
           'All 140 planned responses required before this arm can be compared')
    p.need(entry['receipt'] is not None and entry['report'] is not None, 'Bound grading evidence missing')
    arm = collected['arm']
    receipt_pin = _file(entry['receipt'], arm + '.receipt.json')
    report_pin = _file(entry['report'], arm + '.report.json')
    receipt = p.decode(p.read(grading_root / entry['receipt']['file'], c.METADATA_CAP, receipt_pin))
    submission_pin = {key: collected['submission'][key] for key in ('bytes', 'sha256')}
    expected = {'schema': RECEIPT_SCHEMA, 'arm': arm, 'collection': collection_pin,
                'source': source_pin, 'submission': submission_pin, 'cases': CASES_PIN,
                'grader': GRADER_PIN, 'report': report_pin,
                'binding_scope': 'trusted_operator_consistency_only'}
    p.need(c.same(receipt, expected), 'Exact report-to-arm/submission/roster/source/collection binding required')
    body = p.read(grading_root / entry['report']['file'], c.METADATA_CAP, report_pin)
    return _grade(body), {'receipt': receipt_pin, 'report': report_pin, 'submission': submission_pin}


def contrast_pairs():
    pairs = []
    for access in ('direct_visual', 'numerical_tools'):
        for left, right in (('combined', 'behavior_only'), ('combined', 'calcium_only'),
                            ('calcium_only', 'behavior_only')):
            pairs.append((left + '.' + access, right + '.' + access))
    for mode in ('calcium_only', 'behavior_only', 'combined'):
        pairs.append((mode + '.direct_visual', mode + '.numerical_tools'))
    return pairs


def _contrasts(grades):
    result = []
    for left, right in contrast_pairs():
        row = {'left': left, 'right': right, 'required_cases': 140, 'required_mice': 7,
               'sign': 'left_minus_right', 'directions': dict(DIRECTIONS)}
        if left not in grades or right not in grades:
            result.append({**row, 'status': 'incomplete', 'per_mouse': None,
                           'equal_mouse_difference': None,
                           'reason': 'Both complete same-roster arms and bound grader reports are required'})
            continue
        per_mouse = [{'fold': fold, **{key: grades[left]['per_fold'][fold][key] -
                      grades[right]['per_fold'][fold][key] for key in METRICS}} for fold in range(7)]
        means = {key: math.fsum(item[key] for item in per_mouse) / 7 for key in METRICS}
        result.append({**row, 'status': 'complete_unqualified', 'per_mouse': per_mouse,
                       'equal_mouse_difference': means, 'reason': None})
    return result


def compare(attempt_root, submission_dir, grading_dir, expected_grading_sha256, output, *, expected_source=None):
    """Write one immutable comparison, retaining missing or mismatched arms."""
    output = c.path(output)
    roots = [c.path(value) for value in (attempt_root, submission_dir, grading_dir)]
    p.need(output.parent.is_dir() and not output.exists() and
           all(output != root and root not in output.parents and output not in root.parents for root in roots),
           'Fresh comparison file outside retained input trees required')
    grades, arms, errors = {}, [], []
    collection_pin = grading_pin = source_pin = None
    try:
        attempt, collected, collection_pin = c.load_collection(attempt_root, submission_dir, expected_source=expected_source)
        source_pin = attempt['source']
        root, manifest, grading_pin = _manifest(grading_dir, expected_grading_sha256, collection_pin, source_pin)
        for entry, arm in zip(manifest['arms'], collected['arms'], strict=True):
            try:
                grade, binding = _bound_grade(root, entry, arm, collection_pin, source_pin)
            except ERRORS as error:
                arms.append({'arm': arm['arm'], 'status': 'incomplete', 'required_cases': 140,
                             'summary': None, 'binding': None, 'reason': str(error)[:500]})
            else:
                grades[arm['arm']] = grade
                arms.append({'arm': arm['arm'], 'status': 'complete_unqualified', 'required_cases': 140,
                             'summary': grade['summary'], 'binding': binding, 'reason': None})
    except ERRORS as error:
        errors.append({'error_type': type(error).__name__, 'reason': str(error)[:500]})
        grades = {}
        arms = [{'arm': arm, 'status': 'incomplete', 'required_cases': 140,
                 'summary': None, 'binding': None, 'reason': 'Collection or grading-manifest binding incomplete'}
                for arm in p.ARM_ORDER]
    contrasts = _contrasts(grades)
    result = {'schema': COMPARISON_SCHEMA,
              'status': 'complete_unqualified' if len(grades) == 6 else 'incomplete',
              'collection': collection_pin, 'grading_manifest': grading_pin, 'source': source_pin,
              'cases': dict(CASES_PIN), 'grader': dict(GRADER_PIN), 'counts': dict(c.COUNTS),
              'arms': arms, 'contrasts': contrasts, 'errors': errors,
              'qualification': dict(p.QUALIFICATION), 'protected_targets_read': False,
              'grader_executed': False, 'new_primary_metric': None, 'scientific_success_threshold': None,
              'scientific_success': None,
              'interpretation': 'Existing co-primary endpoints and all seven paired mouse differences only. '
               'Behavior-only similarity is compatible with behavioral-cue reliance, not equivalence or absence '
               'of calcium information. Access differences include representation and computational access; '
               'they are not tools-only causal effects. Repeated windows/exposures are not independent mice.'}
    p.write_new(output, p.encode(result))
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-sha256', required=True)
    parser.add_argument('--repository-root', type=Path)
    parser.add_argument('--attempt', type=Path, required=True)
    parser.add_argument('--submissions', type=Path, required=True)
    parser.add_argument('--grading', type=Path, required=True)
    parser.add_argument('--grading-sha256', required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    source = p.package_identity(args.source_sha256, args.repository_root)
    result = compare(args.attempt, args.submissions, args.grading, args.grading_sha256, args.output,
                     expected_source=source)
    print(p.encode(result).decode(), end='')
    return 0 if result['status'] == 'complete_unqualified' else 2


if __name__ == '__main__':
    raise SystemExit(main())
