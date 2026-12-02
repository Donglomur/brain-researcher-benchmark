"""Exact signed-rank regressions through the active DPAD v3 dependency route."""
from fractions import Fraction
import itertools
import unittest

import paired as p


def false_tie_pairs():
    # All 35 pairs are admissible binary64 correlations. Six differences are
    # nonzero: -1, followed by five exact values 1 + 2**-53.
    epsilon = 2.0 ** -53
    return [0.0] + [1.0] * 5 + [0.0] * 29, [1.0] + [-epsilon] * 5 + [0.0] * 29


def sign_permutation_oracle(a, b):
    """Count all signs using rational pairwise rank comparisons, without a DP."""
    differences = [Fraction.from_float(float(x)) - Fraction.from_float(float(y))
                   for x, y in zip(a, b)]
    differences = [d for d in differences if d]
    ranks = []
    for difference in differences:
        lower = sum(abs(other) < abs(difference) for other in differences)
        equal = sum(abs(other) == abs(difference) for other in differences)
        ranks.append(Fraction(1 + lower) + Fraction(equal - 1, 2))
    observed = sum(rank for rank, difference in zip(ranks, differences) if difference > 0)
    tail = sum(sum(rank for rank, positive in zip(ranks, signs) if positive) >= observed
               for signs in itertools.product((False, True), repeat=len(ranks)))
    return Fraction(tail, 2 ** len(ranks))


class ExactSignedRank(unittest.TestCase):
    def test_false_difference_tie_uses_exact_binary64_operands(self):
        a, b = false_tie_pairs()
        self.assertEqual(len(a), 35)
        self.assertTrue(all(-1 <= value <= 1 for value in a + b))
        # Exact doubled ranks are 2, 8, 8, 8, 8, 8. The observed positive
        # sum is 40; only the two signs of the rank-2 pair reach that sum.
        self.assertEqual(sign_permutation_oracle(a, b), Fraction(2, 64))
        self.assertEqual(p.e.signed_rank_greater(a, b), 0.03125)
        self.assertEqual(p.e.signed_rank_greater(b, a), 63 / 64)
        # Rounding differences first would instead create six equal ranks.
        rounded = [x - y for x, y in zip(a, b)]
        self.assertEqual(sign_permutation_oracle(rounded, [0.0] * 35), Fraction(7, 64))

    def test_exact_differences_change_full_paired_frontier(self):
        a, b = false_tie_pairs()
        vectors = {name: {"neural_cc": values, "behavior_cc": values}
                   for name, values in (("a", a), ("b", b))}
        result = p.e.frontier(vectors)
        self.assertEqual(result["methods"], ["a"])
        self.assertEqual(result["numerical_profile"],
                         "exact conditional sign permutation; average ties; zero differences removed; population-SD SEM")
        for row in result["pairwise"]:
            for metric in row["metrics"].values():
                self.assertTrue(metric["relative_effect_pass"])
                if row["method"] == "a":
                    self.assertEqual(metric["p_greater"], 0.03125)
                    self.assertTrue(metric["better"])
                    self.assertFalse(metric["worse"])
                else:
                    self.assertEqual(metric["p_less"], 0.03125)
                    self.assertTrue(metric["worse"])
                    self.assertFalse(metric["better"])

    def test_genuine_ties_and_ordinary_differences_match_sign_oracle(self):
        cases = [([1, 1, -2, 0], [0] * 4, Fraction(5, 8)),
                 ([0.5, 1.0, 0.0], [-0.5, 0.0, 0.0], Fraction(1, 4)),
                 ([1] * 5, [0] * 5, Fraction(1, 32)),
                 ([-1, 0, 1], [0] * 3, Fraction(3, 4))]
        for a, b, expected in cases:
            with self.subTest(a=a, b=b):
                self.assertEqual(sign_permutation_oracle(a, b), expected)
                self.assertEqual(p.e.signed_rank_greater(a, b), float(expected))
        a, b = [0.1, 0.4, 0.3], [0.2, 0.2, 0.1]
        self.assertEqual(p.e.signed_rank_greater(a, b), float(sign_permutation_oracle(a, b)))

    def test_exact_zero_differences_are_removed(self):
        a, b = [0.0, -0.0, 0.25, -0.5], [0.0, 0.0, 0.25, -0.5]
        self.assertEqual(p.e.signed_rank_greater(a, b), 1.0)
        self.assertEqual(p.e.signed_rank_greater([0.0] + [1.0] * 5, [0.0] * 6), 1 / 32)
        a, b = false_tie_pairs()
        self.assertEqual(p.e.signed_rank_greater(a[:6], b[:6]), p.e.signed_rank_greater(a, b))

    def test_malformed_pairs_and_nonfinite_scores_are_rejected(self):
        for a, b in (([], []), ([0.0], [0.0, 1.0])):
            with self.subTest(a=a, b=b), self.assertRaises(p.e.ContractError):
                p.e.signed_rank_greater(a, b)
        for invalid in (True, False, None, "0", float("nan"), float("inf"), -float("inf")):
            for a, b in (([invalid], [0.0]), ([0.0], [invalid])):
                with self.subTest(a=a, b=b), self.assertRaises(p.e.ContractError):
                    p.e.signed_rank_greater(a, b)


if __name__ == "__main__":
    unittest.main()
