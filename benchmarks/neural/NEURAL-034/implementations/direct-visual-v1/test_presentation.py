"""Generated presentation controls; no authentic observations or provider calls."""
import copy
import hashlib
import importlib.util
import json
import os
from pathlib import Path
import struct
import tempfile
import types
import unittest
from unittest.mock import patch
import zlib

import presentation as p


def frozen():
    return {'mode': p.MODE, 'gain_units_per_division': 1.0,
            'capacity': {'max_images': 140, 'max_width': 1400, 'max_height': 820,
                         'max_encoded_bytes': 2 * 1024**2},
            'inference': {'wall_seconds': 900, 'max_output_tokens': 4096, 'max_response_bytes': 100000},
            'preparation_seconds': 120}


def blank_png():
    def chunk(kind, body):
        return struct.pack('>I', len(body)) + kind + body + struct.pack('>I', zlib.crc32(kind + body))
    rows = (b'\0' + bytes(1400 * 3)) * 820
    return (b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', 1400, 820, 8, 2, 0, 0, 0)) +
            chunk(b'IDAT', zlib.compress(rows)) + chunk(b'IEND', b''))


class GeneratedPacket:
    def __init__(self, fold=0, host_name='private-animal-context-A'):
        self.fold = fold
        self.pin = {'bytes': 4371604, 'sha256': format(fold + 1, '064x')}
        self.ids = [format(fold * 20 + index + 1, '024x') for index in range(20)]
        self.host_name = host_name
        self.windows = [[0.0] * 12 for _ in range(300)]
        self.behavior = [float(index % 2) for index in range(300)]

    def __getattr__(self, name):
        if name in {'animal_id', 'session', 'query_labels', 'source_path', 'id_key', 'private_targets'}:
            raise AssertionError('Forbidden metadata accessed: ' + name)
        raise AttributeError(name)

    def observation(self, role, index):
        result = {'role': role, 'index': index, 'windows': self.windows, 'behavior': self.behavior}
        if role == 'training':
            result['label'] = index % 2
        return result


class FastRenderer:
    def __init__(self, image):
        self.image = image
        self.calls = []

    def render(self, record, gain, raster):
        self.calls.append((record['role'], record['index'], record.get('label'), gain))
        return self.image, []


class PresentationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.image = blank_png()

    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix='n034-direct-generated-')
        self.root = Path(self.temporary.name).resolve()
        self.packet = GeneratedPacket()
        self.renderer = FastRenderer(self.image)
        self.source_pin = p.pin(b'generated source identity')

    def tearDown(self):
        self.temporary.cleanup()

    def make(self, name='presentation', selection=None, renderer=None, packet=None):
        return p.prepare_packet(packet or self.packet, selection or frozen(), self.root / name,
                                renderer or self.renderer, None, self.source_pin)

    def test_complete_static_projection_counts_and_exact_byte_capacity(self):
        receipt = self.make()
        self.assertEqual(receipt['status'], 'prepared')
        self.assertEqual(receipt['counts'], p.COUNTS)
        self.assertEqual(receipt['counts']['pixels'], 160720000)
        expected = [(role, index, index % 2 if role == 'training' else None, 1.0)
                    for role, index in p.order()]
        self.assertEqual(self.renderer.calls, expected + expected)
        verified, observation = p.verify_presentation(self.root / 'presentation')
        self.assertEqual(verified, receipt)
        self.assertEqual(receipt['encoded_bytes']['images'], 140 * len(self.image))
        body = (self.root / 'presentation/public/OBSERVATION.json').read_bytes()
        self.assertEqual(receipt['encoded_bytes']['total'], 140 * len(self.image) + len(body))
        self.assertEqual(len(observation['images']), 140)
        self.assertTrue(all(not value for value in receipt['qualification'].values()))

    def test_private_identifiers_and_query_labels_never_project(self):
        with patch.object(p.secrets, 'token_hex', return_value='a' * 32):
            self.make('first')
            self.make('renamed', packet=GeneratedPacket(host_name='other-mouse-session-B'))
        first = (self.root / 'first/public/OBSERVATION.json').read_bytes()
        second = (self.root / 'renamed/public/OBSERVATION.json').read_bytes()
        self.assertEqual(first, second)
        public = p.decode(first)
        self.assertNotIn('fold', public)
        self.assertNotIn('input', public)
        self.assertNotIn('source', public)
        for role, index in p.order():
            row = public['images'][index if role == 'training' else 120 + index]
            self.assertEqual(row['file'], f'images/{role}-{index:03d}.png')
            self.assertEqual('context_label' in row, role == 'training')
            self.assertEqual('query_id' in row, role == 'query')
        for forbidden in (self.packet.host_name, str(self.root), 'animal_id', 'query_labels', 'id_key'):
            self.assertNotIn(forbidden.encode(), first)

    def test_capacity_failure_measures_full_panel_and_releases_no_projection(self):
        value = frozen()
        value['capacity']['max_images'] = 139
        value['capacity']['max_encoded_bytes'] = 1
        result = self.make(selection=value)
        self.assertEqual(result['status'], 'presentation_failed')
        self.assertEqual(result['measured_images'], 140)
        self.assertEqual(result['query_ids'], self.packet.ids)
        self.assertEqual(result['encoded_bytes']['images'], 140 * len(self.image))
        self.assertEqual(len(self.renderer.calls), 140)
        self.assertEqual({x['dimension'] for x in result['capacity_failures']}, {'image_count', 'encoded_bytes'})
        self.assertFalse((self.root / 'presentation/public').exists())
        self.assertTrue((self.root / 'presentation/CAPACITY_FAILED.json').is_file())
        with self.assertRaises(ValueError):
            p.verify_presentation(self.root / 'presentation')

    def test_clipping_retains_full_roster_without_dropping_case(self):
        class Clipping(FastRenderer):
            def render(self, record, gain, raster):
                body, _ = super().render(record, gain, raster)
                return body, [12] if record['role'] == 'query' and record['index'] == 19 else []
        result = self.make(renderer=Clipping(self.image))
        self.assertEqual(result['clipped'], [{'role': 'query', 'index': 19, 'cells': [12]}])
        self.assertEqual(len(result['query_ids']), 20)
        self.assertFalse(result['score_eligible'])
        self.assertFalse((self.root / 'presentation/public').exists())
        self.assertTrue((self.root / 'presentation/PRESENTATION_FAILED.json').is_file())

    def test_changed_second_pass_cannot_be_admitted(self):
        class Changed(FastRenderer):
            def render(self, record, gain, raster):
                body, flags = super().render(record, gain, raster)
                return body + (b'changed' if len(self.calls) > 140 else b''), flags
        with self.assertRaises(ValueError):
            self.make(renderer=Changed(self.image))
        self.assertFalse((self.root / 'presentation/PRESENTATION.json').exists())
        self.assertTrue((self.root / 'presentation/PRESENTATION_FAILED.json').exists())

    def test_missing_extra_mutated_images_and_failed_markers_are_rejected(self):
        self.make()
        root = self.root / 'presentation'
        image = root / 'public/images/query-019.png'
        original = image.read_bytes()
        image.write_bytes(original + b'x')
        with self.assertRaises(ValueError):
            p.verify_presentation(root)
        image.write_bytes(original)
        (root / 'public/images/animal-A.png').write_bytes(original)
        with self.assertRaises(ValueError):
            p.verify_presentation(root)
        (root / 'public/images/animal-A.png').unlink()
        image.unlink()
        with self.assertRaises(ValueError):
            p.verify_presentation(root)

    def test_invalid_selection_and_geometry_do_not_silently_resize(self):
        for gain in (True, float('inf'), 0):
            value = frozen()
            value['gain_units_per_division'] = gain
            with self.subTest(gain=gain), self.assertRaises(ValueError):
                p.selection(value)
        altered = bytearray(self.image)
        altered[16:20] = struct.pack('>I', 700)
        with self.assertRaises(ValueError):
            p.png_geometry(bytes(altered))

    def test_original_renderer_receives_exact_permitted_generated_observation(self):
        repo = Path(os.environ.get('NEURAL034_TEST_REPO', str(p.HERE.parents[4])))
        paths = [('render', 'benchmarks/neural/NEURAL-034/implementations/fold-viewer-v1/render.py',
                  'fe5290719e448a2acd9971ecbc47a4014ebc5fceb87d0277d42c4b8607a2dd65'),
                 ('raster', 'benchmarks/neural/NEURAL-077/implementations/visual-viewer-v1/raster.py',
                  'b8cc040978a38104a9adc7747748411e4abe61aa9df9c5a6cdd3c00902dd2a18')]
        modules = {}
        for name, relative, digest in paths:
            body = (repo / relative).read_bytes()
            self.assertEqual(hashlib.sha256(body).hexdigest(), digest)
            module = types.ModuleType('n034_generated_' + name)
            module.__file__ = str(repo / relative)
            exec(compile(body, module.__file__, 'exec'), module.__dict__)
            modules[name] = module
        for role in ('training', 'query'):
            record = self.packet.observation(role, 0)
            image, clipped = modules['render'].render(record, 1.0, modules['raster'])
            self.assertEqual(clipped, [])
            p.png_geometry(image)
            row = p.image_row(record, image, self.packet.ids)
            self.assertEqual('context_label' in row, role == 'training')
            self.assertEqual('query_id' in row, role == 'query')
        self.assertEqual(record['windows'], [[0.0] * 12 for _ in range(300)])

    def test_seven_real_projection_interfaces_collect_exactly_140_generated_cases(self):
        import responses as r
        roots = []
        for fold in range(7):
            name = f'fold-{fold}'
            self.make(name, packet=GeneratedPacket(fold=fold))
            roots.append(self.root / name)
        attempt = self.root / 'attempt'
        sealed = r.freeze_attempt(roots, attempt, expected_source=self.source_pin)
        self.assertEqual(sealed['counts'], {'folds': 7, 'scored_cases': 140, 'image_exposures': 980})
        for fold, row in enumerate(sealed['folds']):
            body = p.encode({'schema': r.RESPONSE_SCHEMA, 'request_id': row['request_id'],
                             'probabilities': [{'query_id': q, 'probability': 0.5} for q in row['query_ids']]})
            path = self.root / f'response-{fold}.json'
            p.write_new(path, body)
            self.assertEqual(r.capture_response(attempt, fold, path)['disposition'], 'valid')
        output = self.root / 'submission.json'
        report = r.collect(attempt, output)
        self.assertEqual(report['status'], 'complete_unqualified')
        self.assertEqual(report['required_cases'], 140)
        rows = p.decode(output.read_bytes())['probabilities']
        self.assertEqual([(row['fold'], row['query_id']) for row in rows],
                         [(f, q) for f in range(7) for q in GeneratedPacket(f).ids])
        self.assertEqual(len(rows), 140)
        self.assertTrue(all(value is False for value in report['qualification'].values()))


if __name__ == '__main__':
    unittest.main()
