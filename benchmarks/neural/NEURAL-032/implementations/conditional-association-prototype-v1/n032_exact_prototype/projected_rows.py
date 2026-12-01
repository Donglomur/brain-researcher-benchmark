"""Construct unqualified numerical inputs from already projected binary64 rows.

This operator component accepts bounded synthetic populations. It authenticates
neither a scientific source roster nor execution provenance or a hierarchy
sidecar. A production wrapper and participant transport remain separate work.
"""

from copy import deepcopy
import math
import struct

from .core import fraction_from_bits, round_fraction_to_bits


_MEMBER_FIELDS = frozenset(
    ("member_index0", "mouse_id", "compartment", "n_rows", "source_member")
)
_NUMERIC_FIELDS = (
    "baseline_volume",
    "followup_volume",
    "coincident",
    "event_rate",
    "movement_amplitude",
    "local",
)
_ROW_FIELDS = frozenset(
    (
        "row_id",
        "mouse_id",
        "compartment",
        "member_index0",
        "source_row0",
        "baseline_flag",
        "followup_flag",
        "movement_spine",
    )
    + _NUMERIC_FIELDS
)
_EXCLUDED_LABELS = ("New Spine", "Eliminated Spine", "Absent", "Shaft Spine")
_PREDICATE_ORDER = ("lifecycle", "baseline", "followup", "local", "movement")


def _fields(value, expected, label):
    if type(value) is not dict or set(value) != expected:
        raise ValueError(label + " requires its exact dictionary fields")


def _identifier(value, label):
    if type(value) is not str or not 1 <= len(value) <= 256:
        raise ValueError(label + " must be a nonempty string of at most256 characters")


def _validated_members(members):
    if type(members) is not list or not 1 <= len(members) <= 27:
        raise ValueError("members must contain one through27 descriptors")
    captured = {}
    sources = set()
    for member in members:
        _fields(member, _MEMBER_FIELDS, "member")
        index = member["member_index0"]
        count = member["n_rows"]
        if (
            type(index) is not int
            or not 0 <= index < len(members)
            or index in captured
        ):
            raise ValueError("member indices must be unique contiguous integers")
        if type(count) is not int or not 0 <= count <= 1143:
            raise ValueError("member row count must be a bounded nonnegative integer")
        _identifier(member["mouse_id"], "mouse ID")
        _identifier(member["source_member"], "source member")
        if member["source_member"] in sources:
            raise ValueError("source member names must be unique")
        if (
            type(member["compartment"]) is not str
            or member["compartment"] not in ("basal", "apical")
        ):
            raise ValueError("member compartment must be basal or apical")
        captured[index] = deepcopy(member)
        sources.add(member["source_member"])
    ordered = [captured[index] for index in range(len(members))]
    if sum(member["n_rows"] for member in ordered) > 1143:
        raise ValueError("total declared population exceeds1143 rows")
    mice = list(dict.fromkeys(member["mouse_id"] for member in ordered))
    if len(mice) > 20:
        raise ValueError("at most20 distinct mice are permitted")
    return ordered, mice


def _validate_flag(flag):
    _fields(flag, frozenset(("kind", "value")), "flag")
    kind, value = flag["kind"], flag["value"]
    if type(kind) is not str or kind not in ("str", "list", "tuple"):
        raise ValueError("flag kind must be str, list or tuple")
    if kind == "str":
        if type(value) is not str or len(value) > 1024:
            raise ValueError("string flag value must have at most1024 characters")
    elif (
        type(value) is not list
        or len(value) > 128
        or any(type(item) is not str or len(item) > 1024 for item in value)
    ):
        raise ValueError("sequence flag requires a bounded JSON-decoded string list")


def _validated_rows(rows, members):
    expected_total = sum(member["n_rows"] for member in members)
    if type(rows) is not list or len(rows) != expected_total:
        raise ValueError("rows must have the complete declared population")
    captured = {}
    for row in rows:
        _fields(row, _ROW_FIELDS, "row")
        member_index = row["member_index0"]
        source_row = row["source_row0"]
        if type(member_index) is not int or not 0 <= member_index < len(members):
            raise ValueError("row member index must identify a declared member")
        member = members[member_index]
        if type(source_row) is not int or not 0 <= source_row < member["n_rows"]:
            raise ValueError("source row index must lie in its declared member")
        row_id = f"m{member_index:02d}r{source_row:04d}"
        if type(row["row_id"]) is not str or row["row_id"] != row_id:
            raise ValueError("row ID must encode its exact source position")
        if row_id in captured:
            raise ValueError("row IDs must be unique")
        if (
            type(row["mouse_id"]) is not str
            or row["mouse_id"] != member["mouse_id"]
            or type(row["compartment"]) is not str
            or row["compartment"] != member["compartment"]
        ):
            raise ValueError("row mouse and compartment must match its member")
        _validate_flag(row["baseline_flag"])
        _validate_flag(row["followup_flag"])
        for field in _NUMERIC_FIELDS:
            value = row[field]
            if value is not None and (
                type(value) is not float or not math.isfinite(value)
            ):
                raise ValueError(field + " must be a projected finite float or null")
        if type(row["movement_spine"]) is not bool:
            raise ValueError("movement_spine must be an exact boolean")
        captured[row_id] = deepcopy(row)

    # Unique valid positions plus the exact total already imply completeness;
    # explicit lookup also records the intended canonical population ordering.
    return [
        captured[f"m{member['member_index0']:02d}r{source_row:04d}"]
        for member in members
        for source_row in range(member["n_rows"])
    ]


