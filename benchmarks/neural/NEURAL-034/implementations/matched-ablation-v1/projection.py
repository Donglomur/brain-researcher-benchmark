"""Operator-only matched observation projection. No provider, grader or targets.

Original packets stay private. Each arm receives only its allowlisted arrays or
fixed full-panel images. Generated controls do not establish scientific access.
"""
import argparse
import ast
import hashlib
import io
import json
import math
import os
from pathlib import Path
import secrets
import stat
import struct
import sys
import time
import types
import zipfile

HERE = Path(__file__).resolve().parent
MODES = ('calcium_only', 'behavior_only', 'combined')
ACCESSES = ('direct_visual', 'numerical_tools')
ARM_ORDER = tuple(f'{mode}.{access}' for mode in MODES for access in ACCESSES)
QUALIFICATION = {'provider_delivery': False, 'participant_reset': False,
                 'no_tools': False, 'scientific': False}
FILES = {'projection.py', 'render.py', 'collection.py', 'compare.py', 'test_ablation.py', 'README.md'}
VIEWER = 'benchmarks/neural/NEURAL-034/implementations/fold-viewer-v1/viewer.py'
RASTER = 'benchmarks/neural/NEURAL-077/implementations/visual-viewer-v1/raster.py'
META_CAP, ARRAY_CAP, PNG_CAP = 262144, 5000000, 4194304
SHAPES = {'train_windows': ((120, 300, 12), '<f8'), 'query_windows': ((20, 300, 12), '<f8'),
          'train_behavior': ((120, 300), '<f8'), 'query_behavior': ((20, 300), '<f8'),
          'train_labels': ((120,), '|i1'), 'query_ids': ((20,), '<U24')}
PROMPT = ('Predict experimental context B probability (A=0,B=1) for every query '
          'using the active-fold training observations and labels. The calcium '
          'is author-processed astrocytic fluorescence, not neuronal spikes. '
          'Behavior is an independently observed binary proxy, not the target; '
          'its polarity and provenance remain unresolved. Withheld channels '
          'are unavailable, not zero-valued measurements. No other folds, '
          'conditions, prior answers, private targets or grader feedback may '
          'be available. Fresh participant state is required for every context. '
          'Return one final JSON object with exactly schema, request_id and '
          'probabilities. schema is neural034-ablation-response/v1; copy the '
          'request_id. probabilities contains exactly 20 rows in query order, '
          'each with query_id and finite numeric probability in [0,1].')


def need(value, message):
    if not value:
        raise ValueError(message)


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n').encode()


def decode(body):
    def pairs(rows):
        result = {}
        for key, value in rows:
            need(key not in result, 'Duplicate JSON key')
            result[key] = value
        return result
    return json.loads(body, object_pairs_hook=pairs,
                      parse_constant=lambda _: need(False, 'Nonfinite JSON constant'))


def same(a, b):
    return encode(a) == encode(b)


def pin(body):
    return {'bytes': len(body), 'sha256': hashlib.sha256(body).hexdigest()}


def descriptor(value, cap=ARRAY_CAP):
    need(type(value) is dict and set(value) == {'bytes', 'sha256'} and
         type(value['bytes']) is int and 0 < value['bytes'] <= cap and
         type(value['sha256']) is str and len(value['sha256']) == 64 and
         all(c in '0123456789abcdef' for c in value['sha256']), 'Exact content descriptor required')


def plain(path):
    path = Path(path).absolute()
    need('..' not in path.parts and all(not p.is_symlink() for p in (path, *path.parents)),
         'Ordinary unlinked path required')
    return path


def read(path, cap, expected=None):
    path = plain(path)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    try:
        before = os.fstat(fd)
        need(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and 0 <= before.st_size <= cap,
             'Bounded ordinary single-link file required')
        with os.fdopen(fd, 'rb', closefd=False) as stream:
            body = stream.read(cap + 1)
        fields = ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns', 'st_nlink')
        after, current = os.fstat(fd), path.stat()
        need(len(body) == before.st_size and all(getattr(before, k) == getattr(after, k) ==
             getattr(current, k) for k in fields), 'Stable complete file required')
        need(expected is None or pin(body) == expected, 'Exact content identity required')
        return body
    finally:
        os.close(fd)


