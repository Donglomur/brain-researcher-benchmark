"""Source-bound, three-family NEURAL-043 packet admission; no runtime activation.

The aggregate bundle and private packets remain in operator custody. Only
participant_case() returns one case/family projection. A manifest records joins
in supplied construction inputs, not authentic data,
physical grid equivalence, provider isolation, or scientific qualification.
"""
from __future__ import annotations

import copy
import hashlib
import hmac
import json
import math
import sys
import types
from dataclasses import dataclass
from pathlib import Path

SOURCE_COMMIT = "eca901b0a33140fd01b53017c5b038533ef546ed"
FAMILIES = ("history_time", "neural", "neural_history_time")
SOURCE_PINS = {
    "alm/__init__.py": (83, "736dab1ccf4032d1b08ea5ee1d8d5fe13a9a3aecaf24e63546564734407464a3"),
    "alm/contracts.py": (3578, "168858c7ce4e42e163b6378cfa7bb6b5db7ee1c88c1273ebf7f8ccee64525b45"),
    "alm/splits.py": (2685, "0ed8a4cdb96b278e830f3505d9130988b5668a1936fc3ebf95c9fb069cc885f8"),
    "alm/prediction.py": (3220, "2c5ebeedf1d9aa34d1e903f5cadb249250baea5d490686eda607ca01568ac74e"),
    "alm/packets.py": (3309, "22e907ccda941622525e8f79cbefda6eeccf37c41612ec829d9aa87fb158f70e"),
    "direction_scorer.py": (14684, "366c064e5d2018c37f64fff5af0e736c38e556d2301f04b1c33fb5157241aed0"),
}
PACKET_FIELDS = {"task", "case_id", "claim", "classes", "feature_kind",
                 "training_features", "training_labels", "query_features", "ids"}


class AdmissionError(ValueError):
    """The supplied source, fold, or matched packet set is not admissible."""


def _need(condition, message):
    if not condition:
        raise AdmissionError(message)


def _encoded(value):
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"),
                          allow_nan=False).encode()
    except (TypeError, ValueError, OverflowError) as error:
        raise AdmissionError("noncanonical metadata") from error


def _pin(value):
    raw = _encoded(value)
    return {"bytes": len(raw), "sha256": hashlib.sha256(raw).hexdigest()}


def _commit(key, domain, value):
    return hmac.new(key, _encoded([domain, value]), hashlib.sha256).hexdigest()


def _fields(value, fields, message):
    _need(type(value) is dict and set(value) == set(fields), message)


def _text(value, message):
    _need(type(value) is str and bool(value), message)
    return value


def _texts(values, message):
    _need(type(values) is list and bool(values), message)
    _need(all(type(v) is str and v for v in values), message)
    _need(len(set(values)) == len(values), message)
    return values


def _source_manifest():
    return {name: {"bytes": n, "sha256": sha}
            for name, (n, sha) in SOURCE_PINS.items()}


@dataclass(frozen=True)
class OriginalSources:
    """Captured, pinned source functions; not an external authority issuer."""
    packets: types.ModuleType
    prediction: types.ModuleType
    splits: types.ModuleType
    contracts: types.ModuleType
    scorer: types.ModuleType
    captured_read_bytes: int


def load_original_sources(root):
    """Capture the finite six-file closure, then execute those exact bytes.

    NumPy and the optional SciPy t-distribution are existing external runtime
    dependencies. This function does not install them or run an analysis.
    """
    root = Path(root)
    bodies = {}
    for name, (size, sha) in SOURCE_PINS.items():
        with (root / name).open("rb") as stream:
            raw = stream.read(size + 1)
        _need(len(raw) == size and hashlib.sha256(raw).hexdigest() == sha,
              "original source pin mismatch: " + name)
        bodies[name] = raw
    # Every original relative import resolves to the already captured package.
    # Unique names avoid replacing a caller's alm modules. No path is reread by
    # the interpreter, and a later source-file change cannot change this binding.
    prefix = "_n043_matched_" + hashlib.sha256(b"".join(bodies.values())).hexdigest()
    names = []
    modules = {}
    try:
        for name in SOURCE_PINS:
            suffix = ("alm" if name == "alm/__init__.py"
                      else name[:-3].replace("/", "."))
            qualified = prefix + "." + suffix
            if prefix not in sys.modules:
                parent = types.ModuleType(prefix)
                parent.__path__ = []
                sys.modules[prefix] = parent
                names.append(prefix)
            module = types.ModuleType(qualified)
            module.__file__ = "<pinned:" + name + ">"
            module.__package__ = qualified if name.endswith("__init__.py") else qualified.rpartition(".")[0]
            if name.endswith("__init__.py"):
                module.__path__ = []
            sys.modules[qualified] = module
            names.append(qualified)
            exec(compile(bodies[name], module.__file__, "exec", dont_inherit=True), module.__dict__)
            modules[name] = module
    except BaseException:
        for name in reversed(names):
            sys.modules.pop(name, None)
        raise
    return OriginalSources(modules["alm/packets.py"], modules["alm/prediction.py"],
                           modules["alm/splits.py"], modules["alm/contracts.py"],
                           modules["direction_scorer.py"], sum(map(len, bodies.values())))


