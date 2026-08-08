# Revision Safety

Keep three files: A0 is the immutable original and its SHA-256 anchor; Cn is the last user-accepted text; Pn is the current candidate. Never use Pn as the next source until the author explicitly accepts it. If A0 or its hash changes, stop and ask to rebuild the baseline.

Select exactly one mode. `copyedit` automatically changes only A-class hard errors. `line-edit` and `de-ai` may propose B-class ambiguities but must not alter them before permission. `rewrite` requires clear scope. `draft` uses the material ledger. `evaluation` diagnoses only.

Every diff hunk needs a finding ledger record: `finding_id`, `class`, `source_quote`, `occurrence`, `reason`, `evidence`, `replacement`, and `authorization`. A missing rule, reader-misunderstanding path, or authorization downgrades a proposed change to C and preserves the original. No facts, experience, motives, causal relations, emotions, or conclusions may be supplied by the editor.

Run `pwv.py compare-revision --anchor A0.md --source Cn.md --candidate Pn.md --mode copyedit --findings findings.json`. Copyedit warns over 5% substantive change and blocks over 10%, or any paragraph addition/deletion/move. Line-edit/de-ai warn over 15% and block over 25%. Numeric, date, percentage, money, negation, modality, degree, causality, and quotation changes are never exempt from the finding-and-authorization requirement.
