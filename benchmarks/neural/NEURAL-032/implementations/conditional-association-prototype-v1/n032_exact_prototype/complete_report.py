"""Operator-only complete-report boundary for the unqualified N032 component.

Frozen transforms are consumed without rerunning logs. Packet identity is an
operator assertion, not source authentication or executed-program attestation.
Internal diagnostics contain reference information and must not be released to
participants without a separately designed feedback policy.
"""
from fractions import Fraction
import json
import re
import struct
from types import MappingProxyType

from . import core, grading, projected_rows

SCOPE = "unqualified_operator_component"
SCHEMA = "neural032-complete-report/v1"
CONTRACT = "neural032-operational-fixed-effects-v3"
UNITS = "neural032-operational-coordinates-v1"
RECIPE = "projected-binary64-log-then-exact-subtract-rn64-v1"
MAX_REPORT_BYTES = 1048576
_REASONS = frozenset((
    "empty_mouse_support", "rank_deficient",
    "unrepresentable_reference_output", "numerical_reference_unreportable",
))
_PREPARED = frozenset((
    "scope", "recipe", "members", "mouse_order", "rows", "engine_rows", "support",
))
_ITEM = frozenset((
    "observation", "numeric_bits", "predicates", "failed_predicates",
    "disposition", "transforms",
))
_TRANSFORMS = ("baseline_log_bits", "followup_log_bits", "response_bits")
_SUPPORT = ("total_rows", "eligible_ids", "excluded_ids", "by_mouse", "overlap_mice")
_FIT = frozenset((
    "status", "reason", "n_rows", "mouse_order", "row_ids", "counts", "rank",
    "df", "terms", "term_bits", "wrss",
))
_TOKEN = object()


def _object(value, keys, label):
    if type(value) is not dict or any(type(k) is not str for k in value):
        raise ValueError(label + " must be an ordinary object")
    if set(value) != set(keys):
        raise ValueError(label + " has missing or unexpected fields")
    return value


def _text(value, limit, label):
    if type(value) is not str or not value or len(value) > limit:
        raise ValueError(label + " must be a bounded nonempty string")
    try:
        value.encode("utf-8", "strict")
    except UnicodeError as exc:
        raise ValueError(label + " contains an invalid Unicode scalar") from exc
    return value


def _strings_valid(value):
    if type(value) is str:
        try:
            value.encode("utf-8", "strict")
        except UnicodeError as exc:
            raise ValueError("invalid Unicode in operator preparation") from exc
    elif type(value) is dict:
        for k, v in value.items():
            _strings_valid(k)
            _strings_valid(v)
    elif type(value) is list:
        for v in value:
            _strings_valid(v)


def _uint(value, cap=1143, nullable=False):
    if nullable and value is None:
        return value
    if type(value) is not int or not 0 <= value <= cap:
        raise ValueError("invalid bounded unsigned integer")
    return value


def _bits(value, *, output=True, nonnegative=False):
    if type(value) is not str:
        raise ValueError("number must be a binary64 bit string")
    if output and value == "8000000000000000":
        raise ValueError("reported and transformed zeros must be canonical")
    number = core.fraction_from_bits(value)
    if nonnegative and number < 0:
        raise ValueError("WRSS must be nonnegative")
    return number


def _same(left, right):
    if type(left) is not type(right):
        return False
    if type(right) is dict:
        return (
            all(type(k) is str for k in left)
            and set(left) == set(right)
            and all(_same(left[k], right[k]) for k in right)
        )
    if type(right) is list:
        return len(left) == len(right) and all(_same(a, b) for a, b in zip(left, right))
    return left == right


def _require_same(left, right, label):
    if not _same(left, right):
        raise ValueError("inconsistent operator " + label)


def _float_bits(value):
    return None if value is None else struct.pack(">d", value).hex()


def _freeze(value):
    if type(value) is dict:
        return MappingProxyType({k: _freeze(v) for k, v in value.items()})
    if type(value) is list:
        return tuple(_freeze(v) for v in value)
    return value


def _thaw(value):
    if type(value) is MappingProxyType:
        return {k: _thaw(v) for k, v in value.items()}
    if type(value) is tuple:
        return [_thaw(v) for v in value]
    return value


