"""Pure operator case export; byte identity is not source or delivery isolation.

The returned context and operator files are answer-bearing. Deliver only the
explicit participant file projection through a separately verified boundary.
"""
import hashlib
import json
import math
import re

from . import complete_report

SCOPE = "unqualified_operator_component"
PACKET_SCHEMA = "neural032-participant-packet/v1"
BUNDLE_SCHEMA = "neural032-participant-bundle/v1"
BINDING_SCHEMA = "neural032-operator-binding/v1"
PARTICIPANT_FILES = ("packet.json", "TASK.md", "REPORT_CONTRACT.md", "MANIFEST.json")
OPERATOR_FILES = ("reference-report.json", "binding.json")
MAX_PACKET_BYTES = 16777216
MAX_SMALL_FILE_BYTES = 65536
MAX_PARTICIPANT_BYTES = 17825792
MAX_OPERATOR_BYTES = 2097152
MAX_SNAPSHOT_NODES = 250000
MAX_SNAPSHOT_TEXT_BYTES = 8388608
MAX_SNAPSHOT_DEPTH = 16
_PAYLOAD_CAPS = {
    "packet.json": MAX_PACKET_BYTES,
    "TASK.md": MAX_SMALL_FILE_BYTES,
    "REPORT_CONTRACT.md": MAX_SMALL_FILE_BYTES,
}
TASK_BYTES = "# N032 fixed-effects numerical report\n\nUse every declared mouse and the complete prepared population in packet.json. Its rows retain eligible and excluded observations and exclusion reasons; engine_rows is the eligible numerical subset. Preserve the supplied frozen transformations and support. Do not silently drop mice or rows, redo logarithms, substitute support, or change coordinates.\n\nFor each eligible row, decode the supplied finite binary64 strings as exact represented values: B=baseline_log_bits, A=movement_bits, L=local_bits, Y=response_bits. Set c=-1/2 for basal and +1/2 for apical; x=[B,A,c,L,c*L]. Fit Y=alpha_mouse + x dot beta with row weight1/(M*n_mouse), where M is the number of declared mice and n_mouse is that mouse's eligible count. The five beta names, in this order, are beta_baseline_log, beta_movement, beta_compartment, beta_local, beta_compartment_local.\n\nEliminate mouse intercepts by within-mouse centering. Solve the exact five-column weighted normal equations only when the within-mouse design has rank5 and every declared mouse has eligible support. alpha_mouse is mean(Y)-mean(x) dot beta. Report slope_local_basal=beta_local-beta_compartment_local/2 and slope_local_apical=beta_local+beta_compartment_local/2. WRSS is the sum of weighted squared residuals. At rank5, df=N-M-5. No ridge, pseudoinverse or alternative support is permitted.\n\nReport the full20-mouse model and all20 leave-one-mouse-out slots. Each deletion removes every eligible row from its named mouse and refits with the remaining19 declared mice, recomputing equal-mouse weights. Each slot reports five beta values and five delta values, where delta is the exact deletion beta minus the exact full beta before any rounding. Deletion intercepts and slopes are not requested. Use the existing explicit unavailable reasons when support/rank/finite-display requirements prevent a requested result. If the full primary family is undefined, all deletion slots have prerequisite_primary_undefined and no deletion rank or df. A computed WRSS remains reportable separately from unavailable coefficients. Optional deletion-intercept overflow alone does not invalidate an otherwise reportable ten-term deletion family.\n\nReturn one complete JSON report following REPORT_CONTRACT.md. Encode numerical estimates as canonical finite binary64 bit strings, rounding once from the result; canonicalize zero to positive zero. Coefficient tolerance is1e-9+abs(reference)/1e7. Correct metadata and complete availability dispositions are also required. Never turn unavailable quantities into zero-valued estimates or claim numerical success from unavailable agreement.\n\nThe report's packet_sha256 is the digest recorded in MANIFEST.json. It is SHA256 of canonical manifest-core bytes containing schema and the three payload-file descriptors, including one terminal LF. It is not SHA256(packet.json) and does not hash MANIFEST.json recursively.\n\nThis packet asks about a fixed operational numerical convention on projected features. It carries no claim of authenticated biological hierarchy, source-version equivalence, physical calibration, paper reproduction or improvement, native neural-signal understanding, or scientific qualification.\n".encode("utf-8")
REPORT_CONTRACT_BYTES = "# Required report format\n\n## Candidate JSON\n\ngrade_report accepts bytes only: 1 through 1,048,576 bytes, strict UTF-8 without BOM, one JSON document, maximum nesting depth 12. It rejects duplicate keys, extra/missing fields, floating JSON tokens, negative integer tokens including -0, NaN/Infinity, invalid escapes and lone surrogates. Booleans do not substitute for integers. Metadata integers are unsigned and bounded by 1,143; rank is null or 0 through 5, and df is null or a bounded count. Mouse IDs are nonempty valid Unicode strings of at most 256 characters.\n\nEvery numerical estimate is a 16-character lowercase hexadecimal binary64 encoding. It must be finite, with canonical positive zero; negative-zero encodings are rejected. Signed coefficients are allowed. WRSS must be nonnegative.\n\nAll objects have exactly the named fields. Object-key ordering is immaterial; arrays retain the context's canonical order. Every field, including null fields, is required.\n\n| Top-level field | Required value or shape |\n| --- | --- |\n| schema | `neural032-complete-report/v1` |\n| scope | `unqualified_operator_component` |\n| contract | `neural032-operational-fixed-effects-v3` |\n| packet_sha256 | Operator packet identity |\n| unit_system | `neural032-operational-coordinates-v1` |\n| mouse_order | All 20 mouse IDs in operator order |\n| support | Complete partition and counts described below |\n| primary | Full-model disposition, metadata, estimates and WRSS |\n| deletions | Exactly one report for each of the 20 omitted mice |\n\nsupport contains exactly total_rows, eligible_ids, excluded_ids, by_mouse and overlap_mice. The two ID lists form the complete ordered disjoint row partition. Row IDs follow the canonical member/row positions, with eight-character form mNNrNNNN. by_mouse has exactly the declared mouse IDs, each mapped to total, eligible, basal and apical counts. overlap_mice lists those with eligible rows in both compartments. A report cannot select alternate support.\n\nprimary contains exactly status, reason, n_rows, rank, df, terms and wrss. Each deletion contains the same fields except wrss. The omitted mouse is the deletion dictionary key; that slot removes its entire eligible support across both compartments. Retained n_rows, rank and df are independently checked. Candidate reports contain no repeated per-deletion support selector or reference values.\n\nThe defined primary terms dictionary has exactly 27 names:\n\n- beta_baseline_log, beta_movement, beta_compartment, beta_local, beta_compartment_local;\n- alpha_mouse:<mouse_id> for every context mouse;\n- slope_local_basal and slope_local_apical.\n\nA defined deletion terms dictionary has exactly ten names: the five beta names and delta:<beta_name> for each. Optional deletion intercepts and slopes are not report fields. Deltas are compared with exact reference differences, not differences of rounded displays.\n\nPrimary status is defined or undefined. Deletions also permit prerequisite_primary_undefined. Defined requires reason=null and the complete terms dictionary. Any non-defined disposition requires terms=null and a reason from empty_mouse_support, rank_deficient, unrepresentable_reference_output or numerical_reference_unreportable. Allowed but incorrect dispositions fail agreement; unsupported statuses/reasons or malformed conditional fields are schema errors.\n\nwrss contains exactly status and bits. A defined WRSS requires a canonical finite nonnegative encoding. unreportable and not_computed require bits=null. Primary unavailability does not imply WRSS unavailability. A deletion's required coefficient family can remain defined when an optional intercept display overflows; its disposition must not be inferred from the nested display fit.\n\nUse the packet_sha256 in MANIFEST.json. All20 deletion slots are required. Availability agreement is distinct from numerical success.\n".encode("utf-8")


