# zyBooks continuous integration

This CI implementation protects the collected dataset, locally authored documentation, and collection automation. It does not authenticate to zyBooks, execute publisher content, call AI services, assess academic alignment, or deploy software. See the [repository overview](../../README.md), [metadata scheme](../../docs/metadata-scheme.md), [collection guide](../../docs/collection-guide.md), [mapping methodology](../../docs/mapping-methodology.md), and [notice](../../NOTICE.md).

## Implementation order and workflows

| Phase | Workflow | Trigger and purpose |
| --- | --- | --- |
| 1 | Inventory validation | Push, PR, manual: YAML, metadata, layout, locators, guides, collection status. |
| 2 | Repository and Python validation | Push, PR, manual: configuration, workflow policy, compilation, Ruff, unit tests, actionlint. |
| 2 | Internal links | Push, PR, manual: offline authored Markdown paths and supported fragments. |
| 2 | External links | Manual and Mondays at 11:17 UTC: authored documentation HTTP(S) links. |
| 2 | Markdown lint | Push, PR, manual: root, docs and GitHub-authored Markdown only. |
| 2 | Documentation command syntax | Push, PR, manual: Bash on three runner OSes, PowerShell on Linux/Windows, portable scaffold tests. |
| 3 | Build normalized inventory | Manual, private repository only: deterministic JSON download. |
| 3 | Public catalog audit | Manual and first of month 11:23 UTC, private repository only: compare public catalog links and recorded IDs. |
| 4 | Candidate mapping reference validation | Push, PR, manual: optional provisional reference checks when tracked candidate mappings exist. |

Phases 3 and 4 are limited initial implementations. They do not implement semantic search, persistent content identities, curriculum coverage scoring, SME approval, release migration, or an institutional mapping schema. The catalog audit reports possible missing titles, not confirmed releases or retirement. GitHub schedules use the default branch and can be delayed or disabled. The repository guards restrict execution to `GC-STEM/zybooks`.

## Files and responsibilities

| File | Responsibility |
| --- | --- |
| `repository-policy.json` | Required tracked files for this repository. |
| `common.py` | Tracked path handling and duplicate-key-aware safe YAML loading. |
| `check_inventory.py` | Inventory validation and aggregate collection report. |
| `check_repository.py` | JSON/YAML, prompt metadata, stale path and workflow security checks. |
| `check_links.py`, `lychee.toml` | Scoped offline and external link checks. |
| `check_readme_commands.py` | Syntax-only Bash and PowerShell parsing. |
| `build_inventory.py` | Deterministic, source-hashed JSON derivative. |
| `catalog_audit.py` | Public catalog comparison; supports saved HTML fixtures. |
| `check_mappings.py` | Optional candidate reference verification, not academic evaluation. |
| `test_*.py` | Synthetic, offline regression tests. |
| `requirements.txt` | Pinned CI dependencies. |

The package also corrects `scripts/scaffold_zybooks.py` to use the tracked `templates/` directory, create `previous-releases/` locally, and recognize already existing pending records. The script retains its dry-run default, current `zybooks/` destination, and non-overwrite behavior. It is not used for live collection by CI.

## Inventory validation policy

The validator scans tracked Markdown under `zybooks/`, including `todo/` and release archives, and checks the actual contents. It does not treat scaffolds as collected ToCs. It accepts the current duplicate guide URL representation and flags disagreement. Chapter, section, lab and practice-problem counts are occurrences, not unique cross-release identities. Resource type is determined conservatively from explicit markers (`LAB:`, `PRACTICE:`); other numbered entries are sections unless nested locators indicate subsections. Unrecognized lines and duplicate body headings are flagged. The parser does not interpret full instructional text or infer academic depth.

| Severity | Examples |
| --- | --- |
| Error | Malformed or duplicate-key YAML, wrong field types, invalid populated date, directory/ID disagreement, orphan or duplicate locator, duplicate fully identified inventory, missing tracked guide file, invalid CSV. |
| Warning | Unknown active metadata, inconsistent guide URL/date, legacy flat pending file, unrecognized ToC line, missing fields, incomplete active ToC. |
| Information | Pending scaffolds, duplicate scaffold headings, pending files that contain usable ToCs. |

Only errors fail the default inventory run; `--strict` also fails warnings. Core metadata completeness is specifically publisher, domain, title, book ID, configuration, release, and retrieval date; it does not mean all optional metadata is complete. Source URLs are syntax-checked, not fetched. The CSV reader checks readability and nonempty content, not publisher-specific column semantics, formatting, or correspondence correctness. Conflicting dates in descriptive prose require human review. The report is a collection snapshot, not proof of completeness or adoption. Counts include current, pending and historical inventories; placement and ToC status are reported separately.

