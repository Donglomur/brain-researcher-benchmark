# Case and reference export

The case exporter freezes a complete projected preparation into participant file bytes and a separate operator reference bundle. It is an unqualified operator component. It does not establish authentic provenance, scientific validity, participant isolation or model performance.

## Interface

```python
from n032_exact_prototype import case_export, complete_report, projected_rows

prepared = projected_rows.prepare_rows(rows, members)
case = case_export.export_case(prepared)

packet_sha256 = case["packet_sha256"]
case_export.verify_participant_files(
    case["participant_files"], expected_packet_sha256=packet_sha256
)
operator_reference_bytes = case["operator_files"]["reference-report.json"]
operator_check = complete_report.grade_report(
    operator_reference_bytes, case["context"]
)
```

The result has exactly scope, packet_sha256, participant_files, operator_files and context. scope remains `unqualified_operator_component`. The file mappings contain byte values; context is a separate operator-only TrustedContext. No files are written by these calls. Returned file dictionaries remain mutable; retain the trusted digest and reverify the final participant mapping before delivery.

export_case snapshots the complete prepared structure, freezes the participant bytes, constructs exactly one reference context with make_context, and serializes that context's existing reference. It never replays logarithms. complete_report.export_reference_report(context) returns canonical report bytes without fitting, logarithms, rounding or grading; it uses the frozen reference bits and validates the complete report shape.

Only participant_files may be delivered to a participant. The entire returned object, operator_files, context, answer and detailed grading diagnostics must remain inaccessible to the participant. Python dictionaries and separate byte mappings are not a filesystem sandbox. Actual delivery and access isolation require a separate implementation and probe.

## Participant files and identity

The participant mapping has exactly these names:

| File | Contents |
| --- | --- |
| packet.json | schema, scope, contract, unit_system and the complete prepared snapshot |
| TASK.md | Fixed task instructions embedded in the exporter |
| REPORT_CONTRACT.md | Fixed participant report contract embedded in the exporter |
| MANIFEST.json | Bundle schema, payload descriptors and packet_sha256 |

The embedded participant REPORT_CONTRACT.md is distinct from this repository's component documentation. Do not substitute a repository document for those fixed bytes.

The packet schema is `neural032-participant-packet/v1`; the manifest schema is `neural032-participant-bundle/v1`. The snapshot includes every projected row, including exclusions and otherwise unused values, together with identities, flags, nulls, signed zero, frozen transforms, support and eligible engine rows. It does not reconstruct the original data types or information lost before projection.

Canonical JSON uses ASCII escapes, sorted object keys, compact separators, finite values only and one trailing LF. Each of the three payload files has a descriptor containing bytes and sha256. packet_sha256 is SHA-256 of the canonical manifest core containing exactly schema and files. The final MANIFEST.json adds packet_sha256 to that core. This digest is neither the hash of packet.json alone nor a recursive hash of MANIFEST.json.

verify_participant_files(files, *, expected_packet_sha256) requires an independently trusted expected digest and returns the verified digest string. It checks exact names and byte types, resource bounds, fixed instruction bytes, strict canonical manifest structure, every payload descriptor and the derived identity. Recomputing a manifest after changing payloads cannot replace the trusted digest. This verifies bundle identity; it does not authenticate external source data, parse the packet's scientific meaning or construct a reference.

The byte limits are 16 MiB for packet.json, 64 KiB for each small file, 17 MiB for the participant bundle and 2 MiB for the operator bundle. Snapshot limits also bound nesting, node count, strings and total text. Oversized or malformed preparations fail without a truncated or partially returned case. These limits can reject unusually large otherwise valid preparations.

## Hidden reference and report checking

operator_files contains exactly reference-report.json and binding.json. The first is the answer-bearing complete report. The binding uses schema `neural032-operator-binding/v1` and records scope, packet_sha256, the reference_report byte count and SHA-256, and scientific_qualification=false. It establishes identity relationships, not external authenticity.

The reference report preserves all 20 deletion slots and each family's disposition. A required deletion coefficient family can remain defined despite overflow in an optional nested-fit display. An unavailable primary can coexist with separately available WRSS. Correctly matching unavailable dispositions does not establish numerical success.

A report with a different, syntactically valid packet digest returns metadata disagreement through grade_report, with all numerical families suppressed. Invalid participant bundles instead raise ValueError from verify_participant_files. Resource or unexpected evaluator failures remain execution failures, not participant scores.

## Evidence and remaining work

The retained source-preparation evidence records seventeen generated control methods with 90 subtests passing once in 6.695 seconds; the unchanged raw log is evidence/case-export-controls.raw.log. These controls cover serialization, complete projected-population preservation, fixed identity and mapping separation. They do not demonstrate actual participant delivery isolation or an authentic-data result.

At that source-preparation snapshot, the combined 85-method package had not been executed. This describes retained preparation evidence, not live CI status; current CI results must be checked independently. Authentic source admission, hierarchy validation, calibrated scientific interpretation, production delivery, protected evaluator access and participant experiments remain separate work. This component demonstrates no native neural understanding, paper reproduction, improvement over a paper or scientific qualification.
