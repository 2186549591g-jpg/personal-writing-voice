# Feedback Loop

Raw feedback is not automatically a stable rule.

## Rule States

- Candidate: observed from user feedback, not yet stable
- Adopted: repeatedly useful or explicitly confirmed
- Conflict: useful in one situation but harmful in another
- Retired: outdated, over-constraining, or no longer true

## Workflow

1. Add raw feedback to `Calibration Log`.
2. Distill repeated or clear feedback into Candidate rules.
3. Promote only rules that help the active style without harming other styles.
4. Mark conflicts when a rule depends on genre, reader, task, or emotional state.
5. Retire rules that make prose fake, timid, or over-polished.

## CLI Mapping

- `add-feedback`: append raw feedback
- `distill-feedback`: create Candidate rules only
- `promote-rule`: add an Adopted rule to the active style
- `retire-rule`: move a rule into Retired without deleting history
- `profile-diff`: show candidate, adopted, conflict, and retired rules
- `learn-feedback`: append feedback and distill Candidate rules without promotion

Do not update author-wide rules unless the user explicitly says the lesson applies across styles.
