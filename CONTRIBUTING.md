# Contributing to Qianzhi

**English** | [简体中文](#参与贡献)

## Getting started

Read the [README](README.md), [Docker guide](docker/README.md) and [script guide](scripts/README.md). For public contributions, fork this repository, create a focused branch from current main, and work in a local isolated environment. The development stack uses Docker Compose v2; backend checks require Python 3.12+ and uv.

Discuss substantial design or interface changes before implementing them. Keep changes narrowly scoped, follow existing conventions, and include compatible schema migrations and tests when relevant.

## Verify your changes

From the repository root in a bash environment:

```bash
bash scripts/ci-gate.sh
```

The checked-in gate covers the Alembic head, pytest and changed backend Python files. Database and image-related tests may require extra setup; report skips honestly. For frontend changes, use the commands in [frontend/package.json](frontend/package.json), including the build and applicable tests. Document commands, results, failure/skip reasons and relevant UI screenshots in the PR. Do not claim verification that was not performed.

Use the issue and PR templates, and follow the [Code of Conduct](CODE_OF_CONDUCT.md). For vulnerabilities, use [SECURITY.md](SECURITY.md) rather than public details. Never commit real credentials, local configuration, customer data, generated artifacts or unrelated changes.

## Licensing

Platform contributions must be suitable for distribution under the repository's [AGPL-3.0-only license](LICENSE) and must respect third-party terms and notices. Submit only material you have the right to contribute. The standalone [qianzhi-harness SDK](https://github.com/hqh0421/qianzhi-harness) has its own Apache-2.0 license. This guide is not a contributor license agreement; alternative commercial licensing requires separate written agreement with the applicable rights holders.

---

# 参与贡献

[English](#contributing-to-qianzhi) | **简体中文**

## 开始开发

阅读 [README](README.zh-CN.md)、[Docker 指南](docker/README.md) 和 [脚本指南](scripts/README.md)。公开贡献请先 Fork 本仓库，从当前 main 创建聚焦的分支，在本地隔离环境工作。开发栈使用 Docker Compose v2；后端检查需要 Python 3.12+ 与 uv。

重大设计或接口调整应先讨论。控制改动范围，遵守现有约定，相关变更应配套兼容的数据库迁移及测试。

## 验证改动

在仓库根目录的 bash 环境运行：

```bash
bash scripts/ci-gate.sh
```

现有门禁检查 Alembic 迁移头、pytest 和改动过的后端 Python 文件。数据库及镜像相关测试可能需要额外准备，应如实说明跳过项。前端改动使用 [frontend/package.json](frontend/package.json) 中的构建与相关测试命令。PR 中注明命令、结果、失败或跳过原因，以及适用的界面截图。不得声称完成了未执行的验证。

使用 Issue 与 PR 模板，并遵守 [行为准则](CODE_OF_CONDUCT.md)。漏洞报告请遵循 [安全政策](SECURITY.md)，不要公开细节。不得提交实际凭据、本地配置、客户数据、生成产物或无关改动。

## 授权

平台贡献须适合依据仓库 [AGPL-3.0-only 许可证](LICENSE) 分发，并遵守第三方许可及声明。请仅提交有权贡献的材料。独立 [qianzhi-harness SDK](https://github.com/hqh0421/qianzhi-harness) 适用其 Apache-2.0 许可证。本指南并非贡献者许可协议；替代商业授权需与相应权利人另行签订书面协议。