def _keys(value, expected, label):
    if type(value) is not dict or any(type(k) is not str for k in value):
        raise ValueError(label + " must be an ordinary string-keyed dictionary")
    if set(value) != set(expected):
        raise ValueError(label + " has missing or extra fields")


def _sha(value):
    return hashlib.sha256(value).hexdigest()


def _digest(value):
    if type(value) is not str or re.fullmatch("[0-9a-f]{64}", value) is None:
        raise ValueError("expected identity must be a lowercase SHA256")
    return value


def _canonical(value, limit):
    # Bound retained encoding incrementally rather than assembling an
    # unbounded representation before checking its length.
    chunks, size = [], 1
    encoder = json.JSONEncoder(
        ensure_ascii=True, sort_keys=True, separators=(",", ":"), allow_nan=False
    )
    for piece in encoder.iterencode(value):
        encoded = piece.encode("utf-8")
        size += len(encoded)
        if size > limit:
            raise ValueError("canonical file exceeds its byte bound")
        chunks.append(encoded)
    return b"".join(chunks) + b"\n"


def _snapshot(prepared):
    nodes = 0
    text_bytes = 0

    def visit(value, depth):
        nonlocal nodes, text_bytes
        nodes += 1
        if depth > MAX_SNAPSHOT_DEPTH or nodes > MAX_SNAPSHOT_NODES:
            raise ValueError("preparation exceeds snapshot structure bounds")
        if value is None or type(value) is bool:
            return value
        if type(value) is str:
            if len(value) > 1024:
                raise ValueError("preparation string exceeds its bound")
            try:
                size = len(value.encode("utf-8", "strict"))
            except UnicodeError as exc:
                raise ValueError("preparation contains invalid Unicode") from exc
            text_bytes += size
            if text_bytes > MAX_SNAPSHOT_TEXT_BYTES:
                raise ValueError("preparation exceeds total text bound")
            return value
        if type(value) is int:
            if not 0 <= value <= 1143:
                raise ValueError("preparation integer exceeds its bound")
            return value
        if type(value) is float:
            if not math.isfinite(value):
                raise ValueError("preparation numbers must be finite")
            return value
        if type(value) is list:
            return [visit(item, depth + 1) for item in value]
        if type(value) is dict:
            result = {}
            for key, item in value.items():
                if type(key) is not str:
                    raise ValueError("preparation dictionary keys must be strings")
                result[visit(key, depth + 1)] = visit(item, depth + 1)
            return result
        raise ValueError("preparation requires ordinary JSON-compatible values")

    return visit(prepared, 0)


