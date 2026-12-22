---
name: audit-inventory
description: 'Audit collected zyBooks inventories, provenance, and collection completeness.'
disable-model-invocation: true
---

# Audit zyBooks inventory

Apply [AGENTS.md](../../../AGENTS.md), [metadata scheme](../../../docs/metadata-scheme.md), and [collection guide](../../../docs/collection-guide.md). Inspect the actual tree and relevant source records. Distinguish active, historical, pending with collected content, and title-only scaffolds. Check content rather than judging completeness by path or file size alone.

Check YAML syntax and field types when a parser is available, placeholders, missing or conflicting release/configuration metadata, duplicate headings/keys, source references, book IDs, actual ToC entries, supporting-file paths, version-guide consistency, and collection notes. Distinguish errors, warnings, and legitimate unknowns. Do not fabricate missing values or silently resolve contradictory publisher sources. Check references locally where possible; avoid unauthorized external retrieval.

Return an audit summary and prioritized findings table (path, severity, observed issue, evidence, recommended fix, and validation required). Suggest collection priorities for the supplied course/program scope when relevant. State which checks were actually run and which could not be performed. Do not modify or move files unless explicitly requested.
