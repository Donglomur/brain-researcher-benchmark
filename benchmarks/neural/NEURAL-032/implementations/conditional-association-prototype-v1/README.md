# Conditional association: preparation and report prototype

This package provides operator-side preparation, reference calculations and numerical scoring for NEURAL-032. It implements a new benchmark convention, not the source paper's statistical model. The registered task remains unqualified; this component adds no benchmark or scientific result.

## Model and projected inputs

The numerical engine consumes frozen binary64 inputs and uses exact rational arithmetic. It fits mouse intercepts and five terms: baseline log-volume B, movement amplitude A, compartment C, deposited local coactivity L, and C*L. C is -1/2 for basal and +1/2 for apical. A row from mouse m has weight 1/(M*n_m), giving each mouse equal total weight. The full fit has 20 declared mice; whole-mouse deletions have 19. Exact rank five is required, with residual degrees of freedom N-M-5. No regularized or floating-rank fallback is used.

The primary report contains five coefficients, 20 intercepts and two local slopes. Each of 20 deletion reports compares five coefficients and five exact changes from the full fit. Optional deletion-intercept display overflow does not invalidate its required coefficient family. Weighted residual error has separate availability. Agreement uses exact discrepancy divided by 1e-9 + abs(reference)/1e7; unavailable results are not numerical successes.

The row builder starts after the historical binary64/null projection. It cannot recover original dtypes or distinguish NaN from infinity. It preserves all rows, exclusion reasons, mouse identities, flag representation semantics and signed predictors. Both visits apply the declared lifecycle exclusions, including Shaft Spine: an explicit benchmark convention. Positive volumes produce separate math.log values, then their exact rational difference is rounded once to binary64. It never uses log(followup/baseline). These are operational transforms, not exact-real logarithms or verified physical units.

## Library interface

The n032_exact_prototype modules expose core.fit and core.leave_one_mouse_out; grading.grade_terms, grade_wrss and grade_deletions; projected_rows.prepare_rows; and complete_report.make_context and complete_report.grade_report.

The operator constructs a context from its prepared rows and an asserted packet digest. Context construction validates the prepared structure and computes exact full/deletion references internally, without replaying logarithms. grade_report validates strict candidate JSON bytes and compares the complete report against that context without refitting. See [REPORT_CONTRACT.md](REPORT_CONTRACT.md) for the interface, report shape and grading semantics.

Identity, support, rank or df mismatches suppress all numerical grading. Valid but incorrect availability/status claims are handled within their families; they do not automatically suppress other independently gradeable families. An unavailable primary may coexist with valid WRSS. Matching unavailable dispositions is not a numerical result.

## Generated checks and evidence

After binding the reviewed commit and source closure through maintained CI, run standard-library discovery from this directory:

    python3.11 -I -S -B -m unittest discover -s . -p 'test_*.py' -v

SOURCE_MANIFEST.json records the current package hashes and 68 exact method IDs: 24 numerical/grading, 16 projected-row and 28 complete-report methods. It is a source inventory, not executed-byte attestation. Maintained CI must bind the complete discovery route, enforce the expected count and zero skips, and retain fresh evidence. No custom launcher is added.

Three unchanged raw logs record separate earlier generated-fixture runs: the 24 numerical/grading methods with 121 subtests, the 16 row-construction methods with 162 subtests, and the 28 report methods in 6.906 seconds. The report run did not separately count subtests. These are component controls, not participant or authentic-data experiments.

The report fixture is packaged as report_fixtures.py to avoid collision with the existing fixtures.py. Only the corresponding import in test_complete_report.py changed; all other tested Python bodies and all raw logs retain their bytes. The manifest records the original test hash and adaptation. The adapted report module and combined 68-method discovery command have not been executed in this package. The separate logs do not attest that command or imply a combined timing.

## Remaining boundaries

Authentic release still needs the exact scientific roster, original projection and hierarchy sidecar; authenticated transform execution and packet construction; production report admission bound to that authentic material; and matched participant interfaces and budgets. Scientific lineage, chronology, calibration and construct validity remain unresolved.

A future evaluation must define permitted participant inputs and protect reference reports and evaluator-only materials. The context and detailed grading diagnostics belong to the operator; they may disclose reference values and are not participant feedback. This library is not a sandbox or an execution attestation system. Publishing it is not a native-versus-program experiment, proof of contamination resistance, original-paper reproduction, or evidence of native neural-signal understanding. Exact coefficient calculation is an analytical capability; interpretation claims require separate participant-level evidence.