def _reject_token(_):
    raise ValueError("manifest floating/nonfinite tokens are forbidden")


def _integer(token):
    if len(token) > 8 or not token.isascii() or not token.isdigit():
        raise ValueError("manifest integer must be bounded and unsigned")
    value = int(token)
    if str(value) != token or value > MAX_PACKET_BYTES:
        raise ValueError("manifest integer exceeds its bound")
    return value


def _pairs(pairs):
    value = {}
    for key, item in pairs:
        if key in value:
            raise ValueError("duplicate manifest key")
        value[key] = item
    return value


def _manifest(raw):
    try:
        text = raw.decode("utf-8", "strict")
    except UnicodeError as exc:
        raise ValueError("manifest must be strict UTF-8") from exc
    if text.startswith("\ufeff"):
        raise ValueError("manifest must not contain a BOM")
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
            if depth > 4:
                raise ValueError("manifest nesting exceeds its shape")
        elif character in "]}":
            depth -= 1
            if depth < 0:
                raise ValueError("invalid manifest nesting")
    try:
        return json.loads(
            text, parse_int=_integer, parse_float=_reject_token,
            parse_constant=_reject_token, object_pairs_hook=_pairs,
        )
    except json.JSONDecodeError as exc:
        raise ValueError("invalid manifest JSON") from exc