def write_new(path, body):
    need(type(body) is bytes, 'Bytes required')
    with plain(path).open('xb') as stream:
        stream.write(body)
    return pin(body)


def package_identity(expected_sha256, repository_root=None):
    body = read(HERE / 'SOURCE.json', 65536)
    need(pin(body)['sha256'] == expected_sha256, 'Externally selected source identity required')
    value = decode(body)
    need(set(value) == {'schema', 'base', 'files', 'dependencies', 'scope'} and
         value['schema'] == 'neural034-ablation-source/v1' and set(value['files']) == FILES,
         'Complete seven-file source closure required')
    for name, expected in value['files'].items():
        descriptor(expected, META_CAP)
        read(HERE / name, META_CAP, expected)
    root = plain(repository_root) if repository_root is not None else HERE.parents[4]
    need(type(value['dependencies']) is dict and {VIEWER, RASTER} <= set(value['dependencies']),
         'Pinned original dependency closure required')
    for relative, expected in value['dependencies'].items():
        need(type(relative) is str and not Path(relative).is_absolute() and '..' not in Path(relative).parts,
             'Relative dependency required')
        descriptor(expected, META_CAP)
        read(root / relative, META_CAP, expected)
    return pin(body)


def selection(value):
    keys = {'gain_units_per_division', 'visual_capacity', 'numerical_max_bytes',
            'inference', 'tools', 'preparation_seconds'}
    need(type(value) is dict and set(value) == keys, 'Exact shared experiment selection required')
    gain = value['gain_units_per_division']
    need(type(gain) in (int, float) and math.isfinite(gain) and 2**-20 <= gain <= 2**60,
         'Shared predeclared finite gain required')
    cap = value['visual_capacity']
    need(type(cap) is dict and set(cap) == {'max_images', 'max_width', 'max_height', 'max_encoded_bytes'},
         'Complete visual capacity declaration required')
    for key, maximum in (('max_images', 10000), ('max_width', 10000), ('max_height', 10000),
                         ('max_encoded_bytes', 1024**3)):
        need(type(cap[key]) is int and 0 < cap[key] <= maximum, 'Bounded visual capacity required')
    need(type(value['numerical_max_bytes']) is int and 0 < value['numerical_max_bytes'] <= 1024**3,
         'Bounded numerical capacity required')
    inf = value['inference']
    need(type(inf) is dict and set(inf) == {'wall_seconds', 'max_output_tokens', 'max_response_bytes'},
         'Same aggregate inference budget required')
    for number, maximum in ((inf['wall_seconds'], 86400), (value['preparation_seconds'], 3600)):
        need(type(number) in (int, float) and math.isfinite(number) and 0 < number <= maximum,
             'Bounded positive wall time required')
    need(type(inf['max_output_tokens']) is int and 0 < inf['max_output_tokens'] <= 1000000 and
         type(inf['max_response_bytes']) is int and 0 < inf['max_response_bytes'] <= 100000,
         'Bounded aggregate token/response budget required')
    tools = value['tools']
    need(type(tools) is dict and set(tools) == {'cpu_seconds', 'memory_bytes', 'max_actions', 'catalogue_sha256'},
         'Frozen numerical tool allowance required')
    for key, maximum in (('cpu_seconds', 86400), ('memory_bytes', 2**40), ('max_actions', 1000000)):
        need(type(tools[key]) is int and 0 < tools[key] <= maximum, 'Positive numerical tool limit required')
    need(type(tools['catalogue_sha256']) is str and len(tools['catalogue_sha256']) == 64 and
         all(c in '0123456789abcdef' for c in tools['catalogue_sha256']), 'Frozen tool catalogue identity required')
    return decode(encode(value))


def members(mode):
    need(mode in MODES, 'Declared observation arm required')
    names = {'train_labels', 'query_ids'}
    if mode != 'behavior_only':
        names |= {'train_windows', 'query_windows'}
    if mode != 'calcium_only':
        names |= {'train_behavior', 'query_behavior'}
    return tuple(sorted(names))


