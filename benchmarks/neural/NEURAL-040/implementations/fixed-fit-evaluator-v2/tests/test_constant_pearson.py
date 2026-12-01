"""Exact constant rejection; generated arrays are not authentic neural evidence."""
import importlib.util
from pathlib import Path
import unittest
from unittest.mock import Mock

import numpy as np


SOURCE = Path(__file__).resolve().parents[1] / "evaluator.py"
spec = importlib.util.spec_from_file_location("neural040_constant_controls", SOURCE)
ev = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ev)


def tiny_fixed_fit(constant):
    """Full admitted four-person, 1000-parcel packet; no external fixtures."""
    p = {
        "schema_version": 1, "task_id": ev.base.TASK,
        "data_scope": "public_development_only", "dataset_commit": ev.base.DATASET_COMMIT,
        "estimator": "equal_film_pearson", "participants": list(ev.base.PEOPLE),
        "parcel_ids": {person: [f"generated-{i}" for i in range(1000)]
                       for person in ev.base.PEOPLE},
        "tr_seconds": 1.49, "lags_tr": [0], "guard_tr": 0,
        "feature_context_left_tr": 0, "feature_context_right_tr": 0,
        "capacity_rank": 1, "ridge_alpha": 1.0,
        "feature_assets": {family: {"extractor_revision": "generated-control-v1",
                                    "checkpoint_sha256": "0" * 64,
                                    "context_policy": "generated-pointwise"}
                           for family in ev.base.FAMILIES},
        "segments": [],
    }
    features, training, private = {}, {}, {}
    for person in ev.base.PEOPLE:
        for split, rows in (("train", 4), ("evaluation", 3)):
            sid = person + "-" + split
            keys = {family: sid + "-" + family for family in ev.base.FAMILIES}
            segment = {"id": sid, "participant_id": person, "film_id": split + "-film",
                       "run_id": "generated-run", "split": split, "n_samples": rows,
                       "feature_keys": keys}
            if split == "evaluation":
                segment["null_offsets_tr"] = [1]
            p["segments"].append(segment)
            values = np.arange(rows, dtype=np.float64) - 1.0
            for index, family in enumerate(ev.base.FAMILIES, 1):
                features[keys[family]] = (index * values)[:, None]
            neural = (np.full((rows, 1000), 0.1, dtype=np.float64) if constant else
                      np.repeat(values[:, None], 1000, axis=1))
            (training if split == "train" else private)[sid] = neural
    metadata = lambda split: {"protocol_sha256": ev.base.digest(p),
                              "parcel_ids": p["parcel_ids"], "split": split}
    training_meta = metadata("train")
    predictions, prediction_meta = ev.base.encode(p, features, training, training_meta)
    claims = [{"family": family, "mean_delta_r": 0.0} for family in ev.base.FAMILIES]
    return p, features, training, training_meta, predictions, prediction_meta, claims, private, metadata("evaluation")


