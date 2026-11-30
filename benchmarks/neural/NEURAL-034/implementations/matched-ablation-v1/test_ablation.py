"""Generated protocol/masking controls, never scientific performance evidence."""
from contextlib import contextmanager
import copy
import hashlib
import io
import json
import math
import os
from pathlib import Path
import struct
import tempfile
import types
import unittest
from unittest.mock import patch
import zipfile
import zlib

import projection as p
import render as renderer


SOURCE = {'bytes': 123, 'sha256': 'a' * 64}


def frozen():
    return {'gain_units_per_division': 1.0,
            'visual_capacity': {'max_images': 140, 'max_width': 1400, 'max_height': 820,
                                'max_encoded_bytes': 2000000}, 'numerical_max_bytes': 5000000,
            'inference': {'wall_seconds': 120, 'max_output_tokens': 4096, 'max_response_bytes': 100000},
            'tools': {'cpu_seconds': 20, 'memory_bytes': 536870912, 'max_actions': 20,
                      'catalogue_sha256': 'b' * 64}, 'preparation_seconds': 120}


class GeneratedArray:
    def __init__(self, name, ids, calcium=0.125, phase=0):
        self.name, self.ids, self.calcium, self.phase = name, ids, calcium, phase
        self.shape, dtype = p.SHAPES[name]
        self.dtype = types.SimpleNamespace(str=dtype)

    def __getitem__(self, index):
        if self.name == 'train_labels':
            return index % 2
        if self.name == 'query_ids':
            return self.ids[index]
        if 'windows' in self.name:
            return [[self.calcium] * 12 for _ in range(300)]
        return [float((i + self.phase) % 2) for i in range(300)]

    def tobytes(self, order='C'):
        assert order == 'C'
        if self.name == 'train_labels':
            return bytes(range(2)) * 60
        if self.name == 'query_ids':
            return b''.join(q.encode('utf-32-le') for q in self.ids)
        if 'windows' in self.name:
            return struct.pack('<d', self.calcium) * math.prod(self.shape)
        return b''.join(struct.pack('<d', float((i + self.phase) % 2)) for i in range(300)) * self.shape[0]


class Forbidden:
    def __getattribute__(self, name):
        raise AssertionError('Withheld channel accessed: ' + name)


class GeneratedPacket:
    def __init__(self, fold=0, calcium=0.125, phase=0):
        self.fold = fold
        self.ids = [f'{fold * 20 + i + 1:024x}' for i in range(20)]
        self.pin = {'bytes': 4371604, 'sha256': f'{fold + 1:064x}'}
        self.arrays = {n: GeneratedArray(n, self.ids, calcium, phase) for n in p.SHAPES}

    def hide(self, mode):
        for name in set(p.SHAPES) - set(p.members(mode)):
            self.arrays[name] = Forbidden()
        return self


def blank_png():
    def chunk(kind, data):
        return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1400, 820, 8, 2, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress((b'\0' + bytes(4200)) * 820)) + chunk(b'IEND', b''))


class FastRenderer:
    def __init__(self, clipping=False):
        self.image = blank_png()
        self.calls = []
        self.clipping = clipping

    def render(self, record, gain, raster, mode):
        self.calls.append((mode, record['role'], record['index'], set(record)))
        clipped = [1] if self.clipping and record['role'] == 'query' and record['index'] == 19 else []
        return self.image, clipped


def original_modules():
    root = Path(os.environ.get('NEURAL034_TEST_REPO', str(p.HERE.parents[4])))
    entries = {'raster': (p.RASTER, 'b8cc040978a38104a9adc7747748411e4abe61aa9df9c5a6cdd3c00902dd2a18'),
               'render': ('benchmarks/neural/NEURAL-034/implementations/fold-viewer-v1/render.py',
                          'fe5290719e448a2acd9971ecbc47a4014ebc5fceb87d0277d42c4b8607a2dd65')}
    result = {}
    for name, (relative, digest) in entries.items():
        body = (root / relative).read_bytes()
        assert hashlib.sha256(body).hexdigest() == digest
        result[name] = p.load_module('_n034_generated_' + name, body, root / relative)
    return result


