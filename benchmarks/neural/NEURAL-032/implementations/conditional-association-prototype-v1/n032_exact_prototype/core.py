"""Generated-only exact numerical engine for the NEURAL-032 design prototype.

Inputs are already eligible frozen binary64 features. This module authenticates
neither biological source data nor transformations, and does not qualify a task.
All regression arithmetic and comparison guards are rational; no float solve is
used. Resource exhaustion is allowed to propagate as an execution failure.
"""

from fractions import Fraction


BETA_NAMES = (
    "beta_baseline_log",
    "beta_movement",
    "beta_compartment",
    "beta_local",
    "beta_compartment_local",
)
_ROW_FIELDS = frozenset(
    (
        "row_id",
        "mouse_id",
        "compartment",
        "baseline_log_bits",
        "movement_bits",
        "local_bits",
        "response_bits",
    )
)
_HEX_DIGITS = frozenset("0123456789abcdef")
_ZERO_BITS = "0000000000000000"


def fraction_from_bits(bits: str) -> Fraction:
    """Decode a canonical finite binary64 encoding using integer arithmetic."""
    if (
        type(bits) is not str
        or len(bits) != 16
        or any(character not in _HEX_DIGITS for character in bits)
    ):
        raise ValueError("exactly 16 lowercase hexadecimal digits required")
    word = int(bits, 16)
    exponent = (word >> 52) & 0x7FF
    trailing = word & ((1 << 52) - 1)
    if exponent == 0x7FF:
        raise ValueError("finite binary64 required")
    if exponent == 0:
        significand = trailing
        power = -1074
    else:
        significand = (1 << 52) + trailing
        power = exponent - 1023 - 52
    if power >= 0:
        value = Fraction(significand << power, 1)
    else:
        value = Fraction(significand, 1 << (-power))
    return -value if word >> 63 else value


def _nearest_even_integer(numerator: int, denominator: int) -> int:
    quotient, remainder = divmod(numerator, denominator)
    twice_remainder = remainder << 1
    if twice_remainder > denominator or (
        twice_remainder == denominator and quotient & 1
    ):
        quotient += 1
    return quotient


def _floor_binary_exponent(numerator: int, denominator: int) -> int:
    """Floor(log2(numerator / denominator)) for positive integer operands."""
    exponent = numerator.bit_length() - denominator.bit_length()
    if exponent >= 0:
        if numerator < (denominator << exponent):
            exponent -= 1
    elif (numerator << (-exponent)) < denominator:
        exponent -= 1
    return exponent


def round_fraction_to_bits(value: Fraction) -> str:
    """Round exactly once to binary64, nearest/ties-even; canonicalize zero.

    OverflowError means the rounded output is infinite. Subnormal rounding can
    carry into the minimum normal number. A zero rounded magnitude always has
    positive sign, including negative values that underflow.
    """
    if not isinstance(value, Fraction):
        raise ValueError("an exact Fraction is required")
    if value == 0:
        return _ZERO_BITS
    sign = 1 if value < 0 else 0
    numerator = abs(value.numerator)
    denominator = value.denominator
    exponent = _floor_binary_exponent(numerator, denominator)

    if exponent < -1075:
        return _ZERO_BITS
    if exponent > 1023:
        raise OverflowError("rounded binary64 output is infinite")

    if exponent < -1022:
        # Subnormals are integer multiples of 2**-1074. A rounded significand
        # of 2**52 is also the exact bit pattern of the minimum normal value.
        significand = _nearest_even_integer(numerator << 1074, denominator)
        if significand == 0:
            return _ZERO_BITS
        word = (sign << 63) | significand
        return f"{word:016x}"

    shift = 52 - exponent
    if shift >= 0:
        significand = _nearest_even_integer(numerator << shift, denominator)
    else:
        significand = _nearest_even_integer(numerator, denominator << (-shift))
    if significand == (1 << 53):
        significand >>= 1
        exponent += 1
    if exponent > 1023:
        raise OverflowError("rounded binary64 output is infinite")
    word = (
        (sign << 63)
        | ((exponent + 1023) << 52)
        | (significand - (1 << 52))
    )
    return f"{word:016x}"


