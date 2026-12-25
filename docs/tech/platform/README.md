# Platform 模块文档索引

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档版本 2.0｜适用版本：历史 V2（V3 待专项复核）｜状态：模块导航｜更新时间：2026-09-07｜上级入口：[技术架构总入口](../README.md)

| 类型 | 文件 | 唯一职责 |
| :--- | :--- | :--- |
| 主架构 | [后端架构](backend-architecture.md) | API、Service、Repository、数据和基础设施边界 |
| 横切架构 | [平台安全](PLATFORM_SECURITY_ARCHITECTURE.md) | 身份、租户、凭据、沙箱、供应链和审计门禁 |
| 专项规范 | [用户与权限](USER_MANAGEMENT_REFERENCE.md) | 用户、工作区、成员、角色和资源归属 |
| 专项规范 | [配置与密钥](CONFIGURATION_STRATEGY.md) | 配置分层、Secret 和环境绑定 |
| 专项规范 | [文件系统](FILE_SYSTEM_IMPLEMENTATION.md) | 文件域、对象存储、授权和 Agent 文件工具 |
| 专项规范 | [日志架构](LOGGING_ARCHITECTURE.md) | 日志结构、脱敏、采集和查询 |
| 强制规范 | [SSE 传输](SSE_TRANSPORT.md) | 流式链路和代理边界 |
| 技术基线 | [技术栈](TECH_STACK_SELECTION.md) | 依赖选型和工程分层，不承担业务架构 |

产品范围见[V2 产品规划](../../prd/modules/README.md)，状态见[项目总览](../../progress/PROJECT_STATUS.md)。
