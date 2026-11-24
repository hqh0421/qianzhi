# ppt-master（vendored）— 来源与边界

| 项 | 说明 |
| :--- | :--- |
| 上游 | https://github.com/hugohe3/ppt-master |
| 版本 | 6.8.0（SKILL.md metadata） |
| 许可 | MIT（上游 `LICENSE`；`scripts/attribution_guard.py` 完整性门禁随包验证通过） |
| 接入方式 | `backend/builtin_skills/catalog.yaml` 注册，`enabledByDefault: false`（opt-in，按工作区启用） |
| 用途 | 平台通用 PPT 生成能力：智能体读取 SKILL.md 后按路由调用本包脚本生成可编辑 PPTX；也支持用户自行导入等价 skill 包 |

## 分发形态

本包只含指令与脚本（`SKILL.md` + `workflows/` + `scripts/` + `references/`），不含上游 `templates/`（43MB 模板资产）。需要 `create-template` 路线时按上游同步命令补齐。

## 依赖边界

- 主链（SVG→PPTX 转换）需要：`python-pptx`、`XlsxWriter`、`skia-pathops`、`uharfbuzz`；其中 `python-pptx` 已在 `backend/pyproject.toml`。
- `PyMuPDF`（AGPL-3.0）仅用于 PDF 源转 Markdown，本平台不启用该输入路径、不引入该依赖；如需重分发含该依赖的 bundle，须先核对 AGPL 条款。
- AI 生图脚本（`image_gen.py`）依赖的厂商密钥属独立授权能力，默认不启用。

## 同步命令（升级版本时）

```bash
git clone --depth 1 https://github.com/hugohe3/ppt-master.git reference-projects/ppt-master
# 按本目录现有范围重拷：SKILL.md/LICENSE/SPONSORS*/requirements.txt/.env.example + scripts/ + workflows/ + references/
# 末尾必须复跑：python scripts/attribution_guard.py（非零退出即停止使用）
```

## 许可红线

MIT 主链可用；AGPL / source-available 的转换器（PyMuPDF、svg2ooxml 等）不引入主链。attribution_guard 校验失败时停止使用该包。