Detailed audit reports are retained as artifacts for 14 days only when the repository is private. On public runs, the inventory summary is aggregate counts and logs contain diagnostic paths and messages. Do not run private-data workflows on an unauthorized runner or distribute derived artifacts without permission. Private GitHub visibility does not establish licensing authorization.

## Local validation

Run from the repository root with Git and Python 3.12. Use a virtual environment and stage only intended new files because validators enumerate tracked paths using `git ls-files`. Validators read working-tree content for those paths; source SHA-256 identifies exact exported bytes. Use a clean checkout for a commit-reproducible result.

```bash
python -m pip install -r .github/ci/requirements.txt
python .github/ci/check_inventory.py
python .github/ci/check_repository.py
python -m compileall -q scripts .github/ci
python -m ruff check --isolated --select E4,E7,E9,F scripts .github/ci
python -m unittest discover -s .github/ci -p 'test_*.py' -v
python .github/ci/check_readme_commands.py --shell bash
```

PowerShell 7 must be installed for its parser:

```powershell
python .github/ci/check_readme_commands.py --shell powershell
```

Install Lychee v0.24.2 and actionlint v1.7.12 from their official releases. Use output locations outside `zybooks/` and do not commit generated reports or inventories unless specifically authorized.

```bash
python .github/ci/check_links.py --mode internal --output .ci-reports/internal-links.md
python .github/ci/check_links.py --mode external --output .ci-reports/external-links.md
actionlint -color
```

Internal link checking uses no network. External checking sends no GitHub token and scans only locally authored Markdown. It does not crawl authenticated publisher links in the source inventories. Login pages, rate limits, bot protection and private GitHub URLs can require manual verification. No blanket success exceptions are configured. Add precise, reviewed exceptions only when warranted. Markdown lint never reformats files. The workflow excludes all `zybooks/` and `templates/` source records from generic linting. Shell checks parse explicitly labeled Bash or PowerShell examples and do not execute those examples; unlabeled blocks and transcripts are excluded. A passing syntax check does not prove a command runs successfully.

## Derived inventory and candidate mapping validation

The optional JSON export is generated from the same validator. It includes each inventory's source path, SHA-256, recorded book identity, release/configuration (null when unknown), collection placement, ToC status and exact resource occurrences with source line numbers. It is not a stable publisher identifier or a complete content corpus. Rebuild rather than hand-edit it. The hosted export job is manual and private-only; use only when institutional processing and artifact retention are authorized.

```bash
python .github/ci/build_inventory.py --output .ci-reports/inventory.json
python .github/ci/check_mappings.py --if-present
```

The mapping check is deliberately limited to an **optional proposed candidate interchange format**, not a change to the metadata scheme or a course adoption policy. It runs only against a tracked `mappings/candidates.json` (or an explicitly supplied tracked path). If the default file does not exist, the workflow prints that validation is not applicable; this is not evidence of mapping quality. No mapping records are created by CI. Example with fictional identifiers:

```json
{
  "format": "zybooks-candidate-mappings-v1",
  "mappings": [
    {
      "target_id": "EXAMPLE-01",
      "curriculum_revision": "draft-1",
      "source_path": "zybooks/example/example.md",
      "source_sha256": "replace-with-exported-source-sha256",
      "resource_type": "lab",
      "locator": "1.2",
      "title": "LAB: Example",
      "review_status": "candidate"
    }
  ]
}
```

Use the exact source fingerprint from the export and recorded title, type and locator. Book-level mappings omit the locator or use an empty string. Any source file change, even editorial metadata, invalidates its fingerprint conservatively; the tool does not automatically migrate references to other releases. It checks references, not the existence or accuracy of the supplied curriculum target, scope, cognitive demand, or assessment alignment. Do not treat a passing check as SME approval. A permanent mapping schema and richer impact analysis require review with actual versioned curriculum inputs.

## Maintenance and security

Follow the [organization contribution guidelines](https://github.com/GC-STEM/.github/blob/main/CONTRIBUTING.md). Workflows use read-only contents permissions, full action SHA pins, disabled persisted checkout credentials and timeouts. Initial action, dependency and actionlint checksum pins are based on the reviewed reference repositories; confirm upstream provenance and hosted availability before promotion to required checks. Dependabot proposes updates to Actions and CI-only Python dependencies; review them before merging. Do not introduce `pull_request_target`, send restricted materials to external services, or suppress genuine validation errors to get a green run.

Inspect the Actions run after installing. Do not set new jobs as required status checks until baseline failures are triaged and runner/tool availability is confirmed. Existing source defects should be corrected at the source without altering publisher wording. Some collection guidance predates the scaffold fix and should be updated in a focused follow-up.

## Baseline follow-up

At reviewed commit `85b1856c`, `README.md` line 117 still contains the obsolete inventory directory reference. Change that table entry to `zybooks/` before expecting the repository-policy check to pass. The package intentionally leaves root documentation and all publisher records untouched. Update the old scaffold-path warning in the collection guide after reviewing the included script change.
