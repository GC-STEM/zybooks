# Public zyBooks catalog collection

The collector discovers publisher catalog cards, extracts public metadata
and both catalog descriptions and numbered accordion ToCs, stages inventories using the existing
collection template, and produces reviewable comparisons against the
local inventory. It complements the scaffold and catalog audit; it does
not replace the authorized platform collection or archival process.

## Installation

Extract the distribution ZIP at the root of the repository checkout.
This update replaces the collector, its offline tests, the inventory
template and this guide. No existing book inventory or workflow is
replaced. Python 3.10+ and PyYAML are required.
The existing CI requirements already include PyYAML.

From the checkout root, install the dependency and run the offline tests.

```bash
python -m pip install PyYAML==6.0.3
python -m unittest discover -s .github/ci -p test_catalog_collection.py -v
```

Use the repository's normal virtual environment if available.

## Recommended first run

In PowerShell on Windows:

```powershell
cd D:\zyBooks
python scripts/collect_zybooks.py --live --only ai-essentials algebra --output D:\zyBooks-catalog-description-review
```

On macOS or Linux, from the checkout root:

```bash
python scripts/collect_zybooks.py --live --only ai-essentials algebra --output ../zybooks-catalog-description-review
```

The output directory must be new and outside the checkout. Choose a different
name for each collection run; the script will not overwrite a prior output.
If omitted, the script previews the report in the terminal and writes nothing.

Only use live collection if public metadata collection and local retention
are authorized under applicable publisher terms and institutional agreements.
The script fetches the public catalog, reads robots.txt, and uses a sequential
minimum 10-second delay between requests (longer if specified by robots.txt
or by `--delay`). It does not download instructional text or authenticate.
A refusal, authentication challenge, throttling response, or disallowed path
stops the run. Do not bypass such restrictions.

### Retain HTML for review

Use `--save-html` with a new `--output` directory to retain the exact
public HTML response bytes for the catalog and each fetched book page.
For example, a targeted PowerShell run is:

```powershell
python scripts/collect_zybooks.py --live --only powerbi-introduction cod-arm --save-html --output D:\zyBooks-catalog-toc-review
```

The `html/` subdirectory contains `catalog.html`, `<catalog-slug>.html`,
and `manifest.json`, which records source URLs, SHA-256 hashes, encodings,
and capture dates. Captures are retained before parsing, including pages
whose extraction fails. This option also works with offline input, but
requires an output directory; preview mode still writes nothing.
Retain captures only when authorized, outside the repository. Do not
commit the raw HTML or copy it into the inventory tree.

## All catalog titles

After reviewing a targeted test run:

```powershell
python scripts/collect_zybooks.py --live --output D:\zyBooks-catalog-all-v2
```

Discoverable cards are processed in alphabetical slug order.
A 79-title catalog takes at least approximately 14 minutes at the
default request interval. Actual time depends on server responses, catalog
size, and any requested longer delay. Discovery covers the returned HTML;
pagination, dynamic filters, hidden titles and unrecognized structures
may require separate review. It is not guaranteed to enumerate every
publisher offering.

Use `--only` with one or more catalog slugs to collect a smaller subset.
`--root` selects a different checkout. Both live and offline capture
modes use the checkout's actual template and local inventory.

## Offline mode

Save authorized public HTML as `catalog.html` and one
`<catalog-slug>.html` per requested title in a separate folder. Supply the
actual retrieval date of those captures (not the day of processing).
An offline run never calls the network.

```powershell
python scripts/collect_zybooks.py --html-dir D:\catalog-html --retrieved 2026-12-20 --only algebra --output D:\zyBooks-offline-review
```

Use a single capture date for the offline input batch; run separate batches
for HTML captured on different dates.

The saved `html/` subdirectory can be used directly as `--html-dir`.
When its capture manifest is present, the collector verifies each file's
URL and hash and uses its original encoding and capture date. Supply the
catalog capture date for `--retrieved`; individual captured page dates are
preserved if a live run crossed midnight. Unmanifested fixtures are read
as UTF-8 and use the supplied date.

## Generated folder and filename conventions

