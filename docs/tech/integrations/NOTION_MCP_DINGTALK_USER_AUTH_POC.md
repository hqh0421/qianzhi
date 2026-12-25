# Notion 官方 MCP 与钉钉用户授权/服务发现接入方案

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

更新时间：2026-08-11

## 结论

Notion 采用官方托管远程 MCP，不要求用户填写 Notion 密码，也不在工作区保存 Integration Token 明文。用户在 Notion 官方页面完成 OAuth，服务端通过 OAuth Protected Resource Metadata、Authorization Server Metadata、动态客户端注册和 PKCE 获取 Connection Token；Token、刷新令牌及动态客户端元数据均由现有加密字段保存。运行时只开放 `notion.get_self`、`notion.search`、`notion.fetch` 三个语义动作，并在调用前检查 MCP 协议版本、工具别名及输入 Schema。

钉钉用户授权 POC 采用官方 `dws` 的浏览器回环登录或设备码登录做候选方案，服务发现只允许执行 `dws schema --all --format json`，不读取 Token、通讯录、消息、日历等业务数据。现有企业 App Connector 保留，用于机器人群消息和待办等工作区共享动作；用户授权连接与企业 App 连接使用不同 auth mode，不互相覆盖。

“只填写账号密码接入”不作为方案：平台不应收集第三方账号密码。可接受的低门槛体验是点击“连接”后跳转官方 OAuth，或在无浏览器环境使用设备码。

## Notion 托管 MCP

官方资料：

- [Notion MCP 快速开始](https://developers.notion.com/guides/mcp/get-started-with-mcp)
- [自定义 MCP Client 的 OAuth 接入](https://developers.notion.com/guides/mcp/build-mcp-client)
- [Notion MCP 支持的工具](https://developers.notion.com/guides/mcp/mcp-supported-tools)
- [MCP Authorization 规范 2025-11-25](https://modelcontextprotocol.io/specification/2025-11-25/basic/authorization)

### 已落地链路

1. 市场安装并启用 Notion 1.0.0。
2. 前端点击“连接 Notion MCP”，后端发现 OAuth 元数据并动态注册客户端。
3. 后端创建 10 分钟有效、一次性消费的 state，并保存加密 PKCE verifier 与加密 OAuth metadata。
4. 浏览器跳转 Notion 官方授权页；回调携带 `resource=https://mcp.notion.com/mcp` 兑换 Token。
5. Connection Token、refresh token、动态 client id/secret、token/revoke endpoint 只在服务端加密保存。
6. 每次 MCP 调用先执行 initialize、分页 tools/list、协议版本检查和托管 allowlist 解析；上游新增工具不会自动暴露。
7. 连接刷新使用 Redis `SET NX EX` 分布式锁，Redis 不可用时仍由数据库凭据行锁防止重复刷新。

### 安全边界

- 仅信任 HTTPS 且主机为 `notion.com` 或其子域的发现、注册、授权、Token 和撤销端点。
- MCP 输出限制为 30,000 字符；Token 不进入 API 响应、Agent 上下文、验收报告或审计元数据。
- 上游协议不在受支持集合、工具缺失或输入 Schema 非 object 时拒绝调用。
- 当前 `get_self` 兼容 `notion-get-self`，并允许在上游未提供该工具时使用官方 fetch/self 语义别名；删除、更新等未托管工具不会暴露。

## 钉钉用户授权 POC

参考实现：[DingTalk Workspace CLI](https://github.com/DingTalk-Real-AI/dingtalk-workspace-cli)。该项目提供浏览器回环登录、设备码登录、自定义 App、多 Profile、Schema 服务发现和升级校验能力。

### POC 接口

`GET /api/v1/integrations/providers/dingtalk/user-auth-poc`

仅 `integration.manage` 可调用。默认 `DINGTALK_DWS_POC_ENABLED=false`，返回离线能力基线；启用且找到 `dws` 时只执行：

```text
dws schema --all --format json
```

约束：20 秒超时、5 MB 输出上限、JSON object 校验、产品名规范化，只保存 Schema SHA-256，不保存原始 Schema、登录 Token 或业务响应。

### 双连接模式

| 模式 | 所有者 | 用途 | 当前状态 |
| :--- | :--- | :--- | :--- |
| 企业 App Connector | 工作区 | 机器人群消息、创建待办等共享写动作 | 保留并继续使用 |
| 用户 OAuth/dws | 个人用户/Profile | 用户日历、通讯录、云盘、文档等按用户权限发现 | POC，尚未取得真实租户授权 |

后续进入生产前还需要：固定并校验 `dws` 版本与发布 SHA-256、Profile 与 Connection 的加密映射、Token 撤销/刷新、细粒度产品 allowlist、真实测试租户只读验收，以及所有写动作的逐次审批。

## 验收状态

- Notion：代码、迁移、前端入口、allowlist 和自动化契约测试已完成；因当前环境没有专用 Notion 测试工作区，真实 OAuth/MCP 探针待执行。
- 钉钉：离线服务目录基线与受限 Schema 探测已完成；当前环境没有 `dws` 可执行文件和测试租户，用户授权 POC 尚未执行真实登录。
- 企业 App Connector：保持原行为，不因用户授权 POC 改写现有凭据或动作绑定。
