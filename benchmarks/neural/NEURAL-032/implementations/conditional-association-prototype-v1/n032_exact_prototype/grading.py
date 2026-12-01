"""Exact numerical graders for a generated-only NEURAL-032 prototype.

These helpers do not authenticate inputs, admit a production report, execute
candidate programs, or establish scientific or participant qualification.
"""

from collections.abc import Mapping
from fractions import Fraction

from .core import fraction_from_bits, round_fraction_to_bits


_BETA_NAMES = (
    "beta_baseline_log",
    "beta_movement",
    "beta_compartment",
    "beta_local",
    "beta_compartment_local",
)
_DELETION_NAMES = frozenset(
    _BETA_NAMES + tuple("delta:" + name for name in _BETA_NAMES)
)
_UNDEFINED_REASONS = frozenset(
    (
        "empty_mouse_support",
        "rank_deficient",
        "unrepresentable_reference_output",
        "numerical_reference_unreportable",
    )
)
_SLOT_STATUSES = frozenset(
    ("defined", "undefined", "prerequisite_primary_undefined")
)


def _mapping(value, label):
    if not isinstance(value, Mapping):
        raise ValueError(label + " must be a mapping")
    captured = dict(value)
    if any(type(key) is not str or not key for key in captured):
        raise ValueError(label + " must have nonempty string keys")
    return captured


def _schema(value, keys, label):
    captured = _mapping(value, label)
    if set(captured) != set(keys):
        raise ValueError(label + " has missing or extra fields")
    return captured


def _candidate_value(bits):
    if type(bits) is not str:
        raise ValueError("candidate number must be a canonical bit string")
    if bits == "8000000000000000":
        raise ValueError("candidate zero must use the positive-zero encoding")
    return fraction_from_bits(bits)


def _candidate_terms(value, expected=None):
    captured = _mapping(value, "candidate terms")
    if not captured or (expected is not None and set(captured) != set(expected)):
        raise ValueError("candidate terms have missing or extra names")
    decoded = {name: _candidate_value(bits) for name, bits in captured.items()}
    return captured, decoded


def _reference_terms(value, expected=None):
    captured = _mapping(value, "reference terms")
    if not captured or (expected is not None and set(captured) != set(expected)):
        raise ValueError("reference terms have missing or extra names")
    if any(type(number) is not Fraction for number in captured.values()):
        raise ValueError("reference terms must be exact Fractions")
    return captured


def grade_terms(candidate_bits, reference_terms):
    """Grade a complete defined term family without rounding the comparisons."""
    _, candidate = _candidate_terms(candidate_bits)
    reference = _reference_terms(reference_terms, candidate)
    discrepancies = {}
    tolerances = {}
    errors = []
    for name, expected in reference.items():
        difference = candidate[name] - expected
        tolerance = Fraction(1, 10**9) + abs(expected) / 10**7
        discrepancies[name] = difference
        tolerances[name] = tolerance
        errors.append(abs(difference) / tolerance)
    exact_error = max(errors)
    try:
        error_bits = round_fraction_to_bits(exact_error)
    except OverflowError:
        error_bits = None
        display_status = "above_binary64_max"
    else:
        display_status = "finite"
    return {
        "agreement": exact_error <= 1 and display_status == "finite",
        "exact_error": exact_error,
        "error_bits": error_bits,
        "error_display_status": display_status,
        "discrepancies": discrepancies,
        "tolerances": tolerances,
    }


def grade_wrss(candidate, reference_wrss):
    """Compare WRSS separately; unavailable reference output is not a zero score."""
    observed = _schema(candidate, ("status", "bits"), "candidate WRSS")
    if observed["status"] not in ("defined", "unreportable"):
        raise ValueError("invalid candidate WRSS status")
    if observed["status"] == "defined":
        if _candidate_value(observed["bits"]) < 0:
            raise ValueError("candidate WRSS must be nonnegative")
    elif observed["bits"] is not None:
        raise ValueError("unreportable candidate WRSS must have no bits")

    expected = _schema(
        reference_wrss, ("status", "exact", "bits"), "reference WRSS"
    )
    if expected["status"] not in ("defined", "unreportable"):
        raise ValueError("reference WRSS is not an admitted comparison")
    exact = expected["exact"]
    if type(exact) is not Fraction or exact < 0:
        raise ValueError("reference WRSS must be a nonnegative exact Fraction")
    if expected["status"] == "unreportable":
        if expected["bits"] is not None:
            raise ValueError("unreportable reference WRSS must have no bits")
        return {
            "status": "not_scored",
            "agreement": observed["status"] == "unreportable",
            "grade": None,
        }
    if _candidate_value(expected["bits"]) < 0:
        raise ValueError("defined reference WRSS requires finite nonnegative output")
    if observed["status"] != "defined":
        return {"status": "graded", "agreement": False, "grade": None}
    grade = grade_terms({"wrss": observed["bits"]}, {"wrss": exact})
    return {"status": "graded", "agreement": grade["agreement"], "grade": grade}