def observation(packet, mode, role, index):
    need(mode in MODES and role in ('training', 'query') and type(index) is int and
         0 <= index < (120 if role == 'training' else 20), 'One active-fold observation required')
    prefix = 'train' if role == 'training' else 'query'
    row = {'role': role, 'index': index}
    if mode != 'behavior_only':
        row['windows'] = packet.arrays[prefix + '_windows'][index]
    if mode != 'calcium_only':
        row['behavior'] = packet.arrays[prefix + '_behavior'][index]
    if role == 'training':
        row['label'] = int(packet.arrays['train_labels'][index])
    return row


def npy(name, array):
    shape, dtype = SHAPES[name]
    need(tuple(array.shape) == shape and array.dtype.str == dtype, 'Original permitted array shape/dtype required')
    body = array.tobytes(order='C')
    width = 96 if dtype == '<U24' else 1 if dtype == '|i1' else 8
    need(len(body) == math.prod(shape) * width, 'Exact original array bytes required')
    return npy_frame(name, body)


def npy_frame(name, body):
    shape, dtype = SHAPES[name]
    header = repr({'descr': dtype, 'fortran_order': False, 'shape': shape}).encode('ascii')
    header += b' ' * ((64 - (10 + len(header) + 1) % 64) % 64) + b'\n'
    return b'\x93NUMPY\x01\x00' + struct.pack('<H', len(header)) + header + body


def numerical(packet, mode):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, 'w', compression=zipfile.ZIP_STORED) as archive:
        for name in members(mode):
            info = zipfile.ZipInfo(name + '.npy', date_time=(1980, 1, 1, 0, 0, 0))
            info.external_attr = (stat.S_IFREG | 0o400) << 16
            archive.writestr(info, npy(name, packet.arrays[name]))
    body = stream.getvalue()
    need(len(body) <= ARRAY_CAP, 'Bounded selected-array bundle required')
    return body


def inspect_numerical(body, mode, ids):
    """Strict standard-library inspection; no pickle or numerical code execution."""
    need(type(body) is bytes and len(body) <= ARRAY_CAP, 'Bounded selected-array bytes required')
    result = {}
    canonical = io.BytesIO()
    clean = zipfile.ZipFile(canonical, 'w', compression=zipfile.ZIP_STORED)
    with zipfile.ZipFile(io.BytesIO(body)) as archive:
        infos = archive.infolist()
        need(not archive.comment and len(infos) == len(members(mode)) and
             [i.filename for i in infos] == [n + '.npy' for n in members(mode)],
             'Exact allowed numerical members; withheld arrays physically absent')
        for name, info in zip(members(mode), infos):
            need(info.compress_type == zipfile.ZIP_STORED and info.file_size == info.compress_size and
                 not info.flag_bits & 9 and not info.comment and not info.extra and not info.is_dir(),
                 'Stored ordinary array only')
            need(info.file_size <= ARRAY_CAP and info.date_time == (1980, 1, 1, 0, 0, 0) and
                 info.external_attr == (stat.S_IFREG | 0o400) << 16, 'Canonical bounded array container')
            raw = archive.read(info)
            need(raw[:8] == b'\x93NUMPY\x01\x00' and len(raw) >= 10, 'Exact generated NPY header required')
            length = struct.unpack('<H', raw[8:10])[0]
            need(length <= 4096 and len(raw) >= 10 + length, 'Bounded NPY header')
            header = ast.literal_eval(raw[10:10 + length].decode('ascii').strip())
            shape, dtype = SHAPES[name]
            need(header == {'descr': dtype, 'fortran_order': False, 'shape': shape}, 'Original array metadata required')
            values = raw[10 + length:]
            need(raw == npy_frame(name, values), 'Canonical header without hidden fields/comments required')
            entry = zipfile.ZipInfo(name + '.npy', date_time=(1980, 1, 1, 0, 0, 0))
            entry.external_attr = (stat.S_IFREG | 0o400) << 16
            clean.writestr(entry, raw)
            width = 96 if dtype == '<U24' else 1 if dtype == '|i1' else 8
            need(len(values) == math.prod(shape) * width, 'Exact array extent required')
            if name == 'query_ids':
                got = [values[i:i + 96].decode('utf-32-le').rstrip('\0') for i in range(0, len(values), 96)]
                need(got == ids, 'Exact active query identities required')
            elif name == 'train_labels':
                need(set(values) <= {0, 1} and values.count(1) == 60, 'Complete balanced training labels required')
            else:
                for (number,) in struct.iter_unpack('<d', values):
                    need(math.isfinite(number) and ('behavior' not in name or number in (0., 1.)),
                         'Original finite signals/binary behavior required')
            result[name] = {'shape': list(shape), 'dtype': dtype, **pin(values)}
    clean.close()
    need(canonical.getvalue() == body, 'Canonical selected-array container without hidden trailing data')
    return result


