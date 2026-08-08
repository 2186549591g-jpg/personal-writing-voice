# Chinese Influence Analysis

## Contents

- Evidence rule
- Lexical fingerprint
- Sentence fingerprint
- Argument-progression fingerprint
- Article-rhythm fingerprint
- Output schema

## Evidence Rule

Do not output labels such as “高级”“朴素”“深刻” without mechanism and evidence.

Every transferable feature must answer:

1. What exactly is the mechanism?
2. Where does it appear?
3. Why does it fit this task and active style?
4. Where will it be used?
5. At what intensity?
6. What is the imitation or voice risk?

Use a short excerpt only. Store no full article.

## Lexical Fingerprint

Analyze:

- concrete versus abstract nouns
- action versus judgment verbs
- adjective, adverb, and degree-word density
- written, spoken, professional, and internet vocabulary
- keyword clusters
- transition and connector habits
- first-person use
- emotional-word density
- fixed collocations
- signature vocabulary that must not transfer

Express a generative tendency:

```text
Use action verbs to carry judgment and reduce degree adverbs in the analytical middle;
do not transfer the source author's recurring catchphrases.
```

Lexical transfer requires a verified Chinese-original source.

## Sentence Fingerprint

Analyze:

- average length and variance
- long/short alternation
- subject omission
- statements, questions, and rhetorical questions
- coordination, progression, contrast, and causality
- punctuation and internal pauses
- paragraph-opening and paragraph-ending sentence types
- complex-sentence splitting
- fragments and standalone short sentences
- degree of certainty

Extract sentence-generation rules, not recognizable sentences. Sentence transfer also requires a verified Chinese-original source.

## Argument-Progression Fingerprint

Use “argument progression and cognitive organization,” not mind reading.

Analyze:

- story, contradiction, question, or judgment as entry
- early or delayed conclusion
- causal-chain construction
- contrast, analogy, and counterexample use
- handling objections
- movement from experience to judgment
- return from abstraction to life
- exposed uncertainty and boundary
- cognitive turn
- answer, restraint, refusal to summarize, or open ending

## Article-Rhythm Fingerprint

Analyze:

- each paragraph's job
- alternation of material and judgment
- information-density changes
- acceleration and pause
- emotional rise and fall
- judgment placement
- repeated explanation
- over-raised ending

Do not copy the source's full sequence of paragraph jobs. Reduce it to one or two transferable rhythm controls.

## Output Schema

Store four arrays:

```json
{
  "features": {
    "lexical": [],
    "sentence": [],
    "reasoning": [],
    "rhythm": []
  }
}
```

Each feature contains:

```json
{
  "feature_id": "feat-...",
  "description": "specific generative mechanism",
  "evidence": {
    "quote": "short source evidence",
    "locator": "section/paragraph/page"
  },
  "suitability": "task and style fit",
  "transfer_position": "opening/core turn/ending/whole draft",
  "intensity": "low|medium|high",
  "confidence": "low|medium|high",
  "risks": ["imitation or voice risk"],
  "transferable": true,
  "post_status": "planned"
}
```

Mark a feature `transferable: false` when the mechanism is interesting but the evidence, source eligibility, author compatibility, or task need is insufficient.
