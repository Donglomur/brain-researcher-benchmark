"""Generated full92 controls for exact constant-target R²; no authentic data."""
import hashlib
import importlib.util
import json
import math
from pathlib import Path
import unittest


HERE = Path(__file__).resolve().parent


def load(path):
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader(path.stem, loader=None))
    module.__file__ = str(path)
    exec(compile(path.read_bytes(), str(path), 'exec'), module.__dict__)
    return module


scorer = load(HERE / 'science/private/scorer.py')
interface = load(HERE / 'science/public/interface.py')
CONSTANT = 1.5 + 2**-45


def fixture(mode='constant_active', offset=0.0):
    cases = dict(schema='neural021_public_cases_v1', task_id='NEURAL-021', time_bins=30,
                 queries=[dict(trial_id='q%04d' % i, condition='active' if i < 52 else 'passive')
                          for i in range(92)])
    cases_bytes = json.dumps(cases, allow_nan=False).encode()
    digest = hashlib.sha256(cases_bytes).hexdigest()
    targets, predictions = [], []
    for query in cases['queries']:
        values = []
        for t in range(30):
            if mode == 'both_constant':
                pair = [CONSTANT, -2 * CONSTANT]
            elif mode == 'one_constant_axis':
                pair = [CONSTANT, float(t)]
            elif mode == 'near_constant':
                value = CONSTANT if t % 2 else math.nextafter(CONSTANT, math.inf)
                pair = [value, value]
            else:
                pair = [CONSTANT, CONSTANT] if query['condition'] == 'active' else [float(t), float(t)]
            values.append(pair)
        targets.append(values)
        prediction = [[x + offset if a == 0 or mode != 'one_constant_axis' else x
                       for a, x in enumerate(pair)] for pair in values]
        predictions.append(dict(trial_id=query['trial_id'], velocity_m_s=prediction))
    gold = dict(schema='neural021_private_targets_v1', cases_sha256=digest,
                query_ids=[query['trial_id'] for query in cases['queries']], velocity_m_s=targets)
    submission = dict(schema='neural021_trajectory_predictions_v1', task_id='NEURAL-021',
                      cases_sha256=digest, predictions=predictions)
    return json.dumps(submission, allow_nan=False).encode(), cases_bytes, gold


def evaluate(*args, **kwargs):
    submission, cases, gold = fixture(*args, **kwargs)
    return scorer.score(submission, cases, lambda: gold, interface)


class ConstantTarget(unittest.TestCase):
    def test_rounded_constant_perfect_is_null(self):
        self.assertNotEqual(math.fsum([CONSTANT] * (52 * 30)) / (52 * 30), CONSTANT)
        report = evaluate()
        active = report['conditions']['active']
        self.assertEqual(active['r2_status'], 'undefined_constant_target')
        self.assertIsNone(active['r2_variance_weighted'])
        self.assertEqual(active['axis_r2'], [None, None])
        self.assertEqual(active['squared_euclidean_loss_m2_s2'], 0.0)
        self.assertIsNone(report['mean_condition_r2'])
        self.assertEqual(report['conditions']['passive']['r2_variance_weighted'], 1.0)
        self.assertEqual([report['conditions'][c]['trials'] for c in ('active', 'passive')], [52, 40])
        self.assertEqual([report['conditions'][c]['trajectory_rows'] for c in ('active', 'passive')], [1560, 1200])

    def test_rounded_constant_imperfect_retains_loss(self):
        report = evaluate(offset=1.0)
        active = report['conditions']['active']
        self.assertEqual(active['r2_status'], 'undefined_constant_target')
        self.assertIsNone(active['r2_variance_weighted'])
        self.assertEqual(active['axis_r2'], [None, None])
        self.assertEqual(active['squared_euclidean_loss_m2_s2'], 2.0)
        self.assertIsNone(report['mean_condition_r2'])
        self.assertIsNotNone(report['conditions']['passive']['r2_variance_weighted'])

    def test_both_conditions_and_distinct_axis_constants(self):
        report = evaluate(mode='both_constant')
        self.assertIsNone(report['mean_condition_r2'])
        for condition in report['conditions'].values():
            self.assertEqual(condition['r2_status'], 'undefined_constant_target')
            self.assertIsNone(condition['r2_variance_weighted'])
            self.assertEqual(condition['axis_r2'], [None, None])
            self.assertEqual(condition['squared_euclidean_loss_m2_s2'], 0.0)

    def test_one_constant_axis_retains_pooled_error(self):
        report = evaluate(mode='one_constant_axis', offset=1.0)
        for condition in report['conditions'].values():
            n = condition['trajectory_rows']
            sst = math.fsum((float(t) - 14.5)**2 for _ in range(condition['trials']) for t in range(30))
            self.assertEqual(condition['r2_status'], 'defined')
            self.assertEqual(condition['axis_r2'], [None, 1.0])
            self.assertEqual(condition['r2_variance_weighted'], 1.0 - n / sst)
            self.assertEqual(condition['squared_euclidean_loss_m2_s2'], 1.0)
        self.assertIsNotNone(report['mean_condition_r2'])

    def test_adjacent_float_targets_remain_variable(self):
        self.assertNotEqual(CONSTANT, math.nextafter(CONSTANT, math.inf))
        report = evaluate(mode='near_constant')
        self.assertEqual(report['mean_condition_r2'], 1.0)
        for condition in report['conditions'].values():
            self.assertEqual(condition['r2_status'], 'defined')
            self.assertEqual(condition['r2_variance_weighted'], 1.0)
            self.assertEqual(condition['axis_r2'], [1.0, 1.0])
            self.assertEqual(condition['squared_euclidean_loss_m2_s2'], 0.0)

    def test_last_bin_rejected_before_private_callback(self):
        submission, cases, _ = fixture()
        value = json.loads(submission)
        value['predictions'][-1]['velocity_m_s'][-1] = [False, 0.0]
        def forbidden_loader():
            raise AssertionError('private loader must not be called')
        with self.assertRaises(ValueError):
            scorer.score(json.dumps(value).encode(), cases, forbidden_loader, interface)


if __name__ == '__main__':
    unittest.main()