def _identity(row):
    return tuple(_text(row.get(k), "missing source trial identity")
                 for k in ("mouse", "session", "trial_id"))


def _fold_inputs(rows, fold, sources):
    """Validate existing row joins before delegating numerical construction."""
    train, query = fold["train"], fold["test"]
    _need(type(train) is list and type(query) is list, "fold indices must be lists")
    _need(all(type(i) is int and 0 <= i < len(rows) for i in train + query),
          "fold index outside construction")
    _need(len(set(train)) == len(train) and len(set(query)) == len(query),
          "repeated fold index")
    train_ids, query_ids = [_identity(rows[i]) for i in train], [_identity(rows[i]) for i in query]
    _need(not set(train_ids) & set(query_ids), "training/query source identity overlap")
    selected = [rows[i] for i in train + query]
    if not selected:
        return
    layout = _text(selected[0].get("layout"), "missing declared grid identity")
    classes = _texts(selected[0].get("classes"), "invalid native class axis")
    _need(len(classes) in (16, 25), "retain all 16 or 25 native directions")
    axes = _encoded(selected[0].get("features"))
    _need(type(selected[0].get("features")) is list and bool(selected[0]["features"]),
          "missing feature axis")
    _need(len({_encoded(x) for x in selected[0]["features"]}) == len(selected[0]["features"]),
          "duplicate feature axis")
    for row in selected:
        _need(row.get("layout") == layout, "declared grid differs within fold")
        _need(row.get("classes") == classes, "class identity/order differs within fold")
        _need(_encoded(row.get("features")) == axes, "feature axis differs within fold")
        _need(row.get("y") in classes, "target outside native class space")
        _need(len(row["x"]) == len(row["features"]), "neural feature width differs from axis")
    # Empty/unsupported-class folds are dispositions, as in original source.
    sources.splits.validate_fold(rows, fold)