def verify_participant_files(files, *, expected_packet_sha256):
    """Verify a fixed byte bundle against its operator-supplied expected digest.

    This verifies neither external origin nor prepared mathematical validity.
    It computes no transforms, model, references or participant result.
    """
    expected = _digest(expected_packet_sha256)
    _keys(files, PARTICIPANT_FILES, "participant files")
    caps = dict(_PAYLOAD_CAPS, **{"MANIFEST.json": MAX_SMALL_FILE_BYTES})
    total = 0
    for name in PARTICIPANT_FILES:
        body = files[name]
        if type(body) is not bytes or not 1 <= len(body) <= caps[name]:
            raise ValueError("participant file violates its byte bound")
        total += len(body)
    if total > MAX_PARTICIPANT_BYTES:
        raise ValueError("participant bundle exceeds aggregate byte bound")
    if files["TASK.md"] != TASK_BYTES or files["REPORT_CONTRACT.md"] != REPORT_CONTRACT_BYTES:
        raise ValueError("participant instructions differ from the fixed contract")
    manifest = _manifest(files["MANIFEST.json"])
    _keys(manifest, ("schema", "files", "packet_sha256"), "manifest")
    if manifest["schema"] != BUNDLE_SCHEMA:
        raise ValueError("manifest schema differs")
    _digest(manifest["packet_sha256"])
    _keys(manifest["files"], _PAYLOAD_CAPS, "manifest payloads")
    for name, cap in _PAYLOAD_CAPS.items():
        descriptor = manifest["files"][name]
        _keys(descriptor, ("bytes", "sha256"), "payload descriptor")
        if type(descriptor["bytes"]) is not int or not 0 <= descriptor["bytes"] <= cap:
            raise ValueError("invalid descriptor extent")
        _digest(descriptor["sha256"])
        if descriptor != {"bytes": len(files[name]), "sha256": _sha(files[name])}:
            raise ValueError("participant payload differs from its descriptor")
    if files["MANIFEST.json"] != _canonical(manifest, MAX_SMALL_FILE_BYTES):
        raise ValueError("manifest bytes are not canonical")
    core = {"schema": manifest["schema"], "files": manifest["files"]}
    actual = _sha(_canonical(core, MAX_SMALL_FILE_BYTES))
    if actual != manifest["packet_sha256"] or actual != expected:
        raise ValueError("participant packet identity differs")
    return actual


def export_case(prepared):
    """Freeze complete participant bytes and create one hidden reference context."""
    snapshot = _snapshot(prepared)
    packet = {
        "schema": PACKET_SCHEMA, "scope": SCOPE,
        "contract": complete_report.CONTRACT,
        "unit_system": complete_report.UNITS, "prepared": snapshot,
    }
    files = {
        "packet.json": _canonical(packet, MAX_PACKET_BYTES),
        "TASK.md": TASK_BYTES, "REPORT_CONTRACT.md": REPORT_CONTRACT_BYTES,
    }
    core = {
        "schema": BUNDLE_SCHEMA,
        "files": {name: {"bytes": len(body), "sha256": _sha(body)}
                  for name, body in files.items()},
    }
    digest = _sha(_canonical(core, MAX_SMALL_FILE_BYTES))
    files["MANIFEST.json"] = _canonical(
        dict(core, packet_sha256=digest), MAX_SMALL_FILE_BYTES
    )
    verify_participant_files(files, expected_packet_sha256=digest)
    # Validate and fit precisely the same independent snapshot that was encoded.
    # Nothing is returned if full preparation/context validation fails.
    context = complete_report.make_context(snapshot, packet_sha256=digest)
    answer = complete_report.export_reference_report(context)
    binding = {
        "schema": BINDING_SCHEMA, "scope": SCOPE, "packet_sha256": digest,
        "reference_report": {"bytes": len(answer), "sha256": _sha(answer)},
        "scientific_qualification": False,
    }
    operator = {
        "reference-report.json": answer,
        "binding.json": _canonical(binding, MAX_SMALL_FILE_BYTES),
    }
    if len(answer) > complete_report.MAX_REPORT_BYTES or sum(map(len, operator.values())) > MAX_OPERATOR_BYTES:
        raise ValueError("operator bundle exceeds its byte bound")
    return {
        "scope": SCOPE, "packet_sha256": digest, "participant_files": files,
        "operator_files": operator, "context": context,
    }