def _bits(value):
    return None if value is None else struct.pack(">d", value).hex()


def _contains_excluded(flag):
    # A string keeps substring membership; a decoded list keeps element
    # membership, including when its original tag was tuple.
    return any(label in flag["value"] for label in _EXCLUDED_LABELS)


def _log_bits(value):
    result = math.log(value)
    if type(result) is not float or not math.isfinite(result):
        raise ValueError("required log transform did not return a finite float")
    return _bits(0.0 if result == 0.0 else result)


def prepare_rows(rows, members):
    """Validate the complete population, then retain all rows and dispositions.

    This has no authentic-admission flag and never silently changes support
    after a required transform fails. Input descriptors and rows are copied
    only after their bounded, primitive-only schemas have been validated.
    """
    canonical_members, mice = _validated_members(members)
    observations = _validated_rows(rows, canonical_members)

    prepared = []
    engine_rows = []
    support = {
        "total_rows": len(observations),
        "eligible_ids": [],
        "excluded_ids": [],
        "by_mouse": {
            mouse: {"total": 0, "eligible": 0, "basal": 0, "apical": 0}
            for mouse in mice
        },
        "overlap_mice": [],
    }
    for observation in observations:
        baseline = observation["baseline_volume"]
        followup = observation["followup_volume"]
        predicates = {
            "lifecycle": not (
                _contains_excluded(observation["baseline_flag"])
                or _contains_excluded(observation["followup_flag"])
            ),
            "baseline": baseline is not None and baseline > 0.0,
            "followup": followup is not None and followup > 0.0,
            "local": observation["local"] is not None,
            "movement": observation["movement_amplitude"] is not None,
        }
        failures = [name for name in _PREDICATE_ORDER if not predicates[name]]
        transforms = {
            "baseline_log_bits": None,
            "followup_log_bits": None,
            "response_bits": None,
        }
        if predicates["baseline"] and predicates["followup"]:
            baseline_bits = _log_bits(baseline)
            followup_bits = _log_bits(followup)
            transforms = {
                "baseline_log_bits": baseline_bits,
                "followup_log_bits": followup_bits,
                "response_bits": round_fraction_to_bits(
                    fraction_from_bits(followup_bits)
                    - fraction_from_bits(baseline_bits)
                ),
            }
        numeric_bits = {
            name: _bits(observation[name]) for name in _NUMERIC_FIELDS
        }
        prepared.append(
            {
                "observation": observation,
                "numeric_bits": numeric_bits,
                "predicates": predicates,
                "failed_predicates": failures,
                "disposition": failures[0] if failures else "eligible",
                "transforms": transforms,
            }
        )
        row_id = observation["row_id"]
        mouse = observation["mouse_id"]
        support["by_mouse"][mouse]["total"] += 1
        if failures:
            support["excluded_ids"].append(row_id)
        else:
            support["eligible_ids"].append(row_id)
            support["by_mouse"][mouse]["eligible"] += 1
            support["by_mouse"][mouse][observation["compartment"]] += 1
            engine_rows.append(
                {
                    "row_id": row_id,
                    "mouse_id": mouse,
                    "compartment": observation["compartment"],
                    "baseline_log_bits": transforms["baseline_log_bits"],
                    "movement_bits": numeric_bits["movement_amplitude"],
                    "local_bits": numeric_bits["local"],
                    "response_bits": transforms["response_bits"],
                }
            )
    support["overlap_mice"] = [
        mouse
        for mouse in mice
        if support["by_mouse"][mouse]["basal"] > 0
        and support["by_mouse"][mouse]["apical"] > 0
    ]
    return {
        "scope": "unqualified_operator_component",
        "recipe": "projected-binary64-log-then-exact-subtract-rn64-v1",
        "members": canonical_members,
        "mouse_order": mice,
        "rows": prepared,
        "engine_rows": engine_rows,
        "support": support,
    }
