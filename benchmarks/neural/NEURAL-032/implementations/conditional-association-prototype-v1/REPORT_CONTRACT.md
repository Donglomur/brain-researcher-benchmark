# Complete-report interface

This standard-library Python 3.11 component checks reports under a fixed operational model. Every context/result remains scoped to `unqualified_operator_component`. It does not authenticate source data, execute participant programs or qualify the scientific benchmark.

## Operator sequence

```python
from n032_exact_prototype import projected_rows, complete_report

prepared = projected_rows.prepare_rows(rows, members)
context = complete_report.make_context(
    prepared, packet_sha256=operator_asserted_packet_sha256
)
result = complete_report.grade_report(candidate_json_bytes, context)
```

Here rows and members are the operator's complete projected population under the projected_rows contract; they are not accepted from the candidate report. make_context takes exactly this prepared object plus the keyword packet_sha256. It independently snapshots and validates the prepared structure, preserves its frozen transforms, then computes the full/deletion reference internally. It never replays math.log. grade_report never refits.

The context requires 20 unique declared mice and retains all 20 deletion slots. At most 27 members and 1,143 rows are admitted structurally. Bounded synthetic populations are permitted; these bounds do not certify an authentic population. All eligible and excluded identities, per-mouse counts, overlap mice, engine rows and frozen coordinates must agree internally. The context is read-only through its ordinary API, but is not a security boundary against code running in the trusted process.

packet_sha256 is a 64-character lowercase hexadecimal operator assertion. This module does not receive packet bytes and cannot verify their digest, provenance, transform execution or biological hierarchy.

## Candidate JSON

grade_report accepts bytes only: 1 through 1,048,576 bytes, strict UTF-8 without BOM, one JSON document, maximum nesting depth 12. It rejects duplicate keys, extra/missing fields, floating JSON tokens, negative integer tokens including -0, NaN/Infinity, invalid escapes and lone surrogates. Booleans do not substitute for integers. Metadata integers are unsigned and bounded by 1,143; rank is null or 0 through 5, and df is null or a bounded count. Mouse IDs are nonempty valid Unicode strings of at most 256 characters.

Every numerical estimate is a 16-character lowercase hexadecimal binary64 encoding. It must be finite, with canonical positive zero; negative-zero encodings are rejected. Signed coefficients are allowed. WRSS must be nonnegative.

All objects have exactly the named fields. Object-key ordering is immaterial; arrays retain the context's canonical order. Every field, including null fields, is required.

| Top-level field | Required value or shape |
| --- | --- |
| schema | `neural032-complete-report/v1` |
| scope | `unqualified_operator_component` |
| contract | `neural032-operational-fixed-effects-v3` |
| packet_sha256 | Operator packet identity |
| unit_system | `neural032-operational-coordinates-v1` |
| mouse_order | All 20 mouse IDs in operator order |
| support | Complete partition and counts described below |
| primary | Full-model disposition, metadata, estimates and WRSS |
| deletions | Exactly one report for each of the 20 omitted mice |

support contains exactly total_rows, eligible_ids, excluded_ids, by_mouse and overlap_mice. The two ID lists form the complete ordered disjoint row partition. Row IDs follow the canonical member/row positions, with eight-character form mNNrNNNN. by_mouse has exactly the declared mouse IDs, each mapped to total, eligible, basal and apical counts. overlap_mice lists those with eligible rows in both compartments. A report cannot select alternate support.

primary contains exactly status, reason, n_rows, rank, df, terms and wrss. Each deletion contains the same fields except wrss. The omitted mouse is the deletion dictionary key; that slot removes its entire eligible support across both compartments. Retained n_rows, rank and df are independently checked. Candidate reports contain no repeated per-deletion support selector or reference values.

The defined primary terms dictionary has exactly 27 names:

- beta_baseline_log, beta_movement, beta_compartment, beta_local, beta_compartment_local;
- alpha_mouse:<mouse_id> for every context mouse;
- slope_local_basal and slope_local_apical.

A defined deletion terms dictionary has exactly ten names: the five beta names and delta:<beta_name> for each. Optional deletion intercepts and slopes are not report fields. Deltas are compared with exact reference differences, not differences of rounded displays.

Primary status is defined or undefined. Deletions also permit prerequisite_primary_undefined. Defined requires reason=null and the complete terms dictionary. Any non-defined disposition requires terms=null and a reason from empty_mouse_support, rank_deficient, unrepresentable_reference_output or numerical_reference_unreportable. Allowed but incorrect dispositions fail agreement; unsupported statuses/reasons or malformed conditional fields are schema errors.

wrss contains exactly status and bits. A defined WRSS requires a canonical finite nonnegative encoding. unreportable and not_computed require bits=null. Primary unavailability does not imply WRSS unavailability. A deletion's required coefficient family can remain defined when an optional intercept display overflows; its disposition must not be inferred from the nested display fit.

## Grading and failures

The complete JSON/schema is validated before metadata or numerical comparison. Valid but incorrect fixed identifiers, packet/unit identity, mouse order, support, primary n_rows/rank/df or any deletion n_rows/rank/df produce metadata mismatches and suppress all numerical grading: primary, wrss and deletions are None.

With matching metadata, those three families are handled independently. An incorrect allowed primary status/reason fails primary agreement while separately gradeable WRSS and deletion families remain available. A deletion disposition mismatch suppresses the deletion aggregate but preserves other per-slot diagnostics. No unavailable numerical family is silently assigned a perfect numerical score.

The result has exactly scope, metadata_agreement, metadata_mismatches, agreement, primary, wrss and deletions. Top-level agreement combines family agreements and may be true for correctly matching unavailable dispositions. Always inspect family availability; agreement=True alone is not numerical success or benchmark completion.

Numerical comparison uses exact rational references and tolerance 1e-9 + abs(reference)/1e7. Detailed diagnostics may contain Fraction values, exact discrepancies and reference-derived information. They are operator-side objects, not directly JSON-serializable public feedback. A future evaluation must separately define participant isolation and what feedback may be released.

Malformed candidate bytes/schema or invalid operator context raise ValueError. Resource failures and unexpected evaluator errors propagate as execution failures; they are not participant scores or mathematical undefinedness. This module provides no file/network access, subprocess execution or candidate-code execution.

## Case export

complete_report.export_reference_report(context) serializes the existing frozen operator reference into canonical complete-report bytes without fitting, logarithms, rounding or grading. Its output is answer-bearing operator material. For complete participant bytes, a separately bound hidden reference bundle and identity verification, see [CASE_EXPORT.md](CASE_EXPORT.md).
