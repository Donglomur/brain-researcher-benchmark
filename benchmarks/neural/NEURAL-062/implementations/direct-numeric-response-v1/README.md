# NEURAL-062 direct numerical responses

This source companion presents the complete original numerical FIT and INFER
observations and captures participant responses for all136 cases and four
CONTEXT/PRE/POST/PRE_POST panels. It reuses the unchanged public phase reader
and prediction preflight. It does not fit a decoder, launch a provider, read
protected targets, score a campaign, or qualify a runtime.

## Operator custody and complete admission

`DirectCondition` takes the independently selected complete136-case roster,
current generation,544 cell bindings, explicit capacities and a fresh output
path. Each binding names its original FIT/INFER directories and exact VIEW.json
pins. The caller must obtain those operands from authentic source preparation;
passing a well-formed roster does not authenticate it.

All cells are read through `phase_input.open_phase` before any actor projection
is available. Array geometry/pins, original feature names, all training rows,
eight classes, positive original weights, repeated opaque mouse groups and
query IDs remain intact. Within each case, the four panels must have identical
query support/order and FIT label/weight/group support. Missing or duplicate
cells and changed per-panel support are refusals, not a reduced comparison.

The object, aggregate packet memory, complete roster, source paths, input pins,
response files and diagnostics belong to the operator. Give an actor only the
current bytes returned by `present_fit(case,arm)` or
`present_infer(case,arm)`. Do not give it the object, another cell, the whole
condition, source directories or previous transcripts. A Python object is not
an adversarial sandbox; fresh provider context, filesystem isolation and
prevention of cross-case memory remain external requirements.

## Separate phases and actual state

FIT exposes every original feature value, label, weight and row-aligned opaque
training group. Finite float32 values are emitted as exact representable Python
numbers; JSON preserves their float32 round-trip, including signed zero. Source
NaN missingness is explicitly `null`; no NaN payload-bit claim is made. There
is no rounding, averaging, row selection, truncation or image-only substitute.

After FIT, supply the actual participant response as a bounded binary stream to
`capture_fit`. Its closed JSON fields are `format`, `generation`, `case`, `arm`
and `state`; format is `neural062_direct_fit_state_v1` and state is UTF-8 text.
The first raw response is retained exactly, including a malformed response or
an over-cap prefix. A valid current-cell state is written exclusively, sealed
read-only, pinned and read back. Empty text is allowed only when the participant
explicitly produced it; the host never manufactures a state or prediction.

`present_infer` rechecks that exact state and adds only its participant-produced
text to the current complete query packet. It adds no FIT matrix, labels,
training-group table, rationale or transcript automatically. State may legitimately
contain learned training information; it is bounded, not censored by content.
No other-cell state is admitted. The returned immutable bytes form a fresh
context request; they do not prove a provider actually reset its context.

`capture_infer` retains the first response, binds its bytes before and after the
unchanged `prediction_preflight`, and requires the original
`neural062_predictions_v1` envelope. Every query ID and eight finite probabilities
are required, with original simplex tolerance1e-6. An empty query cell still
requires its original envelope and empty probability list. No missing response
is filled with a prior or placeholder.

Any captured failure is terminal for the comparison. The first exception and
raw response remain retained; corrected replacement responses are refused before
reading them. Operator diagnostics retain all544 coordinates, including
unattempted ones. `export_complete()` returns544 detached original-grammar
outputs only after every cell succeeds. Those outputs are predictions, not
scores or evidence of native process retirement.

## Explicit capacity before exposure

All eight capacities are required: `state_bytes`, `fit_context_bytes`,
`infer_context_bytes`, `fit_response_bytes`, `infer_response_bytes`,
`total_context_bytes`, `total_response_bytes`, `total_state_bytes`. They bound
this representation in bytes, not provider tokens, billing or enforceable
process memory. State bytes may not exceed the preserved32,000,000-byte source
ceiling; this companion represents one text state rather than fabricating a
native1,024-node state-tree receipt.

Before creating its output root, the constructor checks every complete FIT
packet, every INFER packet plus worst permitted state framing, all response
support, and the aggregate capacities. JSON escaping can require six ASCII
characters per UTF-8 state byte, so both the FIT-state response envelope and
INFER context reserve that expansion. INFER response planning includes every
original row/ID and eight compact finite binary64 probability representations;
actual raw responses remain subject to the declared byte cap. One additional
byte per response is reserved to retain an over-cap prefix. Capacity failure
never authorizes fewer cells, panels, examples or features. Real provider
context/token feasibility remains unqualified.

## Source dependencies and ordinary controls

The installed component resolves `../phase-access-v1/phase_input.py` and
`../registered-runtime/source/public/{protocol.py,delivery_io.py}` by default.
`load_sources` checks the exact three pins in `SOURCE_PINS.json`; those sources
are neither copied into this public component nor reimplemented. Only the
standard library is required.

For an ordinary installed test-file invocation, with an existing owned scratch
directory:

```sh
NEURAL062_TEST_TMP=/absolute/owned/scratch python3 -I -B /absolute/path/to/direct-numeric-response-v1/test_direct_response.py
```

No particular cwd is required. An isolated source copy may additionally set
`NEURAL062_PHASE_INPUT` to the unchanged phase_input.py and
`NEURAL062_PUBLIC_CODE` to the unchanged public-module directory. Set these
before discovery/import. The tests explicitly load their sibling module by
file path, so `-I` needs no private sys.modules injection. Hosted strict-method
rosters, timeout/output capture and resource evidence belong to the CI owner.

The24 generated methods use one complete136×4 fixture:8 FIT rows/cell covering
all classes, group runs A/B/A/B of two rows each, and two query rows/cell except
every seventeenth case, whose four panels are empty. This means4,352 FIT rows,
1,024 query-output rows and32 empty cells. Full-census capture exercises all544
outputs through the original preflight. Focused lifecycle controls reuse that
one immutable generated admission with independent response custody, while
constructor negatives call the real constructor; no unchanged full campaign is
repeated per method. Uniform generated probabilities are structural controls,
not model results. Boundary tests use128-byte states rather than allocating32M.

## Scientific limits

Preserve the original declared107 mice and73/15/19 training/validation/test split,
136 held mouse/image-set/context cases, four panels, original32/46/46/60 feature
widths, known-image eight-class target, sample weights and all exclusions. This
component changes no eligibility, source population, original scoring or benchmark
count. The protected grader's log-loss floor1e-12 is unchanged and not executed.

Authentic full-payload projection, cohort/source identity, target custody,
competent references, provider/model identity and cost, complete token capacity,
qualified fresh contexts, native isolation/runtime and scientific validation
remain unresolved. The existing programme's3,264 predictions/6,528 retired phases
are a different contract; this component emits neither those receipts nor an
invented barrier. No new native-understanding or neural-performance result is
established by source or generated controls.
