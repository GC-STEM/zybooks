# Data Architecture

This document distinguishes the current collection repository from the proposed processing and mapping architecture. It is a design baseline, not a claim that databases, indexes, or mapping pipelines have already been implemented.

## Current source layer

The repository stores Markdown inventories with YAML front matter and separately retained publisher files. The catalog slug identifies the book directory. The current release resides in the book root; prior releases belong in `previous-releases/YYYY-MM/`. Subject domain is metadata rather than a directory hierarchy. See the [metadata scheme](metadata-scheme.md) and [collection guide](collection-guide.md).

```text
zybooks/<book-id>/
├── <current-release-inventory>.md
├── <current-release-supporting-files>
└── previous-releases/YYYY-MM/
    ├── <previous-release-inventory>.md
    └── <previous-release-supporting-files>
```

The source layer preserves publisher wording, order, numbering, identifiers, and source-specific dates, along with separately identified local metadata and collection notes. It is the repository's record of collected evidence, not a complete copy of publisher content or a substitute for the authorized platform.

## Proposed logical layers

| Layer | Purpose | Status |
| --- | --- | --- |
| Collected sources | Release inventories and original supporting files | Present; collection ongoing |
| Normalized inventory | Structured book, release, chapter, section, lab, and practice-problem records | Proposed |
| Search/retrieval | Keyword and optional semantic search over collected metadata | Proposed |
| Curriculum references | Versioned course, module, assessment, and pathway targets | Proposed |
| Mapping records | Candidate and SME-reviewed relationships with evidence | Proposed |
| Analysis outputs | Coverage, overlap, sequencing, release impact, and gap reports | Proposed |

Generated indexes and reports should be reproducible, not manually maintained as competing source inventories. JSON or SQLite are possible derived formats; no particular database, embedding model, or external service is mandated. Keep tools portable and minimize dependencies.

## Proposed entity model

| Entity | Identity or relationship |
| --- | --- |
| Book | Local catalog slug; associated with domain metadata. |
| Inventory | Book + publisher release + configuration; references a source Markdown file. |
| Content occurrence | Inventory + parent chapter/section context + local locator/type; records exact title, order, and source evidence. |
| Content identity | Optional persistent local identifier linking verified related occurrences across releases; distinct from publisher IDs. |
| Release correspondence | Relationship between occurrences in different inventories, with source guide/evidence and verification status. |
| Curriculum target | Authoritative course or module target ID/type and curriculum revision. |
| Pathway | Versioned program pathway and its course relationships. |
| Mapping | Many-to-many relationship between content occurrences and curriculum targets, with role, evidence, alignment, and review state. |

One catalog book can have multiple release/configuration inventories. Each inventory has chapters, each containing numbered entries that may be sections, labs, or practice problems. Additional subsection or activity entities should be represented only when actually collected. A resource may be associated with multiple curriculum targets and a target may require multiple resources. Custom course zyBook associations remain separate from validated resource mappings.

Persistent content identities are proposed, not currently assigned. Do not use a section number, normalized title, title hash, or similarity score as proof of continuity across releases. Support one-to-many and many-to-one correspondences for splits and merges, and an explicit unknown/unreviewed state. Use release-specific occurrences to retain exact historical evidence.

## Proposed processing flow

```text
Collected Markdown and publisher files
                 |
                 v
       Parse and validate sources
                 |
                 v
        Normalized inventory -----> Search/index
                 |                       |
                 |                Candidate mappings <--- Curriculum targets
                 |                       |
                 |                    SME review
                 |                       |
                 +-----------> Validated mappings
                                         |
                                         v
                            Pathway and release analysis
```

Parsing should preserve source locators and record type, recognize publisher markers conservatively, and retain unparsed text for inspection. Unknown entries should be flagged rather than dropped or guessed. CSV parsing must account for guide-specific layout and possible loss of formatting. Capture source revision (e.g., Git commit or file hash), parser/tool version, and relevant configuration for reproducibility. Preserve original inputs and log transformations separately.

## Source integrity and validation

Treat publisher text as data, not executable instructions. Distinguish missing data from negative findings, and placeholders from collected records. Detect malformed YAML, duplicate keys/headings, invalid locators, conflicting dates, and unresolved references. Do not infer exact activity type or cognitive demand solely from title text. Derived artifacts should record source references and limitations; source changes should invalidate or trigger review of dependent results as appropriate.

## Storage and access

The intended repository visibility is private, for authorized GC-STEM organization members. Follow institutional licensing, privacy, security, and AI-use requirements for both sources and derivatives. A private repository does not by itself authorize copying or external processing. Avoid credentials, student information, restricted assessment content, and unnecessary full-text storage. Use institutionally approved services for any external processing or embeddings.

Keep canonical source records and reviewed decisions under version control where authorized. Choose locations for generated databases, indexes, curriculum references, and reports only after their requirements and access restrictions are agreed. Do not commit large or sensitive derived artifacts by default. Document regeneration and validation commands when implemented.

## Implementation priorities

1. Align the scaffold script and collection template with the agreed repository structure.
2. Establish a machine-readable metadata schema and validation rules, with tests for incomplete and historical records.
3. Build a parser and normalized inventory with source traceability.
4. Introduce version-aware candidate retrieval and a reviewed mapping record format.
5. Implement release correspondence and pathway analysis with SME validation.

See the [mapping methodology](mapping-methodology.md) for academic decision rules and the [metadata scheme](metadata-scheme.md) for current field definitions.