def construct_matched_packets(construction, private_key, *, sources):
    """Return (operator_bundle, private_packets) for one complete original track.

    Both return values stay in evaluator custody: another fold's training labels
    can identify this fold's query labels. Freeze an independent copy of the
    manifest before exposure. Use participant_case() for a single case/family;
    never expose the aggregate bundle or its full manifest to an actor.
    """
    _need(type(sources) is OriginalSources, "explicit pinned source binding required")
    _need(type(private_key) is bytes and len(private_key) >= 32, "private identifier key missing")
    _need(type(construction) is dict, "construction must be a mapping")
    rows, folds, track = construction.get("rows"), construction.get("folds"), construction.get("track")
    _need(type(rows) is list and bool(rows) and all(type(r) is dict for r in rows), "complete construction rows required")
    _need(type(folds) is list and bool(folds), "complete fold roster required")
    identities = [_identity(row) for row in rows]
    _need(len(set(identities)) == len(identities), "duplicate source trial identity")
    _need(track in ("held_block", "held_mouse"), "original split track required")
    # This also preserves adjacent-block embargo and separate layout/mouse folds.
    original_folds = list(sources.splits.prediction_folds(rows, track))
    _need(folds == original_folds, "construction is not the complete original fold roster")
    packets = {family: [] for family in FAMILIES}
    private_packets, receipts, dispositions = [], [], []
    for fold in folds:
        case_id = sources.packets._opaque(private_key, fold["id"])
        try:
            _fold_inputs(rows, fold, sources)
        except sources.contracts.Refusal as error:
            # The original routine emits fixed diagnostic reasons without row
            # identities. Do not convert new source-join failures to exclusions.
            dispositions.append({"case_id": case_id, "status": "not_estimable",
                                 "reason": str(error), "families": list(FAMILIES)})
            continue
        per_case, private = {}, None
        for family in FAMILIES:
            public, current_private = sources.packets.prediction_packet(rows, fold, family, private_key)
            _fields(public, PACKET_FIELDS, "original public packet fields changed")
            _need(private is None or current_private == private, "family private target/source join differs")
            private = current_private
            per_case[family] = public
            packets[family].append(public)
        train = [rows[i] for i in fold["train"]]
        query = [rows[i] for i in fold["test"]]
        training_ids = [sources.packets._opaque(private_key, list(_identity(row))) for row in train]
        query_ids = [sources.packets._opaque(private_key, list(_identity(row))) for row in query]
        receipt = {"case_id": case_id, "claim": fold["claim"],
                   "training_ids": training_ids, "query_ids": query_ids,
                   "classes": list(query[0]["classes"]),
                   "declared_grid_commitment": _commit(private_key, "declared_grid", query[0]["layout"]),
                   "feature_axis_commitment": _commit(private_key, "neural_feature_axis", query[0]["features"]),
                   "training_targets_commitment": _commit(private_key, "training_targets", [row["y"] for row in train]),
                   "public_packets": {family: _pin(per_case[family]) for family in FAMILIES}}
        receipts.append(receipt)
        private_packets.append(private)
        dispositions.append({"case_id": case_id, "status": "admitted", "families": list(FAMILIES)})
    manifest = {"schema": "n043_matched_admission_v1", "source_commit": SOURCE_COMMIT,
                "source_pins": _source_manifest(), "task": "NEURAL-043", "track": track,
                "families": list(FAMILIES), "cases": receipts, "fold_dispositions": dispositions,
                "declared_grid_only": True, "authentic_source_verified": False,
                "provider_verified": False, "scientific_qualification": False,
                "programme_activated": False, "canonical_task_count": 1}
    bundle = {"packets": packets, "manifest": manifest}
    validate_matched_packets(bundle, expected_manifest=copy.deepcopy(manifest))
    return bundle, private_packets


def _matrix(value, rows, width=None):
    _need(type(value) is list and len(value) == rows, "feature matrix row mismatch")
    for row in value:
        _need(type(row) is list and bool(row), "empty or invalid feature vector")
        if width is None:
            width = len(row)
        _need(len(row) == width and all(type(v) in (int, float) and math.isfinite(v) for v in row),
              "nonfinite or inconsistent feature matrix")
    return width


