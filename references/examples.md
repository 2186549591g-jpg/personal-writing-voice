# Examples

These examples are anonymous and intentionally small. They show structure, not a real author's private voice.

## CLI Quick Start

```text
python personal-writing-voice/scripts/pwv.py --yes init-author --author demo-author --language zh
python personal-writing-voice/scripts/pwv.py new-style --author demo-author --style reflection --purpose "匿名演示短评"
python personal-writing-voice/scripts/pwv.py prepare-task --author demo-author --style reflection --task-id demo-piece --mode fast --title "工具与课堂"
python personal-writing-voice/scripts/pwv.py add-material --author demo-author --task-id demo-piece --kind emotional-anchor --text "作者真正介意的是课堂里被指标遮住的学生。"
python personal-writing-voice/scripts/pwv.py draft-preflight --author demo-author --style reflection --task-id demo-piece
python personal-writing-voice/scripts/pwv.py check-draft --author demo-author --style reflection --task-id demo-piece --draft personal-writing-voice/examples/drafts/ai-ish-draft.md
python personal-writing-voice/scripts/pwv.py evaluate-draft --author demo-author --style default --draft personal-writing-voice/examples/drafts/ai-ish-draft.md --mode full
python personal-writing-voice/scripts/pwv.py learn-feedback --author demo-author --style reflection --feedback "这段太像评论腔，不像我。"
```

## Profile Fragment

```markdown
---
schema_version: 3
type: style_profile
author_id: demo-author
style_id: default
language: zh
state: provisional
created_at: 2026-07-07
updated_at: 2026-07-07
---

# Style: default

## Style Identity

- Purpose: 公众号反思长文，给熟悉教育和技术议题的普通读者。

## Generative Moves

- Opening moves: start from a concrete pressure
- Judgment moves: name the cost before the slogan

## Rhythm And Language

- 多用中等长度段落，允许短句停顿。
- 避免一口气铺开三个并列概念。

## Taboo List

- 赋能
- 底层逻辑
- 总的来说

## Rule Status

- Candidate: 开头不要从时代背景开始
- Adopted:
- Conflict:
- Retired:
```

## Before And After

Before:

```text
总的来说，技术正在深度赋能教育生态，我们应该积极拥抱变化。
```

After:

```text
我更在意的是另一件事：当一堂课被拆成数据指标以后，老师还能不能看见那个突然沉默的学生。
```

The after version is not universally better. It is better for a reflective style that wants concrete pressure, visible concern, and restrained judgment.

## Influence Card

```text
Source title:
URL:
Publication date:
Source role:
Chinese original:
Genre/reader/topic fit:

Transferable feature:
- Mechanism:
- Short evidence and locator:
- Suitability:
- Use position:
- Intensity:
- Risk:

What not to borrow:
- Signature wording
- Unique metaphor
- Recognizable sentence pattern
- Full structure path
```
