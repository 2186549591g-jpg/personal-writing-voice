# Privacy And Storage

Use this reference before writing files, preparing examples, or publishing the repository.

## Public Repository Rule

The public skill folder should contain:

- skill instructions
- templates
- CLI scripts
- anonymous examples
- tests

The public skill folder should not contain:

- real private profiles
- unpublished drafts
- task briefs and material ledgers
- full personal samples
- private interview answers
- complete copied external articles
- sensitive influence notes

## Default Ignored Paths

Keep these ignored by default:

```text
profiles/
samples/
private/
influence-notes/
context-packs/
tasks/
*.context.md
```

The default private profile root is `writing_skill/profiles/`. Override order:

```text
--library-root <path> > PWV_LIBRARY_ROOT > writing_skill/profiles/
```

The first command that creates private data should ask for confirmation unless `--yes` is supplied intentionally.

Private task files live beside the profile root by default:

```text
tasks/
└── <author-id>/
    └── <task-id>/
        ├── brief.md
        ├── materials.md
        ├── workflow.json
        ├── influence-plan.md
        ├── influence.jsonl
        ├── draft-preflight.json
        ├── draft-review.json
        ├── memory-gate.json
        └── reader-sim.md
```

Do not export `tasks/`. It may contain live drafts, private author state, unverified facts, do-not-invent boundaries, and task-specific influence decisions.

## Profile Storage

Use this private structure:

```text
profiles/
└── <author-id>/
    ├── index.md
    ├── research/
    ├── samples/
    └── styles/
        ├── default.md
        ├── wechat-reflection.md
        ├── academic-plain.md
        └── social-short.md
```

Store profile notes as patterns, constraints, and calibration rules. Avoid full sample text unless the user explicitly wants a private archive.

## External Sources

For influence research:

- store title, URL, date, and high-level craft notes
- do not store full articles
- do not copy distinctive phrases into reusable style rules
- keep influence notes tied to the active style

## Before Publishing

Run:

```text
python personal-writing-voice/scripts/pwv.py validate-library --allow-missing
python personal-writing-voice/scripts/pwv.py release-check
python scripts/quick_validate.py personal-writing-voice
python personal-writing-voice/scripts/pwv.py export-public --output dist/public-release
```

Upload only `dist/public-release`. GitHub does not clean personal information automatically, and `.gitignore` does not protect webpage drag-and-drop uploads or zip files made from the original working folder.
