"""Complete static NEURAL-034 visual observations; operator source, no provider.

One fold is one fresh participant context: 120 labeled training images and 20
unlabeled query images. Seven folds have 980 image exposures and 140 scored cases.
"""
import argparse
import hashlib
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

HERE = Path(__file__).resolve().parent
MODE = 'direct_visual_combined_v1'
VIEWER = 'benchmarks/neural/NEURAL-034/implementations/fold-viewer-v1/viewer.py'
FILES = {'presentation.py', 'responses.py', 'test_presentation.py', 'test_responses.py', 'README.md'}
WIDTH, HEIGHT, IMAGE_CAP, META_CAP = 1400, 820, 4 * 1024**2, 262144
COUNTS = {'images': 140, 'training': 120, 'query': 20, 'width': WIDTH,
          'height': HEIGHT, 'pixels': 140 * WIDTH * HEIGHT}
QUALIFICATION = {'provider_delivery': False, 'participant_reset': False,
                 'no_tools': False, 'scientific': False}
PROMPT = ('Predict the probability of experimental context B (A=0, B=1) for all '
          '20 queries, using only these fixed images and the 120 labeled training '
          'examples. Return one final response; no tools, retrieval, code, extra '
          'views or revisions are permitted by this proposed condition. Images '
          'show 300 samples of 12 selected author-processed astrocytic calcium '
          'traces and an aligned observed binary behavior proxy. The proxy is not '
          'the target; its freezing polarity is unresolved. No new filtering or '
          'normalization is applied. Rasterization loses numerical precision. '
          'This combined observation cannot establish neural-only understanding '
          'or causal memory. A fresh independent participant context is required '
          'for this fold; no other fold or prior responses may be available. '
          'Return only JSON with exactly schema, request_id, and probabilities. '
          'Set schema to neural034-direct-visual-response/v1 and copy this '
          'observation request_id. probabilities must contain all 20 queries in '
          'the manifest order, each with exactly query_id and probability; '
          'probability must be a finite number in [0,1].')


def need(condition, message):
    if not condition:
        raise ValueError(message)


def encode(value):
    return (json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False) + '\n').encode()


def decode(body):
    def pairs(items):
        value = {}
        for key, item in items:
            need(key not in value, 'Duplicate JSON key')
            value[key] = item
        return value
    return json.loads(body, object_pairs_hook=pairs,
                      parse_constant=lambda _: need(False, 'Nonfinite JSON constant'))


def pin(body):
    return {'bytes': len(body), 'sha256': hashlib.sha256(body).hexdigest()}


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
        after = os.fstat(fd)
        fields = ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns', 'st_ctime_ns', 'st_nlink')
        need(len(body) == before.st_size and all(getattr(before, k) == getattr(after, k) ==
             getattr(path.stat(), k) for k in fields), 'Stable complete file required')
        need(expected is None or pin(body) == expected, 'Exact content identity required')
        return body
    finally:
        os.close(fd)


def write_new(path, body):
    need(type(body) is bytes, 'Explicit bytes required')
    with plain(path).open('xb') as stream:
        stream.write(body)
    return pin(body)


def descriptor(value, cap):
    need(type(value) is dict and set(value) == {'bytes', 'sha256'} and
         type(value['bytes']) is int and 0 < value['bytes'] <= cap and
         type(value['sha256']) is str and len(value['sha256']) == 64 and
         all(c in '0123456789abcdef' for c in value['sha256']), 'Exact descriptor required')


def package_identity(expected_sha256, repository_root=None):
    body = read(HERE / 'SOURCE.json', 65536)
    need(pin(body)['sha256'] == expected_sha256, 'Externally selected package identity required')
    source = decode(body)
    need(set(source) == {'schema', 'task_id', 'base', 'files', 'dependencies', 'scope'} and
         source['schema'] == 'neural034-direct-visual-source/v1' and
         source['task_id'] == 'NEURAL-034' and set(source['files']) == FILES,
         'Complete six-file package closure required')
    for name, expected in source['files'].items():
        descriptor(expected, META_CAP)
        read(HERE / name, META_CAP, expected)
    root = plain(repository_root) if repository_root is not None else HERE.parents[4]
    need(type(source['dependencies']) is dict and VIEWER in source['dependencies'],
         'Pinned existing viewer dependencies required')
    for relative, expected in source['dependencies'].items():
        need(type(relative) is str and not Path(relative).is_absolute() and '..' not in Path(relative).parts,
             'Relative dependency path required')
        descriptor(expected, META_CAP)
        read(root / relative, META_CAP, expected)
    return pin(body)


