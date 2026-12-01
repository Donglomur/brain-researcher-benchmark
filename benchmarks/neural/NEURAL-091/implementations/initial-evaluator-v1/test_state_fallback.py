"""Generated complete-route fallback controls; no authentic recordings."""
import copy
import importlib.util
import math
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

import evaluator as e

_v2_path = Path(e.__file__).resolve().parents[1] / 'complete-roster-evaluator-v2' / 'complete_roster.py'
_spec = importlib.util.spec_from_file_location('state_fallback_complete_roster', _v2_path)
v2 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v2)

TINY_PRIOR = math.ulp(0.0)


def fixture(prior=TINY_PRIOR, *, seen=False, zero_training=False):
    presentations = [
        {'presentation_id': 'train-low', 'stimulus_name': 'drifting_gratings',
         'stimulus_condition_id': 'c-low', 'start_time': -4, 'stop_time': -2},
        {'presentation_id': 'train-high', 'stimulus_name': 'drifting_gratings',
         'stimulus_condition_id': 'c-high', 'start_time': 0, 'stop_time': 2},
        {'presentation_id': 'query-scene', 'stimulus_name': 'natural_scenes',
         'stimulus_condition_id': 'c-scene', 'start_time': 4, 'stop_time': 6},
        {'presentation_id': 'query-movie', 'stimulus_name': 'natural_movie_one',
         'stimulus_condition_id': 'c-movie', 'start_time': 8, 'stop_time': 10},
    ]
    sessions, roster = [], []
    for i in range(2):
        sid, mouse = 'generated-session-' + str(i), 'generated-mouse-' + str(i)
        session = {'session_id': sid, 'mouse_id': mouse,
                   'session_type': 'brain_observatory_1.1',
                   'source_file_sha256': str(i + 1) * 64, 'source_file_bytes': 123,
                   'units': [{'unit_id': 'unit', 'probe_id': 'probe',
                              'spike_times': ([] if zero_training else [-3.5, -3.0]) + [4.5, 8.5]}],
                   'presentations': copy.deepcopy(presentations), 'invalid_intervals': [],
                   'running_samples': [
                       {'start_time': a, 'stop_time': b, 'velocity': value}
                       for a, b, value in [(-6, -4, 0), (-2, 0, 2), (2, 4, 2), (6, 8, 2)]],
                   'pupil_samples': [{'time': -6, 'pupil_area': 10}, {'time': -2, 'pupil_area': 0},
                                     {'time': 2, 'pupil_area': 0 if seen else 10},
                                     {'time': 6, 'pupil_area': 0 if seen else 10}]}
        sessions.append(session)
        roster.append({'session_id': sid, 'mouse_id': mouse, 'unit_ids': ['unit'],
                       'source_file_sha256': session['source_file_sha256'], 'source_file_bytes': 123,
                       'presentation_ids': [p['presentation_id'] for p in presentations],
                       'presentation_table_sha256': e.digest(presentations)})
    protocol = {'schema_version': 1, 'contract_sha256': e.CONTRACT_SHA256,
                'sdk_commit': e.SDK_PIN, 'session_type': 'brain_observatory_1.1',
                'heldout_families': ['natural_scenes', 'natural_movie_one'],
                'temporal_guard_seconds': .2, 'pupil_max_age_seconds': 2,
                'state_history_seconds': 2, 'state_prior_seconds': prior,
                'quality_selection_policy': 'generated software controls only', 'sessions': roster}
    return {'source': e.SOURCE, 'sessions': sessions}, protocol


def complete(prior=TINY_PRIOR, **kwargs):
    public, private = e.prepare(*fixture(prior, **kwargs))
    v2.validate_packet(public, private)
    return public, private


