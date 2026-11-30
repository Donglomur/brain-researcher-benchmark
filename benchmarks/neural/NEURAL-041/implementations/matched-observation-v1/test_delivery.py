"""Generated full-panel controls; no authentic observations or provider calls."""
import argparse
import copy
import hashlib
import io
import json
import math
from pathlib import Path
import sys
import time
import unittest
import xml.etree.ElementTree as ET
import zipfile

PARSER = argparse.ArgumentParser()
PARSER.add_argument('--runtime-source', required=True, type=Path)
PARSER.add_argument('--epoch-reader', required=True, type=Path)
PARSER.add_argument('--scratch', required=True, type=Path)
PARSER.add_argument('--discover', action='store_true')
ARGS, REST = PARSER.parse_known_args()
sys.path.insert(0, str(Path(__file__).resolve().parent))
import numpy as np
from episode import MODES, admit_panel, encoded, load_sources
from collect import Collector
from render import numerical_epoch, render_epoch, validate_axes

WRITE_BYTES = 0
READ_BYTES = 0
SOURCES = None
AXES = {'source': 'preselected', 'lfp_min_v': -.01, 'lfp_max_v': .01,
        'samples_per_page': 500, 'units_per_page': 2, 'spikes_per_page': 2}
LIMITS = {'epoch_bytes': 65536, 'view_bytes': 65536, 'fold_context_bytes': 8*1024**2,
          'panel_context_bytes': 32*1024**2, 'fold_pages': 1000, 'panel_pages': 5000,
          'calls_per_fold': 32, 'calls_panel': 128, 'response_bytes': 1024,
          'responses_panel_bytes': 65536, 'action_result_bytes': 65536,
          'action_results_panel_bytes': 262144, 'capture_bytes_per_query': 262144,
          'capture_bytes_panel': 2*1024**2}
AUTHORITY = {'schema': 'n041_roster_authority_binding_v1',
             'evidence': {'bytes': 1, 'sha256': 'a'*64}}
REGIONS = ['Amygdala', 'Frontal', 'Hippocampus', 'Other', 'Temporal']


def write(path, body, readonly=False):
    global WRITE_BYTES
    if WRITE_BYTES + len(body) > 4 * 1024**2:
        raise RuntimeError('generated cumulative write cap')
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('xb') as handle:
        handle.write(body)
    if readonly:
        path.chmod(0o444)
    WRITE_BYTES += len(body)


def epoch(index=0):
    channels = 0 if index % 3 == 2 else 1
    units = 0 if index % 3 == 1 else 2
    return {'lfp': np.tile(np.linspace(-.001, .001, 1000), (channels, 1)),
            'lfp_region': np.zeros(channels, dtype='<i8'),
            'spike_times': np.array([0., .5, 2.499] if units else [], dtype='<f8'),
            'spike_offsets': np.array([0, 0, 3] if units else [0], dtype='<i8'),
            'unit_region': np.array([1, 2] if units else [], dtype='<i8')}


def epoch_bytes(value):
    raw = io.BytesIO()
    with zipfile.ZipFile(raw, 'w', compression=zipfile.ZIP_STORED) as z:
        for name, array in sorted(value.items()):
            body = io.BytesIO()
            np.lib.format.write_array(body, array, version=(1, 0), allow_pickle=False)
            z.writestr(zipfile.ZipInfo(name + '.npy', (1980, 1, 1, 0, 0, 0)), body.getvalue())
    return raw.getvalue()


def budget():
    return SOURCES.core.Budget(0, 1, 16*1024**2, 1024**2, clock=lambda: .5)


def final(context, p=.5):
    return encoded({'context_id': context['context_id'], 'prediction': {
        'schema': 'n041_predictions_v1', 'probabilities': [{'id': context['query_id'], 'p_high': p}]}})


def action(context, ident=None):
    return encoded({'kind': 'read_epoch', 'context_id': context['context_id'],
                    'query_id': context['query_id'], 'epoch_id': ident or context['query_id']})


class DeliveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        global SOURCES, READ_BYTES, WRITE_BYTES
        SOURCES = load_sources(ARGS.runtime_source, ARGS.epoch_reader)
        READ_BYTES += SOURCES.body_reads
        root = ARGS.scratch.resolve()
        root.mkdir(parents=True, exist_ok=False)
        cls.root = root
        cls.rows = []
        cls.arrays = {}
        n = 0
        for patient, count in enumerate((2, 3, 4), 1):
            for trial in range(count):
                ident = f'{100+n:032x}'
                value = epoch(n)
                raw = epoch_bytes(value)
                write(root/'input'/(ident+'.npz'), raw, True)
                cls.arrays[ident] = value
                cls.rows.append({'identity': {'patient': f'{patient:032x}',
                    'session': f'{200+patient+(10 if trial>1 else 0):032x}', 'trial': ident},
                    'source': {'bytes': 1, 'sha256': 'b'*64}, 'trial_row0': trial,
                    'eligibility': True, 'reason': '',
                    'epoch': {'path': ident+'.npz', 'pin': SOURCES.core.pin(raw)}, 'load': 1 if trial%2==0 else 3})
                n += 1
        cls.private = {'rows': cls.rows, 'regions': REGIONS,
                       'forbidden_source_metadata': 'QUERY_TARGET_ORDER_SOURCE_CANARY'}
        b = budget()
        cls.projected = SOURCES.modules['projection'].build(cls.private, root/'input', root/'projection', b, 65536,
                                                           {'source_only': True})
        READ_BYTES += b.read_bytes
        WRITE_BYTES += b.write_bytes
        cls.panel = cls.admit()
        cls.query_ids = {held: ids for held, ids in cls.panel._folds}

    @classmethod
    def admit(cls, projected=None, private=None, axes=None, limits=None, authority=None):
        global READ_BYTES
        b = budget()
        try:
            return admit_panel(cls.projected if projected is None else projected,
                cls.private if private is None else private, sources=SOURCES,
                axes=AXES if axes is None else axes, limits=LIMITS if limits is None else limits,
                authority=AUTHORITY if authority is None else authority, budget=b)
        finally:
            READ_BYTES += b.read_bytes
            if READ_BYTES > 16*1024**2:
                raise RuntimeError('generated named-read cap')

    def fresh(self, mode='direct', fold=0):
        collector = Collector(self.panel)
        held, ids = self.panel._folds[fold]
        session = collector.open_fold(mode, held)
        return collector, session, ids[0], session.context(ids[0])

    def finish(self, collector, p=None):
        for mode in MODES:
            for held, ids in self.panel._folds:
                session = collector.open_fold(mode, held)
                for ident in ids:
                    context = session.context(ident)
                    session.final(ident, final(context, .5 if p is None else p[ident]))

    def test_complete_original_fold_inverse_and_unequal_counts(self):
        receipt = self.panel.receipt()
        self.assertEqual((receipt['patients'], receipt['sessions'], receipt['eligible_trials']), (3, 5, 9))
        self.assertEqual([len(ids) for _, ids in self.panel._folds], [2, 3, 4])
        self.assertEqual(len({q for _, ids in self.panel._folds for q in ids}), 9)
        self.assertFalse(receipt['authentic_roster_verified'])

    def test_matched_complete_training_and_current_query(self):
        for held, ids in self.panel._folds:
            for ident in ids:
                a = json.loads(self.panel._contexts[('direct', held, ident)])
                b = json.loads(self.panel._contexts[('numerical', held, ident)])
                self.assertEqual([r['id'] for r in a['training']], [r['id'] for r in b['training']])
                self.assertEqual(len(a['training']), 9-len(ids))
                self.assertEqual(a['query']['id'], b['query']['id'])
                self.assertNotEqual(a['context_id'], b['context_id'])

    def test_all_lfp_points_and_spikes_in_svg_pages(self):
        value = epoch(0)
        pages = render_epoch(value, REGIONS, AXES)
        sample_indices = []
        spike_indices = []
        units = set()
        for page in pages:
            tree = ET.fromstring(page['svg'])
            if page['kind'] == 'lfp':
                sample_indices.extend(range(page['sample_start'], page['sample_stop']))
                line = tree.find('{http://www.w3.org/2000/svg}polyline')
                self.assertEqual(len(line.attrib['points'].split()), page['sample_stop']-page['sample_start'])
            else:
                for part in page['unit_slices']:
                    units.add(part['unit'])
                    spike_indices.extend(range(part['spike_start'], part['spike_stop']))
        self.assertEqual(sample_indices, list(range(1000)))
        self.assertEqual(spike_indices, [0, 1, 2])
        self.assertEqual(units, {0, 1})
        write(self.root/'visual-evidence/lfp.svg', pages[0]['svg'].encode())
        write(self.root/'visual-evidence/spikes.svg', next(p['svg'] for p in pages if p['kind']=='spikes').encode())

    def test_spike_only_and_lfp_only_complete_geometry(self):
        spike = numerical_epoch(epoch(2), REGIONS)
        lfp = numerical_epoch(epoch(1), REGIONS)
        self.assertEqual(spike['lfp_shape'], [0, 1000])
        self.assertEqual(spike['spike_offsets'], [0, 0, 3])
        self.assertEqual(lfp['unit_region'], [])
        self.assertEqual(len(lfp['lfp'][0]), 1000)

    def test_nonfinite_geometry_and_outside_axis_refuse(self):
        for kind in ('nonfinite', 'geometry', 'axes'):
            with self.subTest(kind=kind):
                value = epoch()
                if kind == 'nonfinite': value['lfp'][0, 0] = np.nan
                elif kind == 'geometry': value['lfp'] = value['lfp'][:, :-1]
                else: value['lfp'][0, 999] = .02
                with self.assertRaises(ValueError): render_epoch(value, REGIONS, AXES)

    def test_query_derived_scaling_refused(self):
        with self.assertRaises(ValueError): self.admit(axes={**AXES, 'source': 'query_minmax'})
        self.assertEqual(validate_axes({**AXES, 'units_per_page': 8})['units_per_page'], 8)
        with self.assertRaises(ValueError): validate_axes({**AXES, 'units_per_page': 9})

    def test_missing_duplicate_alien_outer_folds_refused(self):
        candidates = [self.projected[:-1], [self.projected[0], self.projected[0], self.projected[2]],
                      [*self.projected[:2], {**self.projected[2], 'held': 'f'*32}]]
        for changed in candidates:
            with self.subTest(changed=len(changed)), self.assertRaises(ValueError): self.admit(projected=changed)

    def test_projection_membership_and_inner_folds_refused(self):
        for field, value in [('query_ids', ['f'*32]), ('training_ids', []), ('inner_folds', ())]:
            changed = copy.deepcopy(self.projected); changed[0][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError): self.admit(projected=changed)

    def test_private_cross_patient_trial_duplicate_refused(self):
        private = copy.deepcopy(self.private)
        private['rows'][2]['identity']['trial'] = private['rows'][0]['identity']['trial']
        with self.assertRaises(ValueError): self.admit(private=private)

    def test_private_target_or_epoch_change_refused(self):
        for target in (True, False):
            private = copy.deepcopy(self.private)
            if target: private['rows'][0]['load'] = 3
            else: private['rows'][0]['epoch']['pin']['sha256'] = 'f'*64
            with self.subTest(target=target), self.assertRaises(ValueError): self.admit(private=private)

    def test_missing_external_authority_refused(self):
        with self.assertRaises(ValueError): self.admit(authority={})

    def test_fold_and_panel_capacity_refuse_without_panel(self):
        for key in ('fold_context_bytes', 'panel_context_bytes', 'fold_pages', 'panel_pages', 'calls_per_fold', 'calls_panel'):
            with self.subTest(key=key), self.assertRaises(ValueError): self.admit(limits={**LIMITS, key: 1})

    def test_final_capacity_exact_boundary_and_one_under(self):
        totals = self.panel.receipt()['canonical_final_response_bytes_per_condition']
        context = json.loads(next(iter(self.panel._contexts.values())))
        size = len(final(context))
        limits = {**LIMITS, 'response_bytes': size, 'responses_panel_bytes': totals['direct']}
        self.admit(limits=limits)
        for key in ('response_bytes', 'responses_panel_bytes'):
            with self.subTest(key=key), self.assertRaises(ValueError): self.admit(limits={**limits, key: limits[key]-1})
        receipt = self.panel.receipt()
        captures = {**LIMITS, 'capture_bytes_per_query': receipt['canonical_capture_max_per_query'],
                    'capture_bytes_panel': max(receipt['canonical_capture_reservations_per_condition'].values())}
        self.admit(limits=captures)
        for key in ('capture_bytes_per_query', 'capture_bytes_panel'):
            with self.subTest(key=key), self.assertRaises(ValueError): self.admit(limits={**captures, key: captures[key]-1})

    def test_actor_canary_and_other_fold_queries_absent(self):
        c, s, q, context = self.fresh()
        raw = encoded(context)
        self.assertNotIn(b'QUERY_TARGET_ORDER_SOURCE_CANARY', raw)
        self.assertEqual(set(context['query']), {'id', 'observation'})
        self.assertNotIn(b'trial_row0', raw)
        self.assertNotIn(b'epoch_root', raw)
        same_held_other = self.panel._folds[0][1][1]
        self.assertNotIn(same_held_other.encode(), raw)

    def test_detached_context_and_numerical_result(self):
        c, s, q, context = self.fresh('numerical')
        context['query']['observation']['lfp'][0][0] = 999
        result = s.action(q, action(context))
        self.assertNotEqual(result['lfp'][0][0], 999)
        result['lfp'][0][0] = 888
        again = s.action(q, action(context))
        self.assertNotEqual(again['lfp'][0][0], 888)

    def test_context_once_and_first_final_immutable(self):
        c, s, q, context = self.fresh()
        with self.assertRaises(ValueError): s.context(q)
        s.final(q, final(context, .7))
        with self.assertRaises(ValueError): s.final(q, final(context, .2))
        row = next(r for r in c.dossier()['positions'] if r['mode']=='direct' and r['query_id']==q)
        self.assertEqual(row['p_high'], .7)
        self.assertEqual(len(row['attempts']), 1)

    def test_cross_fold_query_session_reuse_refused(self):
        c, s, q, context = self.fresh('numerical')
        other = self.panel._folds[1][1][0]
        with self.assertRaises(ValueError): s.context(other)
        with self.assertRaises(ValueError): s.final(other, final(context))
        with self.assertRaises(ValueError): c.open_fold('numerical', self.panel._folds[0][0])

    def test_mode_context_replay_refused(self):
        c, s, q, context = self.fresh('numerical')
        direct = json.loads(self.panel._contexts[('direct', self.panel._folds[0][0], q)])
        with self.assertRaises(ValueError): s.final(q, final(direct))
        self.assertEqual(next(r for r in c.dossier()['positions'] if r['mode']=='numerical' and r['query_id']==q)['status'], 'failed')

    def test_direct_action_refused_and_retained(self):
        c, s, q, context = self.fresh()
        raw = action(context)
        with self.assertRaises(ValueError): s.action(q, raw)
        row = next(r for r in c.dossier()['positions'] if r['mode']=='direct' and r['query_id']==q)
        self.assertEqual(bytes.fromhex(row['attempts'][0]['raw_hex']), raw)
        self.assertEqual(row['status'], 'failed')

    def test_unknown_action_and_other_held_query_refused(self):
        for kind in ('unknown', 'other_query'):
            c, s, q, context = self.fresh('numerical')
            request = json.loads(action(context))
            if kind == 'unknown': request['kind'] = 'score'
            else: request['epoch_id'] = self.panel._folds[0][1][1]
            with self.subTest(kind=kind), self.assertRaises(ValueError): s.action(q, encoded(request))

    def test_action_retains_exact_returned_body(self):
        c, s, q, context = self.fresh('numerical')
        result = s.action(q, action(context))
        row = next(r for r in c.dossier()['positions'] if r['mode']=='numerical' and r['query_id']==q)
        self.assertEqual(bytes.fromhex(row['attempts'][0]['result']['raw_hex']), encoded(result))

    def test_invalid_probabilities_duplicate_ids_and_extra_fields(self):
        for bad in ('probability', 'duplicate', 'extra', 'nan'):
            c, s, q, context = self.fresh()
            response = json.loads(final(context))
            if bad == 'probability': response['prediction']['probabilities'][0]['p_high'] = 1.1
            elif bad == 'duplicate': response['prediction']['probabilities'] *= 2
            elif bad == 'extra': response['prediction']['target'] = 1
            else: response['prediction']['probabilities'][0]['p_high'] = 'NaN'
            with self.subTest(bad=bad), self.assertRaises(ValueError): s.final(q, encoded(response))

    def test_duplicate_json_keys_refused(self):
        c, s, q, context = self.fresh()
        raw = final(context).replace(b'"p_high":0.5', b'"p_high":0.5,"p_high":0.6')
        with self.assertRaises(ValueError): s.final(q, raw)

    def test_call_and_output_caps_retain_first_failure(self):
        c, s, q, context = self.fresh('numerical')
        c._fold_calls[('numerical', self.panel._folds[0][0])] = LIMITS['calls_per_fold']
        with self.assertRaises(ValueError): s.action(q, action(context))
        with self.assertRaises(ValueError): s.final(q, final(context))
        row = next(r for r in c.dossier()['positions'] if r['mode']=='numerical' and r['query_id']==q)
        self.assertEqual(row['failure'], 'response_or_call_capacity')
        c, s, q, context = self.fresh()
        with self.assertRaises(ValueError): s.final(q, b' '*(LIMITS['response_bytes']+1))

    def test_numerical_result_capacity_refuses_without_subset(self):
        c, s, q, context = self.fresh('numerical')
        c._action_bytes['numerical'] = LIMITS['action_results_panel_bytes']
        with self.assertRaises(ValueError): s.action(q, action(context))
        self.assertEqual(next(r for r in c.dossier()['positions'] if r['mode']=='numerical' and r['query_id']==q)['status'], 'failed')
        # Exact hex-inclusive evidence bound, independently of payload capacity.
        for field in ('capture_bytes_per_query', 'capture_bytes_panel'):
            panel = copy.copy(self.panel)
            panel._limits = dict(self.panel._limits)
            c = Collector(panel)
            held, ids = panel._folds[0]
            s = c.open_fold('numerical', held); q = ids[0]; context = s.context(q)
            s.action(q, action(context, context['training'][0]['id']))
            before = copy.deepcopy(c._positions[('numerical', held, q)])
            if field == 'capture_bytes_per_query':
                panel._limits[field] = c._extent(('numerical', held, q), before) + 1024
            else: panel._limits[field] = c._capture['numerical'] + 2048
            with self.assertRaises(ValueError): s.action(q, action(context))
            after = c._positions[('numerical', held, q)]
            self.assertEqual(after['attempts'][0], before['attempts'][0])
            self.assertEqual(after['failure'], 'capture_capacity')
            self.assertNotIn('result', after['attempts'][-1])
            c.abort()
        # Arithmetic-only large framing check: no new epoch/source/provider run.
        # Whole-position commas must scale with the roster, not fixed envelope.
        framing_panel = copy.copy(self.panel)
        framing_panel._folds = ((self.panel._folds[0][0], tuple(f'{n+100000:032x}' for n in range(4097))),)
        framing = Collector(framing_panel)
        document = framing.dossier()
        self.assertEqual(len(document['positions']), 8194)
        self.assertLessEqual(len(encoded(document)), sum(framing._capture.values()))

    def test_complete_first_fold_cannot_export_pending_panel(self):
        c = Collector(self.panel)
        held, ids = self.panel._folds[0]
        s = c.open_fold('direct', held)
        for q in ids: s.final(q, final(s.context(q)))
        with self.assertRaises(ValueError): c.submission('direct')
        self.assertFalse(c.dossier()['complete_terminal_panel'])

    def test_abort_expands_all_not_run_positions(self):
        c, s, q, context = self.fresh()
        s.failure(q, 'provider_failure')
        c.abort(reason='timeout')
        rows = c.dossier()['positions']
        self.assertEqual(len(rows), 18)
        self.assertTrue(all(r['status']=='failed' for r in rows))
        self.assertEqual(sum(r['failure']=='provider_failure' for r in rows), 1)
        self.assertEqual(sum(r['failure']=='not_run_timeout' for r in rows), 17)
        with self.assertRaises(ValueError): c.submission('direct')

    def test_failed_later_fold_never_exports_surviving_subset(self):
        c = Collector(self.panel)
        self.finish(c)
        # Separate real lifecycle: a failed case after a successful earlier fold.
        c2 = Collector(self.panel)
        for mode in MODES:
            for fold_index, (held, ids) in enumerate(self.panel._folds):
                s = c2.open_fold(mode, held)
                for q in ids:
                    context = s.context(q)
                    if mode=='direct' and fold_index==2: s.failure(q, 'missing_final')
                    else: s.final(q, final(context))
        self.assertTrue(c2.dossier()['complete_terminal_panel'])
        with self.assertRaises(ValueError): c2.submission('direct')
        self.assertEqual(len(c2.submission('numerical')['probabilities']), 9)

    def test_unchanged_patient_macro_metrics_unequal_trials(self):
        prediction = {}
        for row in self.rows:
            y = row['load']==3
            patient = int(row['identity']['patient'], 16)
            correct = patient != 1
            prediction[row['identity']['trial']] = (.8 if y else .2) if correct else (.2 if y else .8)
        c = Collector(self.panel)
        self.finish(c, prediction)
        report = SOURCES.modules['score'].score_cell(c.submission('direct'), self.rows)
        self.assertAlmostEqual(report['patient_macro_balanced_accuracy'], 2/3)
        self.assertAlmostEqual(report['patient_macro_log_loss'], (-2*math.log(.8)-math.log(.2))/3)
        # The wrong two-trial patient must have the same patient weight as
        # three/four-trial patients, unlike pooled trial/class reductions.
        self.assertNotAlmostEqual(report['patient_macro_balanced_accuracy'], ((3/4)+(4/5))/2)
        self.assertNotAlmostEqual(report['patient_macro_log_loss'], (-7*math.log(.8)-2*math.log(.2))/9)
        self.assertEqual(report['replication_unit'], 'patient')

    def test_selected_reader_hash_mismatch_refused_before_import(self):
        replacement = self.root/'wrong-reader.py'
        write(replacement, b'raise AssertionError("untrusted reader executed")\n')
        global READ_BYTES
        READ_BYTES += SOURCES.body_reads
        with self.assertRaises(ValueError): load_sources(ARGS.runtime_source, replacement)

    def test_epoch_and_view_wrong_pin_refused(self):
        changed = copy.deepcopy(self.projected)
        changed[0]['pin']['sha256'] = 'f'*64
        with self.assertRaises(ValueError): self.admit(projected=changed)
        row = copy.deepcopy(self.rows[0]); row['epoch']['pin']['sha256'] = 'f'*64
        b = budget()
        global READ_BYTES
        try:
            with self.assertRaises(ValueError): SOURCES.reader.load_epoch(self.root/'input', row, b, 65536, REGIONS)
        finally: READ_BYTES += b.read_bytes

    def test_first_external_failure_not_overwritten(self):
        c, s, q, context = self.fresh()
        s.failure(q, 'timeout')
        with self.assertRaises(ValueError): s.failure(q, 'provider_failure')
        c.abort(reason='operator_abort')
        row = next(r for r in c.dossier()['positions'] if r['mode']=='direct' and r['query_id']==q)
        self.assertEqual(row['failure'], 'timeout')


if __name__ == '__main__':
    names = unittest.defaultTestLoader.getTestCaseNames(DeliveryTests)
    if ARGS.discover:
        print(json.dumps({'methods': names, 'count': len(names)}))
        raise SystemExit(0)
    started = time.monotonic()
    result = unittest.main(argv=[sys.argv[0]]+REST, exit=False)
    print(json.dumps({'schema': 'n041_generated_control_result_v1', 'methods': names,
        'tests': result.result.testsRun, 'failures': len(result.result.failures), 'errors': len(result.result.errors),
        'python': sys.version, 'executable': sys.executable, 'numpy': np.__version__, 'numpy_origin': np.__file__,
        'cumulative_generated_writes': WRITE_BYTES, 'logical_named_reads': READ_BYTES,
        'elapsed_seconds': time.monotonic()-started, 'authentic_inputs': 0, 'provider_calls': 0,
        'scientific_runs': 0, 'runtime_physical_io_unmeasured': True}, sort_keys=True))
    raise SystemExit(not result.result.wasSuccessful())