def load_viewer(source_sha256, repository_root=None):
    source_pin = package_identity(source_sha256, repository_root)
    root = plain(repository_root) if repository_root is not None else HERE.parents[4]
    source = decode(read(HERE / 'SOURCE.json', 65536, source_pin))
    body = read(root / VIEWER, META_CAP, source['dependencies'][VIEWER])
    module = types.ModuleType('_neural034_direct_existing_viewer')
    module.__file__ = str(root / VIEWER)
    exec(compile(body, module.__file__, 'exec'), module.__dict__)
    return module, source_pin


def selection(value):
    need(type(value) is dict and set(value) == {'mode', 'gain_units_per_division', 'capacity',
         'inference', 'preparation_seconds'} and value['mode'] == MODE, 'Exact frozen selection required')
    gain = value['gain_units_per_division']
    need(type(gain) in (int, float) and math.isfinite(gain) and 2**-20 <= gain <= 2**60,
         'One finite predeclared shared display gain required')
    capacity = value['capacity']
    need(type(capacity) is dict and set(capacity) == {'max_images', 'max_width', 'max_height',
         'max_encoded_bytes'}, 'Caller-declared image/dimension/byte capacity required')
    for key, upper in (('max_images', 10000), ('max_width', 10000), ('max_height', 10000),
                       ('max_encoded_bytes', 1024**3)):
        need(type(capacity[key]) is int and 0 < capacity[key] <= upper, 'Bounded positive capacity required')
    inference = value['inference']
    need(type(inference) is dict and set(inference) == {'wall_seconds', 'max_output_tokens',
         'max_response_bytes'}, 'Explicit inference/response limits required')
    need(type(inference['wall_seconds']) in (int, float) and math.isfinite(inference['wall_seconds']) and
         0 < inference['wall_seconds'] <= 86400, 'Bounded declared inference wall time required')
    need(type(inference['max_output_tokens']) is int and 0 < inference['max_output_tokens'] <= 1000000 and
         type(inference['max_response_bytes']) is int and 0 < inference['max_response_bytes'] <= 100000,
         'Bounded token and response declarations required')
    need(type(value['preparation_seconds']) in (int, float) and math.isfinite(value['preparation_seconds']) and
         0 < value['preparation_seconds'] <= 3600, 'Bounded preparation deadline required')
    return decode(encode(value))


def png_geometry(body):
    need(type(body) is bytes and 33 <= len(body) <= IMAGE_CAP and body[:8] == b'\x89PNG\r\n\x1a\n' and
         body[8:16] == b'\x00\x00\x00\rIHDR' and
         struct.unpack('>II', body[16:24]) == (WIDTH, HEIGHT) and body[24:29] == bytes((8, 2, 0, 0, 0)),
         'Original complete RGB image dimensions required; no resizing or cropping')


def order():
    return [(role, index) for role, count in (('training', 120), ('query', 20)) for index in range(count)]


def image_row(record, body, query_ids):
    role, index = record['role'], record['index']
    row = {'role': role, 'index': index, 'file': f'images/{role}-{index:03d}.png', **pin(body)}
    if role == 'training':
        need(type(record['label']) is int and record['label'] in (0, 1), 'Permitted training label required')
        row['context_label'] = record['label']
    else:
        row['query_id'] = query_ids[index]
    return row


