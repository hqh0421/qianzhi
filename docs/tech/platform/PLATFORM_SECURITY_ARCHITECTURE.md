# 千智平台整体安全技术架构

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

更新时间：2026-08-31

状态：V2 目标架构与生产门禁；“当前实现”以本地代码审计为依据，未完成项不得对外宣称。

产品入口：[V2 平台整体安全产品规划](../../prd/modules/12-platform-security.md)

## 1. 安全基线与原则

平台采用零信任与纵深防御：网络位置、容器内网、随机 ID 和模型判断都不构成信任；每次访问均基于主体、租户、资源、动作、环境与风险进行认证和授权。Web/API 安全验证以 OWASP ASVS 5.0 为测试基线，密码、会话、访问控制、加密、日志、文件和 API 分别建立可执行控制项。

强制原则：default deny、服务端裁决、最小权限、租户上下文不可变、敏感数据最少化、能力短期化、密钥与数据分离、安全失败关闭、不可抵赖审计、可撤销与可恢复。

## 2. 威胁模型与信任边界

### 2.1 保护资产

- 用户身份、会话、密码摘要、MFA/SSO 状态。
- 工作区业务数据、文件、知识库、向量、会话、工作流和任务产物。
- 模型、连接器、OAuth、API Key、Webhook Secret 和内部服务凭据。
- RPA Cookie、storage state、CDP 能力、Viewer 画面和下载内容。
- 源代码、Skill/插件包、构建产物、镜像、审计与备份。

### 2.2 不可信区域

浏览器客户端、模型输出、网页/邮件/文件内容、用户 Skill、第三方插件/MCP、外部回调、互联网、上传文件及所有客户端资源标识均不可信。内部服务也只因服务身份和明确策略获得权限，不因位于 Docker 网络而自动可信。

### 2.3 主要攻击

IDOR/跨租户缓存污染、会话固定与窃取、CSRF/XSS/SSRF、提示注入、恶意文件与供应链、沙箱逃逸、CDP/Viewer 接管、凭据泄露、内部横向移动、日志泄密、重放、删除后残留及备份泄露。

## 3. 分层安全架构

```text
Internet / User Browser
  → Edge: TLS, WAF, rate limit, request size, security headers
  → Identity: session, MFA/SSO, CSRF, risk checks
  → Policy Enforcement: workspace membership + capability + resource owner
  → Application Services: tenant-scoped repository and audit
  → Async/Agent Plane: signed task context, tool policy, approvals
  → Isolated Runtime: Skill Sandbox / RPA Worker / Browser Runtime
  → Data Plane: PostgreSQL / Redis / Object / Vector / Backup
  → Security Plane: KMS/Vault, SIEM, vulnerability and incident response
```

所有入口，包括 HTTP、SSE、WebSocket、Celery、定时任务、Webhook、下载和内部服务调用，都必须经过对应的身份与策略执行点。

## 4. 身份、认证与会话

### 4.1 当前实现

- 密码使用随机 salt 的 scrypt（`N=16384,r=8,p=1`）。
- Access/refresh/reset/invitation 使用 CSPRNG 随机 Token，数据库只保存 SHA-256 摘要；refresh 会轮换且会话可撤销。
- Web Cookie 为 HttpOnly、SameSite=Lax，写请求已接入双提交 CSRF 校验；工作区成员关系由服务端验证。
- 登录失败与密码重置具备 Redis 跨实例限流和本地降级。

### 4.2 目标控制

- 生产仅允许 HTTPS，Cookie 始终设置 `Secure + HttpOnly + SameSite`；HTTP 请求重定向或拒绝，不允许根据转发协议静默取消 Secure。
- Access 会话建议 15–60 分钟，refresh 会话按客户策略控制；高风险操作使用近期认证或 MFA step-up。
- Session 绑定用户和安全状态，密码修改、账号禁用、成员移除、MFA/SSO 策略变化时级联撤销。
- 企业身份支持 OIDC/SAML，使用 PKCE/state/nonce；服务账号使用独立主体、范围、到期和轮换，不冒用用户。
- 密码哈希参数按硬件基准定期复核，登录成功时支持透明升级；不得用可逆加密保存密码。

## 5. 授权与多租户隔离

授权决策至少包含：`subject(user/service) + workspace + resource owner + capability + action + risk context`。客户端 workspace、模型参数和资源 ID 只是输入，可信上下文由认证层生成并沿调用链传递。