def _validated_inputs(rows, mouse_order, allowed_counts=(19, 20)):
    """Validate the entire row collection before any regression algebra."""
    if type(mouse_order) not in (list, tuple):
        raise ValueError("mouse_order must be a list or tuple")
    mice = list(mouse_order)
    if len(mice) not in allowed_counts:
        raise ValueError("wrong number of declared mice")
    if any(type(mouse) is not str or not mouse for mouse in mice):
        raise ValueError("nonempty string mouse IDs required")
    if len(set(mice)) != len(mice):
        raise ValueError("unique declared mouse IDs required")
    if type(rows) not in (list, tuple):
        raise ValueError("rows must be a list or tuple")
    declared = set(mice)
    seen = set()
    decoded = []
    for row in rows:
        if type(row) is not dict or set(row) != _ROW_FIELDS:
            raise ValueError("exact engine row fields required")
        row_id = row["row_id"]
        mouse_id = row["mouse_id"]
        if type(row_id) is not str or not row_id or row_id in seen:
            raise ValueError("nonempty unique row IDs required")
        if type(mouse_id) is not str or not mouse_id or mouse_id not in declared:
            raise ValueError("declared nonempty mouse ID required")
        compartment = row["compartment"]
        if type(compartment) is not str or compartment not in ("basal", "apical"):
            raise ValueError("basal or apical compartment required")
        baseline = fraction_from_bits(row["baseline_log_bits"])
        movement = fraction_from_bits(row["movement_bits"])
        local = fraction_from_bits(row["local_bits"])
        response = fraction_from_bits(row["response_bits"])
        compartment_value = Fraction(-1 if compartment == "basal" else 1, 2)
        decoded.append(
            {
                "row_id": row_id,
                "mouse_id": mouse_id,
                "x": (
                    baseline,
                    movement,
                    compartment_value,
                    local,
                    compartment_value * local,
                ),
                "y": response,
            }
        )
        seen.add(row_id)
    return decoded, mice


def _rank_and_solution(gram, rhs):
    """Exact RREF with fixed columns and the first available nonzero pivot.

    Missing pivots do not end the census: later columns still contribute to the
    rank. The augmented right-hand side is never counted as a design column.
    """
    matrix = [list(row) + [rhs[index]] for index, row in enumerate(gram)]
    next_row = 0
    for column in range(5):
        pivot = next(
            (row for row in range(next_row, 5) if matrix[row][column] != 0),
            None,
        )
        if pivot is None:
            continue
        matrix[next_row], matrix[pivot] = matrix[pivot], matrix[next_row]
        divisor = matrix[next_row][column]
        matrix[next_row] = [value / divisor for value in matrix[next_row]]
        for row in range(5):
            if row == next_row:
                continue
            multiplier = matrix[row][column]
            if multiplier != 0:
                matrix[row] = [
                    value - multiplier * pivot_value
                    for value, pivot_value in zip(matrix[row], matrix[next_row])
                ]
        next_row += 1
        if next_row == 5:
            break
    solution = [matrix[row][5] for row in range(5)] if next_row == 5 else None
    return next_row, solution


def _tolerance(value):
    return Fraction(1, 10**9) + abs(value) / 10**7


def _rounded_reference_terms(terms):
    """Return exact-target reportability status without hiding resource errors."""
    bits = {}
    for name, exact in terms.items():
        try:
            rounded = round_fraction_to_bits(exact)
        except OverflowError:
            return None, "unrepresentable_reference_output"
        if abs(fraction_from_bits(rounded) - exact) > _tolerance(exact) / 8:
            return None, "numerical_reference_unreportable"
        bits[name] = rounded
    return bits, None


def _wrss_record(exact):
    bits, reason = _rounded_reference_terms({"wrss": exact})
    if reason is not None:
        return {"status": "unreportable", "exact": exact, "bits": None}
    return {"status": "defined", "exact": exact, "bits": bits["wrss"]}


