# Personal Writing Voice

中文影响力研究与个人写作迁移系统。帮助作者在保留自己真实判断与风格的前提下，研究中文原创文章的表达机制，并把筛选后的表达手法迁移到自己的写作中。

系统强调：**作者的判断和材料是意义来源，公开文章只是表达机制的证据**。它是一套技能（skill）+ 一个离线确定性 CLI 的组合，不调用任何 LLM、不联网浏览。

## 版本

当前版本：**V5.8**（2026-08 修订）

- V5 系列按基准驱动演进：每个候选版本（V5.3–V5.8）在合并前都对照 `tests/benchmarks/` 中的基线套件做评估，只有通过确定性门禁的版本才会成为安装基线。
- V5.8 为当前安装基线，包含：
  - V5 中文源筛选：只用可验证的 `zh_original` 中文原创来源，拒绝转载、聚合、SEO 农场、疑似批量 AI 文章
  - 四层语言与论证指纹：用词选择、句式生成、论证推进、文章节奏
  - 证据驱动的迁移计划：每个可迁移特征都绑定短证据、定位、用途、强度与模仿风险
  - 作者 / 材料 / 风格 / 迁移 / 近仿全套门禁
  - 读者模拟、反馈学习回路（候选 / 采纳 / 冲突 / 退役规则）、多风格隔离、私有长期记忆

## 功能

- 用少量高价值问题建立作者写作画像，而非长问卷
- 同一作者的多种写作风格互相隔离、独立演进
- 分析代表性写作样本，研究偏好作者的公开文章
- 起草与修订文章、随笔、公众号文、社交媒体文、演讲稿等
- 起草前建立任务简报与材料清单，绝不虚构经历、情感、动机、因果、事实或结论
- 去 AI 味：保留作者真实的节奏与毛边
- 确定性检查与编辑判断分离，不用单一分数冒充文章质量
- 本地 Python CLI：画像创建、任务材料、门禁校验、研究模板、迁移、上下文打包

## 结构

```text
personal-writing-voice/
├── SKILL.md                    # 技能入口：优先级、模式路由、工作流、硬门禁
├── agents/
│   └── openai.yaml             # 模型接口展示配置
├── references/                 # 分主题的参考手册（写作、迁移、门禁、隐私）
├── examples/
│   └── drafts/
│       └── ai-ish-draft.md     # 公开示例：AI 味草稿（反面示例）
├── scripts/
│   ├── pwv.py                  # CLI 入口
│   ├── pwv_core/               # 确定性逻辑实现
│   └── revision_guard.py       # 修订边界守卫
├── tests/                      # 测试与基准清单
├── README.md
├── LICENSE                     # MIT
└── THIRD_PARTY_LICENSES.md     # 可选依赖的上游许可证
```

## 安装

把 `personal-writing-voice` 文件夹复制到你的 agent skills 目录，例如：

```text
%USERPROFILE%\.codex\skills\personal-writing-voice
```

然后在对话中调用：

```text
Use $personal-writing-voice to interview me briefly, build my writing voice profile, and draft or revise an article.
```

## 首次使用

在 `personal-writing-voice/` 文件夹下：

```text
python scripts/pwv.py init-author --author cc --language zh
```

私有数据默认写入 `profiles/`（该目录已在 `.gitignore` 中忽略）。CLI 在创建前会要求确认并显示将要创建的路径；自动化场景可加 `--yes`。

## CLI 主入口

```text
python scripts/pwv.py prepare-task --author cc --style wechat-reflection --task-id task-1 --mode publish --title "题目"
python scripts/pwv.py check-draft --author cc --style wechat-reflection --task-id task-1 --draft draft.md
python scripts/pwv.py learn-feedback --author cc --style wechat-reflection --feedback "这段不像我"
```

CLI 默认离线，绝不联网、不调用 LLM。它记录证据并执行确定性门禁；研究与编辑判断由 agent 完成。

## 隐私

- 作者画像、草稿、材料、反馈、来源笔记、任务记录与上下文包属于私有数据，不会被公开导出
- `profiles/`、`写作记录/`、`context-packs/` 等私有路径已由 `.gitignore` 排除
- 本仓库只包含匿名示例，不含任何真实作者样本

## 第三方许可

核心无第三方运行时依赖。可选适配包的上游许可证见 [THIRD_PARTY_LICENSES.md](THIRD_PARTY_LICENSES.md)。

## License

[MIT](LICENSE)
