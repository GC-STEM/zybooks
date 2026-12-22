---
name: compare-releases
description: 'Compare zyBooks releases and identify mappings requiring review.'
disable-model-invocation: true
---

# Compare releases

Apply [AGENTS.md](../../../AGENTS.md), [metadata scheme](../../../docs/metadata-scheme.md), and [collection guide](../../../docs/collection-guide.md). Identify the requested book, old/new releases and configurations using collected evidence. Read inventories and publisher comparison guides where available. Preserve conflicting release dates and identify missing inputs.

Compare exact titles, numbering, placement, and documented changes. Distinguish added, removed, renamed, renumbered, moved, split, merged, unchanged-title, modified-content (only when evidenced), and undetermined entries. Allow one-to-many and many-to-one relationships. Report guide exclusions, formatting loss, and uncertainty; do not claim unchanged content merely because titles match.

Return old and new exact locators, change type, evidence, correspondence status, and potential mapping impact. If affected curriculum mappings are supplied, identify which require SME review and why. If no mapping records are available, report resource-level impact only. Do not migrate mappings, overwrite archives, or modify source files in an analysis request.