def prepare_packet(packet, frozen, output, renderer, raster, source_pin):
    """Operator seam; production prepare() supplies an authenticated original Packet.

    The first pass stays private and measures every image. Only a successful
    complete capacity/clipping check can create the participant projection.
    """
    frozen = selection(frozen)
    descriptor(source_pin, 65536)
    need(type(packet.fold) is int and 0 <= packet.fold < 7 and len(packet.ids) == 20 and
         len(set(packet.ids)) == 20 and all(type(q) is str and len(q) == 24 and
         all(c in '0123456789abcdef' for c in q) for q in packet.ids), 'Complete original active-fold IDs required')
    descriptor(packet.pin, 4371604)
    root = plain(output)
    need(not os.path.lexists(root) and root.parent.is_dir(), 'Fresh operator presentation directory required')
    root.mkdir(mode=0o700)
    started = time.monotonic()
    request_id = secrets.token_hex(16)
    base = {'schema': 'neural034-direct-visual-presentation/v1', 'fold': packet.fold,
            'source': source_pin, 'selection': frozen, 'input': packet.pin,
            'query_ids': list(packet.ids), 'request_id': request_id, 'counts': dict(COUNTS),
            'qualification': dict(QUALIFICATION)}
    images, clips = [], []
    try:
        for role, index in order():
            need(time.monotonic() - started < frozen['preparation_seconds'], 'Presentation preparation deadline')
            record = packet.observation(role, index)
            body, clipped = renderer.render(record, frozen['gain_units_per_division'], raster)
            png_geometry(body)
            images.append(image_row(record, body, packet.ids))
            if clipped:
                clips.append({'role': role, 'index': index, 'cells': list(clipped)})
        observation = {'schema': 'neural034-direct-visual-observation/v1', 'mode': MODE,
                       'request_id': request_id, 'instructions': PROMPT, 'images': images,
                       'image_count': 140, 'image_dimensions': {'width': WIDTH, 'height': HEIGHT},
                       'gain_units_per_division': frozen['gain_units_per_division']}
        public_body = encode(observation)
        need(len(public_body) <= META_CAP, 'Bounded complete observation manifest')
        image_bytes = sum(item['bytes'] for item in images)
        totals = {'images': image_bytes, 'observation': len(public_body), 'total': image_bytes + len(public_body)}
        capacity = frozen['capacity']
        refusals = []
        for name, actual, limit in (('image_count', 140, capacity['max_images']),
                                   ('width', WIDTH, capacity['max_width']), ('height', HEIGHT, capacity['max_height']),
                                   ('encoded_bytes', totals['total'], capacity['max_encoded_bytes'])):
            if actual > limit:
                refusals.append({'dimension': name, 'required': actual, 'declared': limit})
        if clips or refusals:
            failure = {**base, 'status': 'presentation_failed', 'score_eligible': False,
                       'encoded_bytes': totals, 'measured_images': 140, 'clipped': clips,
                       'capacity_failures': refusals, 'provider_capacity_verified': False}
            write_new(root / ('CAPACITY_FAILED.json' if refusals else 'PRESENTATION_FAILED.json'), encode(failure))
            return failure
        public = root / 'public'
        public.mkdir(mode=0o700)
        (public / 'images').mkdir(mode=0o700)
        for (role, index), expected in zip(order(), images):
            need(time.monotonic() - started < frozen['preparation_seconds'], 'Presentation preparation deadline')
            body, clipped = renderer.render(packet.observation(role, index), frozen['gain_units_per_division'], raster)
            need(not clipped and pin(body) == {k: expected[k] for k in ('bytes', 'sha256')},
                 'Frozen image changed between measurement and projection')
            write_new(public / expected['file'], body)
        write_new(public / 'OBSERVATION.json', public_body)
        need(time.monotonic() - started < frozen['preparation_seconds'], 'Presentation preparation deadline')
        receipt = {**base, 'status': 'prepared', 'observation': pin(public_body), 'encoded_bytes': totals}
        write_new(root / 'PRESENTATION.json', encode(receipt))
        return receipt
    except BaseException as error:
        failure = {**base, 'status': 'presentation_failed', 'score_eligible': False,
                   'measured_images': len(images), 'error_type': type(error).__name__,
                   'error': str(error)[:1000], 'partial_projection_unusable': True}
        if not (root / 'PRESENTATION_FAILED.json').exists():
            write_new(root / 'PRESENTATION_FAILED.json', encode(failure))
        raise


