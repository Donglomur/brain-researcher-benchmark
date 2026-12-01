"""Independent algebraic fixtures; no numerical implementation imports."""
from collections import Counter
from fractions import Fraction
from itertools import product
import math
import struct

BETA_NAMES = (
    "beta_baseline_log", "beta_movement", "beta_compartment",
    "beta_local", "beta_compartment_local",
)
MICE = tuple(f"m{i:02d}" for i in range(20))
TINY = Fraction(1, 1 << 1074)
MAX_FINITE = Fraction(((1 << 53) - 1) * (1 << 971))


def exact_bits(value):
    """Encode only independently intended, exactly representable fixture inputs."""
    value = Fraction(value)
    number = float(value)
    if not math.isfinite(number) or Fraction.from_float(number) != value:
        raise AssertionError(f"fixture value is not exactly binary64: {value}")
    return struct.pack(">d", number).hex()


def nearest_bits(value):
    """Independent CPython conversion oracle for finite rational report values."""
    number = float(Fraction(value))
    if not math.isfinite(number):
        raise AssertionError("finite report fixture expected")
    return struct.pack(">d", 0.0 if number == 0.0 else number).hex()


def expected_terms(mice, betas, *, zero_alpha=False):
    out = {name: Fraction(betas[name]) for name in BETA_NAMES}
    out.update({
        f"alpha_mouse:{mouse}": (
            Fraction(0) if zero_alpha else Fraction(int(mouse[1:]), 16)
        ) for mouse in mice
    })
    out["slope_local_basal"] = out["beta_local"] - out["beta_compartment_local"] / 2
    out["slope_local_apical"] = out["beta_local"] + out["beta_compartment_local"] / 2
    return out


def factorial_rows(mode="ordinary", *, heterogeneous=False, repeat_high=False,
                   single_overlap=False):
    """Return exact canonical inputs; expected answers are known algebraically.

    Orthogonality is within each mouse. Transformations below change known raw
    coordinate coefficients while preserving exact binary64 fixture inputs.
    """
    modes = {
        "ordinary", "rank_deficient", "near_collinear", "tiny_scale",
        "native_cancellation", "overflow_coefficient", "huge_residual",
    }
    if mode not in modes:
        raise ValueError(mode)
    betas = dict(zip(BETA_NAMES, map(Fraction, (2, 3, 4, 5, 6))))
    if mode == "tiny_scale":
        betas["beta_movement"] = Fraction(3 * (1 << 900))
    elif mode == "overflow_coefficient":
        betas["beta_movement"] = Fraction(3 * (1 << 1074))
    elif mode == "native_cancellation":
        betas["beta_local"] = Fraction(-3)
    elif mode == "huge_residual":
        betas = {name: Fraction(0) for name in BETA_NAMES}
    rows = []
    for index, mouse in enumerate(MICE):
        compartments = (("basal", Fraction(-1, 2)), ("apical", Fraction(1, 2)))
        if single_overlap and index:
            compartments = (compartments[index % 2 == 0],)
        copies = 9 if repeat_high and mouse == MICE[-1] else 1
        for b0, a0, l0 in product((-1, 1), repeat=3):
            for compartment, c in compartments:
                b, a, local = map(Fraction, (b0, a0, l0))
                if mode == "rank_deficient":
                    local = Fraction(0)
                elif mode == "near_collinear":
                    a = b + Fraction(a0, 1 << 40)
                elif mode == "tiny_scale":
                    a = Fraction(a0, 1 << 900)
                elif mode == "overflow_coefficient":
                    a = Fraction(a0, 1 << 1074)
                elif mode == "native_cancellation":
                    a += 1 << 40
                    local += 1 << 40
                local_beta = Fraction(0 if index < 10 else 2) if heterogeneous else betas["beta_local"]
                alpha = Fraction(index, 16)
                y = (alpha + betas["beta_baseline_log"] * b
                     + betas["beta_movement"] * a + betas["beta_compartment"] * c
                     + local_beta * local + betas["beta_compartment_local"] * c * local)
                if mode == "huge_residual":
                    # b*A is orthogonal to every modeled column and all intercepts.
                    y = Fraction(1 << 1023) * b * a
                for copy_index in range(copies):
                    rows.append({
                        "row_id": f"{mouse}/{b0}/{a0}/{l0}/{compartment}/{copy_index}",
                        "mouse_id": mouse, "compartment": compartment,
                        "baseline_log_bits": exact_bits(b),
                        "movement_bits": exact_bits(a),
                        "local_bits": exact_bits(local),
                        "response_bits": exact_bits(y),
                    })
    return rows, list(MICE), betas


