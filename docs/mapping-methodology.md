# Curriculum Mapping Methodology

The repository supports manual, computational, and AI-assisted identification and evaluation of zyBooks resources for GC-STEM curriculum development. The objective is defensible alignment, not maximizing the number of mappings. See the [README](../README.md), [collection guide](collection-guide.md), and [data architecture](data-architecture.md).

## 1. Define the curriculum target

Use the authoritative curriculum documents for the relevant course revision and program pathway. Preserve official wording, IDs, and source references. Establish the intended knowledge, skill, cognitive demand, scope, prerequisite assumptions, and assessment evidence before searching for resources.

| Level | Mapping targets |
| --- | --- |
| Course | Competencies, mastery statements, summative assessments |
| Module | Topics, learning objectives, formative assessments |
| Program | Aggregated course relationships, coverage, sequencing, gaps, and duplication |

Map the most specific useful curriculum target and the most specific available resource. Book- or chapter-level associations may support discovery but should not substitute for section- or lab-level evidence where finer alignment is required.

## 2. Identify candidate resources

Search across relevant catalog titles and available releases/configurations, not just currently adopted books. Use manual review, keyword and synonym search, computational retrieval, or approved AI-assisted semantic search. Favor recall during candidate discovery: a potentially relevant result can be rejected later, while a missed result may conceal a better resource.

Record the exact source locator and why the item was retrieved. Search rankings or AI confidence scores are retrieval signals, not evidence of academic alignment. Do not infer subsection content, activity coverage, or cognitive depth from a title alone. Record inventory limitations and candidates that require additional source inspection.

## 3. Evaluate evidence

Review the actual authorized resource, including section objectives, explanations, examples, activities, lab tasks, and assessment expectations as applicable. Compare them with the target's scope, depth, cognitive demand, expected performance, prerequisite knowledge, and instructional context. Consider accessibility, technical requirements, compatibility, and student effort when selecting materials.

Use the following proposed alignment categories consistently; they do not represent an implemented scoring system:

| Alignment | Meaning |
| --- | --- |
| Full | Reviewed evidence supports the stated target at the required scope and depth for the stated instructional role. |
| Partial | Reviewed evidence supports some, but not all, of the target or does so at insufficient depth. |
| None | Reviewed evidence does not support the stated target for the intended role. |
| Undetermined | Evidence is insufficient to establish alignment, including title-only candidates. |

Record the intended role separately (e.g., introduction, reinforcement, practice, application, or assessment). A resource can fully support a narrow instructional objective without independently assessing the associated course competency. Summative alignment requires evidence that the assessed performance and criteria match the competency or mastery statement; topical similarity alone is insufficient.

## 4. Document and validate mappings

Maintain distinct candidate and reviewed mapping records. At a minimum, a proposed mapping should identify the curriculum target and revision, book ID, release/configuration, resource type and locator, resource title, intended role, alignment finding, evidence reference, rationale, review status, and unresolved limitations. Record reviewer and review date for reviewed mappings according to institutional practices. Distinguish a rejected candidate from an unreviewed or indeterminate one. The exact storage schema remains to be implemented.

A qualified SME validates the alignment against authoritative curriculum requirements and the actual resource. AI and computational tools may assist with retrieval and analysis, but may not independently designate a mapping as validated or establish course adoption. Follow the relevant academic approval process before using mappings to make curricular changes.

## 5. Analyze program pathways

Aggregate validated mappings across the actual courses and revisions in each pathway. Compare required and elective routes, prerequisites, and course sequencing. Use shared source content and semantic similarity to identify potential overlap, then evaluate the curriculum purpose and student experience.

| Finding | Interpretation |
| --- | --- |
| Unnecessary duplication | Repeated material at substantially the same scope, depth, and instructional role without a documented curricular reason. |
| Intentional reinforcement | Repeated material that supports retention, prerequisite refresh, or deliberate practice. |
| Progressive development | Related material that increases depth, complexity, independence, or cognitive demand. |
| Transfer/application | Existing knowledge applied in a different context or to a new problem. |
| Potential gap | Required target lacks sufficient mapped evidence; may reflect incomplete inventory or mapping rather than actual curricular absence. |

Do not remove repeated content solely because its title, resource ID, or topic matches another course. Conversely, different titles do not rule out duplication. Evaluate the pathway as a whole, including resources outside zyBooks when available; this repository alone cannot establish total curriculum coverage.

For each finding, retain the affected pathway, courses, targets, source references, evidence, rationale, and proposed action (retain, differentiate, consolidate, relocate, replace, or investigate). Treat automated overlap findings as candidates for SME review.

## 6. Review after release or curriculum changes

Use publisher comparison guides to propose correspondences between releases. Check changes to title, numbering, placement, content, activities, and assessment demands. Record mappings requiring review when content is added, removed, split, merged, or modified, or when curriculum requirements change. Do not transfer validation solely because a section number or title is unchanged. Retain prior mapping evidence and record new decisions against the new release and curriculum revision.

## Responsible use and limitations

Use institutionally approved tools and authorized materials. Retain evidence and disclose AI-assisted methods when relevant to reproducibility. Do not submit restricted content or sensitive institutional information to unapproved services. Document data completeness, uncertain correspondences, and known limitations in every consequential analysis.
