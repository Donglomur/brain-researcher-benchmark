"""Complete source-only NEURAL-062 direct numerical FIT/INFER responses.

An operator retains this object, all paths, the complete panel and captured
responses. Only the bytes returned by present_fit/present_infer are actor input.
Fresh provider processes, context reset, isolation and science remain external.
"""
from __future__ import annotations

import copy
import hashlib
import importlib.util
import math
from pathlib import Path
import struct

HERE = Path(__file__).resolve().parent
PHASE_INPUT = HERE.parent / "phase-access-v1/phase_input.py"
PUBLIC_CODE = HERE.parent / "registered-runtime/source/public"
SOURCE_COMMIT = "64d27e927ad19ea8d842d0909e073e484897c5dd"
PINS = {
    "phase_input.py": (11013, "ea34fe7eeaff8a36ee52533975ca748f3de0e19ad62380ddcaa49581fba95184"),
    "protocol.py": (2282, "e02a6c6b93e2c4f2c8bfd4792ee7d1318a41fc5cf83092f1011dc67ea9234ea4"),
    "delivery_io.py": (7332, "1c6171e9abc8f732fe8ab190af040251a6ad0253e74bbecbb4c046ec967c375b"),
}
ARMS = ("CONTEXT", "PRE", "POST", "PRE_POST")
LIMITS = {"state_bytes", "fit_context_bytes", "infer_context_bytes",
          "fit_response_bytes", "infer_response_bytes", "total_context_bytes",
          "total_response_bytes", "total_state_bytes"}


def need(value, message):
    if not value:
        raise ValueError(message)


def load_sources(phase_input=PHASE_INPUT, public_code=PUBLIC_CODE):
    """Verify the finite public source closure; do not install or import a grader."""
    phase_input, public_code = Path(phase_input), Path(public_code)
    bodies = {}
    for name, (size, sha) in PINS.items():
        path = phase_input if name == "phase_input.py" else public_code / name
        need(path.is_file() and not path.is_symlink(), "Ordinary selected source")
        with path.open("rb") as stream:
            raw = stream.read(size + 1)
        need(len(raw) == size and hashlib.sha256(raw).hexdigest() == sha,
             "Selected source pin: " + name)
        bodies[name] = raw
    spec = importlib.util.spec_from_file_location("n062_direct_phase", phase_input)
    phase = importlib.util.module_from_spec(spec)
    exec(compile(bodies["phase_input.py"], str(phase_input), "exec"), phase.__dict__)
    protocol, io = phase.dependencies(public_code)
    need(protocol.ARMS == ARMS, "Unchanged original panel order")
    return phase, protocol, io, public_code


def _features(values):
    # Python floats represent each original float32 value exactly. JSON -0.0
    # preserves negative zero. Only source NaN missingness becomes explicit null;
    # this intentionally makes no claim to retain irrelevant NaN payload bits.
    return [None if math.isnan(value) else value for value in values]