class ProjectionControls(unittest.TestCase):
    def test_numerical_masks_physically_omit_channels_and_preserve_permitted_bytes(self):
        packet = GeneratedPacket()
        for mode in p.MODES:
            with self.subTest(mode=mode):
                selected = GeneratedPacket().hide(mode)
                body = p.numerical(selected, mode)
                descriptors = p.inspect_numerical(body, mode, packet.ids)
                self.assertEqual(set(descriptors), set(p.members(mode)))
                with zipfile.ZipFile(io.BytesIO(body)) as archive:
                    self.assertEqual(archive.namelist(), [n + '.npy' for n in p.members(mode)])
                    for name in p.members(mode):
                        raw = archive.read(name + '.npy')
                        length = struct.unpack('<H', raw[8:10])[0]
                        self.assertEqual(raw[10 + length:], packet.arrays[name].tobytes())
                with self.assertRaises(ValueError):
                    p.inspect_numerical(body + b'hidden trailing data', mode, packet.ids)
        combined = p.numerical(packet, 'combined')
        with self.assertRaises(ValueError):
            p.inspect_numerical(combined, 'calcium_only', packet.ids)
        self.assertEqual(p.numerical(GeneratedPacket(calcium=1000), 'behavior_only'),
                         p.numerical(GeneratedPacket(calcium=-999), 'behavior_only'))
        self.assertEqual(p.numerical(GeneratedPacket(phase=0), 'calcium_only'),
                         p.numerical(GeneratedPacket(phase=1), 'calcium_only'))

    def test_real_raster_noninterference_visible_effect_and_exact_combined_pixels(self):
        modules = original_modules()
        for role in ('training', 'query'):
            for mode in p.MODES:
                packet = GeneratedPacket().hide(mode)
                row = p.observation(packet, mode, role, 0)
                image, clips = renderer.render(row, 1.0, modules['raster'], mode)
                p.geometry(image)
                self.assertEqual(clips, [])
                if mode == 'combined':
                    original, original_clips = modules['render'].render(row, 1.0, modules['raster'])
                    self.assertEqual((image, clips), (original, original_clips))
                else:
                    varied = GeneratedPacket(calcium=1000 if mode == 'behavior_only' else 0.125,
                                             phase=1 if mode == 'calcium_only' else 0)
                    hidden_image, hidden_clips = renderer.render(p.observation(varied, mode, role, 0), 1.0,
                                                                 modules['raster'], mode)
                    self.assertEqual((image, clips), (hidden_image, hidden_clips))
                    visible = GeneratedPacket(calcium=0.25 if mode == 'calcium_only' else 0.125,
                                              phase=1 if mode == 'behavior_only' else 0)
                    visible_image, _ = renderer.render(p.observation(visible, mode, role, 0), 1.0, modules['raster'], mode)
                    self.assertNotEqual(image, visible_image)
            extra = p.observation(GeneratedPacket(), 'combined', role, 0)
            with self.assertRaises(ValueError):
                renderer.render(extra, 1.0, modules['raster'], 'calcium_only')

    def test_complete_visual_projection_capacity_and_public_identity(self):
        with tempfile.TemporaryDirectory(prefix='ablation-visual-') as tmp:
            root = Path(tmp).resolve()
            fast = FastRenderer()
            packet = GeneratedPacket().hide('calcium_only')
            receipt = p.prepare_packet(packet, 'calcium_only', 'direct_visual', frozen(), root / 'bundle', fast, None, SOURCE)
            verified, manifest = p.verify_bundle(root / 'bundle')
            self.assertEqual(receipt, verified)
            self.assertEqual(len(fast.calls), 280)
            self.assertTrue(all('behavior' not in row[-1] for row in fast.calls))
            self.assertEqual(receipt['counts'], {'training': 120, 'query': 20, 'images': 140})
            self.assertEqual(receipt['encoded_bytes']['content'], len(fast.image) * 140)
            for forbidden in ('fold', 'input', 'source', 'animal_id', 'session'):
                self.assertNotIn(forbidden, manifest)
            for row, (role, index) in zip(manifest['images'], p.image_order()):
                self.assertEqual(row['file'], f'images/{role}-{index:03d}.png')
                self.assertEqual('context_label' in row, role == 'training')
                self.assertEqual('query_id' in row, role == 'query')
            wrong = root / 'bundle/public/images/identity.png'
            p.write_new(wrong, fast.image)
            with self.assertRaises(ValueError):
                p.verify_bundle(root / 'bundle')
            wrong.unlink()
            (root / 'bundle/public/images/query-019.png').unlink()
            with self.assertRaises(ValueError):
                p.verify_bundle(root / 'bundle')

    def test_capacity_and_clipping_keep_full_roster_without_projection(self):
        with tempfile.TemporaryDirectory(prefix='ablation-failure-') as tmp:
            root = Path(tmp).resolve()
            for name, mode, fast in [('capacity', 'behavior_only', FastRenderer()), ('clipping', 'combined', FastRenderer(True))]:
                selection = frozen()
                if name == 'capacity':
                    selection['visual_capacity']['max_images'] = 139
                receipt = p.prepare_packet(GeneratedPacket(calcium=1000).hide(mode), mode, 'direct_visual', selection,
                                           root / name, fast, None, SOURCE)
                self.assertEqual(receipt['status'], 'presentation_failed')
                self.assertEqual(len(receipt['query_ids']), 20)
                self.assertEqual(receipt['measured_images'], 140)
                self.assertEqual(len(fast.calls), 140)
                self.assertFalse((root / name / 'public').exists())
                self.assertFalse(receipt['score_eligible'])
                if name == 'capacity':
                    self.assertEqual(receipt['clipped'], [])

    def test_real_numerical_bundle_verifier_and_capacity(self):
        with tempfile.TemporaryDirectory(prefix='ablation-numeric-') as tmp:
            root = Path(tmp).resolve()
            receipt = p.prepare_packet(GeneratedPacket().hide('behavior_only'), 'behavior_only', 'numerical_tools',
                                       frozen(), root / 'bundle', None, None, SOURCE)
            verified, manifest = p.verify_bundle(root / 'bundle')
            self.assertEqual(receipt, verified)
            self.assertEqual(set(manifest['arrays']), set(p.members('behavior_only')))
            self.assertEqual(receipt['counts']['images'], 0)
            self.assertTrue(all(value is False for value in receipt['qualification'].values()))
            selected = frozen()
            selected['numerical_max_bytes'] = 1
            failed = p.prepare_packet(GeneratedPacket(), 'behavior_only', 'numerical_tools', selected,
                                      root / 'failed', None, None, SOURCE)
            self.assertEqual(failed['status'], 'presentation_failed')
            self.assertFalse((root / 'failed/public').exists())