- Repository 查询必须包含 workspace 条件；不得先按全局 ID 查询后仅在 Controller 补判断。
- 缓存、Redis、对象存储、向量 collection、任务队列、锁和幂等键统一包含 workspace；用户私有状态再包含 user。
- 异步任务携带签名/防篡改的 actor、workspace、resource、trace，上线前在 Worker 再验证资源归属。
- 返回 403/404 采用统一策略，避免泄露其他租户资源存在性。
- 运维 break-glass 使用临时审批、最小时间窗和完整审计，默认无权读取客户正文。
- 所有模块必须通过双租户 IDOR 矩阵：读、写、删、恢复、导出、下载、分享、取消、流式重连、缓存命中和后台任务。

## 6. 数据分类与生命周期

| 等级 | 示例 | 核心控制 |
| :--- | :--- | :--- |
| S0 公开 | 公开产品资料 | 完整性、发布权限 |
| S1 内部 | 普通配置、非敏感指标 | 租户权限、审计、备份 |
| S2 敏感 | 客户文件、对话、知识库、个人资料 | TLS、静态加密、细粒度授权、保留删除 |
| S3 高敏/Secret | 密码凭据、OAuth Token、Cookie、CDP、密钥 | 字段/信封加密、最小可见、禁止日志/模型、短TTL、强审计 |

数据必须登记来源、目的、主体、存储位置、第三方接收方、保留期限和删除方式。删除覆盖主库、缓存、索引、对象和运行时；备份按不可变保留期自然淘汰并防止删除数据被业务恢复。

## 7. 加密与密钥管理

### 7.1 加密标准

| 场景 | 目标方案 |
| :--- | :--- |
| 传输 | 外部 TLS 1.2+，优先 TLS 1.3；HSTS；内部敏感服务 mTLS 或等价服务身份 |
| 业务敏感字段 | AES-256-GCM 信封加密；每工作区/数据域 DEK，AAD 绑定 workspace、resource、field、keyVersion |
| DEK 保护 | KMS/HSM/Vault 中 KEK 包裹；密文旁只保存 encrypted DEK、nonce、tag、algorithm、keyVersion |
| 密码 | scrypt/Argon2id 等内存困难哈希，独立随机 salt；不可逆 |
| 随机 Token | CSPRNG 至少 256 bit 熵；库中保存摘要；比较使用恒定时间函数 |
| 完整性/签名 | HMAC-SHA-256 或非对称签名；密钥用途分离，禁止复用加密密钥 |
| 对象与备份 | 存储层加密 + 高敏对象应用层信封加密；备份密钥与数据分离 |

禁止自研密码算法、AES-ECB、静态 IV/nonce、将密码当密钥直接使用、把 KEK 与密文放在同一数据库、将密钥提交 Git 或写入日志。

### 7.2 当前实现与迁移

当前 `API_ENCRYPTION_KEY` 使用 Fernet 对部分用户凭据做认证加密，生产缺少该值会拒绝启动；这是可用基线，但仍是单全局密钥，支持 passphrase 派生且缺少 key ID、KMS、按租户 DEK 和在线轮换。目标迁移：

1. 建立版本化 `SecretEnvelope` 与 KMS adapter，新增数据使用 AES-256-GCM 信封加密。
2. 旧 Fernet 密文按读取或后台任务重新加密，保留明确算法与 keyVersion。
3. 禁止生产 passphrase 自动 SHA-256 派生；只接受 KMS key ARN/ID 或高熵密钥材料。
4. 支持双读单写轮换、密钥吊销、妥善销毁和恢复演练；轮换失败不得写明文。

### 7.3 密钥职责

- Root/KEK：仅存在 KMS/HSM/Vault，应用不导出明文。
- DEK：按 workspace/用途生成，在内存短暂解包，禁止持久化明文。
- Signing/Session/CSRF/Internal Service Key：用途隔离、独立轮换和权限。
- 开发、测试、预发、生产完全分离；生产密钥不得复制到非生产。
- 密钥轮换周期基于数据敏感性与威胁模型确定；疑似泄露时立即轮换和撤销，不等待固定周期。

## 8. Secret 与第三方连接器