def _slot_status(slot, label):
    status, reason = slot["status"], slot["reason"]
    if type(status) is not str or status not in _SLOT_STATUSES:
        raise ValueError(label + " has an invalid status")
    if status == "defined":
        if reason is not None:
            raise ValueError(label + " defined status must have no reason")
    elif type(reason) is not str or reason not in _UNDEFINED_REASONS:
        raise ValueError(label + " has an invalid undefined reason")


def _reference_bundle(value):
    bundle = _schema(value, ("full", "deletions"), "reference bundle")
    full = _mapping(bundle["full"], "full reference fit")
    order = full.get("mouse_order")
    if (
        type(order) is not list
        or len(order) != 20
        or any(type(mouse) is not str or not mouse for mouse in order)
        or len(set(order)) != 20
    ):
        raise ValueError("reference bundle requires twenty unique declared mice")
    status, reason = full.get("status"), full.get("reason")
    if status not in ("defined", "undefined"):
        raise ValueError("invalid full reference fit status")
    if status == "defined":
        if reason is not None:
            raise ValueError("defined full reference fit must have no reason")
    elif type(reason) is not str or reason not in _UNDEFINED_REASONS:
        raise ValueError("invalid full reference fit reason")

    deletions = _mapping(bundle["deletions"], "reference deletions")
    if set(deletions) != set(order):
        raise ValueError("reference deletions must contain all twenty mice")
    captured = {}
    for mouse in order:
        slot = _schema(
            deletions[mouse],
            ("fit", "terms", "term_bits", "status", "reason"),
            "reference deletion",
        )
        _slot_status(slot, "reference deletion")
        if status == "undefined":
            if (
                slot["status"] != "prerequisite_primary_undefined"
                or slot["reason"] != reason
                or slot["fit"] is not None
            ):
                raise ValueError("reference deletion contradicts undefined primary")
        elif slot["status"] == "prerequisite_primary_undefined":
            raise ValueError("reference deletion contradicts defined primary")
        if slot["status"] == "defined":
            slot["terms"] = _reference_terms(slot["terms"], _DELETION_NAMES)
            # Displayed bits are not used as exact numerical reference values.
            _candidate_terms(slot["term_bits"], _DELETION_NAMES)
        elif slot["terms"] is not None or slot["term_bits"] is not None:
            raise ValueError("undefined reference deletion must have no terms")
        captured[mouse] = slot
    return order, captured


def grade_deletions(candidate_slots, reference_bundle):
    """Keep every deletion disposition and grade exact, unrounded signed deltas.

    Any status or reason mismatch prevents a numeric aggregate, including a
    mismatch on a reference-undefined slot. Valid per-slot grades remain visible
    as diagnostics, never as an incomplete-subset secondary score.
    """
    candidates = _mapping(candidate_slots, "candidate deletions")
    if len(candidates) != 20:
        raise ValueError("candidate deletions require all twenty mice")
    admitted = {}
    for mouse, value in candidates.items():
        slot = _schema(value, ("status", "reason", "terms"), "candidate deletion")
        _slot_status(slot, "candidate deletion")
        if slot["status"] == "defined":
            slot["terms"], _ = _candidate_terms(slot["terms"], _DELETION_NAMES)
        elif slot["terms"] is not None:
            raise ValueError("undefined candidate deletion must have no terms")
        admitted[mouse] = slot

    order, references = _reference_bundle(reference_bundle)
    if set(admitted) != set(order):
        raise ValueError("candidate deletions have missing or extra mouse IDs")

    results = {}
    errors = []
    defined_count = 0
    complete_disposition_match = True
    for mouse in order:
        observed, expected = admitted[mouse], references[mouse]
        status_match = observed["status"] == expected["status"]
        reason_match = observed["reason"] == expected["reason"]
        grade = None
        if not status_match or not reason_match:
            complete_disposition_match = False
        if expected["status"] == "defined":
            defined_count += 1
            if status_match and reason_match:
                grade = grade_terms(observed["terms"], expected["terms"])
                errors.append(grade["exact_error"])
        agreement = status_match and reason_match
        if grade is not None:
            agreement = agreement and grade["agreement"]
        results[mouse] = {
            "agreement": agreement,
            "status_match": status_match,
            "reason_match": reason_match,
            "grade": grade,
        }
    scored = defined_count > 0 and complete_disposition_match
    return {
        "agreement": all(slot["agreement"] for slot in results.values()),
        "status": "graded" if scored else "not_scored",
        "defined_count": defined_count,
        "exact_error": max(errors) if scored else None,
        "slots": results,
    }
