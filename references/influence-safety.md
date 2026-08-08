# Influence Safety

## Contents

- Allowed and forbidden borrowing
- Author-voice protection
- Close-imitation review
- Tool limits
- Decision protocol

## Allowed And Forbidden Borrowing

Allow:

- entry mechanism
- argument pace
- material organization
- concrete/abstract switching
- emotional temperature
- sentence-length variation
- reader relationship

Forbid:

- signature sentences
- unique metaphors
- catchphrases
- recognizable parallelism
- continuous wording
- the source's complete structure or argument path

Every selected source must contain a non-empty `do_not_borrow` list.

## Author-Voice Protection

After transfer, check:

- Does the draft still sound like the author?
- Did a source introduce an unfamiliar strong judgment?
- Is the prose implausibly clever or frictionless?
- Did transfer erase real hesitation, uncertainty, restraint, or roughness?
- Did another style profile leak into the active style?
- Did source language displace the author's material?

When source mechanism conflicts with author voice, mark `voice_conflict` and remove or reduce the transfer. Do not “fix” the author to match the source.

## Close-Imitation Review

Check:

- continuous similar wording
- rare phrase repetition
- signature metaphors
- the same paragraph-transition sequence
- similar opening or ending
- substantially similar argument path
- a cluster of medium similarities that becomes recognizable in combination

Review both local wording and whole-article shape. A draft can avoid identical sentences yet still imitate a distinctive sequence.

## Tool Limits

Deterministic tools may compare stored short evidence, do-not-borrow expressions, source roles, feature counts, and intensity. They produce warnings, not plagiarism verdicts.

Do not treat ordinary Chinese collocations as copying. Final judgment must consider rarity, length, context, sequence, and cumulative resemblance.

Do not store full source articles merely to improve matching. Use short evidence and editorial review.

## Decision Protocol

For each warning:

1. Locate the source and draft passage.
2. Decide whether the overlap is ordinary language, necessary factual phrasing, or distinctive expression.
3. If distinctive, revise the smallest local passage or change the argument path.
4. Recheck author voice after revision.
5. Record the feature as `over_applied`, `voice_conflict`, or `not_applied` when appropriate.
