# 第三方动作资源参数设计

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

## 结论

采用“连接授权 + 搭建时资源选择 + 运行时字段映射”的三层模型：

1. 集成中心只保存账号授权、租户验收、权限范围和动作启用状态。
2. 工作流节点配置时选择目标资源，例如钉钉机器人和目标群；资源内部 ID 写入节点配置，不写入凭据表。
3. 每次运行只动态计算消息标题、正文等业务字段。用户输入只用于业务内容，不用于填写 `robotCode`、`openConversationId` 这类基础设施标识。

## 成熟平台参考

- Make 在模块搭建阶段配置连接、目标资源和必填字段，也允许把上游模块字段映射到动作参数：
  https://help.make.com/module-settings
- Zapier 的动作字段支持从前序步骤选择字段进行映射，静态配置和运行时动态值分离：
  https://help.zapier.com/hc/en-us/articles/8496343026701-Send-data-between-steps-by-mapping-fields
- n8n 将 Slack 频道、表格页签等资源做成 resource locator / load-options 下拉资源：
  https://github.com/n8n-io/n8n-docs/blob/main/docs/connect/connect-to-n8n-mcp-server/mcp-server-tools-reference.md

## 适用于本项目的钉钉方案

### 第一阶段：可用且安全

- 在插件动作面板展示动作 `inputSchema` 和必填字段。
- `robotCode`、`openConversationId` 在节点配置阶段填写或选择；`title`、`text` 支持变量映射。
- 运行前审批展示解析后的目标群、标题和正文摘要。
- 服务端继续强制校验当前成员、连接状态、动作绑定和审批凭证。

### 第二阶段：资源选择器

建议新增：

```text
GET /api/v1/integrations/connections/{connection_id}/dingtalk/robots
GET /api/v1/integrations/connections/{connection_id}/dingtalk/groups?robotCode=...
```

接口使用当前工作区和成员身份获取访问令牌，只返回名称、脱敏展示信息和资源 ID，不返回 token、Secret。节点配置保存：

```json
{
  "robotCode": "robot_xxx",
  "openConversationId": "cid_xxx",
  "title": "当前时间播报",
  "text": "{{获取当前时间.output}}"
}
```

如果钉钉租户权限不支持列出机器人或群，保留“手动填写 ID”作为明确的高级回退，不把 ID 放到每次运行输入中。

### 第三阶段：资源失效处理

- 运行前检查资源是否仍属于当前连接可访问范围。
- 群被删除、机器人被移除或连接重新授权后，节点标记为“资源需重新选择”。
- 不自动把同名群替换为新群，避免误发消息。

## 当前代码状态

- `AgentToolDefinition.inputSchema` 已返回给前端动作选择器。
- 选中动作后，节点面板显示必填参数提示。
- 空 `payload` 不再覆盖上游输入。
- 钉钉动作缺少 `robotCode/openConversationId/title/text` 时仍会阻止执行，这是安全行为；下一步实现资源接口和结构化参数表单。