class DirectCondition:
    """Operator-only complete-condition owner, not a participant/provider object.

    expected_cases is the independently selected complete 136-case roster; the
    constructor cannot establish its authentic origin. Each cell binds original
    fit/infer VIEW.json pins and directories. No actor projection is returned
    until all 544 cells, cross-panel support and worst-case capacities pass.
    """
    def __init__(self, cells, expected_cases, generation, limits, output, *, sources=None):
        self.phase, self.protocol, self.io, self.public_code = sources or load_sources()
        self.io.exact(limits, LIMITS)
        need(all(type(v) is int and v > 0 for v in limits.values()), "Explicit positive capacities")
        need(limits["state_bytes"] <= 32_000_000, "State exceeds preserved source byte ceiling")
        need(type(expected_cases) is list and len(expected_cases) == 136 and
             all(self.phase.digest(x) for x in expected_cases) and len(set(expected_cases)) == 136,
             "Independently supplied complete 136-case roster")
        need(self.phase.digest(generation), "Selected generation")
        need(type(cells) is list and len(cells) == 544, "Complete four-panel case census")
        self.expected_cases = tuple(expected_cases)
        self.generation = generation
        self.limits = dict(limits)
        self.first_error = None
        self.first_failure = None
        self.secondary_errors = []
        self._exported = False
        self._plans = {}
        self._records = {}
        self.order = tuple((case, arm) for case in expected_cases for arm in ARMS)
        inputs = {}
        for cell in cells:
            self.io.exact(cell, ("case", "arm", "fit", "infer", "fit_view_pin", "infer_view_pin"))
            key = (cell["case"], cell["arm"])
            need(key in self.order and key not in inputs, "Exact unique original cell roster")
            inputs[key] = cell
        need(set(inputs) == set(self.order), "Complete original cell inverse")
        total_context = 0
        fit_support = {}
        query_support = {}
        for key in self.order:
            cell = inputs[key]
            fit, fit_view = self._phase_packet(cell["fit"], cell["fit_view_pin"], key, "fit")
            infer, infer_view = self._phase_packet(cell["infer"], cell["infer_view_pin"], key, "infer")
            training = [(r["label"], struct.pack("<f", r["weight"]), r["group"]) for r in fit["rows"]]
            queries = [r["id"] for r in infer["rows"]]
            need(fit_support.setdefault(key[0], training) == training,
                 "Cross-panel original FIT labels/weights/groups differ")
            need(query_support.setdefault(key[0], queries) == queries,
                 "Cross-panel original query support/order differs")
            fit["format"] = "neural062_direct_fit_v1"
            infer["format"] = "neural062_direct_infer_v1"
            infer["fit_state"] = ""
            fit_body = self.io.canonical(fit)
            infer_empty = self.io.canonical(infer)
            state_envelope = self.io.canonical(self.fit_response(key[0], key[1], ""))
            # ensure_ascii JSON expands an ASCII control byte to six characters;
            # no valid UTF-8 code point has a larger expansion per source byte.
            escaped_state = 6 * limits["state_bytes"]
            infer_bound = len(infer_empty) + escaped_state
            fit_response_bound = len(state_envelope) + escaped_state
            need(len(fit_body) <= limits["fit_context_bytes"] and
                 infer_bound <= limits["infer_context_bytes"], "Complete phase context capacity")
            need(fit_response_bound <= limits["fit_response_bytes"], "Complete escaped FIT-state response capacity")
            # A compact finite binary64 probability uses at most32 characters.
            # Reserve all eight probabilities, all IDs and exact original
            # framing. Responses with arbitrary extra whitespace still obey the
            # separately declared response byte cap, never truncate support.
            minimal = self.io.canonical(self.prediction(key[0], key[1], queries))
            response_bound = len(minimal) + len(queries) * 8 * 32
            need(response_bound <= limits["infer_response_bytes"], "Complete original INFER response capacity")
            total_context += len(fit_body) + infer_bound
            self._plans[key] = {"fit": fit_body, "infer": self.io.canonical(infer),
                                "infer_root": Path(cell["infer"]),
                                "infer_view_pin": copy.deepcopy(cell["infer_view_pin"]),
                                "queries": tuple(queries), "fit_context": len(fit_body),
                                "infer_context_bound": infer_bound,
                                "fit_response_bound": fit_response_bound,
                                "infer_response_bound": response_bound}
            self._records[key] = {"stage": "unexposed", "fit_raw": None, "infer_raw": None,
                                  "state_pin": None, "prediction_pin": None}
        need(total_context <= limits["total_context_bytes"], "Whole-condition context capacity")
        need(544 * limits["state_bytes"] <= limits["total_state_bytes"], "Whole-condition captured state capacity")
        # Include one extra retained byte for each bounded over-cap response.
        response_reserve = 544 * (limits["fit_response_bytes"] + limits["infer_response_bytes"] + 2)
        need(response_reserve <= limits["total_response_bytes"], "Whole-condition first-response capacity")
        self.capacity = {"cells": 544, "context_bytes": total_context,
                         "state_bytes": 544 * limits["state_bytes"], "response_bytes": response_reserve}
        # No output directory or participant exposure exists before all checks.
        self.output = self.io.fresh(output)

    def _phase_packet(self, root, view_pin, key, phase_name):
        self.io.check_pin(view_pin, 40_000_000)
        original = self.io.json_file(Path(root) / "VIEW.json", 40_000_000, view_pin)
        with self.phase.open_phase(root, self.public_code) as phase:
            view = phase.view
            need(view == original and view["phase"] == phase_name and
                 (view["case"], view["arm"]) == key and view["generation"] == self.generation,
                 "Current original phase binding")
            rows = []
            for row in phase.rows():
                item = dict(row)
                item["features"] = _features(row["features"])
                rows.append(item)
            packet = {k: copy.deepcopy(view[k]) for k in ("phase", "generation", "case", "arm", "feature_names", "classes")}
            packet["rows"] = rows
        self.io.read(Path(root) / "VIEW.json", 40_000_000, view_pin)
        return packet, view

    def fit_response(self, case, arm, state):
        """The required participant response grammar; caller supplies actual state."""
        return {"format": "neural062_direct_fit_state_v1", "generation": self.generation,
                "case": case, "arm": arm, "state": state}

    def prediction(self, case, arm, query_ids):
        """Original probability envelope skeleton for capacity planning only.

        This function is never used to supply, fill or repair participant output.
        The zeros are not a valid simplex or a model prediction.
        """
        return {"format": "neural062_predictions_v1", "generation": self.generation,
                "case": case, "arm": arm,
                "probabilities": [{"id": key, "p": [0.0] * 8} for key in query_ids]}

    def _guard(self, key, wanted):
        if self.first_error is not None:
            raise self.first_error
        need(not self._exported, "Condition already exported")
        need(key in self._records, "Selected current cell")
        need(self._records[key]["stage"] == wanted, "One original response in the prescribed phase")

    def _failure(self, error, key, stage):
        if self.first_error is None:
            self.first_error = error
            self.first_failure = {"case": key[0], "arm": key[1], "stage": stage,
                                  "error_type": type(error).__name__}
            if key in self._records:
                self._records[key]["stage"] = "failed"
        elif error is not self.first_error:
            self.secondary_errors.append(error)
        return self.first_error

    def present_fit(self, case, arm):
        key = (case, arm)
        try:
            self._guard(key, "unexposed")
            self._records[key]["stage"] = "fit_presented"
            return self._plans[key]["fit"]
        except BaseException as error:
            raise self._failure(error, key, "present_fit")

    def _capture(self, key, phase, stream):
        record = self._records[key]
        cap = self.limits[phase + "_response_bytes"]
        folder = self.output / (key[0] + "-" + key[1])
        if not folder.exists():
            folder.mkdir(mode=0o700)
        path = folder / ("FIT_RESPONSE.json" if phase == "fit" else "prediction.json")
        chunks, size, first = [], 0, None
        try:
            while size <= cap:
                block = stream.read(cap + 1 - size)
                need(type(block) is bytes, "Participant response must be a binary stream")
                need(len(block) <= cap + 1 - size, "Participant stream exceeded requested bound")
                if not block:
                    break
                chunks.append(block)
                size += len(block)
            need(size <= cap, "Participant response byte cap")
        except BaseException as error:
            first = error
        body = b"".join(chunks)
        record[phase + "_raw"] = body
        try:
            pin = self.io.put_bytes(path, body, cap + 1)
            record[phase + "_response_pin"] = pin
        except BaseException as error:
            if first is None:
                first = error
            else:
                self.secondary_errors.append(error)
        if first is not None:
            raise first
        return path, body

    def capture_fit(self, case, arm, response_stream):
        key = (case, arm)
        try:
            self._guard(key, "fit_presented")
            self._records[key]["stage"] = "fit_response_attempted"
            path, body = self._capture(key, "fit", response_stream)
            value = self.io.decode(body)
            self.io.exact(value, ("format", "generation", "case", "arm", "state"))
            need(value["format"] == "neural062_direct_fit_state_v1" and
                 (value["generation"], value["case"], value["arm"]) == (self.generation, case, arm),
                 "Actual FIT response current-cell binding")
            need(type(value["state"]) is str, "Explicit participant-produced text state")
            state = value["state"].encode("utf8", "strict")
            need(len(state) <= self.limits["state_bytes"], "Captured FIT-state byte cap")
            state_path = path.parent / "FIT_STATE.txt"
            state_pin = self.io.put_bytes(state_path, state, self.limits["state_bytes"])
            self.io.read(state_path, self.limits["state_bytes"], state_pin, empty=True)
            self._records[key].update(stage="fit_captured", state_pin=state_pin, state_path=state_path)
            return copy.deepcopy(state_pin)
        except BaseException as error:
            raise self._failure(error, key, "capture_fit")

    def present_infer(self, case, arm):
        key = (case, arm)
        try:
            self._guard(key, "fit_captured")
            record = self._records[key]
            state = self.io.read(record["state_path"], self.limits["state_bytes"], record["state_pin"], empty=True)
            packet = self.io.decode(self._plans[key]["infer"])
            packet["fit_state"] = state.decode("utf8", "strict")
            body = self.io.canonical(packet)
            need(len(body) <= self.limits["infer_context_bytes"], "Admitted INFER context extent")
            record["stage"] = "infer_presented"
            return body
        except BaseException as error:
            raise self._failure(error, key, "present_infer")

    def capture_infer(self, case, arm, response_stream):
        key = (case, arm)
        try:
            self._guard(key, "infer_presented")
            self._records[key]["stage"] = "infer_response_attempted"
            path, body = self._capture(key, "infer", response_stream)
            plan = self._plans[key]
            self.io.read(path, self.limits["infer_response_bytes"], self.io.pin(body))
            self.io.read(plan["infer_root"] / "VIEW.json", 40_000_000, plan["infer_view_pin"])
            checked = self.phase.prediction_preflight(plan["infer_root"], path, self.public_code)
            self.io.read(plan["infer_root"] / "VIEW.json", 40_000_000, plan["infer_view_pin"])
            self.io.read(path, self.limits["infer_response_bytes"], self.io.pin(body))
            need(checked["rows"] == len(plan["queries"]), "Original complete query support")
            self._records[key].update(stage="infer_captured", prediction_pin=self.io.pin(body))
            return copy.deepcopy(checked)
        except BaseException as error:
            raise self._failure(error, key, "capture_infer")

    def export_complete(self):
        """Return all 544 detached original-grammar outputs, never scores/receipts."""
        if self.first_error is not None:
            raise self.first_error
        need(not self._exported and all(self._records[key]["stage"] == "infer_captured" for key in self.order),
             "All 544 original outputs required")
        results = [self.io.decode(self._records[key]["infer_raw"]) for key in self.order]
        self._exported = True
        return results

    def status(self):
        """Operator diagnostics only; contains no participant projection."""
        return {"task": "NEURAL-062", "source_only": True, "cells": 544,
                "coordinates": [{"case": key[0], "arm": key[1], "stage": self._records[key]["stage"]} for key in self.order],
                "first_failure": copy.deepcopy(self.first_failure), "successful_export": self._exported,
                "provider_verified": False, "fresh_context_verified": False,
                "authentic_source_verified": False, "runtime_qualified": False,
                "scientifically_qualified": False, "canonical_task_count_delta": 0,
                "native_retirement_receipts": 0, "programme_barrier_receipts": 0}
