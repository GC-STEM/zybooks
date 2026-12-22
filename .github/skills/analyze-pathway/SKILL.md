---
name: analyze-pathway
description: 'Analyze curriculum coverage, resource overlap, and progression across courses.'
disable-model-invocation: true
---

# Analyze pathway alignment

Apply [AGENTS.md](../../../AGENTS.md) and [mapping methodology](../../../docs/mapping-methodology.md). Use the supplied pathway, course versions, target requirements, and resource mappings or adoption evidence. If some inputs are missing, identify the limits and perform only the comparisons supported by the available data.

Identify shared sections and potential semantic overlap, compare scope, depth, cognitive demand, instructional role, prerequisites, sequencing and assessment expectations. Distinguish actual mapped/adopted resources from candidate resources. Identify potential gaps and opportunities for reinforcement, progression, transfer, and differentiation. Do not infer actual course duplication from book similarity alone.

Return a matrix with pathway/course pair, affected target(s), exact source resources and evidence, overlap or gap classification, rationale, proposed action, review status, and evidence needed. Include a prioritized summary of findings and state missing course data, unknowns, and limitations from resources outside zyBooks. Any counts must have explicit denominators. Do not change curricula or source files.
