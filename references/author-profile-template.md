# Author Profile Template

Profiles use `schema_version: 3`. V2 profiles remain readable and can be migrated with `migrate-profile --author <id>`.

## Author Index Sections

Required frontmatter:

```yaml
schema_version: 3
type: author_index
author_id: <id>
language: zh
state: provisional
created_at: YYYY-MM-DD
updated_at: YYYY-MM-DD
```

Core sections:

- Status
- Author-Wide Constants
- Writing Philosophy
- Durable Boundaries
- Reader Relationships
- Cross-Style Notes

Keep style-specific rhythm, opening habits, and taboo phrases out of the author index unless they truly apply across styles.

## Style Profile Sections

Required frontmatter adds `style_id`.

Core sections:

- Style Identity
- Audience And Reader Effect
- Stable Voice Traits
- Structure Preferences
- Generative Moves
- Material Habits
- Rhythm And Language
- Taboo List
- Influence Notes
- Current Risks
- Controlled Blends
- Rule Status
- Calibration Log
- Retired Rules

`Generative Moves` records how the style starts, judges, turns, and closes. `Current Risks` records where this style writes fake specificity, fake emotion, fake certainty, or false polish. `Rule Status` prevents raw feedback from becoming permanent too quickly.
