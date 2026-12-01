"""Generated full-shape retrieval controls; no simulation or scientific qualification."""
import importlib
from pathlib import Path
import sys
import types
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / "benchmarks/paper/PAPER-FIND-050/implementations/paper-find050-programme/source/critical"
PACKAGE = "_find050_retrieval_controls"
package = types.ModuleType(PACKAGE)
package.__path__ = [str(SOURCE)]
sys.modules[PACKAGE] = package
memory = importlib.import_module(PACKAGE + ".memory_reference")


class RetrievalRanking(unittest.TestCase):
    def test_huge_prediction_does_not_receive_false_credit(self):
        prototypes = np.zeros((1000, 100))
        prototypes[:, 0] = np.arange(1000) / 1000
        predictions = prototypes.copy()
        predictions[0, 0] = 1e20
        actual = memory.retrieval(predictions, prototypes, list(range(1000)), np.eye(100))
        self.assertEqual(actual, [False] + [True] * 999)

    def test_large_signed_predictions_follow_the_gram_metric(self):
        prototypes = np.zeros((1000, 100))
        prototypes[:, 0] = np.linspace(-1, 1, 1000)
        predictions = prototypes.copy()
        predictions[0, 0] = 1e20
        predictions[-1, 0] = -1e20
        gram = np.eye(100)
        gram[0, 0] = 4
        actual = memory.retrieval(predictions, prototypes, list(range(1000)), gram)
        self.assertEqual(actual, [False] + [True] * 998 + [False])

    def test_ordinary_nonidentity_gram_matches_direct_distances(self):
        rng = np.random.default_rng(1729)
        prototypes = rng.uniform(-1, 1, (1000, 100))
        predictions = prototypes + rng.uniform(-0.01, 0.01, (1000, 100))
        for index in range(0, 1000, 7):
            predictions[index] = prototypes[(index + 123) % 1000]
        diagonal = np.linspace(1, 2, 100)
        gram = np.diag(diagonal)
        gram[0, 1] = gram[1, 0] = 0.25
        expected = []
        for index, prediction in enumerate(predictions):
            delta = prediction - prototypes
            distance = np.sum(delta * delta * diagonal, axis=1)
            distance += 0.5 * delta[:, 0] * delta[:, 1]
            expected.append(int(distance.argmin()) == index)
        self.assertTrue(0 < sum(expected) < 1000)
        self.assertEqual(memory.retrieval(predictions, prototypes, list(range(1000)), gram), expected)

    def test_exact_ties_keep_the_first_prototype(self):
        prototypes = np.zeros((1000, 100))
        prototypes[:, 0] = 2
        prototypes[0, 0], prototypes[1, 0] = -1, 1
        predictions = np.zeros((1000, 100))
        self.assertEqual(memory.retrieval(predictions, prototypes, list(range(1000)), np.eye(100)),
                         [True] + [False] * 999)

    def test_subnormal_squared_norm_is_not_halved_to_zero(self):
        prototypes = np.zeros((1000, 100))
        prototypes[0, 0] = 2.0 ** -537
        prototypes[2:, 0] = 1
        predictions = np.zeros((1000, 100))
        self.assertEqual(memory.retrieval(predictions, prototypes, list(range(1000)), np.eye(100)),
                         [False, True] + [False] * 998)

    def test_complete_geometry_and_truth_permutation_remain_required(self):
        prototypes = np.zeros((1000, 100))
        truth = list(range(1000))
        for prediction, gram, selected_truth in ((prototypes[:-1], np.eye(100), truth),
                                                (prototypes, np.eye(99), truth),
                                                (prototypes, np.eye(100), [0] * 1000)):
            with self.subTest(shape=prediction.shape, gram=gram.shape, unique_truth=len(set(selected_truth))):
                with self.assertRaises(ValueError):
                    memory.retrieval(prediction, prototypes, selected_truth, gram)

    def test_nonfinite_ranking_is_still_refused(self):
        prototypes = np.zeros((1000, 100))
        prototypes[:, 0] = 2
        predictions = np.zeros((1000, 100))
        predictions[:, 0] = np.finfo(np.float64).max
        with np.errstate(over="ignore", invalid="ignore"):
            with self.assertRaises(ValueError):
                memory.retrieval(predictions, prototypes, list(range(1000)), np.eye(100))


if __name__ == "__main__":
    unittest.main(verbosity=2)