def fake_receipt(arm, fold):
    mode, access = arm.split('.')
    index = p.ARM_ORDER.index(arm) * 7 + fold
    request = f'{index + 1:032x}'
    return {'schema': 'neural034-ablation-bundle/v1', 'status': 'prepared',
            'arm': arm, 'observation_mode': mode, 'access': access, 'fold': fold,
            'source': dict(SOURCE), 'input': GeneratedPacket(fold).pin, 'selection': frozen(),
            'query_ids': GeneratedPacket(fold).ids, 'request_id': request,
            'manifest': p.pin(p.encode({'request_id': request})),
            'counts': {'training': 120, 'query': 20, 'images': 140 if access == 'direct_visual' else 0},
            'encoded_bytes': {'content': 1, 'manifest': 1, 'total': 2},
            'qualification': dict(p.QUALIFICATION)}


@contextmanager
def ledger_fixture(*, freeze=True, response_cap=100000):
    import collection as c
    with tempfile.TemporaryDirectory(prefix='ablation-ledger-') as tmp:
        root = Path(tmp).resolve()
        bundles = []
        for arm in p.ARM_ORDER:
            for fold in range(7):
                folder = root / f'bundle-{len(bundles):02d}'
                folder.mkdir()
                receipt = fake_receipt(arm, fold)
                receipt['selection']['inference']['max_response_bytes'] = response_cap
                p.write_new(folder / 'RECEIPT.json', p.encode(receipt))
                bundles.append(folder)

        def verified(folder, expected=None):
            # Explicit metadata-only fixture. Real array/image verification is
            # exercised separately above; these are not authentic presentations.
            row = p.decode(p.read(Path(folder) / 'RECEIPT.json', p.META_CAP, expected))
            return row, {'request_id': row['request_id']}

        with patch.object(p, 'verify_bundle', side_effect=verified):
            attempt = root / 'attempt'
            if freeze:
                c.freeze_attempt(bundles, attempt, expected_source=SOURCE)
            yield root, bundles, attempt


def response(row):
    import collection as c
    return {'schema': c.RESPONSE_SCHEMA, 'request_id': row['request_id'],
            'probabilities': [{'query_id': q, 'probability': 0.5} for q in row['query_ids']]}


def complete_ledger(root, attempt):
    import collection as c
    _, sealed, _ = c.load_attempt(attempt)
    for index, row in enumerate(sealed['slots']):
        supplied = root / f'supplied-{index:02d}.json'
        p.write_new(supplied, p.encode(response(row)))
        result = c.capture_response(attempt, row['arm'], row['fold'], supplied)
        assert result['disposition'] == 'valid'
    output = root / 'submissions'
    return output, c.collect(attempt, output)


