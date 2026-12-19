# zyBooks Metadata Scheme

This document describes the current Markdown/YAML collection format and proposed normalization rules. It is a human-readable specification, not an implemented validation schema. See the [template](../templates/zybook-title.md), [collection guide](collection-guide.md), and [data architecture](data-architecture.md).

## Record structure

Each inventory describes a zyBook release and configuration. YAML front matter appears between opening and closing `---` delimiters at the start of a UTF-8 Markdown file. The body contains the exact title, Table of Contents, About this material, optional Additional Material Information, and Collection Notes.

Use quoted strings for dates and identifiers. A date of `YYYY-MM` has month precision; `YYYY-MM-DD` has day precision. Do not coerce publisher identifiers to numbers or fabricate missing date components.

## Top-level fields

| Field | Type | Meaning |
| --- | --- | --- |
| `publisher` | string | Publisher name; normally `zyBooks`. |
| `domain` | string | Locally assigned subject domain; not a directory name. |
| `title` | string | Exact displayed title for the collected configuration. |
| `book_id` | string | Local identifier, normally the lowercase catalog slug; must agree with the book directory. |
| `configuration` | string | Distinguishes the collected book configuration; use a documented local label. Preserve publisher details in the body. |
| `release` | string | Publisher release month, `YYYY-MM`. |
| `intended_adoption` | string | Publisher's intended class-use period; not actual SNHU adoption. |
| `retrieved` | string | Actual collection date, `YYYY-MM-DD`. |
| `sources` | mapping | Source URLs for collected information. |
| `applicable_courses` | sequence of mappings | Potential course applicability. |
| `custom_course_zybooks` | sequence of mappings | Documented associations with course-specific zyBooks. |
| `toc_mapping_guide` | mapping | Publisher-provided comparison guide provenance and local file reference. |

## Nested fields

### `sources`

| Field | Type | Meaning |
| --- | --- | --- |
| `catalog` | string | Public catalog URL for the base title. |
| `toc` | string | Source URL for the collected ToC, when available. |
| `about` | string | Source URL for About this material, when available. |
| `toc_mapping_guide` | string | Existing duplicate guide URL field; see compatibility note below. |

### `applicable_courses[]`

| Field | Type | Meaning |
| --- | --- | --- |
| `course_code` | string | Official course code. |
| `course_title` | string | Official course title. |

### `custom_course_zybooks[]`

| Field | Type | Meaning |
| --- | --- | --- |
| `course_code` | string | Official course code. |
| `course_title` | string | Official course title. |
| `zybook_title` | string | Exact course-specific zyBook title. |
| `zybook_code` | string | Publisher-assigned custom zyBook code. |
| `source_release` | string | Verified source release month, if known; do not assume it equals the inventory's release. |
| `url` | string | Authorized source URL for the custom zyBook. |

### `toc_mapping_guide`

| Field | Type | Meaning |
| --- | --- | --- |
| `url` | string | Publisher comparison guide URL. |
| `file` | string | Relative path from the inventory to the original publisher-generated file. |
| `previous_release` | string | Previous release month as identified by the guide. |
| `current_release` | string | Destination release month as identified by the guide. |
| `previous_version_id` | string | Exact publisher identifier for the previous version. |
| `current_version_id` | string | Exact publisher identifier for the destination version. |

## Missing values and compatibility

Scaffolded files may contain angle-bracket placeholders. They are incomplete records, not verified metadata. In completed inventories, use `""` for an unknown or unavailable string and `[]` for a collection with no documented entries. An empty collection means no entries have been recorded; it does not prove none exist. Use Collection Notes to distinguish unavailable, unverified, not applicable, and not yet collected when material to interpretation.

The current template duplicates the guide URL in `sources.toc_mapping_guide` and `toc_mapping_guide.url`. For future normalization, prefer `toc_mapping_guide.url` as the canonical field. Until template migration, accept either field; if both are populated and disagree, flag the conflict rather than selecting silently. Do not rewrite source records automatically.

Some existing scaffolded inventories contain duplicate body headings from an earlier template. Detect and flag these for review. Do not count repeated placeholders as separate content records.

## Identity and references

A book ID identifies the catalog title, not a specific release. A release/configuration-specific inventory is identified logically by `(book_id, release, configuration)`. Records with missing components cannot be treated as uniquely identified release inventories. Chapter/section numbers are locators within that inventory. A title or number alone is not a persistent cross-release content identifier.

Use repository-relative paths for repository-level references and inventory-relative paths for supporting files. Prefer `/` as a path separator in stored references. Preserve publisher-assigned IDs separately from locally assigned IDs. Never generate a purported publisher ID from a local identifier.

## Validation expectations

Future validators should check YAML syntax, field types, duplicate keys, date precision, required structural fields, book ID/directory consistency, reference resolution, duplicate inventory keys, and plausible release chronology. They should distinguish errors (e.g., invalid YAML or broken references to claimed local files) from warnings (e.g., unknown dates, missing guides, conflicting publisher dates, duplicate headings, and incomplete scaffolds). An inventory may be useful for discovery even when incomplete, but a validated mapping needs sufficient source identity and evidence.

The existing Python inventory illustrates a discrepancy between the previous release month in the guide (August 2025) and the About text (September 2025). Preserve both source-specific values and the collection note until clarified.

Schema changes should be documented, reviewed, and backward-compatible where practical. A future machine-readable schema should implement the agreed rules; this document does not claim one already exists.
