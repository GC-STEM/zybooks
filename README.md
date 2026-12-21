# GC-STEM zyBooks Content Repository

## Overview

This repository supports curriculum development, alignment, evaluation, and maintenance across Global Campus (GC) Science, Technology, Engineering, and Mathematics (GC-STEM).

It maintains a centralized, version-aware inventory of zyBooks instructional and assessment resources in human-readable and computationally processable formats. The repository facilitates manual, computational, and artificial intelligence (AI)-assisted mapping of these resources to course and program requirements.

## Purpose

The primary purposes of this repository are to:

- Identify zyBooks resources that support course competencies, mastery statements, learning objectives, and assessments.
- Support evidence-based selection of instructional and assessment materials.
- Facilitate horizontal and vertical curriculum alignment across courses and program pathways.
- Identify curricular gaps and mitigate unnecessary duplication of content across courses within and across related program pathways.
- Support intentional reinforcement, scaffolding, and progressive development of knowledge and skills.
- Evaluate the potential applicability of zyBooks resources independently of existing course adoptions.
- Document relationships between publisher-provided zyBooks and customized course-specific zyBooks.
- Support curriculum maintenance as zyBooks content evolves across releases.
- Reduce repetitive manual content discovery, evaluation, and mapping efforts.

## Scope

### zyBooks Content

The repository organizes zyBooks content according to the following logical hierarchy:

```text
zyBook
└── Release / Configuration
    └── Chapter
        ├── Section
        ├── Lab
        └── Practice Problem
```

Each zyBook is associated with a subject domain through its metadata. A domain may encompass multiple zyBooks.

Each book directory contains the current release's content inventory and associated publisher-provided files. Previous releases and their associated files are retained in release-specific subdirectories under `previous-releases/`, using the `YYYY-MM` naming convention.

```text
zybooks/
└── <book-id>/
    ├── <current-release-inventory>.md
    ├── <current-release-supporting-files>
    └── previous-releases/
        └── <YYYY-MM>/
            ├── <previous-release-inventory>.md
            └── <previous-release-supporting-files>
```

The primary units of curriculum mapping are books, chapters, sections, labs, and practice problems. More granular information, such as subsection titles, section learning objectives, participation activities, and challenge activities, may be collected as needed to support mapping and validation.

Metadata also documents potentially applicable courses and associations with customized course-specific zyBooks, distinguishing potential applicability from actual course adoption.

### Course-Level Alignment

zyBooks resources may be mapped to:

- Course competencies
- Course mastery statements
- Summative assessments

### Module-Level Alignment

zyBooks resources may be mapped to:

- Module topics
- Module learning objectives
- Formative assessments

### Program-Level Alignment

Aggregated course mappings support analysis of:

- Curriculum coverage
- Curricular gaps
- Content duplication
- Prerequisite knowledge and skills
- Course sequencing and dependencies
- Progressive development of competencies
- Alignment across related degree programs, concentrations, and program pathways

Content overlap is not inherently undesirable. Intentional reinforcement, increased cognitive demand, application in new contexts, and progressive development of proficiency may justify coverage of related content in multiple courses.

## Mapping Approach

The repository supports three complementary approaches to curriculum mapping:

| **Approach** | **Description** |
| --- | --- |
| Manual | Subject matter experts (SMEs) identify and evaluate relevant zyBooks resources. |
| Computational | Scripts, databases, and search technologies identify candidate resources and analyze curriculum relationships. |
| AI-assisted | AI technologies assist with semantic searching, candidate identification, alignment analysis, and curriculum evaluation. |

Automated and AI-assisted mappings are considered preliminary until appropriately validated. Topical similarity alone does not establish alignment with the scope, depth, cognitive demand, or assessment requirements of a competency, mastery statement, or learning objective.

## Repository Organization

```text
zybooks/
├── .github/
├── scripts/
├── templates/
├── zybooks/
│   └── <book-id>/
│       ├── previous-releases/
│       ├── <book-id>.md
│       └── <publisher-provided files>
├── AGENTS.md
└── README.md
```