class TrustedContext:
    """Read-only ownership boundary; not a sandbox against trusted-process code."""
    __slots__ = ("_state",)

    def __init__(self, token, state):
        if token is not _TOKEN:
            raise ValueError("use operator make_context")
        object.__setattr__(self, "_state", _freeze(state))

    def __setattr__(self, name, value):
        raise AttributeError("context is read-only")

    def __delattr__(self, name):
        raise AttributeError("context is read-only")


def _prepared_snapshot(prepared):
    _object(prepared, _PREPARED, "prepared")
    _require_same(prepared["scope"], SCOPE, "scope")
    _require_same(prepared["recipe"], RECIPE, "recipe")
    members, mice = projected_rows._validated_members(prepared["members"])
    _require_same(prepared["members"], members, "member order")
    if len(mice) != 20:
        raise ValueError("complete reports require twenty declared mice")
    for member in members:
        _strings_valid(member)
    _require_same(prepared["mouse_order"], mice, "mouse order")
    items = prepared["rows"]
    if type(items) is not list or len(items) > 1143:
        raise ValueError("invalid prepared row population")
    for item in items:
        _object(item, _ITEM, "prepared row")
    observations = projected_rows._validated_rows(
        [item["observation"] for item in items], members
    )
    support = {
        "total_rows": len(observations), "eligible_ids": [], "excluded_ids": [],
        "by_mouse": {m: {"total": 0, "eligible": 0, "basal": 0, "apical": 0} for m in mice},
        "overlap_mice": [],
    }
    engine = []
    for item, observation in zip(items, observations):
        _require_same(item["observation"], observation, "observation order")
        _strings_valid(observation)
        v, u = observation["baseline_volume"], observation["followup_volume"]
        predicates = {
            "lifecycle": not (
                projected_rows._contains_excluded(observation["baseline_flag"])
                or projected_rows._contains_excluded(observation["followup_flag"])
            ),
            "baseline": v is not None and v > 0.0,
            "followup": u is not None and u > 0.0,
            "local": observation["local"] is not None,
            "movement": observation["movement_amplitude"] is not None,
        }
        failed = [k for k in projected_rows._PREDICATE_ORDER if not predicates[k]]
        _require_same(item["predicates"], predicates, "predicates")
        _require_same(item["failed_predicates"], failed, "exclusion reasons")
        _require_same(item["disposition"], failed[0] if failed else "eligible", "disposition")
        numeric = {k: _float_bits(observation[k]) for k in projected_rows._NUMERIC_FIELDS}
        _require_same(item["numeric_bits"], numeric, "original numeric encodings")
        transforms = _object(item["transforms"], _TRANSFORMS, "transforms")
        if predicates["baseline"] and predicates["followup"]:
            b = _bits(transforms["baseline_log_bits"])
            h = _bits(transforms["followup_log_bits"])
            _bits(transforms["response_bits"])
            try:
                y_bits = core.round_fraction_to_bits(h - b)
            except OverflowError as exc:
                raise ValueError("inconsistent operator response transform") from exc
            _require_same(transforms["response_bits"], y_bits, "response transform")
        else:
            _require_same(transforms, dict.fromkeys(_TRANSFORMS), "unavailable transforms")
        row_id, mouse = observation["row_id"], observation["mouse_id"]
        support["by_mouse"][mouse]["total"] += 1
        if failed:
            support["excluded_ids"].append(row_id)
        else:
            support["eligible_ids"].append(row_id)
            support["by_mouse"][mouse]["eligible"] += 1
            support["by_mouse"][mouse][observation["compartment"]] += 1
            engine.append({
                "row_id": row_id, "mouse_id": mouse,
                "compartment": observation["compartment"],
                "baseline_log_bits": transforms["baseline_log_bits"],
                "movement_bits": numeric["movement_amplitude"],
                "local_bits": numeric["local"],
                "response_bits": transforms["response_bits"],
            })
    support["overlap_mice"] = [
        m for m in mice
        if support["by_mouse"][m]["basal"] and support["by_mouse"][m]["apical"]
    ]
    _require_same(prepared["support"], support, "support")
    _require_same(prepared["engine_rows"], engine, "eligible engine rows")
    # Only independently owned, bounded values enter the reference constructor.
    return mice, support, engine


def _term_names(mice):
    return set(core.BETA_NAMES) | {"alpha_mouse:" + m for m in mice} | {
        "slope_local_basal", "slope_local_apical",
    }


