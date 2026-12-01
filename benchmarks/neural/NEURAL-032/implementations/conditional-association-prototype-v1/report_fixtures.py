"""Independent algebraic report fixtures; no implementation imports."""
from fractions import Fraction
from itertools import product
import json

SCOPE = "unqualified_operator_component"
PACKET = "a" * 64
ZERO = "0000000000000000"
ONE = "3ff0000000000000"
BETA_NAMES = (
    "beta_baseline_log", "beta_movement", "beta_compartment",
    "beta_local", "beta_compartment_local",
)
DELTA_NAMES = tuple("delta:" + name for name in BETA_NAMES)


def zero_terms(mice):
    names = list(BETA_NAMES) + ["alpha_mouse:" + mouse for mouse in mice]
    names += ["slope_local_basal", "slope_local_apical"]
    return dict.fromkeys(names, ZERO)


def make_fixture(variant="balanced", *, n_mice=20):
    """Known support and zero-response fits, never copied from validator output.

    Seven mice have two eight-row compartment members. Other mice have one
    sixteen-row member. Each includes the entire 2x2x2 factorial of baseline
    volume, movement, and local signal. Identical followup/baseline volumes give
    exact y=0 after frozen log subtraction. Full rank is provided by the seven
    compartment-overlap mice and all factorial columns.
    """
    allowed = {
        "balanced", "excluded_one", "empty_mouse", "rank_deficient",
        "unreportable_primary", "maximum", "quoted_ids",
    }
    if variant not in allowed or not 7 <= n_mice <= 20:
        raise ValueError("unknown fixture specification")
    if variant == "maximum":
        mice = ["\U0001f9e0" * 255 + chr(0x400 + index) for index in range(n_mice)]
        assert all(len(mouse) == 256 for mouse in mice)
    elif variant == "quoted_ids":
        mice = ['\\"[[{{' * 30 + f"{index:02d}" for index in range(n_mice)]
        assert all(len(mouse) <= 256 for mouse in mice)
    else:
        mice = [f"mouse{index:02d}" for index in range(n_mice)]
    members, rows, excluded = [], [], set()
    factorial = list(product((1.0, 2.0), (-1.0, 1.0), (-1.0, 1.0)))
    for mouse_index, mouse in enumerate(mice):
        compartments = ("basal", "apical") if mouse_index < 7 else (
            "basal" if mouse_index % 2 else "apical",
        )
        for compartment in compartments:
            member_index = len(members)
            n_rows = 8 if mouse_index < 7 else 16
            if variant == "maximum":
                n_rows = 43 if member_index < 9 else 42
            members.append({
                "member_index0": member_index, "mouse_id": mouse,
                "compartment": compartment, "n_rows": n_rows,
                "source_member": f"synthetic-member-{member_index:02d}",
            })
            for position in range(n_rows):
                volume, movement, local = factorial[position % 8]
                row_id = f"m{member_index:02d}r{position:04d}"
                exclude = (variant == "empty_mouse" and mouse_index == n_mice - 1)
                exclude = exclude or (variant == "excluded_one" and not rows)
                if exclude:
                    excluded.add(row_id)
                followup = volume
                if variant == "rank_deficient":
                    local = 0.0
                elif variant == "unreportable_primary":
                    # h is 0 or log(2), independent of b. Thus y=h-b has
                    # beta_B=-1, alpha=log(2)/2 and beta_A=log(2)*2^1073.
                    # The last coefficient overflows, but exact WRSS is zero.
                    followup = 2.0 if movement > 0 else 1.0
                    movement *= float.fromhex("0x0.0000000000001p-1022")
                    assert abs(Fraction.from_float(movement)) == Fraction(1, 1 << 1074)
                rows.append({
                    "row_id": row_id, "mouse_id": mouse, "compartment": compartment,
                    "member_index0": member_index, "source_row0": position,
                    "baseline_flag": {"kind": "list", "value": ["Eliminated Spine"] if exclude else []},
                    "followup_flag": {"kind": "list", "value": []},
                    "baseline_volume": volume, "followup_volume": followup,
                    "coincident": 0.0, "event_rate": 0.0,
                    "movement_amplitude": movement, "local": local,
                    "movement_spine": False,
                })
    by_mouse = {mouse: {"total": 0, "eligible": 0, "basal": 0, "apical": 0} for mouse in mice}
    eligible_ids, excluded_ids = [], []
    for row in rows:
        counts = by_mouse[row["mouse_id"]]
        counts["total"] += 1
        if row["row_id"] in excluded:
            excluded_ids.append(row["row_id"])
        else:
            eligible_ids.append(row["row_id"])
            counts["eligible"] += 1
            counts[row["compartment"]] += 1
    support = {
        "total_rows": len(rows), "eligible_ids": eligible_ids, "excluded_ids": excluded_ids,
        "by_mouse": by_mouse,
        "overlap_mice": [mouse for mouse in mice if by_mouse[mouse]["basal"] and by_mouse[mouse]["apical"]],
    }
    n_eligible = len(eligible_ids)
    reasons = {
        "empty_mouse": "empty_mouse_support",
        "rank_deficient": "rank_deficient",
        "unreportable_primary": "unrepresentable_reference_output",
    }
    reason = reasons.get(variant)
    primary_rank = None if variant == "empty_mouse" else 3 if variant == "rank_deficient" else 5
    primary = {
        "status": "undefined" if reason else "defined", "reason": reason,
        "n_rows": n_eligible, "rank": primary_rank,
        "df": n_eligible - len(mice) - 5 if primary_rank == 5 else None,
        "terms": None if reason else zero_terms(mice),
        "wrss": {"status": "not_computed", "bits": None} if variant in (
            "empty_mouse", "rank_deficient"
        ) else {"status": "defined", "bits": ZERO},
    }
    deletions = {}
    for mouse in mice:
        n_retained = n_eligible - by_mouse[mouse]["eligible"]
        deletions[mouse] = {
            "status": "prerequisite_primary_undefined" if reason else "defined",
            "reason": reason, "n_rows": n_retained,
            "rank": None if reason else 5,
            "df": None if reason else n_retained - (len(mice) - 1) - 5,
            "terms": None if reason else dict.fromkeys(BETA_NAMES + DELTA_NAMES, ZERO),
        }
    report = {
        "schema": "neural032-complete-report/v1", "scope": SCOPE,
        "contract": "neural032-operational-fixed-effects-v3",
        "packet_sha256": PACKET, "unit_system": "neural032-operational-coordinates-v1",
        "mouse_order": list(mice), "support": support,
        "primary": primary, "deletions": deletions,
    }
    return {"rows": rows, "members": members, "mice": mice, "report": report}


def encode(report):
    return json.dumps(report, ensure_ascii=True, separators=(",", ":"), allow_nan=False).encode("utf-8")


def fully_escaped_json(value):
    """Encode every string code point as JSON Unicode escapes, including ASCII."""
    if value is None:
        return "null"
    if type(value) is int:
        return str(value)
    if type(value) is str:
        chars = []
        for char in value:
            code = ord(char)
            if code <= 0xFFFF:
                chars.append("\\u%04x" % code)
            else:
                code -= 0x10000
                chars.append("\\u%04x\\u%04x" % (0xD800 + (code >> 10), 0xDC00 + (code & 1023)))
        return '"' + "".join(chars) + '"'
    if type(value) is list:
        return "[" + ",".join(fully_escaped_json(item) for item in value) + "]"
    if type(value) is dict:
        return "{" + ",".join(
            fully_escaped_json(key) + ":" + fully_escaped_json(item) for key, item in value.items()
        ) + "}"
    raise TypeError("unsupported independent JSON fixture type")