- UI 永不回显完整 Secret；更新使用替换语义，API 响应只返回掩码和元数据。
- OAuth 使用 PKCE/state/nonce，Token 按用户+工作区+provider+scope 隔离；刷新锁防止并发轮换破坏。
- 模型只获得工具的逻辑 credential reference，不获得明文；连接器执行层在最后一跳解密注入。
- Secret 不出现在 URL、异常、trace、队列载荷和幂等键；必要诊断只记录 provider、scope、keyVersion 和摘要。
- 第三方撤权、用户退出、成员移除和连接删除触发本地撤销与远端 revoke（若支持）。

## 9. Agent、模型与提示注入防护

- 系统/开发者/用户指令与外部内容建立明确数据边界；网页、文件、邮件和工具输出不能提升权限。
- Tool Registry 是唯一执行入口，工具参数经 schema、策略、租户和风险验证；模型不得直接调用 Shell、数据库、CDP 或内部网络。
- 写操作采用 action hash 绑定 run/step/origin/参数/页面状态的审批；内容变化使审批失效。
- 向模型发送数据前执行分类、最少化和脱敏；供应商数据保留、训练使用和地域按配置/合同控制。
- 防数据外泄策略覆盖提示、附件、RAG、工具返回和多轮记忆；高风险命中时停止并给出可解释原因。

## 10. Skill、代码与插件运行时

- 不可信代码只在独立 Sandbox/Runner 执行：非 root、只读根文件系统、临时目录、cap drop、no-new-privileges、资源/时间/进程/输出配额。
- 默认禁网；按任务签发域名/端口 allowlist，阻断 localhost、私网、云 metadata、Docker socket 和控制面。
- 工作区文件路径由服务端构造并 realpath 校验；防目录穿越、符号链接逃逸和跨租户挂载。
- 插件和 Skill 包进行大小、哈希、签名、SBOM、许可证、恶意代码和依赖漏洞检查；版本不可变、可吊销。
- 内部 Runner Token 使用高熵 Secret 或工作负载身份，生产默认值启动失败；请求还绑定任务与租户，而非仅共享一个 bearer token。

## 11. RPA 与浏览器安全

- 每个用户任务创建独立 Steel Session/BrowserContext/user-data-dir，禁止不同用户共享 Cookie jar、持久 Profile 或 CDP。
- Redis 索引按 `workspace + user + conversation` 命名；恢复、操作、取消、Viewer 和 release 全部校验 owner。
- Live View 只走千智同域鉴权网关；每次 HTTP/WebSocket 校验当前用户和 session，短期票据单会话、短TTL、不可复用。
- Backend、RPA Worker、Steel 使用专用 internal network 和服务身份；其他容器不能访问 Steel API/CDP。
- 用户登录接管期间停止模型观察与敏感采集；Cookie/Token/CDP/Viewer ticket 不进入日志、模型或业务数据库。
- 会话采用主动释放、后台 Reaper 和 Steel 硬超时三级回收。详细约束见 [RPA 技术架构](../agent/SUPER_AGENT_RPA_ARCHITECTURE.md)。

当前 P0 缺口：原始 Viewer capability URL、未租户化 conversation Redis key、专用网络/Steel认证和双用户 Viewer IDOR 测试尚未全部完成；未完成前生产关闭 RPA Live View。

## 12. 网络、边缘与 SSRF

- Edge 强制 TLS/HSTS、安全 Header、请求大小、速率限制和可信代理列表；只接受受信任反代写入的 Forwarded Header。
- 服务按 edge/application/async/data/security/rpa/sandbox 分区，默认拒绝东西向通信，只开放明确调用边。
- 出网经 egress proxy/firewall：DNS 解析后和每次重定向后检查目标，阻断私网、环回、link-local、metadata、非允许端口和 DNS rebinding。
- 数据库、Redis、MinIO、CDP、Runner 管理端口不发布公网；管理操作通过受审计控制面。

## 13. 日志、审计与安全运营

- 普通日志用于排障，安全审计用于主体/动作/资源/决策/结果追责；两者分离权限和保留策略。
- 统一脱敏 Cookie、Authorization、API Key、password、token、CDP、Viewer ticket、表单值和高敏正文。
- 审计事件包含 UTC 时间、trace、actor/service、workspace、action、resource摘要、policy decision、结果和原因；防篡改存储并限制导出。
- 登录异常、跨租户拒绝、权限提升、Secret读取/轮换、Runner逃逸、批量导出和审计停写进入 SIEM/告警。
- 安全审计不可用时，高风险管理动作 fail closed；普通业务可按风险继续但必须进入可靠补偿队列。

## 14. 供应链、发布和基础设施

