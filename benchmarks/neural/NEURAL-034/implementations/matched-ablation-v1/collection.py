"""Serialized operator retention for 42 ablation contexts; no provider or grader.

One response slot is consumed before its first supplied file is read. Content
pins establish consistency, not custody or first-provider-response attestation.
"""
import argparse
import math
import os
from pathlib import Path
import re
import stat

import projection as p

RESPONSE_SCHEMA = 'neural034-ablation-response/v1'
ATTEMPT_SCHEMA = 'neural034-ablation-attempt/v1'
CAPTURE_SCHEMA = 'neural034-ablation-capture/v1'
COLLECTION_SCHEMA = 'neural034-ablation-collection/v1'
METADATA_CAP, RESPONSE_CAP = 262144, 100000
FOLDS, PER_FOLD = 7, 20
FAILURES = {'missing', 'timeout', 'provider_error', 'delivery_failure'}
ROOT_FILES = {'ATTEMPT.json', 'slots', 'COLLECTION_STARTED.json', 'COLLECTION.json'}
COUNTS = {'arms': 6, 'contexts': 42, 'unique_cases': 140,
          'required_predictions': 840, 'visual_image_exposures': 2940}


def closed(value, fields, message):
    p.need(type(value) is dict and set(value) == set(fields), message)


def same(left, right):
    return p.encode(left) == p.encode(right)


def path(value):
    result = Path(value)
    p.need(result.is_absolute(), 'Explicit absolute operator path required')
    return p.plain(result)


def content_pin(value, cap=2**30):
    p.descriptor(value, cap)
    return value


def ids(values):
    p.need(type(values) is list and len(values) == PER_FOLD and
           all(type(q) is str and re.fullmatch('[0-9a-f]{24}', q) for q in values) and
           len(set(values)) == PER_FOLD, 'Twenty unique opaque query IDs required')
    return values


def slot_identity(arm, fold):
    p.need(type(arm) is str and arm in p.ARM_ORDER and
           type(fold) is int and 0 <= fold < FOLDS, 'Exact declared arm and fold required')
    return arm, fold


def request_id(value):
    p.need(type(value) is str and re.fullmatch('[0-9a-f]{32}', value), 'Opaque request identity required')
    return value


def _cap(attempt):
    frozen = p.selection(attempt['selection'])
    cap = frozen['inference']['max_response_bytes']
    p.need(type(cap) is int and 0 < cap <= RESPONSE_CAP, 'Bounded frozen response cap required')
    return cap


def _presentation(root, arm, fold, expected=None):
    root = path(root)
    body = p.read(root / 'RECEIPT.json', METADATA_CAP, expected)
    receipt, public = p.verify_bundle(root, expected=p.pin(body))
    p.need(same(receipt, p.decode(body)) and receipt['schema'] == 'neural034-ablation-bundle/v1' and
           receipt['status'] == 'prepared' and receipt['arm'] == arm and
           type(receipt['fold']) is int and receipt['fold'] == fold,
           'Exact verified arm/fold bundle required')
    mode, access = arm.split('.')
    p.need(receipt['observation_mode'] == mode and receipt['access'] == access and
           same(receipt['qualification'], p.QUALIFICATION), 'Bound observation/access identity required')
    for field in ('source', 'input', 'manifest'):
        content_pin(receipt[field])
    ids(receipt['query_ids'])
    request_id(receipt['request_id'])
    p.need(type(public) is dict and public.get('request_id') == receipt['request_id'],
           'Verified participant request must match bundle')
    return receipt, p.pin(body)