def geometry(body):
    need(type(body) is bytes and 33 <= len(body) <= PNG_CAP and body[:16] ==
         b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR' and struct.unpack('>II', body[16:24]) == (1400, 820) and
         body[24:29] == bytes((8, 2, 0, 0, 0)), 'Complete original RGB geometry required')


def image_order():
    return [(role, i) for role, count in (('training', 120), ('query', 20)) for i in range(count)]


def public_base(mode, access, request, ids):
    return {'schema': 'neural034-ablation-observation/v1', 'arm': f'{mode}.{access}',
            'observation_mode': mode, 'access': access, 'request_id': request, 'query_ids': list(ids),
            'instructions': PROMPT + (' No tools or extra views are permitted.' if access == 'direct_visual'
                                     else ' Only the frozen numerical tool catalogue is permitted.')}


def prepare_packet(packet, mode, access, frozen, output, renderer, raster, source_pin):
    frozen = selection(frozen)
    need(mode in MODES and access in ACCESSES and type(packet.fold) is int and 0 <= packet.fold < 7,
         'Declared original fold and observation/access arm required')
    ids = list(packet.ids)
    need(len(ids) == len(set(ids)) == 20 and all(type(q) is str and len(q) == 24 and
         all(c in '0123456789abcdef' for c in q) for q in ids), 'Complete opaque query roster required')
    descriptor(source_pin, 65536)
    descriptor(packet.pin, 4371604)
    need(packet.pin['bytes'] == 4371604, 'Original full packet identity required privately')
    root = plain(output)
    need(not os.path.lexists(root) and root.parent.is_dir(), 'Fresh operator bundle directory required')
    root.mkdir(mode=0o700)
    request = secrets.token_hex(16)
    base = {'schema': 'neural034-ablation-bundle/v1', 'arm': f'{mode}.{access}',
            'observation_mode': mode, 'access': access, 'fold': packet.fold, 'source': source_pin,
            'input': packet.pin, 'selection': frozen, 'query_ids': ids, 'request_id': request,
            'counts': {'training': 120, 'query': 20, 'images': 140 if access == 'direct_visual' else 0},
            'qualification': dict(QUALIFICATION)}
    started = time.monotonic()
    measured, clips = [], []
    try:
        manifest = public_base(mode, access, request, ids)
        if access == 'numerical_tools':
            array_body = numerical(packet, mode)
            manifest.update(data={'file': 'observations.npz', **pin(array_body)},
                            arrays=inspect_numerical(array_body, mode, ids))
            content_bytes = len(array_body)
        else:
            for role, index in image_order():
                need(time.monotonic() - started < frozen['preparation_seconds'], 'Preparation deadline')
                record = observation(packet, mode, role, index)
                body, clipped = renderer.render(record, frozen['gain_units_per_division'], raster, mode)
                geometry(body)
                row = {'role': role, 'index': index, 'file': f'images/{role}-{index:03d}.png', **pin(body)}
                if role == 'training':
                    need(type(record['label']) is int and record['label'] in (0, 1), 'Permitted training label required')
                    row['context_label'] = record['label']
                else:
                    row['query_id'] = ids[index]
                measured.append(row)
                if clipped:
                    clips.append({'role': role, 'index': index, 'cells': list(clipped)})
            manifest.update(images=measured, dimensions={'width': 1400, 'height': 820},
                            gain_units_per_division=frozen['gain_units_per_division'])
            content_bytes = sum(row['bytes'] for row in measured)
        meta = encode(manifest)
        need(len(meta) <= META_CAP, 'Bounded complete public manifest')
        totals = {'content': content_bytes, 'manifest': len(meta), 'total': content_bytes + len(meta)}
        if access == 'direct_visual':
            cap = frozen['visual_capacity']
            requirements = [('images', 140, cap['max_images']), ('width', 1400, cap['max_width']),
                            ('height', 820, cap['max_height']), ('encoded_bytes', totals['total'], cap['max_encoded_bytes'])]
        else:
            requirements = [('encoded_bytes', totals['total'], frozen['numerical_max_bytes'])]
        refusals = [{'dimension': n, 'required': a, 'declared': b} for n, a, b in requirements if a > b]
        if clips or refusals:
            failure = {**base, 'status': 'presentation_failed', 'score_eligible': False,
                       'encoded_bytes': totals, 'clipped': clips, 'capacity_failures': refusals,
                       'measured_images': len(measured)}
            write_new(root / 'FAILED.json', encode(failure))
            return failure
        need(time.monotonic() - started < frozen['preparation_seconds'], 'Preparation deadline')
        public = root / 'public'
        public.mkdir(mode=0o700)
        if access == 'numerical_tools':
            write_new(public / 'observations.npz', array_body)
        else:
            (public / 'images').mkdir(mode=0o700)
            for expected, (role, index) in zip(measured, image_order()):
                need(time.monotonic() - started < frozen['preparation_seconds'], 'Preparation deadline')
                body, clipped = renderer.render(observation(packet, mode, role, index),
                                               frozen['gain_units_per_division'], raster, mode)
                need(not clipped and pin(body) == {k: expected[k] for k in ('bytes', 'sha256')},
                     'Measured projection changed')
                write_new(public / expected['file'], body)
        write_new(public / 'OBSERVATION.json', meta)
        need(time.monotonic() - started < frozen['preparation_seconds'], 'Preparation deadline')
        receipt = {**base, 'status': 'prepared', 'manifest': pin(meta), 'encoded_bytes': totals}
        write_new(root / 'RECEIPT.json', encode(receipt))
        return receipt
    except BaseException as exc:
        if not (root / 'FAILED.json').exists():
            write_new(root / 'FAILED.json', encode({**base, 'status': 'presentation_failed',
                      'score_eligible': False, 'measured_images': len(measured),
                      'error_type': type(exc).__name__, 'partial_projection_unusable': True}))
        raise


