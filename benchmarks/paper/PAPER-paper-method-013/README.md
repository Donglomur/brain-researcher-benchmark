# An end-to-end recurrent compressed sensing method to denoise, detect and demix calcium imaging data

[Paper research](../README.md) · [All benchmarks](../../README.md)

- **Task ID:** `PAPER-paper-method-013`
- **Track:** Paper research
- **Registration:** Original canonical specification
- **Declared specification status:** Design ready
- **Scientific and submission readiness:** Unknown

The `task.json` in this folder is the authoritative registered definition. Implementation artifacts below are assigned explicitly by the registry; their scope may be narrower or alternative, as described in each scope note. Source presence is not evidence of successful execution or complete scientific qualification.

## Separate paper outcomes

The current definition supports two independent outcomes: recreate the original findings and exceed them on the same task. Each uses matched paper+data and paper+data+author-code conditions. Contract eligibility and declared protocol availability do not establish a delivered runtime or scientific result.

- [Original-finding reproduction contract](reproduction.v1.json)
- [Paired outcome protocols](outcomes.v1.json)
- [Preserved definition before dual outcomes](historical/task.pre-outcomes.v1.json)

| Outcome | Information condition | Endpoint eligibility | Protocol status | Declared availability | Scientific outcome |
| --- | --- | --- | --- | --- | --- |
| Reproduction | Paper data | source\_unresolved | unresolved | unresolved | Unknown |
| Reproduction | Paper data author code | source\_unresolved | unresolved | unresolved | Unknown |
| Improvement | Paper data | design\_ready | unresolved | unresolved | Unknown |
| Improvement | Paper data author code | design\_ready | unresolved | unresolved | Unknown |

Author-baseline replay and historical reconstruction attempts retain their original scopes. They are not promoted to qualified AI reproductions or improvements by these contracts.

## Current paper-improvement objective

**Improvement outcome:** surpass the source-paper result on its exact original task, with a justified meaningful effect and predeclared uncertainty rule. Paper reproduction is a separate first-class outcome; this currently bound contract assesses improvement.

**Disposition:** design\_ready. The original ten-video experimental task, ordered segmentation metric and numeric source baseline are recoverable. Native assembly, checkpoint/reference equivalence, baseline replay and a protected improvement episode remain incomplete. The existing post-assembly evaluator is useful infrastructure but does not establish a ready same-task comparison.

- [Source-grounded improvement contract](improvement.v1.json)
- [Preserved historical task definition](historical/task.pre-improvement.v1.json)

Within the existing improvement contract, historical graders and pilot scores retain their calibration role. They are not automatically qualified reproductions or improvements. Published paper results, reproduced author baselines, and verified current SOTA are separate claims. A new split, easier inputs, smaller cohort or changed metric is an extension.

## Recorded public evidence

Each record keeps the scope of its original report. It is not current runtime qualification.

- [Annotation representation provenance](docs/provenance/annotation-comparison-20261124/PROVENANCE_RESULT.json): Four annotation pairs and all 1,050 ROIs per source match in order and multiplicity under axes swap plus zero padding at (0,0); all eight declared conditions remain. This is annotation correspondence, not model performance.
- [Paper source preparation](../../../docs/status/deepcaimx-source-preparation-20261116.json): Authenticated conversion of all ten original manual ROI files and complete-panel identity/empty segmentation arithmetic controls, plus bounded movie-header and inert checkpoint configuration inspection. No movie-to-mask model or author baseline was executed.

Inspect conditions, metrics and limits with `python3 scripts/neurobench.py evidence PAPER-paper-method-013`. Programme evidence does not establish direct interpretation.

## Specification and implementation

- [Authoritative task specification](task.json)
- Specification identity: 30486 bytes; SHA-256 `6d7f822807d07fd3e4641e1e2657d49ef2d4c64683012781dbdbac6a67258b29`.

No legacy runtime declaration is linked to this registered ID. The current implementation artifacts are listed separately below.

## Task documentation

- [Initial evaluator and source requirements](docs/initial-evaluator-v1.md)
- [Four-pair annotation comparison provenance result](docs/provenance/annotation-comparison-20261124/PROVENANCE_RESULT.md)
- [Four-pair annotation comparison machine-readable evidence](docs/provenance/annotation-comparison-20261124/PROVENANCE_RESULT.json)

## Implementation artifacts

- [Initial evaluator v1](implementations/initial-evaluator-v1) — Calibration only.
  Scope: Post-assembly mask and trace evaluation across ten fixed recordings using strict IoU greater than 0.5 segmentation metrics, common-detected-neuron trace correlations and paired runtime summaries, plus a tile geometry planner. Native frame/crop mapping, patch assembly, checkpoint/reference identity, donor/tuning partitions, rights and operational protected-reference isolation remain held. Scientific qualification is unknown. Retained historical reproduction/calibration component; this implementation does not establish source-paper improvement success.
- [Streaming input v1](implementations/streaming-input-v1) — Source movie input and released output adapter.
  Scope: Bounded original-movie slab input, complete ten-recording tile traversal and released output-field decoding. Generated controls support source construction; raw crop/origin authentication, paper-equivalent checkpoint linkage, authentic model execution and scientific reproduction or improvement remain unestablished.
- [Segmentation comparison v1](implementations/segmentation-comparison-v1) — Reviewed source component.
  Scope: Source-authenticated paired segmentation comparison over the original ten-video panel, preserving both score vectors and each signed candidate-minus-baseline F1 difference with 27 generated controls. Supplied method outputs and descriptive arithmetic do not establish native author reproduction, matched checkpoint or assembly, physical movie/frame mapping, protected access, fair budgets, donor-aware uncertainty, meaningful scientific improvement or readiness. The task remains design\_ready and not\_qualified\_by\_binding. The source\_commit names the accepted derivation base only; all four new component files were absent there and are introduced by the later publication. Existing dependency evidence is restricted to that valid base.
- [Source panel v1](implementations/source-panel-v1) — Original panel source preparation and scoring.
  Scope: Original ten-video Allen ROI conversion and full named-panel scoring with 1563 source ROIs and eight unique donors. Repeated recordings from the same donor remain clustered for uncertainty. Source inspection exposes the available checkpoint architecture mismatch and unresolved crop/frame origin; conversion and fixed software controls do not establish the original author baseline, model inference or same-task paper superiority.

Package-local task IDs do not override this registered definition; ownership links alone do not establish equivalent scientific scope.

## Public source citations

- [Code](https://github.com/AllenInstitute/AllenSDK/wiki/Use-the-Allen-Brain-Observatory-%E2%80%93-Visual-Coding-on-AWS)
- [Code](https://github.com/KangningZhang/DeepCaImX/tree/v1.0.0)
- [Code](https://pmc.ncbi.nlm.nih.gov/articles/PMC12327232/)
- [Code](https://raw.githubusercontent.com/KangningZhang/DeepCaImX/305a4827929b2c6e82e44c5c69b2ea9d410e20a4/LICENSE)
- [Code](https://raw.githubusercontent.com/KangningZhang/DeepCaImX/305a4827929b2c6e82e44c5c69b2ea9d410e20a4/README.md)
- [Code](https://www.nature.com/articles/s42256-024-00892-w)
- [Code](https://zenodo.org/records/12650420)
- [Paper](https://www.nature.com/articles/s42256-024-00892-w)
- [Source](https://zenodo.org/records/12650420)

Citations come from the specification; their availability was not rechecked when generating this page.

Generated from the public catalog; edit the authoritative definition and regenerate instead of editing this page.
