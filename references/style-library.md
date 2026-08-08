# Style Library

## Purpose

Use this reference when one author needs multiple language styles. A style library prevents a reflective essay voice, a professional memo voice, a social post voice, an academic voice, and other modes from being merged into one confused profile.

## Core Model

Separate three layers:

1. Author index: stable facts and preferences that apply across styles.
2. Style profile: one distinct writing mode for a specific reader, format, occasion, or effect.
3. Task context: temporary instructions for the current piece only.

Never store task-only choices as durable style rules unless the user asks to keep them.

## Recommended Private Storage

Keep personal profiles outside the open-source skill folder when possible. If stored near a project, use a private ignored path:

```text
profiles/
└── <author-id>/
    ├── index.md
    └── styles/
        ├── default.md
        ├── wechat-reflection.md
        ├── academic-plain.md
        ├── professional-memo.md
        └── social-short.md
```

Use stable, readable style IDs. Prefer lowercase letters, digits, and hyphens, such as `wechat-reflection`, `academic-plain`, `warm-speech`, or `sharp-commentary`.

## Selecting A Style

Before drafting or revising, identify the active style.

Use an explicitly named style when the user provides one. Explicit commands such as `use style: academic-plain` override inferred style, previous thread state, and format guesses.

Infer a style when the request clearly points to a known profile:

- Reader: public readers, colleagues, reviewers, students, clients, friends.
- Format: article, WeChat post, memo, essay, academic section, short post, speech.
- Occasion: publication, application, public response, private reflection, reporting, teaching.
- Desired effect: persuade, comfort, explain, challenge, entertain, document, invite action.
- Sample evidence: old text, revised draft, comments, or preferred examples.

Ask one short clarifying question when two profiles would create substantially different prose. Do not ask when the user has already given enough evidence.

## Active Style Priority

Resolve style selection in this order:

1. User's explicit style command.
2. Active style already selected in the thread.
3. Task context: reader, format, occasion, and desired effect.
4. Sample classification.
5. Clarifying question.

Task instructions can override the active style for one draft, but they do not become durable profile rules unless the user asks to remember them.

## Creating A New Style

Create a new style profile when any of these are true:

- The user asks to create, save, archive, remember, or separate a new style.
- A sample conflicts with the active style on at least two major axes: audience, format, stance, rhythm, evidence habit, emotional temperature, or taboo expressions.
- The target task needs a different reader relationship, such as public commentary versus private speech.
- The user's feedback says "this is not that style" or "this is another voice I use."

Before creating the profile, propose a short style ID and one-sentence purpose. Example:

```text
Style ID: academic-plain
Purpose: clear scholarly prose for papers, proposals, and literature discussion without inflated academic padding.
```

If the user does not care about the name, choose a conservative descriptive ID.

## Updating Profiles

Update only the active style profile by default.

Write to the author index only when a trait is stable across multiple styles, such as:

- permanent taboo words
- privacy boundaries
- preferred language
- recurring subject matter
- general dislike of AI-like scaffolding
- recurring reader relationship

Write to the style profile when a trait belongs to one mode:

- sentence rhythm
- opening habit
- title habit
- evidence density
- amount of first person
- emotional temperature
- formatting
- level of directness
- field-specific vocabulary

## Conflict Handling

When author-wide rules conflict with style-specific rules:

- Follow privacy boundaries and permanent taboo words first.
- Follow the active style for rhythm, openings, endings, formatting, and emotional temperature.
- Follow task context for one-off audience or format requirements.
- Record the conflict in the calibration log if it is likely to recur.

When two style profiles conflict:

- Do not merge them because one seems "better."
- Use reader, format, and occasion to choose the active style.
- Compare profiles only long enough to prevent contamination.
- Ask the user whether to split or merge only when repeated feedback shows the two profiles describe the same writing mode.

## Merge And Split Rules

Merge styles only when they share the same reader relationship, format, rhythm, evidence habits, and taboo list across multiple samples or feedback cycles.

Split a style when at least two major axes diverge:

- audience
- format
- stance
- rhythm
- evidence habit
- emotional temperature
- taboo expressions
- formatting density

When splitting, leave the old profile intact, create the new style with a provisional state, and record what should not leak between them.

## Classification Notes

When classifying a sample or new request, record:

- Candidate style:
- Confidence: low / medium / high
- Evidence:
- Why not other styles:
- Whether a new style was created:
- What should not leak into other styles:

Use this note in the response or in the profile's calibration log when the user asks to maintain records.

## Cross-Style Isolation Rules

- Do not mix sample-derived expressions across styles.
- Do not apply one style's taboo list to all styles unless the user marks it author-wide.
- Do not let a public-facing voice overwrite a private reflective voice.
- Do not let academic clarity force every style into formal prose.
- Do not use a high-energy social style for long essays unless the user selects it.
- Do not merge influence notes from different styles. A writer may admire one author for essays and another for speeches.

## Drafting With Multiple Styles

When a style library exists:

1. Load the author index.
2. Select or infer the active style profile.
3. Read only the active style profile unless comparison is necessary.
4. Apply task context last.
5. Run a contamination check before final output.

Contamination check:

- Did any phrase, rhythm, title habit, or conclusion style come from another profile?
- Did the draft overfit the current style and ignore the task?
- Did the draft accidentally update author-wide rules from one sample?

## Output Shape

For style selection:

1. Active style
2. Reason for selection
3. Missing evidence, if any

For new style creation:

1. New style ID and purpose
2. Initial profile notes
3. Source evidence
4. Boundaries against other styles

For profile update:

1. Updated style
2. Added or changed rules
3. Items kept out of other styles