def verify_presentation(root, expected=None):
    root = plain(root)
    need(root.is_dir() and {p.name for p in root.iterdir()} == {'public', 'PRESENTATION.json'},
         'Only a complete successful presentation is admissible')
    receipt = decode(read(root / 'PRESENTATION.json', META_CAP, expected))
    keys = {'schema', 'status', 'fold', 'source', 'selection', 'input', 'query_ids', 'request_id',
            'observation', 'counts', 'encoded_bytes', 'qualification'}
    need(type(receipt) is dict and set(receipt) == keys and
         receipt['schema'] == 'neural034-direct-visual-presentation/v1' and receipt['status'] == 'prepared' and
         type(receipt['fold']) is int and 0 <= receipt['fold'] < 7 and receipt['counts'] == COUNTS and
         receipt['qualification'] == QUALIFICATION, 'Exact prepared presentation receipt required')
    frozen = selection(receipt['selection'])
    descriptor(receipt['source'], 65536)
    descriptor(receipt['input'], 4371604)
    descriptor(receipt['observation'], META_CAP)
    request = receipt['request_id']
    need(type(request) is str and len(request) == 32 and all(c in '0123456789abcdef' for c in request),
         'Opaque presentation request required')
    ids = receipt['query_ids']
    need(type(ids) is list and len(ids) == len(set(ids)) == 20 and all(type(q) is str and len(q) == 24 and
         all(c in '0123456789abcdef' for c in q) for q in ids), 'Complete unique query identities required')
    public = plain(root / 'public')
    need({p.name for p in public.iterdir()} == {'OBSERVATION.json', 'images'}, 'Exact participant projection')
    body = read(public / 'OBSERVATION.json', META_CAP, receipt['observation'])
    observation = decode(body)
    need(type(observation) is dict and set(observation) == {'schema', 'mode', 'request_id', 'instructions',
         'images', 'image_count', 'image_dimensions', 'gain_units_per_division'} and
         observation['schema'] == 'neural034-direct-visual-observation/v1' and observation['mode'] == MODE and
         observation['request_id'] == request and observation['instructions'] == PROMPT and
         type(observation['image_count']) is int and observation['image_count'] == 140 and
         observation['image_dimensions'] == {'width': WIDTH, 'height': HEIGHT} and
         observation['gain_units_per_division'] == frozen['gain_units_per_division'] and
         type(observation['images']) is list and len(observation['images']) == 140,
         'Exact answer-free complete observation manifest required')
    expected_names = {f'{role}-{index:03d}.png' for role, index in order()}
    image_root = plain(public / 'images')
    need(image_root.is_dir() and {p.name for p in image_root.iterdir()} == expected_names,
         'All 140 images and no additional participant files required')
    image_bytes = 0
    for (role, index), row in zip(order(), observation['images']):
        need(type(row) is dict and set(row) == {'role', 'index', 'file', 'bytes', 'sha256'} |
             ({'context_label'} if role == 'training' else {'query_id'}) and row['role'] == role and
             type(row['index']) is int and row['index'] == index and
             row['file'] == f'images/{role}-{index:03d}.png', 'Exact ordered image identity and fields')
        if role == 'training':
            need(type(row['context_label']) is int and row['context_label'] in (0, 1), 'Training context label only')
        else:
            need(row['query_id'] == ids[index], 'Exact query identity without query label')
        expected_image = {k: row[k] for k in ('bytes', 'sha256')}
        descriptor(expected_image, IMAGE_CAP)
        image = read(public / row['file'], IMAGE_CAP, expected_image)
        png_geometry(image)
        image_bytes += len(image)
    totals = {'images': image_bytes, 'observation': len(body), 'total': image_bytes + len(body)}
    need(receipt['encoded_bytes'] == totals and 140 <= frozen['capacity']['max_images'] and
         WIDTH <= frozen['capacity']['max_width'] and HEIGHT <= frozen['capacity']['max_height'] and
         totals['total'] <= frozen['capacity']['max_encoded_bytes'], 'Complete measured capacity binding')
    return receipt, observation


def prepare(packet_path, fold, frozen, output, source_sha256, repository_root=None):
    viewer, source_pin = load_viewer(source_sha256, repository_root)
    raster, renderer, inputs, ids = viewer.dependencies()
    need(type(fold) is int and fold in viewer.FOLDS, 'One original held-mouse fold required')
    packet = viewer.Packet(packet_path, fold, inputs[f'fold-{fold:02d}'], ids[fold])
    return prepare_packet(packet, frozen, output, renderer, raster, source_pin)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source-sha256', required=True)
    parser.add_argument('--repository-root', type=Path)
    parser.add_argument('--packet', type=Path, required=True)
    parser.add_argument('--fold', type=int, choices=range(7), required=True)
    parser.add_argument('--selection', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        result = prepare(args.packet, args.fold, decode(read(args.selection, 16384)), args.output,
                         args.source_sha256, args.repository_root)
        print(encode(result).decode(), end='')
        return 0 if result['status'] == 'prepared' else 2
    except (ValueError, OSError, TypeError, KeyError, OverflowError) as error:
        print(encode({'status': 'failed_unqualified', 'error_type': type(error).__name__,
                      'error': str(error)[:1000]}).decode(), file=sys.stderr, end='')
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
