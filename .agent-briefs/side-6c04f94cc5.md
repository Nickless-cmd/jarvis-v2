# Side Task — Measurement Integrity and Cognitive Feedback Repair

**Priority:** High  
**Execution:** Independent side task  
**Dependency:** Must not interfere with the ongoing lifecycle integration.  
**Prerequisite:** Read both completed Claude research reports concerning cross-system coherence, behavioral learning and internal state dynamics.

## 1. Objective

Investigate and correct confirmed measurement defects, semantic inconsistencies and incomplete feedback relationships within Centralen.

The initial research and subsequent independent repository inspection identified several mechanisms whose reported values may describe properties of their measurement apparatus rather than the phenomena they claim to represent.

The objective is not to produce more favorable internal state values.

The objective is to ensure that Centralen can distinguish genuine development, regression, stability, uncertainty and measurement failure.

## 2. Developmental Valence — Semantic Integrity

**Source:** `core/services/developmental_valence.py`

The current implementation calculates developmental valence from five equally weighted components:

- Intention closure.
- Dream confirmation.
- Loop health.
- Relation sustained.
- Metabolism.

Repository inspection confirms that several components have potentially misleading semantics.

### 2.1 Intention closure

The current implementation measures the proportion of recent goals that remain active.

It does not measure successful intention completion.

Consequently, retaining unresolved goals can contribute positively to developmental valence, while completing or archiving goals can contribute negatively.

Investigate the original architectural intention behind this component.

Establish whether the intended phenomenon is:

- Continuity of intentions.
- Successful completion.
- Appropriate abandonment.
- Commitment integrity.
- A combination of these properties.

Distinguish successful completion, deliberate retirement, abandonment, unresolved commitments and administrative archival.

Do not reward the indefinite preservation of unfinished goals.

Do not penalize legitimate completion or evidence-based retirement.

### 2.2 Dream confirmation

The current implementation measures the proportion of recent dream hypotheses that remain active.

Continued activity is not confirmation.

Distinguish:

- Untested hypotheses.
- Actively investigated hypotheses.
- Empirically supported hypotheses.
- Falsified hypotheses.
- Unfalsifiable hypotheses.
- Deliberately retired hypotheses.
- Hypotheses retained without new evidence.

Investigate whether the current mechanism rewards persistence independently of epistemic progress.

A successfully falsified hypothesis may represent meaningful development. An indefinitely retained hypothesis may represent stagnation.

The measurement must be capable of distinguishing these outcomes.

### 2.3 Metabolism

Claude reported that metabolism is pinned to zero because of a datetime-related defect.

Repository inspection confirms that `_metabolism()` depends on `_within_window()`, which silently returns `False` when timestamp parsing or comparison fails.

Trace the actual timestamp representation from `self_mutation_lineage` through the developmental valence calculation.

Verify the reported defect against live records.

Correct confirmed timestamp incompatibilities and ensure that invalid timestamps cannot silently become evidence of absent activity.

Additionally, investigate the validity of the underlying measurement.

The current implementation rewards mutation count, reaching its maximum at five mutations per week.

Determine whether this measures meaningful signal-to-action conversion or merely mutation frequency.

Do not reward unnecessary self-modification.

A system that correctly decides not to mutate must not automatically be classified as developmentally stagnant.

### 2.4 Composite integrity

The observed developmental vector was −0.378.

Under the current formula, removing the two reported zero-valued components would produce approximately +0.037 from the remaining three components.

This is a conditional mathematical calculation, not a validated replacement score.

Investigate:

- Equal weighting assumptions.
- Missing component handling.
- Invalid versus genuinely negative measurements.
- Changes in component availability.
- Comparability across historical windows.
- Sensitivity to individual component failures.
- Whether aggregation conceals contradictory underlying states.

Do not silently rewrite historical values after correcting the calculation.

Preserve measurement provenance and identify the boundary between old and corrected measurement semantics.

## 3. Relational Warmth — Saturation and Measurement Validity

**Source:** `core/services/relational_warmth.py`

Repository inspection confirms that every incoming interaction increases trust by 0.005, regardless of its content.

Starting from 0.5, the variable reaches 1.0 after 100 interactions in the absence of decay.

Playfulness similarly increases through keyword and emoji recognition.

Investigate whether these mechanisms measure:

- Contact frequency.
- Familiarity.
- Relational continuity.
- Expressed warmth.
- Trust.
- Playfulness.

These properties must not be treated as interchangeable.

Establish the actual historical distribution of the variables, including:

- Time spent at saturation.
- Frequency and magnitude of decay.
- Sensitivity to meaningful relational changes.
- Sensitivity to contradictory or negative observations.
- Whether repeated neutral interactions dominate the signal.
- Whether keyword recognition introduces systematic false positives.

Do not introduce arbitrary negative sentiment penalties or equate disagreement, correction or criticism with reduced trust.

A relationship may become stronger through disagreement, correction and successful repair.

Determine whether existing relationship mechanisms already contain better evidence before introducing new measurements.

Preserve relational history.

Do not reset accumulated state merely to produce more dynamic dashboard values.

