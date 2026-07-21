# 用户管理开发进度台账

更新时间：2026-07-17

产品方案：[`doc/prd/USER_MANAGEMENT.md`](../prd/USER_MANAGEMENT.md)

技术方案：[`doc/tech/USER_MANAGEMENT_REFERENCE.md`](../tech/USER_MANAGEMENT_REFERENCE.md)

参考项目：Dify、Sim、RAGFlow

## 一、当前结论

用户管理已经从“方案阶段”进入“ToC 基线可测试”阶段。注册、登录、Cookie 持久化、自动刷新、路由守卫、退出、密码找回、工作区、成员和邀请主链已经具备；2026-07-14 已完成注册和登录人工验证。2026-07-15 已落地 Cookie CSRF 双提交校验、固定角色 capability API 和安全审计基线。2026-07-16 新增迁移 `20260716_0013`：当 `default` 下存在旧资源时，为迁移时已有用户补充默认工作区 Owner 关系，恢复模型、知识库、工作流和文件的历史可见性。2026-07-17 已补齐邀请重发、成员关系 ID、角色管理边界、成员退出和工作区成员页风险操作确认交互。

当前仍不能标记为企业生产就绪，原因是跨工作区 IDOR、CSRF、后台任务和对象存储授权、审计日志、登录风控及企业身份能力尚未全部完成。

## 二、模块总览

| 编号 | 模块 | 状态 | 完成度 | 当前说明 |
| :--- | :--- | :--- | :---: | :--- |
| UM-1 | 账号与工作区数据模型 | 已完成基线 | 97% | users、workspaces、members、sessions、reset token、invitation、audit_logs 表及迁移已完成；组织/部门模型未实现 |
| UM-2 | 注册、登录与会话 | 已完成基线 | 97% | 注册、登录、退出、refresh 轮换、密码重置、会话撤销可用；密码重置现采用单邮箱/IP 短窗口限流、仅最新链接有效和一次性令牌；失败限流已支持 Redis 跨实例计数与本地降级，实际 Redis 高可用与监控待部署验收 |
| UM-3 | Cookie 与路由守卫 | 已完成基线 | 97% | HttpOnly Cookie、Next Middleware、AuthBoundary、登录页反向守卫、超时收尾已完成；刷新页面后会在渲染受保护内容前恢复本地工作区上下文，避免请求遗漏 `X-Workspace-ID` |
| UM-4 | 认证上下文与 API 保护 | 已完成基线 | 92% | 所有业务资源路由已默认绑定 WorkspaceContext；Agent Registry 与工作流 SSE 也提升为路由级保护，并有自动化回归防止新增端点漏保护 |
| UM-5 | 业务资源工作区隔离 | 部分完成 | 94% | 工作流、知识库、文件、模型、会话、MCP/Skill、知识库 Celery 主链已接入；会话创建会复核关联工作流归属，后台索引任务强制并规范化 workspace_id，关键模型均按其过滤；真实双工作区 IDOR 与对象存储端到端回归待补 |
| UM-6 | 工作区管理 | 已完成基线 | 90% | 列表、创建、切换、当前工作区 Cookie、设置页可用；重命名、头像、最近使用体验待补 |
| UM-7 | 成员与邀请 | 已完成基线 | 94% | 邀请创建/接受/撤销/重发、一次性 token 失效、角色变更、成员退出、Owner 转移已实现；成员列表显式返回 membershipId，避免把用户 ID 误用于成员关系操作 |
| UM-8 | 固定角色权限矩阵 | 部分完成 | 75% | owner/admin/editor/member/viewer 固定角色 capability API 已提供；工作流、知识库、模型、集成、Agent、Agent 会话解析、会话读写与文件写入/删除已接入统一 permission dependency，剩余边缘接口待审计 |
| UM-9 | 前端账号与安全中心 | 已完成基线 | 92% | 登录/注册、忘记/重置/修改密码、未登录守卫、工作区成员页、邀请接受页、设备会话撤销、审计查看入口、退出入口可用；工作区风险操作已统一确认弹窗 |
| UM-10 | 审计与安全运营 | 部分完成 | 58% | audit_logs 表、身份/成员/邀请/工作区及工作流保存、删除、运行事件已写入和可查询；安全页支持当前工作区 CSV 导出；告警和更多资源事件待补 |
| UM-11 | ToB 身份与组织 | 规划中 | 5% | Organization、OIDC/SAML、SCIM、MFA、企业域和用户组进入后续路线 |
| UM-12 | 配额、用量与计费 | 未完成 | 0% | 依赖可信工作区归属、审计和统一用量口径 |

## 三、已完成的 ToC 基线

### 3.1 身份与会话

