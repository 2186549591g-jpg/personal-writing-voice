# Influence Research

## Contents

- Purpose
- Source roles
- Search workflow
- Deterministic record
- Failure handling
- User report

## Purpose

Use external articles to identify task-relevant expression mechanisms. Keep every source tied to one author, active style, and task. A source creates candidate features only; it never creates a permanent style rule by itself.

Read these companion references:

- `chinese-source-screening.md` before source selection
- `chinese-influence-analysis.md` before feature extraction
- `influence-transfer.md` before writing
- `influence-safety.md` before drafting or close-imitation review

## Source Roles

Assign one primary role per selected source:

- `language`: Chinese-original wording, syntax, and rhythm evidence
- `thinking`: argument progression and cognitive organization
- `structure`: paragraph jobs and article-level rhythm
- `counterexample`: a clear model of what the current piece must avoid
- `fact`: factual evidence; may be translated or foreign-language

For publish mode, prefer role separation:

- one anchor source closest to genre and reader
- one language source
- one thinking or structure source
- optional counterexample and fact sources

Do not splice multiple voices. Transfer only the final 3-6 selected mechanisms.

## Search Workflow

Complete this order before prose:

1. State topic, reader, genre, mode, active style, date range, and exclusions.
2. Search broadly enough to compare original source, reposts, translations, and likely content farms.
3. Trace every repost to the original page or publication.
4. Record candidate metadata and keep/reject reasons.
5. Apply the source-quality gate.
6. Analyze selected sources with the four-layer fingerprint.
7. Create one influence card per source.
8. Build one task transfer plan.
9. Record schema V2 evidence with `add-task-influence`.
10. Run `draft-preflight`; do not write prose until it passes.

Publish mode requires 3-5 selected sources and at least one verified `zh_original` source published on or before 2016-12-31. Standard mode requires 1-2 sources. Fast mode does not require research.

## Deterministic Record

Store task sources in:

```text
tasks/<author>/<task-id>/influence.jsonl
```

Each schema V2 record includes:

- source role, publication metadata, and candidate/selected/rejected status
- Chinese originality and repost status
- genre, reader, and topic fit
- quality signals and risk flags
- four feature arrays
- short evidence, locator, confidence, and transferability
- transfer position and intensity
- imitation risks and do-not-borrow boundaries
- post-draft outcome status

Use `migrate-influence --dry-run` before `--write` for V1 files. Migration must preserve the complete original record under `legacy_v1` and create an untouched backup.

## Failure Handling

Stop before prose when:

- publish/standard source counts are missing
- a language source is not verified Chinese original
- an original source cannot be traced
- risk flags indicate SEO, scraping, plagiarism, or suspected batch AI
- a transferable feature lacks evidence or risk boundaries
- source style conflicts with the active style
- required preflight was created after the draft

Do not weaken the gate by relabeling a language source as structure after extracting its wording.

## User Report

Default to:

1. Search scope and active style
2. Kept and rejected sources with dates and links
3. Final 3-6 transferable features
4. Do-not-borrow boundaries
5. Author decisions still needed