| **Location** | **Purpose** |
| --- | --- |
| `zybooks/` | Publisher and course-specific zyBooks content inventories and supporting source files. |
| `previous-releases/` | Historical content inventories and associated release-specific files. |
| `scripts/` | Cross-platform utilities supporting collection, processing, validation, and analysis. |
| `templates/` | Standardized templates for collecting and documenting zyBooks information. |
| `.github/` | GitHub-specific configuration, governance, and development instructions. |
| `AGENTS.md` | Repository-specific instructions for AI agents. |

## Data Collection and Management

Collected information may include:

- Bibliographic and publication metadata
- Tables of contents
- Book descriptions and instructional scope
- Release information and revision histories
- Publisher-provided ToC mapping guides
- Applicable course associations
- Custom course zyBook associations
- Supplementary instructional and assessment metadata
- Collection notes and documented limitations

Markdown with YAML front matter serves as the primary collection format. Publisher-provided tabular files, such as CSV and XLSX files, are retained separately and referenced through metadata.

Collected source files may be transformed into computational formats, including JSON, relational databases, and search indexes, to support curriculum mapping and analysis.

### BibTeX bibliographies

The [BibTeX generator](scripts/generate_bibtex.py) uses the local Markdown inventories to create `zybooks/<book-id>/<book-id>.bib` for each active book. It requires Python 3.10 or later and PyYAML (included in the CI requirements).

From the repository root, preview the output paths and metadata warnings:

```bash
python scripts/generate_bibtex.py
```

Create missing bibliographies after reviewing the preview:

```bash
python scripts/generate_bibtex.py --apply
```

The script excludes `todo/` and `previous-releases/`, does not access the network, and does not overwrite existing files. Multiple current configurations of a book receive separate entries in the same bibliography. Citation keys include the local book ID, release and configuration.

Entries use the recorded title, publisher, explicitly identified authors, release year and month, and public catalog URL when available. The release date describes the collected zyBook version, not necessarily the original print publication. Contributors are not inferred to be authors. Missing fields are omitted, and incomplete citations are flagged for review before use. The catalog URL may describe the base title rather than the exact evaluation configuration; refer to the source inventory for the version-specific evidence.

## Version Management

zyBooks content changes over time. Chapters, sections, and labs may be added, removed, renamed, renumbered, relocated, modified, split, or combined.

Chapter and section numbers are treated as release- and configuration-specific locators rather than persistent content identifiers.

Historical release information and publisher-provided mapping guides are retained to support content continuity, mapping migration, and curriculum impact analysis.

## Governing Principles

- **Source fidelity:** Preserve publisher-provided content, terminology, numbering, and identifiers.
- **Data integrity:** Do not fabricate, silently correct, or infer missing source information.
- **Traceability:** Maintain source references, release information, and collection dates.
- **Interoperability:** Prefer open, human-readable, and computationally processable formats.
- **Portability:** Favor cross-platform tools, relative paths, and minimal external dependencies.
- **Reproducibility:** Ensure computational artifacts can be regenerated from their source information.
- **Separation of concerns:** Distinguish publisher-supplied information, locally assigned metadata, candidate mappings, and validated mappings.
- **Human oversight:** Apply appropriate SME review to curriculum alignment and instructional decisions.
- **Maintainability:** Minimize redundant data, unnecessary complexity, and repetitive manual processing.
- **Responsible AI use:** Use AI to support, rather than replace, professional academic judgment.

## Access and Appropriate Use

This repository is intended to be a private resource for authorized GC-STEM organization members.

Publisher-provided materials remain the intellectual property of their respective copyright holders. Repository access does not grant additional rights to reproduce, distribute, or otherwise use third-party materials beyond applicable licenses, institutional agreements, and policies.

Do not include student records, credentials, restricted assessment materials, or other sensitive institutional information.

## Project Status

This repository is under active development. Initial efforts focus on establishing standardized collection formats, compiling zyBooks content inventories, and developing supporting automation.

Subsequent development will expand computational processing, curriculum mapping, content version management, and program-level alignment analysis.

## Resources

- [zyBooks Catalog](https://www.zybooks.com/catalog/)
- [zyBooks Platform](https://learn.zybooks.com/)
- [zyBooks Help Center](https://support.zybooks.com/)

## Contributing

Contributions are governed by the
[GC-STEM Contribution Guidelines](https://github.com/GC-STEM/.github/blob/main/CONTRIBUTING.md).

Repository-specific collection procedures, metadata specifications, and curriculum mapping methodologies supplement the organization-level guidelines and are maintained within this repository.
