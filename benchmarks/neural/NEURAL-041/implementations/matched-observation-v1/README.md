# Complete-panel working-memory observation delivery

This source companion prepares matched direct and numerical observation contexts
for NEURAL-041. It adds no model, decoder or scorer. All outputs remain
**UNQUALIFIED**, and the registered programme remains inactive. The original
declared 44 sessions and 36 patients are source-admission goals, not a roster
invented or authenticated by this code.

`episode.admit_panel` consumes the complete captured result of the existing
`projection.build`, the evaluator's complete private disposition roster, an
explicit external authority-evidence binding, fixed representation parameters,
and finite capacity limits. It uses the unchanged `schema.cohort`, `folds`,
`view_row`, `validate_view` and the explicitly selected public-API epoch reader.
Every original patient has exactly one outer fold; training and held-query
membership/order, whole-patient inner folds, source epoch descriptors and the
cross-fold query inverse must agree. Excluded source trials retain their original
dispositions; an entire patient with no admitted query refuses the panel.
The supplied authority digest is a binding, never proof that original records or
clinical decisions were authenticated.

All sealed source views and unique epochs are captured before any context is
returned. Each eligible epoch retains every LFP channel and all 1,000 samples,
every spike unit (including empty trains), all relative spike times and their
five-region mapping. Spike-only LFP geometry is explicitly `[0, 1000]` in numerical
delivery. Existing 400-Hz, 2.5-second `[0, 2.5)` semantics remain unchanged.

## Representation and complete allocation

Only prospectively selected voltage axes are supported. Any nonfinite value,
incorrect geometry or LFP value outside those axes refuses admission; the code
never fits axes to a query, clips data, chooses representative channels or drops
trials. Each direct observation contains deterministic finite SVG pages, with
coverage indices for every LFP sample and spike slice. At most eight unit rows
fit on a raster page, leaving nonoverlapping label/stroke spacing. Numerical
delivery contains detached complete primitive arrays and physical units.

SVG is an intermediate visual representation. Its exact page strings retain
every point and unit/time index, but transformed floating-point coordinates,
screen pixels and human/model visual resolution are not lossless numerical
observations. No rasterizer, provider image transport, resized-image preservation
or complete original-cohort provider capacity is implemented or qualified here.
The trusted operator must retain returned exact context/page bytes if it later
claims delivery; a digest alone is not a retained artifact or evidence of viewing.

Each case presents every training epoch for its held-patient fold plus **one
current held query**. Training targets and training-patient groups follow the
original public view. Other held queries, private source/session/order metadata
and current query targets are absent. Both conditions receive identical complete
training/query identities and source epochs; direct uses SVG, numerical uses
primitive JSON. All repeated complete training exposure is counted for every
query, fold and condition before returning an admitted panel.

`LIMIT_FIELDS` is an exact finite policy: view/epoch capture bytes; complete fold
and panel context bytes/pages; calls per fold/panel; participant response bytes
per call/panel; numerical result bytes per call/panel; and retained evidence bytes
per query/panel. Panel capacities and call/response/result/evidence counters are
**per condition**, with the same selected limits for direct and numerical. Initial
context delivery occurs once per query. Numerical `read_epoch` is an additional
bounded reread of the complete current query or an allowed training epoch; it
cannot access another held query or another fold. Direct has no analysis action.
The action budget changes permitted operations, not the original observations.

Admission derives canonical final-wrapper feasibility from every actual
context/query identity. It also reserves canonical success/failure capture bytes,
including hexadecimal raw bodies and metadata. A longer actual response or
action can still exhaust the selected allowance and then fails explicitly.
During collection, exact canonical position-record extents include raw request
and numerical-result hex expansion plus one conservative list-framing byte per
position, including panels with thousands of trials. Every pending position retains 128 bytes of
terminal-failure headroom; 2,048 bytes per condition reserve the enclosing dossier
metadata. An oversized request is refused with its extent and digest, without
pretending its complete body was retained. A numerical result exceeding capture
capacity is not returned or truncated; prior exact records remain intact.