class StateFallbackControls(unittest.TestCase):
    def test_fractional_unseen_fallback_and_complete_score(self):
        public, private = complete()
        controls = e.fit_controls(public)
        self.assertEqual((len(public['training']), len(public['query'])), (4, 4))
        self.assertEqual(controls['running_pupil'], controls['mean_rate'])
        self.assertEqual([p['rate_hz'] for p in controls['running_pupil']], [.5] * 4)
        report = v2.score(public, private, controls['running_pupil'], bootstrap_replicates=17)
        self.assertEqual(report['overall']['mouse_macro_bits_per_spike'], 0.)
        self.assertEqual(report['overall']['status'], 'finite')
        self.assertEqual(report['overall']['mouse_count'], 2)
        self.assertEqual(report['uncertainty']['limits'], [0., 0.])
        self.assertFalse(report['research_qualified'])

    def test_prior_choice_does_not_change_unseen_fallback(self):
        for prior in (TINY_PRIOR, 1e-100, 1., 1e100):
            with self.subTest(prior=prior):
                public, _ = complete(prior)
                controls = e.fit_controls(public)
                self.assertEqual(controls['running_pupil'], controls['mean_rate'])

    def test_seen_cell_shrinkage_is_preserved(self):
        for prior, expected in ((1., 1. / 6.), (TINY_PRIOR, 0.), (2., .25)):
            with self.subTest(prior=prior):
                public, _ = complete(prior, seen=True)
                controls = e.fit_controls(public)
                self.assertEqual([p['rate_hz'] for p in controls['running_pupil']], [expected] * 4)
                self.assertEqual([p['rate_hz'] for p in controls['mean_rate']], [.5] * 4)

    def test_huge_finite_prior_keeps_unseen_finite_training_mean(self):
        bundle, protocol = fixture(1e308)
        for session in bundle['sessions']:
            session['units'][0]['spike_times'] = [-3.9 + .2 * i for i in range(8)] + [4.5, 8.5]
        public, private = e.prepare(bundle, protocol)
        v2.validate_packet(public, private)
        controls = e.fit_controls(public)
        self.assertEqual([p['rate_hz'] for p in controls['running_pupil']], [2.] * 4)
        self.assertEqual(v2.score(public, private, controls['running_pupil'],
                                 bootstrap_replicates=17)['overall']['mouse_macro_bits_per_spike'], 0.)

    def test_zero_training_rate_policy_is_preserved(self):
        public, private = complete(zero_training=True)
        controls = e.fit_controls(public)
        self.assertEqual([p['rate_hz'] for p in controls['running_pupil']], [0.] * 4)
        report = v2.score(public, private, controls['running_pupil'], bootstrap_replicates=17)
        self.assertEqual(report['overall']['status'], 'undefined')
        self.assertIsNone(report['overall']['mouse_macro_bits_per_spike'])
        self.assertEqual(report['overall']['mouse_count'], 2)
        self.assertTrue(all('zero_training_rate_positive_target' in row['status']
                            for row in report['overall']['mice']))

    def test_mean_rate_comparator_is_unchanged(self):
        public, private = complete()
        report = v2.score(public, private, e.fit_controls(public)['mean_rate'], bootstrap_replicates=17)
        self.assertEqual(report['overall']['mouse_macro_bits_per_spike'], 0.)
        self.assertEqual(report['uncertainty']['limits'], [0., 0.])

    def test_invalid_prior_and_incomplete_predictions_still_reject(self):
        for prior in (0., -1., float('nan'), float('inf')):
            with self.subTest(prior=prior), self.assertRaises(ValueError):
                e.prepare(*fixture(prior))
        public, private = complete()
        with self.assertRaisesRegex(ValueError, 'exactly cover'):
            v2.score(public, private, e.fit_controls(public)['running_pupil'][:-1])

    def test_documented_controls_command_uses_exact_fallback(self):
        public, private = complete()
        with tempfile.TemporaryDirectory() as directory:
            source, output = Path(directory) / 'public.json', Path(directory) / 'controls.json'
            e.write_json(source, public)
            with mock.patch.object(sys, 'argv', ['evaluator.py', 'controls', '--public', str(source),
                                                 '--output', str(output)]):
                e.main()
            controls = e.read_json(output)
        self.assertEqual(controls['running_pupil'], controls['mean_rate'])
        self.assertEqual(v2.score(public, private, controls['running_pupil'],
                                 bootstrap_replicates=17)['overall']['status'], 'finite')

    def test_query_spikes_do_not_change_controls(self):
        bundle, protocol = fixture()
        public, private = e.prepare(bundle, protocol)
        bundle['sessions'][0]['units'][0]['spike_times'].append(9.)
        changed, other_private = e.prepare(bundle, protocol)
        self.assertEqual(changed, public)
        self.assertEqual(e.fit_controls(changed), e.fit_controls(public))
        self.assertNotEqual(other_private['targets'], private['targets'])


if __name__ == '__main__':
    unittest.main()