def verify_bundle(root, expected=None):
    root = plain(root)
    need(root.is_dir() and {p.name for p in root.iterdir()} == {'public', 'RECEIPT.json'}, 'Complete successful bundle required')
    receipt = decode(read(root / 'RECEIPT.json', META_CAP, expected))
    keys = {'schema', 'status', 'arm', 'observation_mode', 'access', 'fold', 'source', 'input',
            'selection', 'query_ids', 'request_id', 'manifest', 'counts', 'encoded_bytes', 'qualification'}
    need(type(receipt) is dict and set(receipt) == keys and receipt['schema'] == 'neural034-ablation-bundle/v1'
         and receipt['status'] == 'prepared', 'Exact prepared bundle receipt required')
    mode, access = receipt['observation_mode'], receipt['access']
    need(mode in MODES and access in ACCESSES and receipt['arm'] == f'{mode}.{access}' and
         type(receipt['fold']) is int and 0 <= receipt['fold'] < 7, 'Exact arm/fold identity required')
    frozen = selection(receipt['selection'])
    ids, request = receipt['query_ids'], receipt['request_id']
    need(type(ids) is list and len(ids) == len(set(ids)) == 20 and all(type(q) is str and len(q) == 24 and
         all(c in '0123456789abcdef' for c in q) for q in ids), 'Complete opaque roster required')
    need(type(request) is str and len(request) == 32 and all(c in '0123456789abcdef' for c in request), 'Opaque request required')
    for field, cap in (('source', 65536), ('input', 4371604), ('manifest', META_CAP)):
        descriptor(receipt[field], cap)
    need(receipt['input']['bytes'] == 4371604 and same(receipt['qualification'], QUALIFICATION) and
         same(receipt['counts'], {'training': 120, 'query': 20, 'images': 140 if access == 'direct_visual' else 0}),
         'Complete original support and unqualified status required')
    public = plain(root / 'public')
    need({p.name for p in public.iterdir()} == {'OBSERVATION.json', 'images' if access == 'direct_visual' else 'observations.npz'},
         'No additional public files permitted')
    meta = read(public / 'OBSERVATION.json', META_CAP, receipt['manifest'])
    manifest = decode(meta)
    base = public_base(mode, access, request, ids)
    extra = {'images', 'dimensions', 'gain_units_per_division'} if access == 'direct_visual' else {'data', 'arrays'}
    need(type(manifest) is dict and set(manifest) == set(base) | extra and
         all(same(manifest[k], v) for k, v in base.items()), 'Exact arm-aware public manifest required')
    if access == 'numerical_tools':
        row = manifest['data']
        need(type(row) is dict and set(row) == {'file', 'bytes', 'sha256'} and row['file'] == 'observations.npz',
             'Only projected numerical bundle permitted')
        content = read(public / 'observations.npz', ARRAY_CAP, {k: row[k] for k in ('bytes', 'sha256')})
        need(same(inspect_numerical(content, mode, ids), manifest['arrays']), 'Exact permitted array content required')
        content_bytes = len(content)
        capacity = frozen['numerical_max_bytes']
    else:
        need(same(manifest['dimensions'], {'width': 1400, 'height': 820}) and
             same(manifest['gain_units_per_division'], frozen['gain_units_per_division']) and
             type(manifest['images']) is list and len(manifest['images']) == 140, 'Complete unchanged geometry required')
        image_root = plain(public / 'images')
        need({p.name for p in image_root.iterdir()} == {f'{r}-{i:03d}.png' for r, i in image_order()},
             'Exactly 140 generic images required')
        content_bytes = 0
        for row, (role, index) in zip(manifest['images'], image_order()):
            allowed = {'role', 'index', 'file', 'bytes', 'sha256'} | ({'context_label'} if role == 'training' else {'query_id'})
            need(type(row) is dict and set(row) == allowed and row['role'] == role and
                 type(row['index']) is int and row['index'] == index and row['file'] == f'images/{role}-{index:03d}.png',
                 'Exact image order and public fields required')
            need(type(row.get('context_label')) is int and row['context_label'] in (0, 1) if role == 'training'
                 else row['query_id'] == ids[index], 'Permitted labels/opaque query IDs only')
            body = read(public / row['file'], PNG_CAP, {k: row[k] for k in ('bytes', 'sha256')})
            geometry(body)
            content_bytes += len(body)
        cap = frozen['visual_capacity']
        need(cap['max_images'] >= 140 and cap['max_width'] >= 1400 and cap['max_height'] >= 820,
             'Full image-count/dimension capacity required')
        capacity = cap['max_encoded_bytes']
    totals = {'content': content_bytes, 'manifest': len(meta), 'total': content_bytes + len(meta)}
    need(same(totals, receipt['encoded_bytes']) and totals['total'] <= capacity, 'Exact complete capacity accounting required')
    return receipt, manifest


