# GitHub 官方远程 MCP 全链路验收（脱敏）

> 文档元数据：文档版本 1.0｜适用产品版本 V1｜状态 历史验收记录｜更新时间 2026-09-02｜上级入口 [文档总入口](../README.md)

执行日期：2026-08-11
结论：BLOCKED — 当前运行环境未提供专用 GitHub OAuth App、测试账号或测试仓库参数，未执行真实 GitHub 登录及远程 MCP 租户调用，不能标记为通过。

## 本轮完成的验收能力

验收接口支持传入专用测试仓库的 owner、name、搜索条件和测试文件路径，并可显式启用以下四个只读动作绑定：

- `github.get_me`
- `github.search_repositories`
- `github.get_file_contents`
- `github.list_issues`

完整验收通过生产动作绑定与 Agent 工具校验路径执行。报告和审计只保存 provider、整体状态、检查项 ID、检查项状态和固定描述；不保存 OAuth code、access token、账号名、仓库名、搜索条件、文件路径、文件内容、Issue 内容或 MCP 原始输出。

## 自动化验证结果

| 检查 | 结果 |
| :--- | :--- |
| OAuth state/PKCE、scope、一次性 state 消费 | PASS（契约测试） |
| Token 仅服务端保存且不进入响应 | PASS（契约测试） |
| 官方远程 MCP endpoint、只读 header、四工具 allowlist | PASS（契约测试） |
| MCP initialize/tools/list 协议与工具兼容检查 | PASS（契约测试） |
| 四个动作绑定全链路执行 | PASS（Fake 上游契约测试） |
| 报告不保留上游输出和测试仓库标识 | PASS（契约测试） |
| 专用测试账号真实登录 | BLOCKED（缺少凭据） |
| `get_me`、仓库搜索、文件读取、Issue 列表真实调用 | BLOCKED（缺少账号和测试仓库） |

## 真实验收所需输入

由测试负责人在运行环境中配置 GitHub OAuth App Client ID/Secret，并创建权限受控的测试账号和测试仓库。随后从集成中心完成 OAuth，调用 acceptance API 时提交测试仓库参数并设置 `ensureActionBindings=true`。执行后只归档本格式的脱敏状态报告，不归档浏览器截图中的账号、仓库内容或任何 Token。

参考：[GitHub MCP Server](https://github.com/github/github-mcp-server)、[GitHub MCP Host Integration](https://github.com/github/github-mcp-server/blob/main/docs/host-integration.md)。