def _fit_with_exact_terms(decoded, mice):
    """Keep solved terms separate from the full display-admission result."""
    groups = {mouse: [] for mouse in mice}
    for row in decoded:
        groups[row["mouse_id"]].append(row)
    counts = {mouse: len(groups[mouse]) for mouse in mice}
    result = {
        "status": "undefined",
        "reason": None,
        "n_rows": len(decoded),
        "mouse_order": list(mice),
        "row_ids": sorted(row["row_id"] for row in decoded),
        "counts": counts,
        "rank": None,
        "df": None,
        "terms": None,
        "term_bits": None,
        "wrss": {"status": "not_computed", "exact": None, "bits": None},
    }
    if any(count == 0 for count in counts.values()):
        result["reason"] = "empty_mouse_support"
        return result, None

    mean_x = {}
    mean_y = {}
    gram = [[Fraction(0) for _ in range(5)] for _ in range(5)]
    rhs = [Fraction(0) for _ in range(5)]
    number_mice = len(mice)
    for mouse in mice:
        group = groups[mouse]
        count = counts[mouse]
        means = [
            sum((row["x"][column] for row in group), Fraction(0)) / count
            for column in range(5)
        ]
        response_mean = sum((row["y"] for row in group), Fraction(0)) / count
        mean_x[mouse] = means
        mean_y[mouse] = response_mean
        weight = Fraction(1, number_mice * count)
        for row in group:
            centered = [row["x"][column] - means[column] for column in range(5)]
            centered_response = row["y"] - response_mean
            for column in range(5):
                weighted = weight * centered[column]
                rhs[column] += weighted * centered_response
                for other in range(column, 5):
                    gram[column][other] += weighted * centered[other]
    for column in range(5):
        for other in range(column):
            gram[column][other] = gram[other][column]

    rank, beta = _rank_and_solution(gram, rhs)
    result["rank"] = rank
    if rank != 5:
        result["reason"] = "rank_deficient"
        return result, None
    result["df"] = len(decoded) - number_mice - 5

    terms = dict(zip(BETA_NAMES, beta))
    intercepts = {}
    for mouse in mice:
        intercept = mean_y[mouse] - sum(
            (mean_x[mouse][column] * beta[column] for column in range(5)),
            Fraction(0),
        )
        intercepts[mouse] = intercept
        terms["alpha_mouse:" + mouse] = intercept
    terms["slope_local_basal"] = beta[3] - beta[4] / 2
    terms["slope_local_apical"] = beta[3] + beta[4] / 2

    wrss = Fraction(0)
    for mouse in mice:
        weight = Fraction(1, number_mice * counts[mouse])
        for row in groups[mouse]:
            residual = row["y"] - intercepts[mouse] - sum(
                (row["x"][column] * beta[column] for column in range(5)),
                Fraction(0),
            )
            wrss += weight * residual * residual
    result["wrss"] = _wrss_record(wrss)

    term_bits, reason = _rounded_reference_terms(terms)
    if reason is not None:
        result["reason"] = reason
        # A solved fit can have unreportable auxiliary display terms. Retain
        # exact terms internally so each required report family is gated alone.
        return result, terms
    result["status"] = "defined"
    result["reason"] = None
    result["terms"] = terms
    result["term_bits"] = term_bits
    return result, terms


def _fit_validated(decoded, mice):
    result, _ = _fit_with_exact_terms(decoded, mice)
    return result


def fit(rows, mouse_order) -> dict:
    """Fit 19 or 20 declared mice from already eligible canonical engine rows."""
    decoded, mice = _validated_inputs(rows, mouse_order)
    return _fit_validated(decoded, mice)


def leave_one_mouse_out(rows, mouse_order) -> dict:
    """Retain all 20 deletion slots and compute deltas before final rounding."""
    decoded, mice = _validated_inputs(rows, mouse_order, allowed_counts=(20,))
    full = _fit_validated(decoded, mice)
    deletions = {}
    if full["status"] != "defined":
        for omitted in mice:
            deletions[omitted] = {
                "fit": None,
                "terms": None,
                "term_bits": None,
                "status": "prerequisite_primary_undefined",
                "reason": full["reason"],
            }
        return {"full": full, "deletions": deletions}

    for omitted in mice:
        retained_mice = [mouse for mouse in mice if mouse != omitted]
        retained_rows = [row for row in decoded if row["mouse_id"] != omitted]
        deletion_fit, exact_terms = _fit_with_exact_terms(
            retained_rows, retained_mice
        )
        slot = {
            "fit": deletion_fit,
            "terms": None,
            "term_bits": None,
            "status": "undefined",
            "reason": deletion_fit["reason"],
        }
        if exact_terms is not None:
            # Only the five betas and exact deltas belong to this family.
            # Nested fit metadata still describes its complete display family.
            terms = {name: exact_terms[name] for name in BETA_NAMES}
            for name in BETA_NAMES:
                terms["delta:" + name] = (
                    exact_terms[name] - full["terms"][name]
                )
            term_bits, reason = _rounded_reference_terms(terms)
            if reason is None:
                slot["terms"] = terms
                slot["term_bits"] = term_bits
                slot["status"] = "defined"
                slot["reason"] = None
            else:
                # The retained fit can be defined while a required delta is
                # unreportable. Do not relabel its rank or discard this slot.
                slot["reason"] = reason
        deletions[omitted] = slot
    return {"full": full, "deletions": deletions}
