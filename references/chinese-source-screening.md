# Chinese Source Screening

## Contents

- Two source lanes
- Required fields
- Hard rejection
- Language eligibility
- Fit and confidence
- Screening output

## Two Source Lanes

Separate:

- Language influence sources: must be verified Chinese-original writing.
- Fact sources: may be foreign-language or translated, but cannot supply Chinese wording, syntax, or rhythm.

Never infer Chinese originality merely because the page is written in Chinese.

## Required Fields

Record:

```json
{
  "source_role": "language|thinking|structure|counterexample|fact",
  "language_status": "zh_original|zh_translation|unknown",
  "publication_type": "essay|column|commentary|speech|blog|academic|media",
  "originality_status": "original|repost|aggregation|unknown",
  "publication_date": "YYYY-MM-DD",
  "genre_fit": "high|medium|low",
  "reader_fit": "high|medium|low",
  "topic_fit": "high|medium|low",
  "quality_signals": [],
  "risk_flags": [],
  "selection_status": "candidate|selected|rejected",
  "selected": true
}
```

Useful quality signals include:

- `original_source_verified`
- `named_author`
- `stable_publication`
- `clear_publication_date`
- `editorial_archive`
- `primary_document`

## Hard Rejection

Reject a selected source when any applies:

- suspected SEO or keyword-farm writing
- suspected batch-AI production
- scraped or plagiarized copy
- untraceable repost used as a core source
- aggregation with no primary article
- fabricated or inconsistent publication metadata
- source/style identity mismatch

Record risk flags explicitly:

```text
suspected_seo
suspected_ai
content_farm
scraped
plagiarism
repost_without_origin
```

## Language Eligibility

Allow lexical or sentence transfer only when:

- `language_status = zh_original`
- `originality_status = original`
- the original page/publication is traceable
- genre fit is not low
- no hard risk flag exists

A translation may contribute facts, conceptual distinctions, or counterarguments. It must not be analyzed as evidence of the original author's Chinese diction.

A same-topic article with poor genre or reader fit may contribute thinking or material only. Do not treat topical similarity as language compatibility.

## Fit And Confidence

Assess three fits separately:

- Genre fit: Is the source doing the same kind of writing?
- Reader fit: Is it addressing a comparable reader relationship?
- Topic fit: Is the material or problem close enough to matter?

Use high/medium/low instead of vague praise. State the evidence behind each high rating.

When originality or publication date remains uncertain, retain the item as an unselected candidate or fact lead. Do not use it as a core language sample.

## Screening Output

For each candidate, report:

```text
Title:
Original source:
Date:
Role:
Language/originality status:
Genre/reader/topic fit:
Quality signals:
Risk flags:
Selection status:
Keep or reject:
Reason:
```

For publish mode, include at least one pre-2017 verified Chinese-original source to reduce generative-text contamination in the language sample pool.
