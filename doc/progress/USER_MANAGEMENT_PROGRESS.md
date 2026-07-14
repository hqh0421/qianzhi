# 用户管理开发进度台账

更新时间：2026-07-14

产品方案：[`doc/prd/USER_MANAGEMENT.md`](../prd/USER_MANAGEMENT.md)

技术方案：[`doc/tech/USER_MANAGEMENT_REFERENCE.md`](../tech/USER_MANAGEMENT_REFERENCE.md)

参考项目：Dify、Sim、RAGFlow

## 一、当前结论

用户管理已经从“方案阶段”进入“ToC 基线可测试”阶段。注册、登录、Cookie 持久化、自动刷新、路由守卫、退出、密码找回、工作区、成员和邀请主链已经具备；2026-07-14 已完成注册和登录人工验证，并用真实 HTTP Cookie 会话验证匿名重定向、Cookie 签发、会话刷新、工作台访问和退出清理。

当前仍不能标记为企业生产就绪，原因是跨工作区 IDOR、CSRF、后台任务和对象存储授权、审计日志、登录风控及企业身份能力尚未全部完成。

## 二、模块总览

| 编号 | 模块 | 状态 | 完成度 | 当前说明 |
| :--- | :--- | :--- | :---: | :--- |
| UM-1 | 账号与工作区数据模型 | 已完成基线 | 95% | users、workspaces、members、sessions、reset token、invitation 表及初始化/迁移已完成；审计表待补 |
| UM-2 | 注册、登录与会话 | 已完成基线 | 90% | 注册、登录、退出、refresh 轮换、密码重置、会话撤销可用；限流和设备元数据待补 |
| UM-3 | Cookie 与路由守卫 | 已完成基线 | 95% | HttpOnly Cookie、Next Middleware、AuthBoundary、登录页反向守卫、超时收尾已完成 |
| UM-4 | 认证上下文与 API 保护 | 部分完成 | 80% | CurrentUser/WorkspaceContext 已接核心 API 与 SSE；仍需全量路由审计和自动化测试 |
| UM-5 | 业务资源工作区隔离 | 部分完成 | 85% | 工作流、知识库、文件、模型、会话、MCP/Skill 主链已接入；Celery、MinIO 和 IDOR 门禁待补 |
| UM-6 | 工作区管理 | 已完成基线 | 90% | 列表、创建、切换、当前工作区 Cookie、设置页可用；重命名、头像、最近使用体验待补 |
| UM-7 | 成员与邀请 | 已完成基线 | 85% | 邀请、接受、撤销、角色变更、移除、Owner 转移已实现；审计和重发待补 |
| UM-8 | 固定角色权限矩阵 | 部分完成 | 45% | owner/admin/editor/member 基础校验存在；统一 permission dependency 和 capability API 待补 |
| UM-9 | 前端账号与安全中心 | 部分完成 | 75% | 登录/注册、忘记/重置/修改密码、工作区成员页、退出入口可用；设备会话页待补 |
| UM-10 | 审计与安全运营 | 未完成 | 10% | 仅有应用日志；结构化安全审计、告警和导出待建设 |
| UM-11 | ToB 身份与组织 | 规划中 | 5% | Organization、OIDC/SAML、SCIM、MFA、企业域和用户组进入后续路线 |
| UM-12 | 配额、用量与计费 | 未完成 | 0% | 依赖可信工作区归属、审计和统一用量口径 |

## 三、已完成的 ToC 基线

### 3.1 身份与会话

- [x] 邮箱密码注册和登录。
- [x] 注册事务内创建初始工作区和 Owner 成员关系。
- [x] access/refresh 随机 token，数据库只保存 hash。
- [x] access token 和 refresh token 轮换、过期和撤销。
- [x] HttpOnly、SameSite Cookie；生产环境 Secure。
- [x] 忘记密码、重置密码和修改密码。
- [x] 会话列表、单会话撤销、密码修改后撤销其他会话。
- [x] Web Cookie 鉴权与 Bearer 兼容。

### 3.2 前端登录状态