def validate_matched_packets(bundle, *, expected_manifest):
    """Check the operator-held bundle against an independently frozen manifest.

    No source truth or held targets are read. Passing a self-authored manifest
    proves nothing about provenance; the host must retain the original one.
    """
    _fields(bundle, ("packets", "manifest"), "closed matched public bundle required")
    _need(type(expected_manifest) is dict and bundle["manifest"] == expected_manifest,
          "independently frozen admission manifest mismatch")
    manifest = expected_manifest
    _need(manifest.get("schema") == "n043_matched_admission_v1" and manifest.get("task") == "NEURAL-043",
          "wrong admission schema/task")
    _need(manifest.get("source_commit") == SOURCE_COMMIT and manifest.get("source_pins") == _source_manifest(),
          "source pin drift")
    _need(manifest.get("families") == list(FAMILIES), "full matched family roster required")
    _need(manifest.get("declared_grid_only") is True and
          all(manifest.get(k) is False for k in ("authentic_source_verified", "provider_verified",
              "scientific_qualification", "programme_activated")), "admission cannot grant scientific authority")
    _fields(bundle["packets"], FAMILIES, "full matched family roster required")
    cases, dispositions = manifest.get("cases"), manifest.get("fold_dispositions")
    _need(type(cases) is list and type(dispositions) is list and bool(dispositions), "complete fold dispositions required")
    case_ids = [r["case_id"] for r in cases]
    fold_ids = [r["case_id"] for r in dispositions]
    _need(len(set(case_ids)) == len(case_ids) and len(set(fold_ids)) == len(fold_ids), "duplicate case/fold identity")
    _need([r["case_id"] for r in dispositions if r["status"] == "admitted"] == case_ids,
          "admitted fold/case inverse mismatch")
    _need(all(r["status"] in ("admitted", "not_estimable") and r["families"] == list(FAMILIES)
              for r in dispositions), "shared fold disposition required")
    for family in FAMILIES:
        family_packets = bundle["packets"][family]
        _need(type(family_packets) is list and len(family_packets) == len(cases), "family case roster mismatch")
        _need([p.get("case_id") for p in family_packets] == case_ids, "family case order mismatch")
    for index, receipt in enumerate(cases):
        first = bundle["packets"][FAMILIES[0]][index]
        _texts(receipt["training_ids"], "invalid training IDs")
        _texts(receipt["query_ids"], "invalid query IDs")
        _need(not set(receipt["training_ids"]) & set(receipt["query_ids"]), "public training/query identity overlap")
        for family in FAMILIES:
            packet = bundle["packets"][family][index]
            _fields(packet, PACKET_FIELDS, "closed original public packet required")
            _need(packet["task"] == "NEURAL-043" and packet["feature_kind"] == family,
                  "packet task/feature family mismatch")
            _need(packet["case_id"] == receipt["case_id"] and packet["claim"] == receipt["claim"] and
                  packet["classes"] == receipt["classes"] and packet["ids"] == receipt["query_ids"],
                  "family query/class/split identity drift")
            _need(len(packet["classes"]) in (16, 25), "full native class space required")
            _need(packet["training_labels"] == first["training_labels"] and
                  len(packet["training_labels"]) == len(receipt["training_ids"]), "family training target/order drift")
            width = _matrix(packet["training_features"], len(receipt["training_ids"]))
            _matrix(packet["query_features"], len(receipt["query_ids"]), width)
            _need(_pin(packet) == receipt["public_packets"][family], "family packet pin drift")
    return {"task": "NEURAL-043", "source_commit": SOURCE_COMMIT,
            "admitted_cases": len(cases), "fold_dispositions": len(dispositions),
            "families": list(FAMILIES), "declared_grid_only": True,
            "authentic_source_verified": False, "targets_checked": False,
            "provider_verified": False, "scientific_qualification": False,
            "programme_activated": False, "canonical_task_count": 1}


def participant_case(bundle, case_id, feature_kind, *, expected_manifest, max_output_bytes):
    """Return one detached, byte-bounded case AND feature-family projection.

    The operator owns the aggregate and chooses the case/family. Never pass the
    aggregate to an actor: labels legitimately used for another fold's training
    are this fold's held targets. No Python return value establishes process,
    provider or cross-case state isolation; those remain external host gates.
    """
    _need(type(max_output_bytes) is int and max_output_bytes > 0, "explicit positive output byte cap required")
    _need(feature_kind in FAMILIES, "explicit allowed feature family required")
    validate_matched_packets(bundle, expected_manifest=expected_manifest)
    _text(case_id, "explicit admitted case identity required")
    cases = expected_manifest["cases"]
    positions = [i for i, receipt in enumerate(cases) if receipt["case_id"] == case_id]
    _need(len(positions) == 1, "case is not in complete admitted roster")
    index = positions[0]
    receipt = cases[index]
    allowed = {key: copy.deepcopy(receipt[key]) for key in (
        "case_id", "claim", "training_ids", "query_ids", "classes",
        "declared_grid_commitment", "feature_axis_commitment", "training_targets_commitment")}
    allowed["public_packet"] = copy.deepcopy(receipt["public_packets"][feature_kind])
    projection = {"schema": "n043_participant_case_v1", "task": "NEURAL-043",
                  "case_id": case_id, "feature_kind": feature_kind,
                  "packet": copy.deepcopy(bundle["packets"][feature_kind][index]),
                  "admission": allowed, "source_commit": SOURCE_COMMIT,
                  "declared_grid_only": True, "cross_case_state_permitted": False,
                  "provider_verified": False, "scientific_qualification": False}
    _need(len(_encoded(projection)) <= max_output_bytes, "case projection exceeds output byte cap")
    return projection
