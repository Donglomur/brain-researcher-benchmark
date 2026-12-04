"""NEURAL-007 cache-free, fixed RF reference; scientific imports occur only in main.

Each fresh invocation regenerates all six training recordings' epoch-local
features and fits one RF. No cached features, model predictions or query labels.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import stat
import sys
import time
import types

HELPERS = {
    'packet_io.py': (8439, 'a2da7dd1c135af5927660f12b4e2bf73107f6e56f0186953599b7ddbb70cd6e4'),
    'schema_features.py': (7261, '2bcacc0d4376591ecedb354978b2c15204ad9d34736ed7de3e9e57fbf43a11d6'),
    'fixed_rf.py': (6036, 'e6558cae4b20adcccd25ffaaae6021b98422457f8dda7b7fca82b407bb9cf25f'),
}
TRAIN = (('train-001', 2630), ('train-002', 2740), ('train-003', 2690),
         ('train-004', 2740), ('train-005', 2740), ('train-006', 2750))
QUERY = {'development-001': 2780, 'development-002': 2670}
ROLES = {'training_raw_signals': 'signals.npy',
         'training_raw_clock': 'clock.npz',
         'training_raw_manifest': 'manifest.json',
         'training_labels': None}
BLOCK_EPOCHS = 64
CLASSES = ('W', 'N1', 'N2', 'N3', 'R')


def need(ok, message):
    if not ok:
        raise ValueError(message)


def lock(row):
    value = {key: row[key] for key in ('bytes', 'sha256')}
    need(type(value['bytes']) is int and value['bytes'] > 0 and
         type(value['sha256']) is str and
         re.fullmatch('[0-9a-f]{64}', value['sha256']) is not None,
         'Positive integer byte count and lowercase SHA256')
    return value


def validate_case(manifest):
    """Pure metadata admission; never opens descriptor paths."""
    need(type(manifest) is dict and set(manifest) ==
         {'schema_version', 'case_id', 'epochs', 'raw', 'training_files'},
         'Exact cache-free case keys; no common_model or query labels')
    need(manifest['schema_version'] == 'sleep-cachefree-program-case-v1', 'Cache-free case version')
    case, n = manifest['case_id'], manifest['epochs']
    need(type(case) is str and case in QUERY and type(n) is int and n == QUERY[case],
         'One complete exposed query recording')
    raw = manifest['raw']
    need(type(raw) is dict and set(raw) == {'manifest.json', 'signals.npy', 'clock.npz'},
         'Exact query raw-file locks')
    for value in raw.values():
        need(type(value) is dict and set(value) == {'bytes', 'sha256'}, 'Exact raw lock keys')
        lock(value)
    rows = manifest['training_files']
    need(type(rows) is list and len(rows) == 24, 'Exactly six raw-plus-label training packets')
    grouped = {case: {} for case, _ in TRAIN}
    counts = dict(TRAIN)
    for row in rows:
        need(type(row) is dict and set(row) ==
             {'bytes', 'sha256', 'case_id', 'epochs', 'role', 'mount_destination'},
             'Exact training descriptor keys')
        c, role = row['case_id'], row['role']
        need(type(c) is str and c in grouped and type(role) is str and role in ROLES and
             role not in grouped[c] and type(row['epochs']) is int and row['epochs'] == counts[c],
             'Unique fixed training person/role/epoch count')
        expected = ('/training/labels/' + c + '_labels.npz' if role == 'training_labels'
                    else '/training/raw/' + c + '/' + ROLES[role])
        need(row['mount_destination'] == expected, 'Literal training mount destination')
        lock(row)
        grouped[c][role] = row
    need(all(set(items) == set(ROLES) for items in grouped.values()), 'All four roles for all six people')
    return grouped


def block_ranges(n):
    need(type(n) is int and n > 0, 'Positive epoch count')
    for left in range(0, n, BLOCK_EPOCHS):
        yield left, min(n, left + BLOCK_EPOCHS)


def load_helpers():
    """Authenticate only three public SOURCE files, then load their exact bytes."""
    root = Path('/public/tools')
    need(root.is_dir() and not root.is_symlink() and
         {p.name for p in root.iterdir()} == set(HELPERS), 'Only three declared public helpers')
    result = []
    for filename, (size, sha) in HELPERS.items():
        path = root / filename
        need(all(not p.is_symlink() for p in (path, *path.parents)), 'Ordinary public source path')
        before = path.lstat()
        # The runtime supplies read-only binds. Host SOURCE mode bits need not
        # be 0444: bind read-only is distinct from the host inode's mode.
        need(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and
             before.st_size == size, 'Ordinary exact-size public source')
        with path.open('rb') as handle:
            body = handle.read(size + 1)
        need(len(body) == size and hashlib.sha256(body).hexdigest() == sha, 'Pinned public helper bytes')
        name = '_neural007_' + filename[:-3]
        module = types.ModuleType(name)
        module.__file__ = str(path)
        sys.modules[name] = module
        exec(compile(body, str(path), 'exec'), module.__dict__)
        result.append(module)
    return tuple(result)


def features_from_raw(root, case, n, locks, packet, feature_module, np):
    """Validate raw bytes, then use exactly one mmap and at most 64 epochs per block."""
    starts, clock, checked_values = packet.raw_packet(root, case, n, locks)
    x = np.empty((n, 21), dtype=np.float64)
    values = np.load(root / 'signals.npy', mmap_mode='r', allow_pickle=False, max_header_size=4096)
    covered = 0
    try:
        need(values.shape == (3, n * 3000) and values.dtype == np.dtype('<f8') and
             values.flags.c_contiguous, 'Same validated raw geometry and volts dtype')
        for left, right in block_ranges(n):
            epochs = values[:, left * 3000:right * 3000].reshape(3, right - left, 3000).transpose(1, 0, 2)
            block = feature_module.signal_features(epochs)
            need(block.shape == (right - left, 3, 6) and np.isfinite(block).all(), 'Finite complete feature block')
            x[left:right, :18] = block.reshape(right - left, 18)
            x[left:right, 18:] = clock[left:right]
            covered += right - left
            del epochs, block
    finally:
        # No view or raw mapping is retained across people, including exceptions.
        if 'epochs' in locals():
            del epochs
        if 'block' in locals():
            del block
        mapping = getattr(values, '_mmap', None)
        if mapping is not None:
            mapping.close()
        del values
    need(covered == n and checked_values == n * 9000 and np.isfinite(x).all(), 'All full-clock epochs regenerated')
    return x, checked_values


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    need(args.input == Path('/input') and args.out == Path('/output'), 'Fixed existing route paths')
    need(args.input.is_dir() and not args.input.is_symlink() and
         {p.name for p in args.input.iterdir()} == {'case.json', 'raw'}, 'Raw-only active input, no model/features/labels')
    need(args.out.is_dir() and not args.out.is_symlink() and not any(args.out.iterdir()), 'Empty output directory')
    sys.dont_write_bytecode = True
    started = time.monotonic()
    packet, feature_module, fixed = load_helpers()
    import numpy as np
    import scipy
    import sklearn
    from sklearn.ensemble import RandomForestClassifier
    # Exact case SOURCE is pinned and read-only bound by the runtime. Retain
    # the helper's sealed-file requirements for every actual raw/label input.
    manifest = packet.json_read(args.input / 'case.json', readonly=False)
    grouped = validate_case(manifest)
    need(tuple(packet.CASES) == TRAIN and tuple(fixed.CLASSES) == CLASSES, 'Pinned helper scientific roster')
    need({p.name for p in Path('/training').iterdir()} == {'raw', 'labels'} and
         {p.name for p in Path('/training/raw').iterdir()} == {c for c, _ in TRAIN} and
         {p.name for p in Path('/training/labels').iterdir()} == {c + '_labels.npz' for c, _ in TRAIN},
         'No training caches or engineered feature files mounted')
    total = sum(n for _, n in TRAIN)
    x_train = np.empty((total, 21), dtype=np.float64)
    y_train = np.empty(total, dtype=np.int64)
    mask_train = np.empty(total, dtype=np.bool_)
    offset, checked = 0, 0
    for case, n in TRAIN:
        items = grouped[case]
        raw = {filename: lock(items[role]) for role, filename in ROLES.items() if filename is not None}
        x, count = features_from_raw(Path('/training/raw') / case, case, n, raw, packet, feature_module, np)
        labels = packet.npz_read(Path('/training/labels') / (case + '_labels.npz'),
                                 lock(items['training_labels']), packet.label_spec(n))
        y, mask = labels['stage'], labels['score_mask']
        need(np.array_equal(labels['epoch_id'], packet.canonical_ids(case, n)) and
             np.isin(y, [-1, 0, 1, 2, 3, 4]).all() and np.array_equal(mask, y >= 0),
             'Complete canonical training labels and unchanged validity mask')
        x_train[offset:offset + n] = x
        y_train[offset:offset + n] = y
        mask_train[offset:offset + n] = mask
        offset += n
        checked += count
        del x, labels, y, mask
    need(offset == total == 16290, 'Full six-person training support')
    before_fit = time.monotonic()
    model = fixed.fit_one(RandomForestClassifier, x_train, y_train, mask_train)
    fit_seconds = time.monotonic() - before_fit
    case, n = manifest['case_id'], manifest['epochs']
    x_query, active_checked = features_from_raw(args.input / 'raw', case, n, manifest['raw'], packet, feature_module, np)
    probability = fixed.probabilities(model, x_query)
    need(probability.shape == (n, 5) and np.isfinite(probability).all(), 'Complete active five-class output')
    output = args.out / 'predictions.npz'
    with output.open('xb') as handle:
        np.savez(handle, class_order=np.asarray(CLASSES),
                 **{case + '__epoch_id': packet.canonical_ids(case, n), case + '__probabilities': probability})
    need(output.stat().st_size <= 400000, 'Canonical output byte cap')
    print(json.dumps({'status': 'cachefree_fixed_rf_complete', 'case_id': case, 'query_epochs': n,
        'training_people': 6, 'training_full_epochs': total, 'valid_training_epochs': int(mask_train.sum()),
        'masked_training_epochs': int((~mask_train).sum()), 'feature_count': 21, 'block_epochs': BLOCK_EPOCHS,
        'verified_training_signal_values': checked, 'verified_query_signal_values': active_checked,
        'fits': 1, 'hyperparameter_trials': 0, 'cached_feature_reads': 0, 'cached_model_reads': 0,
        'query_label_reads': 0, 'parameters': fixed.PARAMETERS, 'fit_wall_seconds': fit_seconds,
        'wall_seconds': time.monotonic() - started,
        'versions': {'numpy': np.__version__, 'scipy': scipy.__version__, 'sklearn': sklearn.__version__},
        'scope': 'six training people; one exposed development person; no reserved-participant inference'},
        allow_nan=False), flush=True)


if __name__ == '__main__':
    main()
