# zyBooks Collection Guide

This guide defines the collection and maintenance procedure for the GC-STEM zyBooks inventory. Follow the [repository README](../README.md), [metadata scheme](metadata-scheme.md), and [GC-STEM contribution guidelines](https://github.com/GC-STEM/.github/blob/main/CONTRIBUTING.md).

## 1. Select the source

Use the [zyBooks catalog](https://www.zybooks.com/catalog/) to identify a title and its catalog URL slug. Open the appropriate book in the authorized zyBooks platform. Confirm the exact displayed title, configuration (including enabled labs or combined titles), release, and intended adoption period, where available. A public catalog entry alone does not establish a particular release, configuration, or course adoption.

Collect only metadata and supporting material needed for curriculum mapping and permitted by applicable institutional agreements, licenses, and policies. Do not copy full instructional sections, solutions, restricted assessments, credentials, or student information. Use only institutionally approved tools and authorized access; do not bypass access controls.

## 2. Prepare the book directory

Use the catalog slug as the local book ID and directory name under `zybooks/`. Reuse an existing directory rather than creating a duplicate. Begin with [the collection template](../templates/zybook-title.md) if no inventory exists. The current release inventory and associated source files reside in the book root.

```text
zybooks/<book-id>/
├── <current-release-inventory>.md
├── <current-release-supporting-files>
└── previous-releases/
    └── YYYY-MM/
        ├── <previous-release-inventory>.md
        └── <previous-release-supporting-files>
```

For newly completed inventories, prefer `<book-id>-YYYY-MM.md`, using the confirmed release month, not the collection date. Existing names need not be changed solely to meet this recommendation. If multiple configurations of the same release must be retained, use distinguishable filenames and document the configuration in metadata. Do not invent a date for an unverified release.

The scaffold script is intended to create catalog-based placeholders, not collect authenticated book content. Review the script and use its dry-run mode before applying changes. **Known implementation issue:** the current script references `zyBook-Template/` and expects a `previous-releases/` template directory; the tracked template is in `templates/`. Until corrected, prepare the book manually rather than relying on the script in a fresh clone.

## 3. Capture the inventory

1. Populate the YAML front matter using verified information. Retain the exact displayed title and the catalog URL. Record the actual collection date and available source URLs. Mark unavailable values according to the [metadata scheme](metadata-scheme.md).
2. Copy the Table of Contents as displayed, including chapter titles, numbered sections, labs, practice problems, and publisher markers. Preserve order, indentation, wording, and numbering. Do not silently correct apparent errors or infer omitted entries. A plain-text fenced block may be used to preserve the displayed numbering in Markdown renderers.
3. Copy the permitted descriptive and release metadata from **About this material**, including release history, configuration details, and adoption dates. Keep publisher wording separate from collector observations.
4. Collect additional permitted metadata when useful, such as subsection titles, section learning objectives, or activity types. Identify the publisher-provided selection title and source context. Do not imply that uncollected details are absent from the book.
5. Document uncertainties, missing information, release discrepancies, collection scope, and any export limitations under **Collection Notes**.

## 4. Retain supporting files

When available and permitted, download the publisher's ToC mapping guide and preserve its original filename. Store it with the newer (destination) release to which the comparison applies. Record its source URL, relative file path, previous and current release dates, and publisher version IDs when available. Retain an authorized original export rather than rewriting it; a separately identified derivative may be used for processing.

CSV exports may omit visual formatting, color-coded changes, comments, or other information from the original guide. A guide may exclude labs or practice problems. Record such limitations; do not interpret omitted or unchanged titles as evidence that instructional content is unchanged.

## 5. Record course associations

Use `applicable_courses` for potential relevance and `custom_course_zybooks` for documented associations with course-specific configurations. Neither establishes validated alignment with a competency or learning objective. Verify adoption, custom book codes, and source releases independently before asserting them. Do not include student-level information.

## 6. Maintain releases

When a new release supersedes the current inventory:

1. Verify the new release and configuration against the publisher's information.
2. Move the superseded inventory and its associated source files to `previous-releases/YYYY-MM/` under the same book ID. Preserve their contents and original supporting-file names.
3. Place the new inventory and its supporting files in the book root. Keep relative references valid after moving files.
4. Preserve release-specific provenance and record unresolved discrepancies. If conflicting dates prevent confident archival placement, resolve or document the conflict before selecting the directory.
5. Identify existing mappings requiring review using the [mapping methodology](mapping-methodology.md). Do not automatically carry forward validated alignment.

Git does not track empty directories; create historical release directories when there are files to archive.

## 7. Review before submission

Confirm that the book ID and directory agree; release and configuration are identifiable or explicitly unknown; the ToC matches the source; release and retrieval dates are distinguished; source references resolve where available; supporting-file names and relative paths are accurate; and local notes do not masquerade as publisher text. Check that placeholders have not been mistaken for verified data, course associations are qualified, and all retained material is authorized. Submit focused changes following the repository's review process.