## Trusted operator API and closure

Load `episode.load_sources(runtime_source, epoch_reader)` from an independently
authenticated deployment of these six source files. `SOURCE_PINS.json` identifies
the exact five existing source dependencies at accepted commit
`eca901b0a33140fd01b53017c5b038533ef546ed`; the complete closure is captured before
any dependency body executes. Defaults resolve repository-relative dependencies.
An existing Python 3.11+ and NumPy environment is required; no package installation
or data/model download occurs.

After `panel = admit_panel(...)`, create `collect.Collector(panel)`. Panel,
Collector, Session, source bundles and private rosters are **evaluator-only**
objects. Open a single `(mode, held_patient)` session and request
`session.context(query_id)` in its frozen query order. Pass only that detached
returned context to a fresh external participant context. Never expose the
Python objects or whole-panel registry to participant code: another fold labels
this fold's held trials as training examples. Provider isolation, context reset,
tool restrictions and physical custody are external unverified requirements.
These ordinary Python objects are not an object-capability or OS sandbox.

A final response is captured bytes containing exactly:

```json
{"context_id":"CURRENT_CONTEXT_SHA256","prediction":{"schema":"n041_predictions_v1","probabilities":[{"id":"CURRENT_QUERY_ID","p_high":0.5}]}}
```

`session.final(query_id, raw_bytes)` binds the original one-probability schema to
the exact mode/fold/query context. Numerical actions are captured JSON bytes with
exact keys `kind="read_epoch"`, `context_id`, `query_id` and `epoch_id`.
`session.failure` records a bounded provider/timeout/missing-final/context failure.
The first final or failure is terminal and cannot be replaced. Invalid first
finals/actions fail that position; later responses cannot repair it silently.

`collector.abort` marks every remaining position in its selected scope with an
explicit not-run failure. `dossier()` retains all mode/fold/query positions,
pending states, first failures and captured attempts. `submission(mode)` refuses
until **both condition panels are terminal**, then additionally requires every
position of the selected condition to have a valid accepted probability. A
successful fold or surviving subset is never exported. A fully valid condition
can be exported separately when the other condition has an explicit complete
failure dossier; that is not a qualified matched comparison.

Only a fully accepted condition exports the unchanged complete
`n041_predictions_v1` schema, in original patient/fold/query order. Presentation
and collection open no evaluator targets and call no scoring function. The
downstream existing target-last barrier, five reference families, patient-macro
balanced accuracy (threshold 0.5), patient-macro log loss (`1e-15` clipping),
clinical/eligibility and original source requirements remain unchanged.

## Generated verification and limits

`test_delivery.py` contains 32 finite generated controls, using one invented
three-patient/nine-trial fixture with unequal session/trial counts and both load
classes per patient. It calls the existing projection and selected epoch reader,
checks complete SVG point/raster coverage and explicit absent-modality geometry,
scoped/immutable contexts, source/roster/pin/axis/capacity refusals, first-final and
failure retention, full-panel closure, exact transcript capture and hand-computed
unequal-patient scores through the unchanged scorer. It writes two generated SVG
artifacts; it does not claim raster/provider validation. Exact executed source,
roster, stdout/stderr, failures and resource observations belong in the external
control receipt. Run only with a separately selected finite control allocation:

```text
python3.11 -I -B test_delivery.py --runtime-source SELECTED_RUNTIME_SOURCE --epoch-reader SELECTED_EPOCH_IO --scratch FRESH_EXTERNAL_DIRECTORY -v
```

Authentic DANDI `000673/0.240118.2135` roster, clinical/artifact adjudication,
source-clock/preprocessing support, identity-key issuance, compatible author
revision `a25e8cc3f61630a428f190381745257d4506f148`, complete source/runtime
qualification, isolated provider/profile/resource owner, full-cohort context and
image capacity, authentic signal-derived references and independent numerical
qualification remain held. Generated controls establish software behavior only.
No load decoding result, native understanding, tool advantage, PAC mechanism,
online-causality, clinical claim, new registration or qualified benchmark follows.