def grading_fixture(root, attempt, submissions, *, corrupt=None, missing=None):
    import collection as c
    import compare as comparison
    sealed, report, collection_pin = c.load_collection(attempt, submissions)
    folder = root / ('grading-' + str(len(list(root.glob('grading-*')))))
    folder.mkdir()
    entries = []
    for index, arm in enumerate(p.ARM_ORDER):
        if arm == missing:
            entries.append({'arm': arm, 'receipt': None, 'report': None})
            continue
        per_mouse = [{'fold': fold, 'balanced_accuracy': 0.5 + 0.01 * index + 0.005 * fold,
                      'log_loss': 0.9 - 0.02 * index + 0.01 * fold} for fold in range(7)]
        summary = {k: math.fsum(row[k] for row in per_mouse) / 7 for k in comparison.METRICS}
        refs = {'generated_constant': {'balanced_accuracy': 0.5, 'log_loss': 1.0}}
        grade = {'status': 'scored', 'score': summary, 'co_primary_metrics': dict(summary),
                 'directions': dict(comparison.DIRECTIONS), 'per_mouse': per_mouse,
                 'reference_metrics': refs,
                 'signed_candidate_minus_reference': {name: {k: summary[k] - v[k] for k in summary}
                                                      for name, v in refs.items()},
                 'private_targets_decoded': True, 'candidate_program_replayed': False,
                 'candidate_code_executed': False, 'scientific_success_threshold': None,
                 'scientific_success': None, 'full_contract_qualified': False,
                 'scope': 'Generated report-shaped fixture only; no actual grader/target execution.'}
        report_pin = p.pin(p.encode(grade))
        collected = report['arms'][index]
        receipt = {'schema': comparison.RECEIPT_SCHEMA, 'arm': arm, 'collection': collection_pin,
                   'source': sealed['source'], 'submission': {k: collected['submission'][k] for k in ('bytes', 'sha256')},
                   'cases': dict(comparison.CASES_PIN), 'grader': dict(comparison.GRADER_PIN),
                   'report': report_pin, 'binding_scope': 'trusted_operator_consistency_only'}
        if corrupt is not None:
            corrupt(arm, receipt, grade)
        report_body = p.encode(grade)
        receipt_body = p.encode(receipt)
        p.write_new(folder / (arm + '.report.json'), report_body)
        p.write_new(folder / (arm + '.receipt.json'), receipt_body)
        entries.append({'arm': arm, 'report': {'file': arm + '.report.json', **p.pin(report_body)},
                        'receipt': {'file': arm + '.receipt.json', **p.pin(receipt_body)}})
    manifest = {'schema': comparison.MANIFEST_SCHEMA, 'collection': collection_pin, 'source': sealed['source'],
                'cases': dict(comparison.CASES_PIN), 'grader': dict(comparison.GRADER_PIN), 'arms': entries}
    body = p.encode(manifest)
    p.write_new(folder / 'GRADING.json', body)
    return folder, p.pin(body)['sha256']


