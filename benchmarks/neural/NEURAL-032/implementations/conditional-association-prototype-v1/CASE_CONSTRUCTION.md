# NEURAL-032: construction evidence for one cohort

On 1 December 2026, one authentic participant case was constructed from the prepared NEURAL-032 source data under the frozen numerical contract. The operation completed in one attempt and produced a participant packet, an operator reference report and grading-control results. This establishes a concrete case-construction milestone. It does not establish that an AI solved the case, reproduced the source paper, improved a published result or understood raw neural signals.

The task context is recorded in [the task definition](../../task.json). The [component overview](README.md) and [case-export contract](CASE_EXPORT.md) describe the implementation and its interfaces. This note reports the construction event without publishing reference coefficients or other hidden numerical answers.

The [source study by Wright, Hedrick and Komiyama](https://www.science.org/doi/10.1126/science.ads4706), published in *Science* on 17 April 2025, examined synaptic plasticity across dendritic compartments during mouse motor learning. Its [associated Zenodo v2 record](https://zenodo.org/records/15047046) provides data and code. These citations identify the study and deposition; matching the preserved prepared inputs to the cited release remains a separate provenance requirement. Release lineage alone does not establish archive byte equivalence.

## Cohort accounting

| Quantity | Observed count |
| --- | ---: |
| Source members | 27 |
| Recorded mouse identifiers | 20 |
| Total rows represented | 1,143 |
| Rows eligible for the declared fit | 715 |
| Excluded rows retained with reasons | 428 |
| Constructed cohort cases | 1 |

Excluded rows remain represented in the packet; they were not silently removed from its accounting. Eligibility is a property of the frozen preparation rules, not a claim that excluded observations lack scientific value. The recorded mouse identifiers organize the computation. Their presence alone does not verify the biological hierarchy or establish independent biological sampling.

The full fit used the 715 eligible rows and the declared five-column design, with a separate intercept for each mouse. Its centered design had rank five and 690 residual degrees of freedom. The contract gives each mouse equal total row-weight mass; this does not imply equal information about every coefficient.

All 20 prescribed leave-one-mouse-out fits also had rank five and defined outputs. Each deletion retained the other 19 mouse identifiers. These results establish that the specified full and single-deletion calculations were computable under the contract. Rank and defined status do not establish numerical conditioning, coefficient agreement, effect direction, effect magnitude or statistical significance. Assessing stability requires the actual full and deletion estimates and a comparison fixed before inspecting favorable outcomes.

## A limitation in compartment support

Only two recorded mice had eligible rows from both compartments: JW153 had 21 apical and 37 basal rows; JW168 had 34 apical and 33 basal rows. Eight other mice contributed eligible apical rows only, and ten contributed eligible basal rows only.

In the declared model with mouse intercepts and within-mouse centering, only those two mixed-compartment mice directly supply nonzero centered compartment-main-effect variation. This is an important limit on the design's support. It does not mean the fitted adjusted compartment coefficient depends exclusively on those two mice: the remaining mice can affect the shared covariate and interaction adjustments. Nor does equal total weighting make all mice equally informative about that coefficient.

Every single-mouse deletion retains at least one mixed-compartment mouse. These runs therefore do not evaluate joint removal or quantify its effects on the fitted coefficients. No such additional fit is reported here. The available support metadata also do not establish causal effects or justify treating row counts as independent biological replication.

## What the controls established

The reference report agreed with its expected metadata and numerical grading checks. A report paired with the wrong packet was rejected at the metadata boundary, and its numerical grading families were suppressed. These checks show that the constructed case follows the packet/report binding rule and that the exercised wrong-packet control did not receive numerical credit.

The reference was derived by the construction implementation. Its successful grading is an internal consistency check, not an independent reproduction of the source paper or a validation of biological truth. No participant model ran during this construction event.

The exporter integration configures 85 component tests alongside 25 existing task tests, for 110 software tests. That count is separate from the one constructed cohort and its 20 dependent deletion analyses. Neither tests nor deletion fits multiply the number of independent benchmark cases. Hosted test execution is reported through the publication evidence rather than inferred from the configured count.

## Remaining qualification

This construction event did not establish original-paper equivalence, physical calibration, source chronology or the biological hierarchy. Those limitations must be resolved or retained explicitly in the scientific task description. Construction also supplies no model-performance estimate, difficulty calibration, native-understanding result or improvement over a published method.

Delivery isolation is a separate validation step and is outside the evidence reported here. Future participant comparisons must preserve the same case and declared evidence across conditions, keep operator answers out of participant access, and distinguish permitted tool use from restricted interpretation. Scientific claims require their own matched evaluation and evidence; successful export and grading controls are the foundation for that work.