def _fit_binding(fit, mice, engine):
    _object(fit, _FIT, "internal reference fit")
    counts = {m: sum(r["mouse_id"] == m for r in engine) for m in mice}
    _require_same(fit["mouse_order"], mice, "reference mouse order")
    _require_same(fit["row_ids"], sorted(r["row_id"] for r in engine), "reference row IDs")
    _require_same(fit["counts"], counts, "reference counts")
    _require_same(fit["n_rows"], len(engine), "reference row count")
    rank = _uint(fit["rank"], 5, nullable=True)
    df = _uint(fit["df"], nullable=True)
    if rank == 5:
        _require_same(df, len(engine) - len(mice) - 5, "reference degrees of freedom")
    elif df is not None:
        raise ValueError("inconsistent reference degrees of freedom")
    if fit["status"] == "defined":
        if fit["reason"] is not None or rank != 5:
            raise ValueError("inconsistent defined reference")
        _object(fit["terms"], _term_names(mice), "reference terms")
        if any(type(v) is not Fraction for v in fit["terms"].values()):
            raise ValueError("reference terms must be exact fractions")
        _object(fit["term_bits"], _term_names(mice), "reference display terms")
        for value in fit["term_bits"].values():
            _bits(value)
    elif fit["status"] == "undefined":
        if fit["reason"] not in _REASONS or fit["terms"] is not None or fit["term_bits"] is not None:
            raise ValueError("inconsistent undefined reference")
        if fit["reason"] == "empty_mouse_support":
            if rank is not None or not any(n == 0 for n in counts.values()):
                raise ValueError("inconsistent empty reference support")
        elif fit["reason"] == "rank_deficient":
            if rank is None or rank >= 5 or any(n == 0 for n in counts.values()):
                raise ValueError("inconsistent reference rank")
        elif rank != 5:
            raise ValueError("unreportable reference must have a solved fit")
    else:
        raise ValueError("unknown reference disposition")
    wrss = _object(fit["wrss"], ("status", "exact", "bits"), "reference WRSS")
    if wrss["status"] == "not_computed":
        if rank == 5 or wrss["exact"] is not None or wrss["bits"] is not None:
            raise ValueError("inconsistent unavailable reference WRSS")
    elif wrss["status"] in ("defined", "unreportable"):
        if rank != 5 or type(wrss["exact"]) is not Fraction or wrss["exact"] < 0:
            raise ValueError("inconsistent computed reference WRSS")
        if wrss["status"] == "defined":
            _bits(wrss["bits"], nonnegative=True)
        elif wrss["bits"] is not None:
            raise ValueError("unreportable WRSS must have no display bits")
    else:
        raise ValueError("unknown reference WRSS disposition")


def make_context(prepared, *, packet_sha256):
    """Snapshot operator preparation, validate its join, and compute references."""
    if type(packet_sha256) is not str or re.fullmatch("[0-9a-f]{64}", packet_sha256) is None:
        raise ValueError("operator packet identity must be a lowercase SHA256")
    mice, support, engine = _prepared_snapshot(prepared)
    reference = core.leave_one_mouse_out(engine, mice)
    _object(reference, ("full", "deletions"), "internal reference")
    _fit_binding(reference["full"], mice, engine)
    grading._reference_bundle(reference)
    deletion_meta = {}
    for mouse in mice:
        slot = reference["deletions"][mouse]
        retained = [r for r in engine if r["mouse_id"] != mouse]
        if reference["full"]["status"] == "defined":
            _fit_binding(slot["fit"], [m for m in mice if m != mouse], retained)
            rank, df = slot["fit"]["rank"], slot["fit"]["df"]
        else:
            rank, df = None, None
        deletion_meta[mouse] = {"n_rows": len(retained), "rank": rank, "df": df}
    full = reference["full"]
    metadata = {
        "schema": SCHEMA, "scope": SCOPE, "contract": CONTRACT,
        "packet_sha256": packet_sha256, "unit_system": UNITS,
        "mouse_order": mice, "support": support,
        "primary": {k: full[k] for k in ("n_rows", "rank", "df")},
        "deletions": deletion_meta,
    }
    return TrustedContext(_TOKEN, {"metadata": metadata, "reference": reference})


def _reject_token(token):
    raise ValueError("floating or nonfinite JSON tokens are not admitted")