- 依赖锁定、SBOM、SCA、SAST、Secret scanning、镜像扫描、签名和来源证明进入 CI。
- 生产镜像不可变、最小基础镜像、非 root、只读文件系统；部署配置和 IaC 评审。
- 数据库迁移、权限策略和加密迁移支持灰度与回滚；回滚不能恢复已撤销凭据或降低安全策略。
- 定期补丁、渗透测试、权限复核、灾备演练和密钥恢复演练；高危漏洞按 SLA 处置。

## 15. 隐私、备份与事件响应

- 建立处理活动记录、数据分类、保留计划、第三方处理方与跨境清单；敏感个人信息执行单独风险评估与更严格控制。
- 备份加密、不可变、分账户保存并定期恢复；恢复后重新执行租户授权和删除墓碑，不能令已撤销会话复活。
- 事件响应阶段：发现→确认→遏制→清除→恢复→通知→复盘；支持按workspace隔离、吊销密钥/会话、冻结Runner和保全审计。
- 是否构成个人信息事件及通知义务由安全与法务按事实判断，技术系统必须提供影响范围和时间线证据。

## 16. 当前实现差距矩阵

| 域 | 当前事实 | 目标/门禁 |
| :--- | :--- | :--- |
| 密码 | scrypt 随机salt | 参数基准与透明升级、MFA/SSO |
| Web会话 | 随机token摘要、refresh轮换、CSRF | 生产HTTPS绝不降级、风险会话策略 |
| 凭据加密 | Fernet单全局密钥 | KMS/HSM信封加密、AES-256-GCM、keyVersion、轮换 |
| 授权 | WorkspaceContext与固定capability | 全入口IDOR矩阵、资源ACL、异步签名上下文 |
| RPA | owner校验、独立Steel Session、TTL | 鉴权Viewer、租户Redis key、专网、双用户测试 |
| Runner | 白名单命令、资源限制、内部Token | 工作负载身份、默认禁网、网络层隔离与逃逸测试 |
| 日志审计 | 业务审计与基础脱敏 | 安全事件模型、防篡改、SIEM、停写策略 |
| 供应链 | 部分哈希/签名/测试 | 统一SBOM、扫描、镜像签名和发布证明 |

## 17. 分阶段实施与验收

### SEC-P0：生产阻断

- 强制 HTTPS/Secure Cookie；移除生产默认密钥和明文回退。
- 全量 workspace/user IDOR 测试，修复缓存、文件、异步、SSE/WebSocket 和 RPA Viewer。
- RPA Viewer 鉴权网关、租户化索引、专用网络和强服务认证。
- Secret 日志扫描与 KMS 不可用 fail-closed。

### SEC-P1：密钥与运行时

- KMS/Vault 信封加密、版本化迁移和轮换演练。
- Sandbox/RPA egress 网络策略、供应链扫描、审计事件规范和告警。
- 数据分类、保留删除、备份恢复与事件响应演练。

### SEC-P2：企业治理

- MFA、SSO/SCIM、条件访问、服务账号、资源ACL、SIEM和企业合规报告。

生产验收必须提供自动化 IDOR 报告、Secret/依赖/镜像扫描报告、密钥轮换和灾备演练证据、渗透测试结果及未关闭高危问题清单；任何跨租户泄露、明文 Secret、无鉴权管理面或生产 HTTP 登录均直接阻断发布。

## 18. 规范依据

- [NIST SP 800-207 Zero Trust Architecture](https://csrc.nist.gov/pubs/sp/800/207/final)
- [NIST SP 800-207A Cloud-Native Zero Trust](https://csrc.nist.gov/pubs/sp/800/207/a/final)
- [OWASP ASVS 5.0](https://owasp.org/www-project-application-security-verification-standard/)
- [OWASP Cryptographic Storage Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Cryptographic_Storage_Cheat_Sheet.html)
- [OWASP Key Management Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/Key_Management_Cheat_Sheet.html)
- [中华人民共和国个人信息保护法](https://www.npc.gov.cn/WZWSREL25wYy9jMi9jMzA4MzQvMjAyMTA4L3QyMDIxMDgyMF8zMTMwODguaHRtbD9yZWY9aW1i)
- [中华人民共和国数据安全法](https://www.miit.gov.cn/zwgk/zcwj/flfg/art/2022/art_284b390b84484f10b0e43eeafaad0f6d.html)
- [网络数据安全管理条例](https://app.www.gov.cn/govdata/gov/202409/30/520076/article.html)
