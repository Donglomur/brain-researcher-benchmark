"""Tiny generated full-panel constant-target regressions; no study inputs."""
import copy
import importlib.util
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('constant_target_evaluator', ROOT / 'evaluator.py')
e = importlib.util.module_from_spec(spec)
spec.loader.exec_module(e)


def fixture():
    rng = e.legacy.np.random.default_rng(734)
    cases = {'source_task': 'NEURAL-071', 'source_task_sha256': e.legacy.SOURCE_TASK_SHA256,
             'target_ids': ['generated_a', 'generated_b'], 'runs': []}
    features, targets = {}, {}
    for listener in ('s1', 's2'):
        for i, split in enumerate(('train', 'train', 'dev', 'test', 'test')):
            n = 8
            rid = listener + '_' + str(i)
            run = {'id': rid, 'listener': listener, 'story_family': 'f' + str(i),
                   'story': 'story' + str(i), 'scan_identity': 'generated-' + rid,
                   'passage_ids': ['passage' + str(i)], 'split': split, 'n_time': n,
                   'indices': list(range(2, n)), 'tr': 1.5, 'scanner_start': 0.,
                   'story_start': 0., 'story_end': n * 1.5}
            cases['runs'].append(run)
            nuisance = rng.normal(size=(n, 4)); nuisance[:, -1] = e.legacy.np.arange(n) / n
            lexical = rng.normal(size=(n, 4)); contextual = rng.normal(size=(n, 4))
            y = e.legacy.np.column_stack([2 * contextual[:, 0] + .3 * nuisance[:, 0],
                                         contextual[:, 1] - .1 * nuisance[:, 1]])
            targets[rid] = y[run['indices']].tolist()
            times = (e.legacy.np.arange(n) * 1.5).tolist()
            features[rid] = {'nuisance': nuisance.tolist(), 'lexical': lexical.tolist(),
                             'contextual': contextual.tolist(), 'support_start': times,
                             'support_end': times}
    protocol = {'task_id': 'NEURAL-072', 'task_sha256': e.legacy.TASK_SHA256,
                'recipe': 'prospective-whitened-ridge-v1', 'cases_sha256': e.legacy.digest(cases),
                'context_direction': 'past_and_present', 'nuisance_columns': e.legacy.NUISANCE,
                'metric': 'run-centered-pooled-family-r2', 'constant_target_policy': 'reject',
                'case_scope': 'within_listener', 'lags': [0, 1], 'feature_rank': 1,
                'alphas': [.01, 1., 100.], 'bootstrap_replicates': 31,
                'null_replicates': 11, 'seed': 42, 'null_min_shift': 2}
    for key in ('atlas_pin', 'clock_manifest_pin', 'checkpoint_pin', 'checkpoint_exposure',
                'feature_lineage_pin', 'rights_review_pin'):
        protocol[key] = 'generated-control-only-unresolved-for-real-data'
    train = {r['id']: targets[r['id']] for r in cases['runs'] if r['split'] != 'test'}
    test = {r['id']: targets[r['id']] for r in cases['runs'] if r['split'] == 'test'}
    reference = e.encode(e.freeze_reference(protocol, cases, features, train))
    return protocol, cases, test, reference


class ConstantTargetControls(unittest.TestCase):
    def setUp(self):
        self.p, self.c, self.test, self.reference = fixture()

    def score(self, targets):
        candidate = {'schema': e.CANDIDATE_SCHEMA, 'task_id': 'NEURAL-072',
                     'protocol_sha256': e.legacy.digest(self.p), 'cases_sha256': e.legacy.digest(self.c),
                     'contextual': copy.deepcopy(targets)}
        return e.score(self.p, self.c, targets, candidate, self.reference, e.sha256(self.reference))

    def test_fractional_constant_rejected_through_selected_scorer(self):
        targets = {rid: [[.1, .1] for _ in values] for rid, values in self.test.items()}
        with self.assertRaisesRegex(e.ContractError, 'constant target'):
            self.score(targets)

    def test_any_constant_column_in_one_run_rejects_whole_panel(self):
        for column in (0, 1):
            targets = copy.deepcopy(self.test)
            for row in targets['s1_3']:
                row[column] = .1
            with self.subTest(column=column), self.assertRaisesRegex(e.ContractError, 'constant target'):
                self.score(targets)

    def test_integer_constant_still_rejected(self):
        targets = {rid: [[1., 1.] for _ in values] for rid, values in self.test.items()}
        with self.assertRaisesRegex(e.ContractError, 'constant target'):
            self.score(targets)

    def test_variable_targets_keep_exact_prediction_score(self):
        report = self.score(self.test)
        self.assertEqual(report['listener_macro_r2']['contextual'], 1.)
        self.assertEqual(report['counts'], {'listeners': 2, 'story_families': 2,
                         'listener_family_cells': 4, 'runs': 4, 'targets': 2})
        self.assertEqual(report['uncertainty']['valid'], 31)
        self.assertFalse(report['scientific_qualified'])
        self.assertFalse(report['submission_ready'])

    def test_small_nonconstant_variation_is_retained(self):
        targets = {rid: [[.1 + i * 1e-10, .1 - i * 1e-10] for i in range(len(values))]
                   for rid, values in self.test.items()}
        self.assertEqual(self.score(targets)['listener_macro_r2']['contextual'], 1.)


if __name__ == '__main__':
    unittest.main()