def freeze_attempt(bundle_roots, attempt_root, *, expected_source=None):
    """Seal ARM_ORDER × folds 0..6 before any response is accepted."""
    p.need(type(bundle_roots) in (list, tuple) and len(bundle_roots) == 42,
           'Exactly 42 bundles in declared arm/fold order required')
    roots = [path(value) for value in bundle_roots]
    root = path(attempt_root)
    p.need(len(set(roots)) == 42 and root.parent.is_dir() and not root.exists(),
           'Distinct bundles and fresh attempt required')
    p.need(all(root != item and root not in item.parents and item not in root.parents for item in roots),
           'Disjoint attempt and presentation trees required')
    rows, requests, fold_ids, fold_inputs = [], set(), {}, {}
    source = frozen = None
    for index, folder in enumerate(roots):
        arm, fold = p.ARM_ORDER[index // FOLDS], index % FOLDS
        receipt, identity = _presentation(folder, arm, fold)
        if source is None:
            source, frozen = receipt['source'], receipt['selection']
        p.need(same(source, receipt['source']) and same(frozen, receipt['selection']),
               'All 42 contexts require the same selected source and global budget')
        if fold not in fold_ids:
            fold_ids[fold] = receipt['query_ids']
            fold_inputs[fold] = receipt['input']
        p.need(receipt['query_ids'] == fold_ids[fold], 'Identical ordered case support across arms required')
        p.need(same(receipt['input'], fold_inputs[fold]),
               'Identical original input packet per fold across all arms required')
        p.need(receipt['request_id'] not in requests, 'Fresh request identity for every context required')
        requests.add(receipt['request_id'])
        rows.append({'arm': arm, 'fold': fold, 'bundle_root': str(folder), 'bundle': identity,
                     'request_id': receipt['request_id'], 'query_ids': receipt['query_ids']})
    p.need(len({q for values in fold_ids.values() for q in values}) == 140,
           'No query identity may cross held-mouse folds')
    if expected_source is not None:
        p.need(same(source, content_pin(expected_source)), 'Selected package source identity mismatch')
    attempt = {'schema': ATTEMPT_SCHEMA, 'status': 'frozen', 'source': source,
               'selection': p.selection(frozen), 'slots': rows, 'counts': dict(COUNTS),
               'qualification': dict(p.QUALIFICATION)}
    _cap(attempt)
    root.mkdir(mode=0o700)
    (root / 'slots').mkdir(mode=0o700)
    for arm in p.ARM_ORDER:
        (root / 'slots' / arm).mkdir(mode=0o700)
    p.write_new(root / 'ATTEMPT.json', p.encode(attempt))
    return attempt


def load_attempt(attempt_root, *, expected_source=None, allow_closed=False):
    root = path(attempt_root)
    p.need(root.is_dir() and {item.name for item in root.iterdir()} <= ROOT_FILES,
           'Exact operator attempt inventory required')
    body = p.read(root / 'ATTEMPT.json', METADATA_CAP)
    value = p.decode(body)
    closed(value, ('schema', 'status', 'source', 'selection', 'slots', 'counts', 'qualification'),
           'Exact attempt fields required')
    p.need(value['schema'] == ATTEMPT_SCHEMA and value['status'] == 'frozen' and
           same(value['counts'], COUNTS) and same(value['qualification'], p.QUALIFICATION),
           'Complete unqualified frozen attempt required')
    content_pin(value['source'])
    if expected_source is not None:
        p.need(same(value['source'], content_pin(expected_source)), 'Selected package source mismatch')
    _cap(value)
    rows = value['slots']
    p.need(type(rows) is list and len(rows) == 42, 'All 42 sealed slots required')
    paths, requests, folds = set(), set(), {}
    for index, row in enumerate(rows):
        closed(row, ('arm', 'fold', 'bundle_root', 'bundle', 'request_id', 'query_ids'),
               'Exact sealed slot fields required')
        arm, fold = p.ARM_ORDER[index // FOLDS], index % FOLDS
        p.need(row['arm'] == arm and type(row['fold']) is int and row['fold'] == fold,
               'Declared arm/fold ordering required')
        folder = path(row['bundle_root'])
        p.need(folder not in paths and root != folder and root not in folder.parents and folder not in root.parents,
               'Distinct disjoint sealed bundle roots required')
        paths.add(folder)
        content_pin(row['bundle'])
        request_id(row['request_id'])
        p.need(row['request_id'] not in requests, 'Unique sealed context requests required')
        requests.add(row['request_id'])
        ids(row['query_ids'])
        if fold not in folds:
            folds[fold] = row['query_ids']
        p.need(folds[fold] == row['query_ids'], 'Identical sealed case support across arms required')
    p.need(len({q for values in folds.values() for q in values}) == 140, 'Disjoint 140-case roster required')
    slots = path(root / 'slots')
    p.need(slots.is_dir() and {item.name for item in slots.iterdir()} == set(p.ARM_ORDER),
           'Exact six arm directories required')
    for arm in p.ARM_ORDER:
        folder = path(slots / arm)
        p.need(folder.is_dir() and {item.name for item in folder.iterdir()} <= {f'{i:02d}' for i in range(7)},
               'Only the seven declared fold slots may exist')
    if not allow_closed:
        p.need(not (root / 'COLLECTION_STARTED.json').exists() and not (root / 'COLLECTION.json').exists(),
               'Attempt closed; responses and collection cannot be replaced')
    return root, value, p.pin(body)


def _reauthenticate(attempt, row):
    receipt, _ = _presentation(row['bundle_root'], row['arm'], row['fold'], row['bundle'])
    p.need(same(receipt['source'], attempt['source']) and
           same(receipt['selection'], attempt['selection']) and
           receipt['request_id'] == row['request_id'] and receipt['query_ids'] == row['query_ids'],
           'Sealed source, budget, request or case support changed')


def validate_response(body, request, query_ids, *, max_bytes=RESPONSE_CAP):
    p.need(type(body) is bytes and type(max_bytes) is int and 0 < max_bytes <= RESPONSE_CAP and
           0 < len(body) <= max_bytes, 'Bounded complete first response required')
    value = p.decode(body)
    closed(value, ('schema', 'request_id', 'probabilities'), 'Exact participant response fields required')
    p.need(value['schema'] == RESPONSE_SCHEMA and value['request_id'] == request,
           'Exact original context request required')
    ids(query_ids)
    rows = value['probabilities']
    p.need(type(rows) is list and len(rows) == PER_FOLD, 'All 20 response rows required')
    result = []
    for row, query in zip(rows, query_ids, strict=True):
        closed(row, ('query_id', 'probability'), 'Exact probability row fields required')
        probability = row['probability']
        p.need(row['query_id'] == query and type(row['query_id']) is str,
               'Original ordered query identity required')
        p.need(type(probability) in (int, float) and math.isfinite(probability) and 0 <= probability <= 1,
               'Finite nonboolean probability in [0,1] required')
        result.append({'query_id': query, 'probability': probability})
    return result


def _prefix(response_path, cap):
    source = path(response_path)
    fd = os.open(source, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        p.need(stat.S_ISREG(before.st_mode) and before.st_nlink == 1, 'Ordinary single-link response file required')
        chunks, remaining = [], cap + 1
        while remaining:
            chunk = os.read(fd, remaining)
            if not chunk:
                break
            chunks.append(chunk)
            remaining -= len(chunk)
        stamp = lambda s: (s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_nlink)
        p.need(stamp(before) == stamp(os.fstat(fd)) == stamp(source.stat()), 'Stable first response required')
        body = b''.join(chunks)
        p.need(len(body) == min(before.st_size, cap + 1), 'Complete bounded response prefix required')
        return body, before.st_size
    finally:
        os.close(fd)


def _reserve(attempt_root, arm, fold, expected_source):
    slot_identity(arm, fold)
    root, attempt, attempt_pin = load_attempt(attempt_root, expected_source=expected_source)
    row = attempt['slots'][p.ARM_ORDER.index(arm) * FOLDS + fold]
    _reauthenticate(attempt, row)
    folder = root / 'slots' / arm / f'{fold:02d}'
    folder.mkdir(mode=0o700)
    return folder, row, attempt_pin, _cap(attempt)


def _record(row, attempt_pin, disposition, raw, detail):
    return {'schema': CAPTURE_SCHEMA, 'arm': row['arm'], 'fold': row['fold'], 'attempt': attempt_pin,
            'bundle': row['bundle'], 'request_id': row['request_id'], 'disposition': disposition,
            'raw': raw, 'detail': detail, 'provider_outcome_attested': False}


def capture_response(attempt_root, arm, fold, response_path, *, expected_source=None):
    folder, row, attempt_pin, cap = _reserve(attempt_root, arm, fold, expected_source)
    try:
        body, source_bytes = _prefix(response_path, cap)
    except (ValueError, OSError) as error:
        record = _record(row, attempt_pin, 'unreadable', None, type(error).__name__)
        p.write_new(folder / 'CAPTURE.json', p.encode(record))
        return record
    p.write_new(folder / 'response.bin', body)
    raw = {**p.pin(body), 'file': 'response.bin', 'source_bytes': source_bytes,
           'complete': source_bytes <= cap}
    if source_bytes > cap:
        disposition, detail = 'oversized', 'bounded_prefix_only'
    else:
        try:
            validate_response(body, row['request_id'], row['query_ids'], max_bytes=cap)
        except (ValueError, TypeError, OverflowError, UnicodeError, RecursionError) as error:
            disposition, detail = 'invalid', type(error).__name__
        else:
            disposition, detail = 'valid', None
    record = _record(row, attempt_pin, disposition, raw, detail)
    p.write_new(folder / 'CAPTURE.json', p.encode(record))
    return record


def record_failure(attempt_root, arm, fold, outcome, *, expected_source=None):
    p.need(type(outcome) is str and outcome in FAILURES, 'Known operator-declared failure outcome required')
    folder, row, attempt_pin, _ = _reserve(attempt_root, arm, fold, expected_source)
    record = _record(row, attempt_pin, outcome, None, 'operator_declared_unattested')
    p.write_new(folder / 'CAPTURE.json', p.encode(record))
    return record


def _retained(root, row, attempt_pin, cap):
    folder = path(root / 'slots' / row['arm'] / f"{row['fold']:02d}")
    disposition = {'arm': row['arm'], 'fold': row['fold'], 'required_cases': PER_FOLD}
    if not folder.exists():
        return {**disposition, 'disposition': 'absent'}, None
    p.need(folder.is_dir(), 'Ordinary response slot directory required')
    names = {item.name for item in folder.iterdir()}
    p.need(names <= {'CAPTURE.json', 'response.bin'}, 'Unexpected response slot file')
    if 'CAPTURE.json' not in names:
        return {**disposition, 'disposition': 'capture_incomplete'}, None
    record = p.decode(p.read(folder / 'CAPTURE.json', METADATA_CAP))
    closed(record, ('schema', 'arm', 'fold', 'attempt', 'bundle', 'request_id', 'disposition',
                    'raw', 'detail', 'provider_outcome_attested'), 'Exact capture receipt required')
    p.need(record['schema'] == CAPTURE_SCHEMA and record['arm'] == row['arm'] and
           type(record['fold']) is int and record['fold'] == row['fold'] and
           same(record['attempt'], attempt_pin) and same(record['bundle'], row['bundle']) and
           record['request_id'] == row['request_id'] and record['provider_outcome_attested'] is False,
           'Capture identity changed')
    state = record['disposition']
    p.need(type(state) is str and state in FAILURES | {'valid', 'invalid', 'oversized', 'unreadable'},
           'Known retained first-response disposition required')
    values = None
    if state in FAILURES | {'unreadable'}:
        p.need(record['raw'] is None and names == {'CAPTURE.json'} and type(record['detail']) is str,
               'Declared failure cannot contain response bytes')
    else:
        raw = record['raw']
        closed(raw, ('file', 'bytes', 'sha256', 'source_bytes', 'complete'), 'Exact retained raw descriptor required')
        p.need(names == {'CAPTURE.json', 'response.bin'} and raw['file'] == 'response.bin' and
               type(raw['bytes']) is int and 0 <= raw['bytes'] <= cap + 1 and
               type(raw['source_bytes']) is int and raw['source_bytes'] >= 0 and type(raw['complete']) is bool,
               'Bounded retained response descriptor required')
        body = p.read(folder / 'response.bin', cap + 1)
        p.need(p.pin(body) == {k: raw[k] for k in ('bytes', 'sha256')}, 'Retained response bytes changed')
        if state == 'oversized':
            p.need(raw['complete'] is False and raw['source_bytes'] > cap and len(body) == cap + 1 and
                   record['detail'] == 'bounded_prefix_only', 'Explicit oversized incomplete prefix required')
        else:
            p.need(raw['complete'] is True and raw['source_bytes'] == len(body) <= cap,
                   'Complete first-response extent required')
            try:
                values = validate_response(body, row['request_id'], row['query_ids'], max_bytes=cap)
            except (ValueError, TypeError, OverflowError, UnicodeError, RecursionError):
                p.need(state == 'invalid' and type(record['detail']) is str, 'Retained valid response no longer validates')
            else:
                p.need(state == 'valid' and record['detail'] is None, 'Invalid response cannot become valid')
    return {**disposition, 'disposition': state}, values


def collect(attempt_root, output_dir, *, expected_source=None):
    """Permanently close all 42 slots; export only seven-complete-fold arms."""
    root, attempt, attempt_pin = load_attempt(attempt_root, expected_source=expected_source)
    output = path(output_dir)
    p.need(output.parent.is_dir() and not output.exists(), 'Fresh external submission directory required')
    protected = [root, *(Path(row['bundle_root']) for row in attempt['slots'])]
    p.need(all(output != item and output not in item.parents and item not in output.parents for item in protected),
           'Submission directory must be outside attempt and input trees')
    output.mkdir(mode=0o700)
    p.write_new(root / 'COLLECTION_STARTED.json', p.encode({'schema': COLLECTION_SCHEMA,
                'attempt': attempt_pin, 'output_dir': str(output)}))
    dispositions, probabilities = [], {arm: [] for arm in p.ARM_ORDER}
    for row in attempt['slots']:
        try:
            _reauthenticate(attempt, row)
            disposition, values = _retained(root, row, attempt_pin, _cap(attempt))
        except (OSError, ValueError, TypeError, KeyError, OverflowError, UnicodeError, RecursionError) as error:
            disposition = {'arm': row['arm'], 'fold': row['fold'], 'required_cases': PER_FOLD,
                           'disposition': 'integrity_failure', 'error_type': type(error).__name__}
            values = None
        dispositions.append(disposition)
        if values is not None:
            probabilities[row['arm']].extend({'fold': row['fold'], **value} for value in values)
    arms = []
    for arm in p.ARM_ORDER:
        valid = sum(row['arm'] == arm and row['disposition'] == 'valid' for row in dispositions)
        submission = None
        if valid == FOLDS:
            p.need(len(probabilities[arm]) == 140, 'Complete original case support required')
            body = p.encode({'schema_version': 1, 'probabilities': probabilities[arm]})
            p.need(len(body) <= RESPONSE_CAP, 'Original common submission byte cap')
            name = arm + '.json'
            p.write_new(output / name, body)
            submission = {'file': name, **p.pin(body)}
        arms.append({'arm': arm, 'status': 'complete_unqualified' if valid == 7 else 'incomplete',
                     'required_cases': 140, 'valid_folds': valid, 'valid_cases': valid * PER_FOLD,
                     'submission': submission})
    complete = sum(row['status'] == 'complete_unqualified' for row in arms)
    report = {'schema': COLLECTION_SCHEMA, 'status': 'complete_unqualified' if complete == 6 else 'incomplete',
              'attempt': attempt_pin, 'source': attempt['source'], 'counts': dict(COUNTS),
              'slots': dispositions, 'arms': arms, 'complete_arms': complete,
              'qualification': dict(p.QUALIFICATION), 'protected_targets_read': False,
              'scientific_scoring_performed': False}
    p.write_new(root / 'COLLECTION.json', p.encode(report))
    return report


def load_collection(attempt_root, submission_dir, *, expected_source=None):
    """Validate sealed public outputs without grading or decoding protected labels."""
    root, attempt, attempt_pin = load_attempt(attempt_root, expected_source=expected_source, allow_closed=True)
    body = p.read(root / 'COLLECTION.json', METADATA_CAP)
    report = p.decode(body)
    closed(report, ('schema', 'status', 'attempt', 'source', 'counts', 'slots', 'arms', 'complete_arms',
                    'qualification', 'protected_targets_read', 'scientific_scoring_performed'),
           'Exact collection report fields required')
    p.need(report['schema'] == COLLECTION_SCHEMA and same(report['attempt'], attempt_pin) and
           same(report['source'], attempt['source']) and same(report['counts'], COUNTS) and
           same(report['qualification'], p.QUALIFICATION) and report['protected_targets_read'] is False and
           report['scientific_scoring_performed'] is False, 'Original sealed collection binding required')
    output = path(submission_dir)
    started = p.decode(p.read(root / 'COLLECTION_STARTED.json', METADATA_CAP))
    p.need(same(started, {'schema': COLLECTION_SCHEMA, 'attempt': attempt_pin, 'output_dir': str(output)}),
           'Selected submission directory differs from sealed collection')
    slots = report['slots']
    p.need(type(slots) is list and len(slots) == 42 and type(report['arms']) is list and len(report['arms']) == 6,
           'Complete six-arm/42-slot disposition ledger required')
    for original, row in zip(attempt['slots'], slots, strict=True):
        p.need(type(row) is dict, 'Typed slot disposition required')
        fields = {'arm', 'fold', 'required_cases', 'disposition'}
        if row.get('disposition') == 'integrity_failure':
            fields.add('error_type')
        closed(row, fields, 'Exact slot disposition required')
        p.need(row['arm'] == original['arm'] and type(row['fold']) is int and row['fold'] == original['fold'] and
               type(row['required_cases']) is int and row['required_cases'] == PER_FOLD and
               type(row['disposition']) is str and row['disposition'] in
               FAILURES | {'valid', 'invalid', 'oversized', 'unreadable', 'absent', 'capture_incomplete', 'integrity_failure'},
               'Complete original slot identities required')
    files = set()
    for arm, row in zip(p.ARM_ORDER, report['arms'], strict=True):
        closed(row, ('arm', 'status', 'required_cases', 'valid_folds', 'valid_cases', 'submission'),
               'Exact collected arm fields required')
        valid = sum(item['arm'] == arm and item['disposition'] == 'valid' for item in slots)
        p.need(row['arm'] == arm and type(row['required_cases']) is int and row['required_cases'] == 140 and
               type(row['valid_folds']) is int and row['valid_folds'] == valid and
               type(row['valid_cases']) is int and row['valid_cases'] == valid * PER_FOLD and
               row['status'] == ('complete_unqualified' if valid == 7 else 'incomplete'),
               'All seven folds required for each complete arm')
        if valid != 7:
            p.need(row['submission'] is None, 'Incomplete arm cannot expose submission')
            continue
        descriptor = row['submission']
        closed(descriptor, ('file', 'bytes', 'sha256'), 'Exact submission descriptor required')
        p.need(descriptor['file'] == arm + '.json', 'Exact arm submission filename required')
        identity = {k: descriptor[k] for k in ('bytes', 'sha256')}
        content_pin(identity, RESPONSE_CAP)
        submission = p.decode(p.read(output / descriptor['file'], RESPONSE_CAP, identity))
        closed(submission, ('schema_version', 'probabilities'), 'Original submission schema required')
        p.need(type(submission['schema_version']) is int and submission['schema_version'] == 1 and
               type(submission['probabilities']) is list and len(submission['probabilities']) == 140,
               'Complete 140-row common submission required')
        expected = [(r['fold'], q) for r in attempt['slots'] if r['arm'] == arm for q in r['query_ids']]
        for supplied, (fold, query) in zip(submission['probabilities'], expected, strict=True):
            closed(supplied, ('fold', 'query_id', 'probability'), 'Exact common probability fields required')
            prob = supplied['probability']
            p.need(type(supplied['fold']) is int and supplied['fold'] == fold and supplied['query_id'] == query and
                   type(prob) in (int, float) and math.isfinite(prob) and 0 <= prob <= 1,
                   'Original complete ordered probability support required')
        files.add(descriptor['file'])
    p.need(output.is_dir() and {item.name for item in output.iterdir()} == files,
           'Only sealed complete-arm submissions permitted')
    complete = sum(row['status'] == 'complete_unqualified' for row in report['arms'])
    p.need(type(report['complete_arms']) is int and report['complete_arms'] == complete and
           report['status'] == ('complete_unqualified' if complete == 6 else 'incomplete'),
           'Collection completion must reflect all six arms')
    return attempt, report, p.pin(body)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-sha256', required=True)
    parser.add_argument('--repository-root', type=Path)
    commands = parser.add_subparsers(dest='action', required=True)
    freeze = commands.add_parser('freeze')
    freeze.add_argument('--bundle', action='append', type=Path, required=True)
    freeze.add_argument('--attempt', type=Path, required=True)
    capture = commands.add_parser('capture')
    capture.add_argument('--attempt', type=Path, required=True)
    capture.add_argument('--arm', choices=p.ARM_ORDER, required=True)
    capture.add_argument('--fold', type=int, choices=range(7), required=True)
    capture.add_argument('--response', type=Path, required=True)
    failure = commands.add_parser('failure')
    failure.add_argument('--attempt', type=Path, required=True)
    failure.add_argument('--arm', choices=p.ARM_ORDER, required=True)
    failure.add_argument('--fold', type=int, choices=range(7), required=True)
    failure.add_argument('--outcome', choices=sorted(FAILURES), required=True)
    finish = commands.add_parser('collect')
    finish.add_argument('--attempt', type=Path, required=True)
    finish.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    source = p.package_identity(args.source_sha256, args.repository_root)
    if args.action == 'freeze':
        result = freeze_attempt(args.bundle, args.attempt, expected_source=source)
    elif args.action == 'capture':
        result = capture_response(args.attempt, args.arm, args.fold, args.response, expected_source=source)
    elif args.action == 'failure':
        result = record_failure(args.attempt, args.arm, args.fold, args.outcome, expected_source=source)
    else:
        result = collect(args.attempt, args.output, expected_source=source)
    print(p.encode(result).decode(), end='')


if __name__ == '__main__':
    main()
