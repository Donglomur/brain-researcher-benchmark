"""Operator-side FUS matched collection; no tool execution or host isolation.

Only bounded request bytes belong on a participant transport. Never expose this
object, its trusted loader, evidence file or private intake to a participant.
"""
import base64
import hashlib
import json
import os
from pathlib import Path
import stat
import time
import types

DEPENDENCIES = {
    "fullfield-delivery-v1/delivery.py": (16104, "35cd0e005a2fdb26bb62935905f27627e4892bd2be40e414570d8e10969ef234"),
    "fullfield-preparation/scorer.py": (14874, "11d1b2a330d5c32c6c2ea93c5c54de5d58c9d4d31008ccafd235afa3a732ad50"),
    "fullfield-preparation/roster.py": (2755, "0f1ac943d56edc5305be4ba74f5d27c8cfa626e555092b7a51a1f6f2641dd4c9"),
}
ARMS = ("native_A", "tools_C")
LIMITS = ("requests_per_query", "requests_total", "request_bytes", "tool_result_bytes",
          "tool_output_bytes_total", "final_response_bytes", "capture_bytes",
          "query_elapsed_ns", "call_elapsed_ns", "arm_elapsed_ns", "call_compute_units",
          "query_compute_units", "arm_compute_units")
CONSTRUCTION = ("packet_bytes", "total_packet_bytes", "query_packets", "deliveries")
HOLDS = ("native_source_authenticated", "full_resolution_delivery_qualified",
         "protected_evaluation_established", "provider_qualified", "mode_isolation_qualified",
         "physical_resource_enforcement_qualified", "scientifically_qualified")
STRICT_ACCESS = {"inputs": "current_packet_only", "network": False, "filesystem": False,
                 "private_inputs": False, "learned_weights": False, "cross_query_state": False}


class AdmissionError(ValueError):
    pass


class CollectionHeld(RuntimeError):
    """Infrastructure/input/evidence failure; no complete export is available."""


def need(ok, message):
    if not ok:
        raise AdmissionError(message)


def fields(value, keys):
    need(type(value) is dict and set(value) == set(keys), "exact fields required")