class ExactConstantControls(unittest.TestCase):
    def test_nonbinary_constant_target_is_rejected(self):
        varying = np.repeat(np.array([-1.0, 0.0, 1.0])[:, None], 1000, axis=1)
        for value in (0.1, -0.1):
            with self.subTest(value=value), self.assertRaisesRegex(ev.ContractError, "constant"):
                ev.base.pearson_columns(np.full_like(varying, value), varying)

    def test_nonbinary_constant_prediction_is_rejected(self):
        varying = np.repeat(np.array([-1.0, 0.0, 1.0])[:, None], 1000, axis=1)
        for value in (0.1, -0.1):
            with self.subTest(value=value), self.assertRaisesRegex(ev.ContractError, "constant"):
                ev.base.pearson_columns(varying, np.full_like(varying, value))

    def test_nonbinary_constant_pair_is_rejected(self):
        for value in (0.1, -0.1):
            constant = np.full((3, 1000), value, dtype=np.float64)
            with self.subTest(value=value), self.assertRaisesRegex(ev.ContractError, "constant"):
                ev.base.pearson_columns(constant, constant)

    def test_near_constant_nonconstant_signs_remain_defined(self):
        delta = 2.0 ** -50
        target = np.array([1.0 - delta, 1.0, 1.0 + delta])[:, None]
        np.testing.assert_array_equal(ev.base.pearson_columns(target, target), [1.0])
        np.testing.assert_array_equal(ev.base.pearson_columns(target, -target), [-1.0])

    def test_near_constant_affine_and_row_invariances(self):
        target = np.repeat([0., 1.], 25)
        prediction = np.where(target == 0., 1., np.nextafter(1., 0.))
        x = np.column_stack([prediction, -prediction,
                             prediction - 1., (prediction - 1.) * 2**52])
        y = np.broadcast_to(target[:, None], x.shape)
        expected = [-1., 1., -1., -1.]
        np.testing.assert_allclose(ev.base.pearson_columns(x, y), expected,
                                   rtol=0, atol=1e-14)
        order = np.arange(50) * 7 % 50
        np.testing.assert_allclose(ev.base.pearson_columns(x[order], y[order]),
                                   expected, rtol=0, atol=1e-14)

    def test_two_near_constant_profiles_match_nonperfect_oracle(self):
        # Balanced binary margins with joint counts 13,12,12,13 give r=.04.
        low = np.nextafter(1., 0.)
        x = np.repeat([1., 1., low, low], [13, 12, 12, 13])[:, None]
        y = np.repeat([1., low, 1., low], [13, 12, 12, 13])[:, None]
        np.testing.assert_allclose(ev.base.pearson_columns(x, y), [.04],
                                   rtol=0, atol=1e-14)

    def test_finite_extreme_means_preserve_signed_correlations(self):
        reference = np.arange(3, dtype=np.float64)[:, None]
        positive = np.array([1e308, 1.1e308, 1.2e308])[:, None]
        mixed = np.array([-1e308, 0., 1e308])[:, None]
        with np.errstate(over="raise", invalid="raise", divide="raise"):
            for values in (positive, -positive, mixed):
                sign = -1. if values is not mixed and values[0, 0] < 0 else 1.
                np.testing.assert_allclose(ev.base.pearson_columns(values, reference),
                                           [sign], rtol=0, atol=1e-14)

    def test_one_constant_parcel_rejects_entire_mixed_panel(self):
        varying = np.arange(3, dtype=np.float64)
        mixed = np.column_stack([varying, np.full(3, .1)])
        valid = np.column_stack([varying, varying])
        for target, prediction in ((mixed, valid), (valid, mixed)):
            with self.assertRaisesRegex(ev.ContractError, "constant"):
                ev.base.pearson_columns(target, prediction)

    def test_fixed_fit_rejects_constant_parcels_after_admitted_reference_fit(self):
        p, features, training, train_meta, predictions, pred_meta, claims, private, private_meta = tiny_fixed_fit(True)
        self.assertEqual(len(predictions), 16)
        for prediction in predictions.values():
            np.testing.assert_array_equal(prediction, np.full((3, 1000), 0.1))
        loader = Mock(return_value=(private, private_meta))
        with self.assertRaisesRegex(ev.ContractError, "constant"):
            ev.score_fixed_fit(p, features, training, train_meta, predictions, pred_meta, claims, loader)
        loader.assert_called_once_with()

    def test_fixed_fit_keeps_valid_signed_endpoint_and_claims(self):
        p, features, training, train_meta, predictions, pred_meta, claims, private, private_meta = tiny_fixed_fit(False)
        loader = Mock(return_value=(private, private_meta))
        result = ev.score_fixed_fit(p, features, training, train_meta, predictions, pred_meta, claims, loader)
        loader.assert_called_once_with()
        self.assertTrue(result["all_numerical_claims_verified"])
        self.assertFalse(result["scientific_qualification"])
        self.assertEqual(result["n_people"], 4)
        for person in result["people"].values():
            np.testing.assert_allclose(list(person["mean_r_by_arm"].values()), 1.0, rtol=0, atol=1e-14)
        for contrast in result["contrasts"].values():
            self.assertAlmostEqual(contrast["mean_delta_r"], 0.0)


if __name__ == "__main__":
    unittest.main()
