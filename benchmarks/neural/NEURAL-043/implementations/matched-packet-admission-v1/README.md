# NEURAL-043 matched feature-packet admission

This companion constructs one matched set of `history_time`, `neural` and
`neural_history_time` packets from a complete original construction track. It
uses the original numerical `design` and `prediction_packet` functions. The
existing direction scorer remains unchanged. No programme, data source,
provider, or scientific benchmark is activated by this component.

The previous packet format contains training features and labels but no
training trial identities or declared grid identifier. The new operator-owned manifest
binds opaque training/query identities and order, the ordered native class axis,
keyed declared-grid and neural-feature-axis commitments, training-target
commitments, exact packet digests, original source pins, and every original fold
disposition. Raw mouse/session/trial/grid/ROI names and query labels remain in
evaluator custody. The original packet bodies remain unchanged.

## Use

Supply a directory containing the six unchanged files named by
`SOURCE_PINS.json`: the original `alm` package subset and
`direction_scorer.py`. `load_original_sources(root)` captures all six with exact
size/hash checks before executing any captured source. The Python interpreter,
standard library, NumPy and optional scorer SciPy are separate existing runtime
dependencies and must be qualified by the operator. Nothing is installed.

```python
sources = load_original_sources(original_source_root)
operator_bundle, private_packets = construct_matched_packets(
    original_construction, private_identifier_key, sources=sources)
# Keep the original manifest in trusted evaluator custody before exposure.
frozen_manifest = copy.deepcopy(operator_bundle["manifest"])
check = validate_matched_packets(operator_bundle,
                                 expected_manifest=frozen_manifest)
# This is the only participant-facing return; host selects one case and family.
case_input = participant_case(operator_bundle, selected_case_id, "history_time",
    expected_manifest=frozen_manifest, max_output_bytes=selected_case_output_cap)
```

Both `operator_bundle` and `private_packets` remain in evaluator custody.
The aggregate bundle contains every fold's training labels and global opaque
training IDs: those labels can reveal another fold's held query targets by an
exact identity join. It must never be mounted, sent or returned to a participant.
The full manifest is also operator-only. `private_packets` additionally contains
original query labels, source IDs and mouse units.

Only `participant_case` returns actor input. It requires an explicit admitted
case and one feature family, validates the complete operator bundle against the
frozen manifest, and returns a detached deep copy of exactly that original
packet plus its allowed case receipt. A history-only actor receives no neural
or combined matrix. It exposes no other-fold training rows, labels or roster.
An explicit serialized-output byte cap is checked before any value is returned;
capacity refusal does not drop cases from the operator panel. Mutating the return
cannot change the operator's bundle or a later projection. This construction
boundary is not an adversarial Python sandbox or physical isolation: the host
must independently enforce fresh case/family participant state and prevent
access to operator memory, files, other-case transcripts and targets. `original_construction` contains
`rows`, `folds` and `track` from one original `construct_prediction` result;
other original construction fields are not consumed. The supplied fold roster
must exactly match the unchanged original fold generator, including order.
Never provide a participant-authored manifest as the expected manifest: the
validator checks the supplied packets against a previously frozen preparation
record, and does not authenticate that record's origin.

Duplicate physical source identities or train/query source-identity overlap,
changed class/layout/feature axes and changed complete fold rosters are hard
failures. Original empty or class-deficient folds receive one shared
`not_estimable` disposition for all three families, preserving their existence.
A zero-admitted-case bundle remains a disposition report, not a scoreable result
or evidence of a qualified cohort. No source defect is converted to a silently
smaller family cohort. Failures do not return a partial successful bundle, and
construction does not mutate its input.

The declared-grid commitment is only a keyed identity for the supplied source
`layout` value. It neither reconstructs coordinates nor proves equivalent
physical layouts across recordings. That requires independent source evidence.
Likewise, feature commitments bind declared axes rather than establish
anatomical correspondence. The constructor cannot authenticate recordings,
clinical decisions, clocks, target truth, provider isolation or author-code
compatibility from supplied Python values.

## Scientific contract preserved

The original source pins are DANDI `001612/0.250927.1801` and author revision
`19fe755ce3b7e2b6d3c6c5f4afccda2829af303d`. The complete declared population is
61 files/15 mice; the original 52-session/13-mouse stimulation subset accounting
is retained, although this component handles NEURAL-043 only. Eligible counts
remain unknown. Generated control rows do not establish source population size.

Keep the retrospective tracking-onset interval `[-0.5,-0.1)` with complete
exposure/preprocessing support, full ordered 16/25-direction spaces,
whole-target-block splits with adjacent-block embargo, and separate
layout-specific held-mouse transfer with independently established anatomical
alignment. All original feature arithmetic and training-only references remain
unchanged. Mouse-macro balanced accuracy and log loss, paired
neural-minus-history and combined-minus-history endpoints, layout/split/access
mode separation, dispositions and small-mouse uncertainty limitations remain
owned by the existing scorer. This is not an author decoder reproduction or a
new neural performance result.

All 22 original gates remain open: complete release identity, full mouse/session
population, NWB mapping, ROI-region identity, cross-epoch ROI identity,
exposure/clock alignment, tracking movement onset, calcium processing temporal
support, target-grid identity, stimulation assignment schedule, artifact mask
and power units, independent tuning split, protocol selection, code license,
private packet separation, provider sandbox/resource owner, native dependencies,
reference/controls, scorer replication, scientific qualification, central
registration and publication. The original `programme.run` and `programme.score`
remain inactive. The component does not change the task registration count.

## Generated controls

`test_matched_packets.py` contains 20 named generated controls. They cover both
native class widths, exact original matrix/packet parity, complete fold/family
closure, source-identity duplication/overlap, consistent versus inconsistent
order, training targets, axes, declared grids, source and packet pins, shared
non-estimable dispositions, private canaries, genuine cross-fold training/query label reuse, case-and-family-local exposure, detached-return mutation, bounded projection and unchanged scorer output.
Generated uniform probabilities are scoring controls, not model results.

Run only within the selected bounded control allocation with existing NumPy and
SciPy, using `N043_ORIGINAL_SOURCE_ROOT` for the six-file closure and
`N043_CONTROL_SCRATCH` for an explicitly owned scratch directory. No data
acquisition, scientific preparation, fitting, model call or provider launch is
performed. A real subprocess timeout and original output/exit/RSS evidence
belong to the operator's verification receipt. A measured RSS value is not a
hard memory-isolation guarantee.

The frozen first private version incorrectly described the aggregate bundle as
participant-visible. Independent review rejected that exposure before source
acceptance. This version adds the explicit case-and-feature-family projection;
the original numerical packet construction remains unchanged.