def _parse_integer(token):
    if len(token) > 4 or not token.isascii() or not token.isdigit():
        raise ValueError("integer token must be bounded and unsigned")
    value = int(token)
    if str(value) != token or value > 1143:
        raise ValueError("integer token must be canonical and bounded")
    return value


def _pairs(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def _parse(raw):
    if type(raw) is not bytes or not 1 <= len(raw) <= MAX_REPORT_BYTES:
        raise ValueError("report must be bounded bytes")
    try:
        text = raw.decode("utf-8", "strict")
    except UnicodeError as exc:
        raise ValueError("report is not strict UTF-8") from exc
    if text.startswith("\ufeff"):
        raise ValueError("report must not contain a BOM")
    depth, quoted, escaped = 0, False, False
    for character in text:
        if quoted:
            if escaped:
                escaped = False
            elif character == "\\":
                escaped = True
            elif character == '"':
                quoted = False
        elif character == '"':
            quoted = True
        elif character in "[{":
            depth += 1
            if depth > 12:
                raise ValueError("report nesting exceeds twelve")
        elif character in "]}":
            depth -= 1
            if depth < 0:
                raise ValueError("invalid report nesting")
    try:
        return json.loads(
            text, parse_int=_parse_integer, parse_float=_reject_token,
            parse_constant=_reject_token, object_pairs_hook=_pairs,
        )
    except json.JSONDecodeError as exc:
        raise ValueError("invalid JSON report") from exc


def _ids(value, limit, *, mice=False):
    if type(value) is not list or len(value) > limit:
        raise ValueError("invalid report ID list")
    for item in value:
        _text(item, 256 if mice else 8, "reported identity")
        if not mice and re.fullmatch(r"m[0-2][0-9]r[0-9]{4}", item) is None:
            raise ValueError("invalid reported source-row identity")
    if len(set(value)) != len(value):
        raise ValueError("duplicate reported identity")
    return value


def _reported_fit(value, names, *, deletion=False):
    fields = {"status", "reason", "n_rows", "rank", "df", "terms"}
    if not deletion:
        fields.add("wrss")
    _object(value, fields, "reported fit")
    _uint(value["n_rows"])
    _uint(value["rank"], 5, nullable=True)
    _uint(value["df"], nullable=True)
    statuses = ("defined", "undefined", "prerequisite_primary_undefined") if deletion else ("defined", "undefined")
    if type(value["status"]) is not str or value["status"] not in statuses:
        raise ValueError("invalid report disposition")
    if value["status"] == "defined":
        if value["reason"] is not None:
            raise ValueError("defined report must have no reason")
        _object(value["terms"], names, "reported terms")
        for bits in value["terms"].values():
            _bits(bits)
    else:
        if type(value["reason"]) is not str or value["reason"] not in _REASONS or value["terms"] is not None:
            raise ValueError("invalid unavailable report")
    if not deletion:
        wrss = _object(value["wrss"], ("status", "bits"), "reported WRSS")
        if type(wrss["status"]) is not str or wrss["status"] not in ("defined", "unreportable", "not_computed"):
            raise ValueError("invalid reported WRSS status")
        if wrss["status"] == "defined":
            _bits(wrss["bits"], nonnegative=True)
        elif wrss["bits"] is not None:
            raise ValueError("unavailable WRSS must have no bits")


def _report(value):
    _object(value, (
        "schema", "scope", "contract", "packet_sha256", "unit_system",
        "mouse_order", "support", "primary", "deletions",
    ), "report")
    for key in ("schema", "scope", "contract", "unit_system"):
        _text(value[key], 128, "report identifier")
    if type(value["packet_sha256"]) is not str or re.fullmatch("[0-9a-f]{64}", value["packet_sha256"]) is None:
        raise ValueError("invalid report packet identity")
    mice = _ids(value["mouse_order"], 20, mice=True)
    if len(mice) != 20:
        raise ValueError("report requires twenty mice")
    support = _object(value["support"], _SUPPORT, "reported support")
    _uint(support["total_rows"])
    eligible = _ids(support["eligible_ids"], 1143)
    excluded = _ids(support["excluded_ids"], 1143)
    if len(eligible) + len(excluded) > 1143:
        raise ValueError("reported partition exceeds population bound")
    _object(support["by_mouse"], mice, "reported mouse counts")
    for mouse in mice:
        counts = _object(support["by_mouse"][mouse], ("total", "eligible", "basal", "apical"), "reported counts")
        for n in counts.values():
            _uint(n)
    _ids(support["overlap_mice"], 20, mice=True)
    _reported_fit(value["primary"], _term_names(mice))
    _object(value["deletions"], mice, "reported deletions")
    deletion_terms = set(core.BETA_NAMES) | {"delta:" + k for k in core.BETA_NAMES}
    for mouse in mice:
        _reported_fit(value["deletions"][mouse], deletion_terms, deletion=True)
    return value


def _metadata_mismatches(candidate, expected):
    mismatches = []
    for key in ("schema", "scope", "contract", "packet_sha256", "unit_system", "mouse_order"):
        if not _same(candidate[key], expected[key]):
            mismatches.append(key)
    for key in _SUPPORT:
        if not _same(candidate["support"][key], expected["support"][key]):
            mismatches.append("support." + key)
    for key in ("n_rows", "rank", "df"):
        if not _same(candidate["primary"][key], expected["primary"][key]):
            mismatches.append("primary." + key)
    if set(candidate["deletions"]) != set(expected["deletions"]):
        mismatches.append("deletions.identities")
    for index, mouse in enumerate(expected["mouse_order"]):
        if mouse in candidate["deletions"]:
            for key in ("n_rows", "rank", "df"):
                if not _same(candidate["deletions"][mouse][key], expected["deletions"][mouse][key]):
                    mismatches.append(f"deletions[{index}].{key}")
    return mismatches


def grade_report(candidate_json_bytes, context):
    """Validate the whole submission before comparing metadata or exact numbers."""
    candidate = _report(_parse(candidate_json_bytes))
    if type(context) is not TrustedContext:
        raise ValueError("an operator-created TrustedContext is required")
    state = _thaw(context._state)
    mismatches = _metadata_mismatches(candidate, state["metadata"])
    result = {
        "scope": SCOPE, "metadata_agreement": not mismatches,
        "metadata_mismatches": mismatches, "agreement": False,
        "primary": None, "wrss": None, "deletions": None,
    }
    if mismatches:
        return result
    reference = state["reference"]
    observed, expected = candidate["primary"], reference["full"]
    if observed["status"] == expected["status"] == "defined":
        grade = grading.grade_terms(observed["terms"], expected["terms"])
        primary = {"status": "graded", "agreement": grade["agreement"], "grade": grade}
    else:
        primary = {
            "status": "not_scored", "grade": None,
            "agreement": observed["status"] == expected["status"] and observed["reason"] == expected["reason"],
        }
    if observed["wrss"]["status"] == "not_computed" or expected["wrss"]["status"] == "not_computed":
        wrss = {
            "status": "not_scored", "grade": None,
            "agreement": observed["wrss"]["status"] == expected["wrss"]["status"] == "not_computed",
        }
    else:
        wrss = grading.grade_wrss(observed["wrss"], expected["wrss"])
    deletions = grading.grade_deletions({
        m: {k: slot[k] for k in ("status", "reason", "terms")}
        for m, slot in candidate["deletions"].items()
    }, reference)
    result.update(
        primary=primary, wrss=wrss, deletions=deletions,
        agreement=primary["agreement"] and wrss["agreement"] and deletions["agreement"],
    )
    return result

def export_reference_report(context):
    """Serialize the existing operator reference; never refit or replay logs.

    This answer-bearing output belongs only in the operator bundle. Matching
    unavailable dispositions must not be interpreted as numerical success.
    """
    if type(context) is not TrustedContext:
        raise ValueError("an operator-created TrustedContext is required")
    state = _thaw(context._state)
    report, reference = state["metadata"], state["reference"]
    full = reference["full"]
    report["primary"].update(
        status=full["status"], reason=full["reason"], terms=full["term_bits"],
        wrss={key: full["wrss"][key] for key in ("status", "bits")},
    )
    for mouse in report["mouse_order"]:
        slot = reference["deletions"][mouse]
        report["deletions"][mouse].update(
            status=slot["status"], reason=slot["reason"], terms=slot["term_bits"],
        )
    raw = (json.dumps(
        report, ensure_ascii=True, sort_keys=True, separators=(",", ":"),
        allow_nan=False,
    ) + "\n").encode("utf-8")
    # The same complete parser/schema applies to exported operator answers.
    # This is structural validation only: no grading or numerical calculation.
    _report(_parse(raw))
    return raw