class CollectionComparisonControls(unittest.TestCase):
    def test_full_42_slot_collection_and_bound_paired_endpoints(self):
        import collection as c
        import compare as comparison
        with ledger_fixture() as (root, _, attempt):
            submissions, report = complete_ledger(root, attempt)
            self.assertEqual(report['status'], 'complete_unqualified')
            self.assertEqual(report['counts'], c.COUNTS)
            self.assertEqual(len(report['slots']), 42)
            for arm in p.ARM_ORDER:
                body = p.decode((submissions / (arm + '.json')).read_bytes())
                self.assertEqual(body['schema_version'], 1)
                self.assertEqual(len(body['probabilities']), 140)
                self.assertEqual([(r['fold'], r['query_id']) for r in body['probabilities']],
                                 [(fold, q) for fold in range(7) for q in GeneratedPacket(fold).ids])
            grade, selected = grading_fixture(root, attempt, submissions)
            result = comparison.compare(attempt, submissions, grade, selected, root / 'comparison.json', expected_source=SOURCE)
            self.assertEqual(result['status'], 'complete_unqualified')
            self.assertEqual(len(result['contrasts']), 9)
            self.assertTrue(all(value is False for value in result['qualification'].values()))
            self.assertIsNone(result['scientific_success_threshold'])
            calcium_added = result['contrasts'][0]
            self.assertGreater(calcium_added['equal_mouse_difference']['balanced_accuracy'], 0)
            self.assertLess(calcium_added['equal_mouse_difference']['log_loss'], 0)
            for row in result['contrasts']:
                self.assertEqual(len(row['per_mouse']), 7)
                for metric in comparison.METRICS:
                    self.assertEqual(row['equal_mouse_difference'][metric],
                                     math.fsum(item[metric] for item in row['per_mouse']) / 7)
            # Missing or wrong report provenance stays incomplete, even when
            # every submission and all metric values look plausible.
            for kind in ('missing', 'submission', 'arm', 'cases', 'summary'):
                arm = p.ARM_ORDER[-1]
                def corrupt(which, receipt, value):
                    if which != arm:
                        return
                    if kind == 'submission': receipt['submission']['sha256'] = 'f' * 64
                    elif kind == 'arm': receipt['arm'] = p.ARM_ORDER[0]
                    elif kind == 'cases': receipt['cases']['sha256'] = 'f' * 64
                    elif kind == 'summary':
                        value['score']['balanced_accuracy'] = 0.99
                        value['co_primary_metrics']['balanced_accuracy'] = 0.99
                        receipt['report'] = p.pin(p.encode(value))
                grade, selected = grading_fixture(root, attempt, submissions, corrupt=corrupt,
                                                  missing=arm if kind == 'missing' else None)
                bad = comparison.compare(attempt, submissions, grade, selected, root / (kind + '.json'))
                self.assertEqual(bad['status'], 'incomplete')
                affected = [r for r in bad['contrasts'] if arm in (r['left'], r['right'])]
                self.assertTrue(all(r['status'] == 'incomplete' and r['per_mouse'] is None for r in affected))
            with self.assertRaises(ValueError):
                c.capture_response(attempt, p.ARM_ORDER[0], 0, root / 'another.json')

    def test_first_failures_and_absences_retain_all_840_required_predictions(self):
        import collection as c
        with ledger_fixture(response_cap=64) as (root, _, attempt):
            arm = p.ARM_ORDER[0]
            supplied = root / 'invalid.json'
            p.write_new(supplied, b'')
            invalid = c.capture_response(attempt, arm, 0, supplied)
            self.assertEqual(invalid['disposition'], 'invalid')
            with self.assertRaises(FileExistsError):
                c.record_failure(attempt, arm, 0, 'timeout')
            oversized = root / 'large.json'
            p.write_new(oversized, b'x' * 100)
            captured = c.capture_response(attempt, arm, 1, oversized)
            self.assertEqual(captured['raw']['bytes'], 65)
            self.assertEqual(captured['raw']['source_bytes'], 100)
            self.assertFalse(captured['raw']['complete'])
            c.record_failure(attempt, arm, 2, 'timeout')
            c.capture_response(attempt, arm, 3, root / 'unreadable.json')
            (attempt / 'slots' / arm / '04').mkdir()
            report = c.collect(attempt, root / 'submissions')
            self.assertEqual(len(report['slots']), 42)
            self.assertEqual(sum(row['required_cases'] for row in report['slots']), 840)
            self.assertEqual([r['disposition'] for r in report['slots'][:7]],
                             ['invalid', 'oversized', 'timeout', 'unreadable', 'capture_incomplete', 'absent', 'absent'])
            self.assertTrue(all(row['submission'] is None for row in report['arms']))
            self.assertEqual(list((root / 'submissions').iterdir()), [])

    def test_mixed_inputs_budgets_or_request_reuse_cannot_freeze(self):
        import collection as c
        with ledger_fixture(freeze=False) as (root, bundles, attempt):
            target = bundles[-1] / 'RECEIPT.json'
            original = target.read_bytes()
            for kind in ('input', 'budget', 'request', 'query'):
                altered = p.decode(original)
                if kind == 'input': altered['input']['sha256'] = 'f' * 64
                elif kind == 'budget': altered['selection']['inference']['max_output_tokens'] += 1
                elif kind == 'request': altered['request_id'] = f'{1:032x}'
                elif kind == 'query': altered['query_ids'][0] = GeneratedPacket(0).ids[0]
                target.write_bytes(p.encode(altered))
                with self.assertRaises(ValueError):
                    c.freeze_attempt(bundles, attempt)
                self.assertFalse(attempt.exists())
                target.write_bytes(original)

    def test_strict_response_rejects_cross_condition_ids_and_nonprobabilities(self):
        import collection as c
        row = fake_receipt(p.ARM_ORDER[0], 0)
        value = response(row)
        for kind in ('request', 'order', 'missing', 'boolean', 'extra'):
            altered = copy.deepcopy(value)
            if kind == 'request': altered['request_id'] = fake_receipt(p.ARM_ORDER[1], 0)['request_id']
            elif kind == 'order': altered['probabilities'].reverse()
            elif kind == 'missing': altered['probabilities'].pop()
            elif kind == 'boolean': altered['probabilities'][0]['probability'] = True
            elif kind == 'extra': altered['answer'] = 'B'
            with self.assertRaises(ValueError):
                c.validate_response(p.encode(altered), row['request_id'], row['query_ids'])


if __name__ == '__main__':
    unittest.main(verbosity=2)