def reference_fit(rows, mice, terms, wrss):
    """Construct the full-rank fixture oracle, never calling a solver."""
    return {
        "status": "defined", "reason": None, "n_rows": len(rows),
        "mouse_order": list(mice), "row_ids": sorted(row["row_id"] for row in rows),
        "counts": dict(Counter(row["mouse_id"] for row in rows)),
        "rank": 5, "df": len(rows) - len(mice) - 5,
        "terms": dict(terms),
        "term_bits": {name: nearest_bits(value) for name, value in terms.items()},
        "wrss": {"status": "defined", "exact": Fraction(wrss), "bits": nearest_bits(wrss)},
    }


def known_weighted_bundle():
    """Algebraic 20-mouse and deletion report oracle for the unequal-count case."""
    rows, mice, betas = factorial_rows(heterogeneous=True, repeat_high=True)
    betas["beta_local"] = Fraction(1)
    full = reference_fit(rows, mice, expected_terms(mice, betas), Fraction(1))
    deletions = {}
    for omitted in mice:
        local = Fraction(18, 19) if int(omitted[1:]) >= 10 else Fraction(20, 19)
        selected = [row for row in rows if row["mouse_id"] != omitted]
        retained = [mouse for mouse in mice if mouse != omitted]
        deletion_betas = dict(betas, beta_local=local)
        deletion_fit = reference_fit(
            selected, retained, expected_terms(retained, deletion_betas), Fraction(360, 361)
        )
        terms = {name: deletion_betas[name] for name in BETA_NAMES}
        terms.update({
            f"delta:{name}": deletion_betas[name] - betas[name] for name in BETA_NAMES
        })
        deletions[omitted] = {
            "fit": deletion_fit, "terms": terms,
            "term_bits": {name: nearest_bits(value) for name, value in terms.items()},
            "status": "defined", "reason": None,
        }
    return {"full": full, "deletions": deletions}


def all_undefined_bundle():
    """Known rank-three factorial with L=0 and all prerequisite slots retained."""
    rows, mice, _ = factorial_rows("rank_deficient")
    full = {
        "status": "undefined", "reason": "rank_deficient", "n_rows": len(rows),
        "mouse_order": mice, "row_ids": sorted(row["row_id"] for row in rows),
        "counts": dict(Counter(row["mouse_id"] for row in rows)),
        "rank": 3, "df": None, "terms": None, "term_bits": None,
        "wrss": {"status": "not_computed", "exact": None, "bits": None},
    }
    return {"full": full, "deletions": {
        mouse: {"fit": None, "terms": None, "term_bits": None,
                "status": "prerequisite_primary_undefined", "reason": "rank_deficient"}
        for mouse in mice
    }}


def candidate_slots(bundle):
    return {
        mouse: {"status": slot["status"], "reason": slot["reason"],
                "terms": None if slot["term_bits"] is None else dict(slot["term_bits"])}
        for mouse, slot in bundle["deletions"].items()
    }


def optional_intercept_overflow_rows():
    """Numerical-engine-only fixture, outside any authentic finite-log domain.

    Within each mouse b-H is balanced +/-d and y=gamma_m*(b-H).
    All other columns form the same balanced factorial, so the common b slope
    is the arithmetic mean of the mouse slopes. No fitting code is used here.
    """
    h, d = Fraction(1 << 1023), Fraction(1 << 971)
    rows = []
    gammas = {mouse: Fraction(1 << 51) * (1 if index < 10 else -1)
              for index, mouse in enumerate(MICE)}
    for mouse in MICE:
        for sign, movement, local, compartment in product(
                (-1, 1), (-1, 1), (-1, 1), ("basal", "apical")):
            baseline = h + sign * d
            response = gammas[mouse] * (baseline - h)
            # These assertions check the *intended* perturbation before encoding.
            assert baseline - h == sign * d
            assert abs(response) == Fraction(1 << 1022)
            rows.append({
                "row_id": f"{mouse}/{sign}/{movement}/{local}/{compartment}",
                "mouse_id": mouse, "compartment": compartment,
                "baseline_log_bits": exact_bits(baseline),
                "movement_bits": exact_bits(movement),
                "local_bits": exact_bits(local),
                "response_bits": exact_bits(response),
            })
    return rows, list(MICE), gammas
