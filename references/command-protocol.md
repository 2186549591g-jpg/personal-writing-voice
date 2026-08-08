# Command Protocol

Use this reference when the user gives compact style commands or wants to operate the profile library explicitly.

## Explicit Commands

Recognize these user intents:

```text
use style: academic-plain
create style: social-short
update style: wechat-reflection
evaluate style fit
pack context
prepare task
quick write
normal write
prepare to publish
draft brief
add material
check materials
check draft
learn feedback
distill feedback
promote rule
retire rule
remember this
do not remember this
author-wide rule:
style-specific rule:
```

## Priority

1. Explicit command from the user.
2. Current thread's selected style, if the user has not changed it.
3. Task context inference from reader, format, occasion, and desired effect.
4. One clarifying question when the result would materially differ.

## Style Creation

When the user says `create style: <id>`, create or propose a profile with:

- style ID
- one-sentence purpose
- language
- initial state: provisional
- reader and format assumptions
- boundaries against existing styles

Use `scripts/pwv.py new-style` for file-backed libraries.

## Remembering Rules

When the user says "remember this" without a layer:

- Ask whether it is author-wide or only the active style when ambiguous.
- Default to active style for rhythm, wording, formatting, and reader relationship.
- Default to author-wide for privacy boundaries and permanent taboo words.

## Task Commands

Route `快速写`, `正常写`, and `准备发表` to `prepare-task --mode fast|standard|publish`. Use legacy `draft-brief` only when the user does not want a V5 workflow record.

When the user supplies facts, cases, quotes, numbers, uncertain claims, emotional anchors, light-touch material, unsupported judgments, open questions, or do-not-invent boundaries, add them to the material ledger with `add-material`.

Run `draft-preflight` before standard/publish prose. Run `check-draft` before publication. Use `learn-feedback` to create candidate evidence only; permanent promotion still requires explicit confirmation.

## Context Packing

When a user asks to "pack context" or prepare another agent:

1. Include the author index.
2. Include only the active style profile.
3. Include the task brief and material ledger only when explicitly requested or clearly useful.
4. Include optional research summary for the active style.
5. Exclude other style profile bodies.