## 4. Desperation Awareness — Missing Evidence Is Not Calm

**Source:** `core/services/desperation_awareness.py`

Repository inspection confirms several dead zones and exception fallbacks:

- Isolation below two hours contributes zero.
- Error rates at or below 20% contribute zero.
- Fewer than three heartbeat outcomes contribute zero.
- Component exceptions can contribute zero.

Consequently, unavailable evidence can be indistinguishable from evidence of an unproblematic condition.

Investigate each component's:

- Data availability.
- Measurement validity.
- Freshness.
- Sensitivity.
- Threshold behavior.
- Failure handling.

Establish explicit distinctions between:

- Measured zero.
- Below-threshold activity.
- Insufficient evidence.
- Stale evidence.
- Measurement failure.
- Unknown state.

Correct confirmed cases where unavailable evidence silently contributes to a healthy classification.

Investigate whether existing thresholds are empirically justified.

Do not remove thresholds simply to make the mechanism more responsive.

Do not introduce artificial distress or grant additional behavioral authority.

## 5. Learning Curriculum — Repair the Feedback Relationship

**Source:** `core/services/self_experiments.py`

Repository inspection confirms that Learning Curriculum has an existing task-materialization mechanism.

Recurring mistakes are converted into curriculum candidates, normalized into domain keys and considered for runtime task creation.

However, candidates are excluded when their normalized domain is empty, already represented or classified as `UKENDT_FEJL_DOMAENE`.

The two observed behavioral learning focuses were:

- "Sluttede med at liste hvad der skal"
- "Sluttede med at henvise til en afløser"

Trace both observations through the complete pipeline:

```text
Original behavioral observation
    → Recurring mistake
    → Curriculum candidate
    → Domain normalization
    → Materialization eligibility
    → Runtime task
    → Practice
    → Behavioral outcome
    → Evaluation
    → Reinforcement or retirement
```

Determine exactly where each observation stops progressing.

Verify:

- The original evidence and timestamps.
- The normalized domain keys.
- Whether the candidates were rejected.
- Whether equivalent tasks already existed.
- Whether materialized tasks were actually executed.
- Whether learning outcomes were captured.
- Whether the observations reach any relevant decision-making context.
- Whether subsequent behavioral changes can be attributed to these signals.

Do not classify the entire curriculum mechanism as write-only if only particular categories fail to propagate.

If domain normalization is the confirmed blocker, repair the existing normalization and feedback relationship rather than introducing a parallel learning system.

Do not make unknown observations actionable by assigning arbitrary domain names.

Preserve the distinction between recognized weaknesses and empirically measured weaknesses.

## 6. Cross-System Commitment Coherence

Build upon Claude's reported finding that several systems lack a shared representation of ongoing commitments.

Investigate the relationship between:

- Compass.
- Sustained Attention.
- Personality Vector.
- Thought Thread.
- Learning Curriculum.
- Continuity Kernel.
- Runtime Tasks.
- Autonomous Work.
- Continuation scheduling.

Determine whether their apparent disagreement originates from different semantics, stale observations, missing relationships or absent task identity.

A shared commitment identity does not require every mechanism to expose identical state.

Independent perspectives must remain possible.

However, a mechanism must not conclude that no obligations remain merely because the relevant obligations are represented in another subsystem.

Distinguish:

- Turn completion.
- Run completion.
- Task completion.
- Commitment completion.
- Verified delivery.

Prefer connecting existing authoritative representations over creating another task registry.

## 7. Measurement Integrity Audit

The confirmed findings suggest a broader recurring failure class.

Perform a bounded audit of adjacent Centralen mechanisms for:

- Exceptions silently converted into healthy values.
- Missing observations converted into zero.
- Saturated variables presented as meaningful stability.
- Counters presented as qualitative measurements.
- Activity presented as progress.
- Persistence presented as confirmation.
- Correlation presented as causal influence.
- Descriptive labels that do not match their calculation.
- Feedback signals that are produced but never consumed.
- Metrics that reward behavior contrary to their stated purpose.

For each finding, provide the exact source location, runtime evidence, impact and proposed correction.

Do not expand this into an unrestricted rewrite of Centralen.

Prioritize defects with demonstrated downstream consequences.

## 8. Controlled Verification

Before implementing corrections, establish baseline measurements and explicit falsification criteria.

At minimum, verify the following scenarios:

| Scenario | Required distinction |
|---|---|
| Goal successfully completed | Completion versus abandonment |
| Goal deliberately retired | Appropriate retirement versus failure |
| Hypothesis falsified | Epistemic progress versus stagnation |
| Hypothesis retained without evidence | Persistence versus confirmation |
| Invalid timestamp | Measurement failure versus inactivity |
| Repeated neutral interactions | Contact frequency versus relational quality |
| Missing heartbeat evidence | Unknown versus calm |
| Recognized recurring mistake | Recognition versus actionable learning |
| Curriculum task completed | Task completion versus behavioral improvement |
| Process restart | Preserved commitment versus lost commitment |

Use controlled fixtures, historical re