- [x] 邮箱密码注册和登录。
- [x] 注册事务内创建初始工作区和 Owner 成员关系。
- [x] 明确注册只创建一个初始工作区；`default` 仅承担历史兼容，不是新用户自动拥有的第二工作区。
- [x] `20260716_0013` 为存在 `default` 历史资源的迁移时已有用户回填成员关系。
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
- [x] 统一 API 客户端从 localStorage 注入 `X-Workspace-ID`，后端按“请求头优先、Cookie 兜底”解析并校验成员关系。
- [x] Owner/Admin/Editor/Member 固定角色基础。
- [x] 成员列表、添加、改角色、移除。
- [x] 一次性邀请 token、邮件发送扩展、接受和撤销。
- [x] 接受邀请后自动将受邀工作区写入服务端工作区 Cookie 和前端工作区状态，避免跳转后的受保护请求缺少工作区上下文。
- [x] Owner 所有权转移。
- [x] 移除成员时撤销其会话。
- [x] 邀请 token 重发：生成新 token、旧链接立即失效、前端提供复制和打开接受页入口。
- [x] 成员列表返回 `membershipId`；角色变更、移除和 Owner 转移均以工作区成员关系 ID 操作。
- [x] 角色边界：管理员不能变更自己的角色或其他管理员角色；移除成员仅允许 Owner；Owner 可指定任一非 Owner 成员接任所有权。
- [x] 非 Owner 成员可自行退出工作区；Owner 必须先移交所有权。
- [x] 工作区成员页仅展示待接受邀请，历史邀请由审计日志追溯；风险操作采用统一确认弹窗。

### 3.4 2026-07-15 代码对照补充

- [x] 后端 `identity.py` 覆盖 refresh、reset password、workspace switch、member lifecycle、invitation lifecycle。
- [x] 前端 `middleware.ts` 与 `AuthBoundary` 覆盖未登录先进入登录/注册页的主路径。
- [x] 前端工作区设置页覆盖工作区选择、创建、成员和邀请管理主路径。
- [x] 知识库 Celery 索引任务已携带 `workspace_id` 并按工作区过滤知识库、文档、规则、模型配置和分段。
- [x] Cookie 写请求双提交 CSRF token 基线：服务端签发 `qianzhi_csrf_token`，前端统一 API 客户端自动带 `X-CSRF-Token`。
- [x] 固定角色 capability API：`GET /auth/workspaces/{workspace_id}/capabilities`。
- [x] 结构化审计基线：`audit_logs` 表、成员/邀请/密码/会话/工作区切换与创建事件写入、`GET /auth/workspaces/{workspace_id}/audit-logs` 查询。
- [x] 前端工作区管理页消费 capability，按后端能力隐藏成员管理、Owner 转移和审计入口。
- [x] 前端账号安全页展示登录会话，并支持撤销指定会话。
- [x] 文件库、附件上传和节点文件上传的原生 fetch 已带 CSRF；工作区文件写接口要求 editor 级权限。
- [x] 文件 API 已迁入统一 capability dependency：上传、创建、编辑使用 `file.write`，删除和临时对象清理使用 `file.delete`。
- [x] 工作区文件下载通过后端受控代理按 `file.read` 能力和当前工作区复核，不再向浏览器返回可脱离权限检查复用的 MinIO 预签名 URL。
- [x] 所有业务资源路由默认依赖 `WorkspaceContext`；Agent Registry 与工作流 SSE 已提升为路由级保护，并有回归测试防止新增端点漏掉工作区认证。
- [x] 知识库 Celery 索引任务执行前强制校验并规范化 `workspace_id`；知识库、文档、模型、规则和分段查询都有工作区过滤回归测试。
- [x] FileService 关键读写/删除/分享路径支持 workspace_id 过滤；Agent 文件工具 schema 保留 `workspaceId` 并传入服务层。
- [x] 新增文件隔离回归测试，覆盖 FileService workspace 参数契约和 Agent 文件工具 schema。
- [x] 登录风控基础：按邮箱与 IP 的 15 分钟滑动窗口限制连续失败；登录会话记录 IP 与 User-Agent，并在账号安全页展示。
- [x] 工作区安全审计改为按需打开的独立 Tab，仅在当前工作区读取，并提供可滚动事件列表，避免成员页持续展示切换事件。
- [x] 工作流保存、删除和运行写入与业务事务一致的工作区审计事件；仅记录资源 ID、节点/边数量、运行状态等安全元数据，不写入用户输入或模型输出。
- [x] 审计安全页支持导出当前工作区最多 10,000 条 CSV；导出动作自身写入 `audit.exported`，并对 CSV 公式注入字符做转义。
- [ ] 全量 IDOR 自动化矩阵、MinIO 下载/预签名授权端到端回归、审计告警仍未完成。