An output for two books has the following layout:

```text
zyBooks-catalog-review/
├── report.md
├── report.json
└── zybooks/
    └── todo/
        ├── algebra/
        │   ├── algebra.md
        │   └── previous-releases/
        └── ap-computer-science-principles/
            ├── ap-computer-science-principles.md
            └── previous-releases/
```

Each Markdown candidate has the same YAML field set and body headings as
[the collection template](../templates/zybook-title.md).
The collector checks the current template shape before making any writes.
The book title appears only in YAML front matter, not as a level-one
Markdown heading. The catalog description has two distinct subsections:

- **Catalog-card excerpt:** the brief listing-page excerpt, from the
  publisher's catalog.
- **Book-page description:** book-specific headings, paragraphs, lists,
  and relevant hyperlinks from the individual catalog page.

The catalog-card extractor associates text with the catalog URL slug,
not the card's position. It considers metadata inside the marked link
or an explicit card wrapper that identifies only that book. Nested
cards and ambiguous wrapper content are excluded from that association.
Conflicting title or excerpt candidates are withheld and reported
rather than choosing the first occurrence. A card/page title mismatch
also prevents the excerpt from being assigned to the book-page record.
Title matching tolerates Unicode typographical dash and quote variants
and whitespace, but does not change the original recorded page title.
Identical excerpts explicitly associated with different slugs are
retained as collected and flagged on every affected record for review;
repetition alone does not establish a publisher or parser error.

Headings from the book page are nested at levels four through six
beneath the level-three book-page description heading. Wording and
ordering are retained; whitespace and markup are normalized. Generic
platform promotions, author sections, related-book panels, sidebar
content, and navigation are excluded from the book-page description.
Author information remains in its separate section where recognized.
The extractor recognizes two current publisher column layouts and
does not depend on a numbered ToC being available. Unrecognized or
ambiguous layouts and missing excerpts are flagged for manual review;
SEO metadata is not substituted for either source.
The slug is the catalog ID. The filename remains undated because the
catalog is not sufficient evidence of a verified release month.

All candidates are placed in a parallel pending tree, including
titles that already have active or pending records. The staged tree is
an output for review, not a drop-in replacement of source files. Existing
pending files may have the same names as draft files. **Do not copy the
entire output tree over the checkout.** Review and selectively merge
verified information into the correct existing book directory. For a
new title, copy its reviewed pending directory to the checkout's
`zybooks/todo/` only after confirming that the title is not already present.
The historical folder is empty; Git does not track empty directories.
Once a release and actual configuration are verified, use the collection
guide's active-release and archival conventions. No archival copies,
publisher supporting files, or adoption information are fabricated.

## Metadata policy

- Exact page title, catalog source, card excerpt, book-page description, displayed update
  label, visible author information (where a recognizable section exists),
  and public ToC wording and numbers are captured. Publisher page HTML is
  used as an input, not embedded in the resulting inventory. Content hashes
  support provenance when source captures are retained separately.
- The local configuration label `public-catalog` distinguishes this
  draft from an authenticated or customized book. It does not assert a
  publisher configuration.
- The displayed update label goes into collection notes; it does not
  populate the release field. Release, intended adoption, local domain,
  unverified source URLs, and unknown guide fields remain empty strings.
- Applicable courses and custom zyBooks remain empty lists. They do not
  prove absence or replace any associations in the existing inventory.
- About this material is collected only from a recognizable public section;
  it does not establish the authenticated book's release history.
- Explicit lab and practice markers are preserved; both `LAB:` and
  `LAB*:` are classified as labs without removing the publisher's asterisk.
  Absent markers do not prove that the corresponding resource types are absent.
- No CMS author fields, page modification timestamps, inferred chapter
  numbers, or publisher identifiers are treated as book metadata.

## Comparison and review