- [x] 匿名访问受保护页面时跳转 `/login?next=...`。
- [x] 已登录访问 `/login` 时回到安全 next 地址或工作台。
- [x] 全局 AuthBoundary 在页面渲染前校验真实会话。
- [x] 401 自动 refresh，refresh token 轮换后重试原请求。
- [x] 会话检测具有超时和 finally 收尾，不永久卡 loading。
- [x] 退出时撤销后端 session、清 Cookie 和本地工作区状态。
- [x] SSE 直连请求携带 Cookie 和工作区上下文。

### 3.3 工作区与成员

- [x] 一个账号加入多个工作区。
- [x] 创建和切换工作区。
- [x] 服务端验证成员关系后保存当前工作区 Cookie。
- [x] Owner/Admin/Editor/Member 固定角色基础。
- [x] 成员列表、添加、改角色、移除。
- [x] 一次性邀请 token、邮件发送扩展、接受和撤销。
- [x] Owner 所有权转移。
- [x] 移除成员时撤销其会话。

## 四、ToC 上线硬门禁

| 门禁 | 优先级 | 状态 | 验收标准 |
| :--- | :--- | :--- | :--- |
| 跨工作区 IDOR | P0 | 未完成 | A 工作区无法读取、更新、删除或运行 B 工作区任何资源 |
| Cookie CSRF | P0 | 未完成 | 所有写请求具备 CSRF token 或同等保护并有测试 |
| 全量 API 默认保护 | P0 | 进行中 | 除公开白名单外，所有业务 API 必须认证并绑定工作区 |
| SSE/后台任务一致授权 | P0 | 进行中 | 建连、重连、Celery 任务都携带并复核用户与工作区 |
| MinIO 文件隔离 | P0 | 进行中 | 对象 key、下载、预签名 URL 均按工作区重新授权 |
| 固定角色矩阵 | P0 | 进行中 | 角色动作由后端统一 permission dependency 执行 |
| 安全审计日志 | P0 | 未完成 | 登录、成员、权限、凭据、删除事件可查询且不含敏感明文 |
| 登录风控 | P1 | 未完成 | 邮箱/IP 限流、失败计数、设备/IP 元数据和异常告警 |
| 邮件交付 | P1 | 待部署验收 | 重置和邀请邮件在实际 SMTP 环境可靠送达 |

## 五、ToB 企业路线

| 阶段 | 状态 | 主要工作 |
| :--- | :--- | :--- |
| B0：ToC 多用户稳定 | 当前阶段 | 完成 IDOR、CSRF、固定角色、审计基线 |
| B1：团队管理 | 规划 | 用户组、资源 ACL、工作区策略、用量统计 |
| B2：企业身份 | 规划 | OIDC、SAML、MFA、企业域、JIT Provisioning |
| B3：组织目录 | 规划 | Organization、部门、SCIM、入转调离生命周期 |
| B4：治理合规 | 规划 | 审计中心、告警、保留策略、审批、密钥治理 |
| B5：商业化 | 规划 | 配额、预算、账单、许可证、SLA |

## 六、测试记录

### 2026-07-14 基础登录链路

| 场景 | 结果 |
| :--- | :--- |
| 无 Cookie 访问 `/` | 通过：307 跳转 `/login?next=%2F` |
| 注册账号和初始工作区 | 通过：201，返回 1 个工作区 |
| 登录签发 Cookie | 通过：access/workspace/refresh 三个 Cookie |
| Cookie 访问 `/auth/me` | 通过：200 |
| 登录后访问工作台 | 通过：200 |
| refresh token 轮换 | 通过：旧 refresh 被替换，`/auth/me` 继续 200 |
| 退出登录 | 通过：204，撤销 session 并清 Cookie |
| 退出后访问工作台 | 通过：重新进入 `/login?next=%2F` |
| 登录状态检查失败收尾 | 通过：204 和网络异常不会永久卡 loading，8 秒超时兜底 |
| 前端 TypeScript | 通过：`pnpm type-check` |
| 后端认证模块编译 | 通过：uv Python 3.12 `py_compile` |

## 七、下一步顺序

1. 建立跨工作区 IDOR 自动化测试矩阵。
2. 为 Cookie 写请求增加 CSRF 保护。
3. 建立统一 permission dependency 和 capability API。
4. 补齐 Celery、SSE 重连、MinIO 下载的授权测试。
5. 新增结构化审计表和安全事件。
6. 完成 ToC 稳定门禁后，再启动 B1 团队版；不提前堆叠 SAML/SCIM 复杂度。