def wire(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode("ascii")


def digest(body):
    return hashlib.sha256(body).hexdigest()


def strict(body):
    def pairs(items):
        result = {}
        for key, value in items:
            need(key not in result, "duplicate JSON key")
            result[key] = value
        return result
    def constant(_):
        raise AdmissionError("nonfinite JSON constant")
    need(type(body) is bytes, "exact response bytes required")
    return json.loads(body, object_pairs_hook=pairs, parse_constant=constant)


def capture_source(root):
    """Pin the complete closure before executing any dependency source bytes."""
    bodies = {}
    root = Path(root)
    for relative, (size, sha) in DEPENDENCIES.items():
        path = root / relative
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        try:
            before = os.fstat(fd)
            need(stat.S_ISREG(before.st_mode) and before.st_nlink == 1 and before.st_size == size,
                 "ordinary exact-size dependency required")
            with os.fdopen(fd, "rb", closefd=False) as stream:
                body = stream.read(size + 1)
            after = os.fstat(fd)
            need((before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
                 (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns, after.st_ctime_ns),
                 "dependency changed during capture")
            need(len(body) == size and digest(body) == sha, "dependency source identity")
            bodies[relative] = body
        finally:
            os.close(fd)
    module = types.ModuleType("_fus_matched_delivery")
    module.__file__ = str(root / "fullfield-delivery-v1/delivery.py")
    exec(compile(bodies["fullfield-delivery-v1/delivery.py"], module.__file__, "exec"), module.__dict__)
    # delivery's existing loader pins/captures scorer+roster before executing them.
    return module, module._scorer()


def population_requirements(roster, eligible_counts):
    """Complete admitted-count arithmetic; never manufactures packets/eligibility."""
    expected = {row[0]: row[3] for row in roster}
    fields(eligible_counts, expected)
    queries = 0
    for rid, declared in expected.items():
        n = eligible_counts[rid]
        need(type(n) is int and (n == 0 if declared == 0 else 16 <= n <= declared),
             "complete eligible-count bounds")
        if declared:
            queries += n - 8
    return {"records": len(expected), "declared_slots": sum(expected.values()),
            "positive_folds": sum(n > 0 for n in expected.values()),
            "query_packets": queries, "deliveries": 2 * queries}


def _schema(schema):
    need(type(schema) is dict and len(schema) <= 32, "bounded scalar field schema required")
    need(all(type(k) is str and k and len(k) <= 64 and
             v in ("string", "integer", "number", "boolean") for k, v in schema.items()),
         "explicit scalar schema types required")


def _value(value, schema):
    fields(value, schema)
    for key, kind in schema.items():
        item = value[key]
        need((kind == "string" and type(item) is str) or
             (kind == "boolean" and type(item) is bool) or
             (kind == "integer" and type(item) is int) or
             (kind == "number" and type(item) in (int, float)), "tool field type")
    wire(value)  # Reject nonfinite/unsupported values without coercion.


class Panel:
    """All 48 folds, A/C same packets, complete durable first-final collection.

    policy limits are declared operator operands, not measured scientific needs.
    Tool dispatch/result APIs record a trusted runner; they do not launch it.
    """

    def __init__(self, intake, receipts, policy, manifest, *, packet_loader,
                 evidence_path, source_root=None):
        self._held = False
        self._closed = False
        self._active = None
        self._index = 0
        self._fd = None
        self._exports = None
        self._D, self._S = capture_source(source_root or Path(__file__).resolve().parent.parent)
        self._policy, self._manifest = strict(wire(policy)), strict(wire(manifest))
        fields(self._policy, ("schema", "construction", "limits", "arms", "compute_unit"))
        need(self._policy["schema"] == "fus_matched_collection_policy_v1", "policy schema")
        fields(self._policy["construction"], CONSTRUCTION)
        fields(self._policy["limits"], LIMITS)
        for value in (*self._policy["construction"].values(), *self._policy["limits"].values()):
            need(type(value) is int and value > 0, "explicit positive finite integer budget required")
        self._limits = self._policy["limits"]
        fields(self._policy["arms"], ARMS)
        common = digest(wire(self._policy["construction"]))
        for arm, budget in self._policy["arms"].items():
            fields(budget, ("construction_sha256", "tool_calls_per_query", "tool_calls_total"))
            need(budget["construction_sha256"] == common, "identical construction budgets required")
            need(all(type(budget[k]) is int and budget[k] >= 0 for k in
                     ("tool_calls_per_query", "tool_calls_total")), "finite tool-call budget")
            need((budget["tool_calls_per_query"] == budget["tool_calls_total"] == 0) if arm == "native_A"
                 else 0 < budget["tool_calls_per_query"] <= budget["tool_calls_total"], "arm tool budget")
        fields(self._manifest, ("schema", "tools", "compute_unit", "runner_sha256"))
        unit = self._policy["compute_unit"]
        need(type(unit) is str and 0 < len(unit) <= 64 and all(c.isascii() and (c.isalnum() or c == "_") for c in unit)
             and self._manifest["compute_unit"] == unit and self._S.pin(self._manifest["runner_sha256"]),
             "one named compute unit and pinned declared runner required")
        need(self._manifest["schema"] == "fus_permitted_tools_v1" and
             type(self._manifest["tools"]) is list and self._manifest["tools"], "explicit tool manifest")
        self._tools = {}
        for tool in self._manifest["tools"]:
            fields(tool, ("id", "implementation_sha256", "arguments_schema", "result_schema", "access"))
            need(type(tool["id"]) is str and 0 < len(tool["id"]) <= 64 and
                 tool["id"] not in self._tools and self._S.pin(tool["implementation_sha256"]), "unique pinned tool")
            _schema(tool["arguments_schema"])
            _schema(tool["result_schema"])
            need(tool["access"] == STRICT_ACCESS and type(tool["access"]) is dict and
                 all(type(tool["access"][k]) is type(v) for k, v in STRICT_ACCESS.items()),
                 "explicit strict current-packet access declaration required")
            need(all(t != "string" for t in tool["arguments_schema"].values()),
                 "strict tool arguments are numeric/boolean selectors, not path/URL/code strings")
            self._tools[tool["id"]] = tool
        need(callable(packet_loader), "trusted packet loader required")
        self._loader = packet_loader
        # Freeze the entire private source census before callbacks. It is never exposed.
        captured = strict(wire(intake))
        partitions = self._S.validate_intake(captured)
        self._intake_sha = digest(wire(captured))
        positive = [p for p in partitions if p[0]["declared_trials"]]
        fields(receipts, (p[0]["record_id"] for p in positive))
        self._receipts = strict(wire(receipts))
        self._slots = []
        folds = set()
        receipt_keys = ("schema", "status", "fold_key", "held_record_id", "roster_records",
                        "positive_records", "declared_source_trials", "calibration_maps", "query_packets",
                        "maps_per_packet", "total_packet_bytes", "packets", "input_receipt_sha256",
                        "intake_sha256", "native_source_authenticated", "full_resolution_delivery_qualified",
                        "protected_evaluation_established", "scientifically_qualified",
                        "publication_requires_success_and_operator_commit")
        total = 0
        for meta, record, queries, _, _ in positive:
            receipt = self._receipts[meta["record_id"]]
            fields(receipt, receipt_keys)
            need(receipt["schema"] == "fus_nine_map_delivery_receipt_v1" and
                 receipt["status"] == "source_component_completed" and
                 receipt["held_record_id"] == meta["record_id"] and
                 receipt["intake_sha256"] == self._intake_sha and
                 self._S.pin(receipt["input_receipt_sha256"]) and
                 receipt["publication_requires_success_and_operator_commit"] is True, "complete receipt binding")
            need(type(receipt["fold_key"]) is str and self._D._FOLD.fullmatch(receipt["fold_key"]) and
                 receipt["fold_key"] not in folds, "unique opaque fold")
            folds.add(receipt["fold_key"])
            for key, expected in (("roster_records", 49), ("positive_records", 48),
                                  ("declared_source_trials", 20622), ("calibration_maps", 8),
                                  ("query_packets", len(queries)), ("maps_per_packet", 9)):
                need(type(receipt[key]) is int and receipt[key] == expected, "complete receipt counts")
            need(all(receipt[k] is False for k in self._D._HOLDS), "qualification flags must remain false")
            query_ids = [q["query_id"] for q in queries]
            support = sorted((q for q in record["trials"] if q["disposition"] == "eligible" and
                              q["query_id"] not in set(query_ids)), key=lambda q: q["direction"])
            need(type(receipt["packets"]) is list and len(receipt["packets"]) == len(queries), "all packets required")
            subtotal = 0
            for qid, packet in zip(query_ids, receipt["packets"]):
                fields(packet, ("query_id", "bytes", "sha256"))
                need(packet["query_id"] == qid and type(packet["bytes"]) is int and
                     0 < packet["bytes"] <= self._policy["construction"]["packet_bytes"] and
                     self._S.pin(packet["sha256"]), "ordered bounded packet identity")
                subtotal += packet["bytes"]
                self._slots.append((receipt["fold_key"], qid, tuple(q["query_id"] for q in support),
                                    packet["bytes"], packet["sha256"]))
            need(type(receipt["total_packet_bytes"]) is int and receipt["total_packet_bytes"] == subtotal,
                 "complete packet-byte count")
            total += subtotal
        construction = self._policy["construction"]
        need(total <= construction["total_packet_bytes"] and len(self._slots) <= construction["query_packets"] and
             2 * len(self._slots) <= construction["deliveries"], "complete panel construction budget")
        self._policy_sha = digest(wire(self._policy))
        self._manifest_sha = digest(wire(self._manifest))
        self._panel_sha = digest(wire({"intake": self._intake_sha, "receipts": self._receipts,
                                      "policy": self._policy_sha, "manifest": self._manifest_sha}))
        self._stats = {a: {"tool_calls": 0, "elapsed_ns": 0, "compute_units": 0,
                           "final": 0, "failed": 0} for a in ARMS}
        self._predictions = {a: [] for a in ARMS}
        self._requests = self._tool_bytes = self._capture_bytes = self._events = 0
        self._head = "0" * 64
        self._hash = hashlib.sha256()
        self._packet = None
        self._support_pin = {}
        self._path = Path(evidence_path)
        self._fd = os.open(self._path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
        self._file_identity = self._identity(os.fstat(self._fd))
        try:
            self._event("panel", {"panel_sha256": self._panel_sha, "intake_sha256": self._intake_sha,
                "policy": self._policy, "tools": self._manifest, "records": 49, "positive_folds": 48,
                "declared_slots": 20622, "queries_per_arm": len(self._slots), "zero_record_retained": True,
                **{k: False for k in HOLDS}})
        except Exception:
            self.close()
            raise

    @staticmethod
    def _identity(st):
        return st.st_dev, st.st_ino

    def _hold(self, reason):
        self._held = True
        raise CollectionHeld(reason)

    def _event(self, kind, detail):
        if self._held or self._closed:
            raise CollectionHeld("collection unavailable")
        record = {"seq": self._events, "previous_sha256": self._head, "kind": kind,
                  "panel_sha256": self._panel_sha, "detail": detail}
        body = wire(record) + b"\n"
        if self._capture_bytes + len(body) > self._limits["capture_bytes"]:
            self._hold("complete evidence exceeds capture budget; no truncation/export")
        try:
            current, named = os.fstat(self._fd), os.lstat(self._path)
            if (self._identity(current) != self._file_identity or self._identity(named) != self._file_identity or
                    not stat.S_ISREG(current.st_mode) or current.st_nlink != 1 or current.st_size != self._capture_bytes):
                self._hold("evidence file identity/length changed")
            at = 0
            while at < len(body):
                n = os.write(self._fd, body[at:])
                if n <= 0:
                    self._hold("incomplete evidence write")
                at += n
            os.fsync(self._fd)
        except OSError as exc:
            self._hold("evidence write failure: " + str(exc))
        self._head = digest(body)
        self._hash.update(body)
        self._capture_bytes += len(body)
        self._events += 1

    def _raw(self, body):
        if 4 * ((len(body) + 2) // 3) > self._limits["capture_bytes"] - self._capture_bytes:
            self._hold("complete raw evidence cannot fit capture budget; no truncated substitute")
        return {"bytes": len(body), "sha256": digest(body), "base64": base64.b64encode(body).decode("ascii")}

    def _packet_check(self, raw, slot):
        need(type(raw) is bytes and len(raw) == slot[3] and digest(raw) == slot[4], "exact retained packet")
        p = strict(raw)
        fields(p, ("schema", "fold_key", "query_id", "class_angles_degrees", "context", "calibration", "query"))
        need(p["schema"] == "fus_nine_map_packet_v1" and p["fold_key"] == slot[0] and p["query_id"] == slot[1] and
             p["context"] == self._D.CONTEXT and p["class_angles_degrees"] == list(range(0, 360, 45)), "packet contract")
        need(type(p["calibration"]) is list and len(p["calibration"]) == 8, "complete support")
        map_keys = ("map_id", "shape", "spatial_pitch", "spatial_pitch_unit", "native_hz", "source_float",
                    "scale", "invalid_pixels", "saturated_pixels", "png_base64")
        for index, item in enumerate(p["calibration"]):
            fields(item, (*map_keys, "direction_degrees"))
            need(item["map_id"] == slot[2][index] and type(item["direction_degrees"]) is int and
                 item["direction_degrees"] == index * 45, "exact ordered earliest support")
        fields(p["query"], map_keys)
        need(p["query"]["map_id"] == slot[1], "query identity")
        support = digest(wire(p["calibration"]))
        need(self._support_pin.setdefault(slot[0], support) == support, "support changed within fold")
        # Native PNG/mask/geometry validation belongs to the pinned packet producer.
        return p

    def open_next(self):
        if self._held or self._closed:
            raise CollectionHeld("collection unavailable")
        need(self._active is None and self._index < 2 * len(self._slots), "previous slot open or panel exhausted")
        slot = self._slots[self._index // 2]
        arm = ARMS[self._index % 2]
        try:
            if arm == "native_A":
                self._packet = self._loader(slot[1])
                self._packet_check(self._packet, slot)
        except Exception as exc:
            self._hold("authenticated packet loading failed: " + str(exc))
        self._active = {"arm": arm, "fold_key": slot[0], "query_id": slot[1], "seq": 0,
                        "requests": 0, "calls": 0, "compute_units": 0, "pending": None,
                        "start": time.monotonic_ns(), "packet_sha256": slot[4]}
        self._event("delivery", {k: self._active[k] for k in ("arm", "fold_key", "query_id", "packet_sha256")})
        return {"arm": arm, "fold_key": slot[0], "query_id": slot[1], "packet": self._packet}

    def _finish_slot(self, failure=None, probabilities=None):
        a = self._active
        elapsed = time.monotonic_ns() - a["start"]
        stats = self._stats[a["arm"]]
        stats["elapsed_ns"] += elapsed
        if elapsed > self._limits["query_elapsed_ns"] or stats["elapsed_ns"] > self._limits["arm_elapsed_ns"]:
            failure = "declared elapsed-time budget exceeded"
        if failure is None:
            self._predictions[a["arm"]].append({"query_id": a["query_id"], "probabilities": probabilities})
            stats["final"] += 1
        else:
            stats["failed"] += 1
        self._event("slot_closed", {"arm": a["arm"], "fold_key": a["fold_key"], "query_id": a["query_id"],
                    "failure": failure, "elapsed_ns": elapsed, "compute_units": a["compute_units"]})
        self._active = None
        self._index += 1
        if self._index % 2 == 0:
            self._packet = None
        return {"status": "failed" if failure else "final", "query_id": a["query_id"]}

    def request(self, raw):
        """Participant bytes only. Returns an operator dispatch or small status."""
        if self._held or self._closed:
            raise CollectionHeld("collection unavailable")
        if type(raw) is not bytes:
            self._hold("transport did not supply exact raw bytes")
        if self._active is None:
            self._requests += 1
            self._event("late_request_refused", {"raw": self._raw(raw), "reason": "no active first-final slot"})
            if self._requests > self._limits["requests_total"]:
                self._hold("late request exhausted complete request allowance")
            raise AdmissionError("no active query; first-final slot is closed")
        a = self._active
        a["requests"] += 1
        self._requests += 1
        self._event("participant_request", {"arm": a["arm"], "query_id": a["query_id"], "raw": self._raw(raw)})
        try:
            need(len(raw) <= self._limits["request_bytes"] and a["requests"] <= self._limits["requests_per_query"] and
                 self._requests <= self._limits["requests_total"], "request budget exhausted")
            need(a["pending"] is None, "tool result still pending")
            need(time.monotonic_ns() - a["start"] <= self._limits["query_elapsed_ns"], "query deadline")
            r = strict(raw)
            need(type(r) is dict and r.get("action") in ("final", "tool_call"), "unknown action")
            common = ("arm", "fold_key", "query_id", "seq", "action")
            fields(r, (*common, "probabilities") if r["action"] == "final" else (*common, "tool_id", "arguments"))
            need(all(r[k] == a[k] for k in ("arm", "fold_key", "query_id")) and type(r["seq"]) is int and
                 r["seq"] == a["seq"], "arm/query/sequence mismatch")
            a["seq"] += 1
            if r["action"] == "final":
                need(len(raw) <= self._limits["final_response_bytes"] and
                     self._S.probabilities(r["probabilities"]) is not None, "malformed final response")
                return self._finish_slot(probabilities=r["probabilities"])
            need(a["arm"] == "tools_C", "native arm forbids tools")
            tool = self._tools.get(r["tool_id"])
            need(tool is not None, "unknown tool")
            _value(r["arguments"], tool["arguments_schema"])
            budget = self._policy["arms"][a["arm"]]
            stats = self._stats[a["arm"]]
            need(a["calls"] < budget["tool_calls_per_query"] and stats["tool_calls"] < budget["tool_calls_total"],
                 "tool-call budget exhausted")
            a["calls"] += 1
            stats["tool_calls"] += 1
            dispatch = {"tool_call_id": digest(raw), "tool_id": tool["id"], "arguments": r["arguments"],
                        "implementation_sha256": tool["implementation_sha256"], "packet_sha256": a["packet_sha256"],
                        "runner_sha256": self._manifest["runner_sha256"], "compute_unit": self._policy["compute_unit"],
                        "access": tool["access"],
                        "arm": a["arm"], "query_id": a["query_id"], "limits": {
                            k: self._limits[k] for k in ("call_elapsed_ns", "call_compute_units", "tool_result_bytes")}}
            a["pending"] = (dispatch, time.monotonic_ns())
            self._event("tool_dispatch", dispatch)
            return {"status": "operator_dispatch", "dispatch": strict(wire(dispatch))}
        except (AdmissionError, ValueError, TypeError, KeyError, UnicodeError, OverflowError, RecursionError) as exc:
            self._event("refusal", {"arm": a["arm"], "query_id": a["query_id"], "reason": str(exc)})
            return self._finish_slot(failure=str(exc))

    def tool_result(self, raw):
        """Trusted operator API; never expose this endpoint to participants."""
        if self._held or self._closed:
            self._held = True
            raise CollectionHeld("collection unavailable")
        a = self._active
        if type(raw) is not bytes:
            self._hold("runner did not supply complete exact output bytes")
        self._event("tool_output", {"arm": a["arm"] if a else None,
                    "query_id": a["query_id"] if a else None, "raw": self._raw(raw)})
        try:
            need(a is not None and a["pending"] is not None, "no operator tool call pending")
            dispatch, began = a["pending"]
            fields_expected = ("tool_call_id", "tool_id", "implementation_sha256", "packet_sha256", "result",
                               "stdout", "stderr", "status", "elapsed_ns", "compute_units", "compute_unit", "completion")
            r = strict(raw)
            fields(r, fields_expected)
            need(all(r[k] == dispatch[k] for k in
                     ("tool_call_id", "tool_id", "implementation_sha256", "packet_sha256")), "unbound runner output")
            need(type(r["stdout"]) is str and type(r["stderr"]) is str and r["status"] in ("success", "failed"),
                 "complete runner streams/status")
            need(r["compute_unit"] == self._policy["compute_unit"], "runner compute unit mismatch")
            completion = r["completion"]
            fields(completion, ("tool_call_id", "implementation_sha256", "packet_sha256", "runner_sha256",
                                "state", "termination_observed", "reason", "exit_code"))
            need(all(completion[k] == dispatch[k] for k in
                     ("tool_call_id", "implementation_sha256", "packet_sha256", "runner_sha256")) and
                 completion["state"] == "completed" and completion["termination_observed"] is True and
                 type(completion["exit_code"]) is int and 0 <= completion["exit_code"] <= 255 and
                 completion["reason"] == ("returned" if r["status"] == "success" else "tool_error") and
                 (r["status"] != "success" or completion["exit_code"] == 0),
                 "bound completed tool termination record required; runner failures hold collection")
            _value(r["result"], self._tools[dispatch["tool_id"]]["result_schema"])
            need(all(type(r[k]) is int and r[k] >= 0 for k in ("elapsed_ns", "compute_units")), "runner consumption required")
            elapsed = max(r["elapsed_ns"], time.monotonic_ns() - began)
            self._tool_bytes += len(raw)
            a["compute_units"] += r["compute_units"]
            stats = self._stats[a["arm"]]
            stats["compute_units"] += r["compute_units"]
            need(len(raw) <= self._limits["tool_result_bytes"] and
                 self._tool_bytes <= self._limits["tool_output_bytes_total"] and
                 elapsed <= self._limits["call_elapsed_ns"] and
                 r["compute_units"] <= self._limits["call_compute_units"] and
                 a["compute_units"] <= self._limits["query_compute_units"] and
                 stats["compute_units"] <= self._limits["arm_compute_units"], "runner budget exhausted")
            a["pending"] = None
            if r["status"] == "failed":
                return self._finish_slot(failure="declared tool failure")
            return {"status": "tool_result", "result": strict(wire(r["result"])), "stdout": r["stdout"], "stderr": r["stderr"]}
        except (AdmissionError, ValueError, TypeError, KeyError, UnicodeError, OverflowError, RecursionError) as exc:
            self._event("runner_output_refused", {"reason": str(exc)})
            self._hold("runner output/provenance/consumption admission failed: " + str(exc))

    def response_failure(self, reason):
        """Operator records absent model response; infrastructure failures use hold()."""
        need(self._active is not None and type(reason) is str and reason, "active response failure reason")
        self._event("response_failure", {"arm": self._active["arm"], "query_id": self._active["query_id"], "reason": reason})
        return self._finish_slot(failure=reason)

    def hold(self, reason):
        self._event("infrastructure_failure", {"reason": str(reason)})
        self._hold(str(reason))

    def finish(self):
        if self._held or self._closed:
            raise CollectionHeld("collection unavailable")
        need(self._active is None and self._index == 2 * len(self._slots), "complete A/C roster required")
        exports = {a: wire(self._predictions[a]) for a in ARMS}
        # Immutable successful output pins are recorded before returning any bytes.
        self._event("complete", {"predictions": {a: {"bytes": len(b), "sha256": digest(b)} for a, b in exports.items()},
                                 "stats": self._stats, **{k: False for k in HOLDS}})
        self._verify_transcript()
        result = {"schema": "fus_matched_collection_receipt_v1", "panel_sha256": self._panel_sha,
                  "queries_per_arm": len(self._slots), "roster_records": 49, "positive_folds": 48,
                  "declared_slots": 20622, "transcript_bytes": self._capture_bytes,
                  "transcript_sha256": self._hash.hexdigest(), "events": self._events,
                  "policy_sha256": self._policy_sha, "tool_manifest_sha256": self._manifest_sha,
                  "stats": strict(wire(self._stats)), **{k: False for k in HOLDS}}
        self._exports = exports
        self.close()
        return result

    def _verify_transcript(self):
        try:
            fd = os.open(self._path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            with os.fdopen(fd, "rb") as stream:
                st = os.fstat(stream.fileno())
                need(self._identity(st) == self._file_identity and st.st_nlink == 1 and st.st_size == self._capture_bytes,
                     "complete transcript identity")
                body = stream.read(self._limits["capture_bytes"] + 1)
            need(len(body) == self._capture_bytes and digest(body) == self._hash.hexdigest(), "complete durable transcript hash")
        except (OSError, AdmissionError) as exc:
            self._hold("transcript verification failed: " + str(exc))

    def predictions(self, arm):
        need(self._exports is not None and not self._held and arm in ARMS, "no complete predictions")
        self._verify_transcript()
        return self._exports[arm]

    def close(self):
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None
        self._closed = True