def load_module(name, body, path):
    module = types.ModuleType(name)
    module.__file__ = str(path)
    exec(compile(body, str(path), 'exec'), module.__dict__)
    return module


def prepare(packet_path, fold, mode, access, frozen, output, source_sha256, repository_root=None):
    identity = package_identity(source_sha256, repository_root)
    root = plain(repository_root) if repository_root is not None else HERE.parents[4]
    manifest = decode(read(HERE / 'SOURCE.json', 65536, identity))
    viewer = load_module('_n034_ablation_original_packet', read(root / VIEWER, META_CAP, manifest['dependencies'][VIEWER]), root / VIEWER)
    raster, _, inputs, ids = viewer.dependencies()
    packet = viewer.Packet(packet_path, fold, inputs[f'fold-{fold:02d}'], ids[fold])
    renderer = load_module('_n034_ablation_renderer', read(HERE / 'render.py', META_CAP, manifest['files']['render.py']), HERE / 'render.py')
    return prepare_packet(packet, mode, access, frozen, output, renderer, raster, identity)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-sha256', required=True)
    parser.add_argument('--repository-root', type=Path)
    parser.add_argument('--packet', type=Path, required=True)
    parser.add_argument('--fold', type=int, choices=range(7), required=True)
    parser.add_argument('--observation', choices=MODES, required=True)
    parser.add_argument('--access', choices=ACCESSES, required=True)
    parser.add_argument('--selection', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    result = prepare(args.packet, args.fold, args.observation, args.access, decode(read(args.selection, 16384)),
                     args.output, args.source_sha256, args.repository_root)
    print(encode(result).decode(), end='')
    return 0 if result['status'] == 'prepared' else 2


if __name__ == '__main__':
    raise SystemExit(main())
