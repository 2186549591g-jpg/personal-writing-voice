# Optional Dependency Licenses

PWV core has no third-party runtime dependency. Optional packages are not bundled.

| Group | Package | Upstream license / boundary |
|---|---|---|
| web | Trafilatura | Apache-2.0 |
| web | lxml-html-clean | BSD-3-Clause |
| similarity | RapidFuzz | MIT |
| similarity | OpenCC | Apache-2.0 |
| proofread | pycorrector | Apache-2.0; model licenses must be checked separately |
| proofread | PyTorch | BSD-style; bundled third-party notices still apply |
| privacy | Microsoft Presidio | MIT; NLP engine/model licenses remain separate |
| nlp-lite | jieba | MIT |
| nlp-full | HanLP code | Apache-2.0 |
| nlp-full | HanLP models | Often CC BY-NC-SA 4.0 or model-specific; never assume commercial permission |
| dev | Hypothesis | MPL-2.0 |

No optional adapter installs packages or downloads models automatically. Commercial release requires an explicit compatible license for every supplied model.