The collector and inventory validator share a conservative locator parser.
Besides conventional numbered chapters and sections, it recognizes
explicit `Chapter 1. Title` headings and numbered `Appendix` headings.
Complete compact section numbers and numbers preceded by an opening
curly quote are parsed with a review warning, leaving the displayed source
line intact. Missing digits, unnumbered future content, duplicate locators,
and orphaned entries remain review findings; numbers are not invented or
renumbered. A panel shared by multiple accordion toggles is ambiguous and
its contents are not assigned to an arbitrary chapter.
An exact repeat of a recognized chapter heading at the start of its own
unambiguous accordion panel is omitted as redundant layout text. The
comparison uses the existing markup/whitespace-normalized text, not fuzzy
title matching. The omission is recorded in Collection Notes and the
collection reports; repeated headings elsewhere remain review findings.

The collector reads current local active and pending inventories, including
legacy flat pending files and untracked Markdown files. It ignores release
archives for current comparison. Multiple existing inventories are
compared separately; none is selected as the authoritative configuration.
Template placeholders and empty ToCs are not treated as content.
Repeated ToC headings are flagged; only a single populated or identical
repeated ToC is used, otherwise comparison is withheld.

Each comparison is a candidate catalog-to-local comparison, not a validated
release comparison:

| Result | Interpretation |
| --- | --- |
| Same locator, title, type | Same displayed label only, not proof of unchanged instructional content. |
| Possible renumbering | Unique exact title and type found at a different locator. |
| Possible title change or replacement | Remaining same-locator, same-type pair has different wording. |
| Possible addition | A numbered occurrence is not matched in the baseline. |
| Possible removal | A numbered baseline occurrence is not matched in the public catalog; not proof it was removed from the actual book. |
| Not seen in catalog/baseline | A partial or ambiguous ToC prevents even a provisional removal/addition interpretation. |

Repeated titles, type changes, unrecognized lines, missing panels,
numbering gaps, duplicate locators, conflicting titles, missing dates,
and configuration differences are flagged. Duplicate locators or orphan
entries suppress comparison. The collector does not automatically
associate renamed or moved content, determine splits/merges, establish
persistent resource identities, or migrate curriculum mappings.

The Markdown and JSON reports include per-book counts, source URL, update
label, capture date and hash, baseline path/release/configuration/hash,
old and new locators/titles, and review notes. The Markdown report
indicates whether each description was collected. The JSON report
also includes the separate `catalog_card_excerpt` (plain text) and
`page_description` (Markdown) values, with
`catalog_card_excerpt_source` and `page_description_source` URLs.
Empty description values or ambiguous extraction are review items and
do not independently count as ToC failures. An exit code of 1 means
one or more collection/ToC failures or an invalid invocation; successful
books still have drafts and reports if processing reached the output
stage. The report marks extraction failures and unattempted titles.
A draft with ToC issues must not be committed before resolution; the
existing inventory validator may reject it.

## CI and maintenance

The added `.github/ci/test_catalog_collection.py` is discovered by the
existing offline regression-test workflow. No scheduled job or new CI
dependency is required. Keep automated live collection manual until a
small sample and any necessary collection permissions have been approved.
Existing CI catalog audit remains unchanged.

Offline card-association regression fixtures cover separate card wrappers,
malformed nested links, ambiguous wrappers, conflicting duplicates,
card/page title disagreements, and shared excerpts across different titles.
These fixtures check parser behavior; validating the actual publisher
markup and resolving suspect published excerpts requires a fresh authorized
capture or retained source HTML.

The description update was checked against five publicly accessible
book-page HTML samples (AI Essentials, Algebra, Programming in Python 3,
Applied Statistics and Probability for Engineers 7e, and Spreadsheets
Essentials). These include both recognized layouts and a page without a
numbered ToC. The entire catalog has not been retested with the updated
description extractor.

The initial implementation was checked against locally retained HTML
from the publisher's catalog and four book pages, and against representative
active and pending source records. The actual catalog HTML contained
79 cards. The three structurally clean page extractions passed the existing
inventory validator at pending placement (with expected incomplete-metadata
information). The Python catalog page had a duplicate locator and was
flagged without modifying it. Not all book pages or hosted runner
environments have been tested. HTML layout changes can require parser
maintenance.

See [collection procedures](collection-guide.md),
[metadata conventions](metadata-scheme.md) and [repository notices](../NOTICE.md).
