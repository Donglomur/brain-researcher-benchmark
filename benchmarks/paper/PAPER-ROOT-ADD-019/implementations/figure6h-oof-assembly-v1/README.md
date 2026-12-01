# Figure 6h candidate out-of-fold assembly

This conditional operator component connects the existing original-fold participant
inputs to the unchanged Figure 6h prediction scorer. It accepts all ten supplied
folds and emits the existing `ach_fig6h_oof_predictions_v1` **candidate** bundle in
original session/trial order, with all eleven settings. It does not fit a model,
create folds, repair source labels, calculate the source-author native losses or
score a comparison. Authentic inputs and scientific qualification remain unresolved.

`assemble(manifest, fold_inputs, receipts, responses, candidate_plan)` returns the
bundle. The first four arguments use the existing OOF manifest, ten existing
participant inputs, ten trusted operator receipts, and ten candidate responses.
Fold collections and response sessions/trials may arrive in any order. The inputs
and receipt mappings must retain the exact order emitted by `prepare_fold`.

The operator-owned candidate plan has exactly:

```json
{
  "schema": "ach_fig6h_candidate_plan_v1",
  "task": "PAPER-ROOT-ADD-019",
  "program_sha256": "<64 lowercase hexadecimal characters>",
  "setting_ids": ["<eleven distinct ordered nonempty identifiers>"]
}
```

The example setting list above describes the required eleven identifiers; it is
not a valid one-setting plan. A response has exactly `schema` equal to
`ach_fig6h_fold_predictions_v1`, `task`, integer `held_out_fold`, the public
`participant_input_sha256`, `program_sha256`, `setting_ids`, and `sessions`.
Each session has exactly its public `session_id` and `trials`. Each trial has its
public held-out `trial_id` and `predictions`, an eleven-element list of integer
binary classes in the declared setting order. Labels, probabilities, abstentions,
training-row answers, duplicate or missing/extra support are refused. Session and
trial identifiers are the aliases from that fold's input, not original identities.

The assembler checks manifest and public-input digests against trusted receipts,
cross-fold source panel/projection/cohort digest agreement, exact original row/fold
joins, training labels, and identical neural rows and feature columns across folds.
It checks participant program/settings declarations against the operator plan.
Receipt source hashes are opaque operator evidence references: there is no claimed
derivation between `preparation_sha256` and the source-panel or projection hashes.
It does not receive the native export and cannot independently authenticate those
references. Matching hashes and identifier counts establish consistency only.

All ten receipts, the manifest, candidate plan and assembled output remain operator
private. Responses originate from the participant; receipts and the plan must be
supplied through trusted operator custody. Never accept participant-supplied receipt
files as authority. A matching program hash does not prove the program executed or
was frozen before outcome access. A changed candidate plan requires independent
operator admission; the assembler provides no admission service.

**Each fold requires a fresh isolated worker with no shared state, file access or
communication.** Other folds' training labels reveal a fold's held-out labels.
Pseudonyms cannot prevent matching neural arrays across folds. This tool runs in the
operator context after response collection and does not create an execution or
permissions boundary. It must not deliver its private aggregate inputs to workers.
Paper+data and paper+data+author-code may use this same conditional assembly route;
their execution, code-access separation, matched budgets and freeze custody remain
external and unqualified.

For operator-controlled files, invoke `assemble.py` with `--manifest`,
`--candidate-plan`, `--output` and exactly ten repetitions of
`--fold-artifacts INPUT RECEIPT RESPONSE`. JSON loading reuses the existing strict
loader, including duplicate-key/nonfinite-number refusal. The output uses exclusive
creation and cannot overwrite an existing file. The output directory must already
exist and have appropriate operator-only permissions; this CLI does not set them.

The original eighteen-session/eight-rat roster, original folds, source example
traces, native author losses and baseline remain unrecovered or unqualified. The
source threshold spelling, mutating-index labels, inclusive quartile ties, SD/SEM
conflict and best-of-eleven selection bias are unchanged. This component admits no
reproduction, improvement, independent-test generalization, cross-rat transfer,
whole-paper causal demixing, SOTA claim, readiness promotion or new benchmark.

`python3 -I -S -B test_assemble.py` runs only generated controls. Its in-memory
fixture passes the unchanged projection and fold exporter for all 18 sessions,
eight invented rats, five units and 21 trials per session across ten unequal folds.
The assembled eleven-setting bundle is consumed by the unchanged candidate scorer.
Adversarial controls cover support, identities, hashes, maps, neural/feature
consistency, labels, program/settings, binary predictions and CLI serialization.
The CLI check mocks filesystem access, so it establishes argument/serialization
behavior, not real filesystem isolation or permission enforcement.

This new source component requires explicit reviewed source/CI enrollment by the
integrator. Its existence does not change canonical task or outcome admission.
