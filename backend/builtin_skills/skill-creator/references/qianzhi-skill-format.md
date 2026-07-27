# Qianzhi Skill package format

## Standard layout

```text
skill-name/
├── SKILL.md
├── agents/openai.yaml
├── scripts/
├── references/
└── assets/
```

Only `SKILL.md` is required. Keep its YAML frontmatter portable:

```yaml
---
name: example-skill
description: Explain what the Skill does and when the Agent should use it.
---
```

Use `agents/openai.yaml` for optional display metadata. All paths in that file are relative to the
Skill root.

## Qianzhi executable extension

Qianzhi supports a controlled extension for Skills that need a deterministic Python step:

```yaml
execution:
  runtime: python
  entrypoint: scripts/main.py
  timeoutSeconds: 60
```

The extension is a top-level `SKILL.md` frontmatter field because imported workspace packages use
it to register `run_user_skill`. A platform-managed built-in Skill may instead receive the same
execution metadata from `backend/builtin_skills/catalog.yaml`, leaving its own frontmatter fully
portable.

The entrypoint:

- reads JSON parameters from `QIANZHI_SKILL_INPUT`;
- writes downloadable artifacts only under `QIANZHI_SKILL_OUTPUT_DIR`;
- uses UTF-8 for source, input, output, stdout, and stderr;
- must not expect database, MinIO, model, or third-party credentials;
- must not install dependencies at runtime.

Only declare an executable extension when the referenced Python entrypoint is included in the
package.

## Safety and portability

- Use lowercase hyphen-case names no longer than 64 characters.
- Keep paths relative, slash-separated, and free of `..`.
- Keep one `SKILL.md` at the package root.
- Prefer text resources in UTF-8.
- Avoid generated caches, virtual environments, secrets, and dependency archives.
- Do not include README, changelog, or separate installation documentation.