### 3.5 2026-07-17 工作区成员生命周期补充

- [x] `POST /auth/workspaces/{workspace_id}/invitations/{invitation_id}/resend`：管理员可为未接受、未撤销邀请轮换 token 并重新发送邮件。
- [x] `DELETE /auth/workspaces/{workspace_id}/leave`：非 Owner 可退出当前工作区，删除自身成员关系并写入 `workspace.member.left` 审计事件。
- [x] 后端将成员角色修改限制为 Owner/Admin 的职责；Admin 不能修改自己或其他 Admin，防止管理员互相降权或越权。
- [x] 前端成员操作列展示当前登录用户在当前工作区的身份，并将退出、移交、移除、撤销邀请接入统一确认弹窗。
- [x] 待处理邀请列表采用滚动、邮箱截断和两行操作布局，已接受或撤销记录不再混入待处理列表。
- [ ] 上述成员生命周期尚缺浏览器级 E2E 覆盖（邀请接受、管理员边界、退出后切换剩余工作区）。

## 四、ToC 上线硬门禁

| 门禁 | 优先级 | 状态 | 验收标准 |
| :--- | :--- | :--- | :--- |
| 跨工作区 IDOR | P0 | 进行中 | 真实 PostgreSQL 回归已覆盖成员关系、邀请列表/撤销，以及知识库、文件、模型、工作流、会话、检查点的 A/B 工作区读取与删除隔离，并验证知识库更新、模型删除、会话关联工作流、工作流覆盖保存、运行、预览确认，以及流式执行、Agent/子代理工作流读取不可越权；其余动作待纳入同一矩阵 |
| Cookie CSRF | P0 | 已完成基线 | Cookie 会话写请求具备双提交 CSRF token；需继续补全端到端覆盖 |
| 全量 API 默认保护 | P0 | 已完成基线 | 所有业务资源路由默认认证并绑定工作区；自动化测试覆盖资源路由依赖，公开认证白名单保持显式管理 |
| SSE/后台任务一致授权 | P0 | 进行中 | 建连、重连、Celery 任务都携带并复核用户与工作区 |
| MinIO 文件隔离 | P0 | 部分完成 | 新文件、知识库和临时对象已统一为 `workspace/{workspace_id}/{domain}/...`；工作流文件解析和 Agent 附件拒绝跨工作区 key；工作区文件下载已改为受认证代理，不再直出预签名 URL。显式分享链接、历史对象迁移与端到端回归待补 |
| 固定角色矩阵 | P0 | 进行中 | capability API 与前端消费已落地；成员角色边界、Owner 转移、仅 Owner 移除和非 Owner 退出已收口；会话列表、消息读取、创建、写消息、删除与 Agent 会话解析已接入 `workflow.run`，业务资源边缘动作仍需逐步迁入统一 permission dependency |
| 安全审计日志 | P0 | 已完成基线 | 高风险身份/成员/邀请/工作区事件可查询且不含 token/密码明文；更多资源事件待接入 |
| 登录风控 | P1 | 部分完成 | 已有邮箱/IP 失败限流、Redis 跨实例计数、本地降级和设备/IP 元数据；异常告警与生产 Redis 高可用待部署验收 |
| 邮件交付 | P1 | 待部署验收 | 重置和邀请邮件支持 STARTTLS（587）与 SMTPS（465）；未配置 SMTP 时记录明确告警而不再静默跳过，仍需在实际邮箱服务商环境验收送达 |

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
| PostgreSQL 跨工作区 IDOR（成员/邀请/知识库/文件/模型/工作流/会话/检查点/运行/预览/Agent/流式执行） | 通过：随机 A/B 工作区中，A 无法读取、更新或删除 B 资源，无法查看、回滚或删除 B 检查点，Agent、子代理和流式执行加载器均无法读取 B 工作流；A 无法覆盖保存、运行或确认 B 工作流预览，运行不会创建记录，无法查看/撤销 B 邀请，无法访问 B 成员关系；测试数据自动清理 |

## 七、下一步顺序

1. 建立跨工作区 IDOR 自动化测试矩阵，覆盖成员、邀请、工作流、知识库、文件和模型。
2. 为成员生命周期补浏览器级 E2E：邀请接受/重发/撤销、Admin 角色边界、非 Owner 退出及 Owner 转移。
3. 将固定角色 capability 逐步迁入统一 permission dependency，并覆盖更多业务 API。
4. 补齐 Celery、SSE 重连、MinIO 下载的授权测试。
5. 增加审计导出、告警和更多资源事件。
6. 完成 ToC 稳定门禁后，再启动 B1 团队版；不提前堆叠 SAML/SCIM 复杂度。
