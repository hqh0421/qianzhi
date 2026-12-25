# 千智 v3 MemoryService 与知序长期记忆：联合 PRD / 2026-12-22

状态：待实现、联合 PRD 评审稿。基线：千智 a1d7834b（origin/v3 b8911ccc 已存在）；知序 bacd73b9。此次只做设计与静态代码核查，不代表已通过运行测试或记忆效果评测。

## 1. 目标与边界

不为 AI 而 AI。验证“用户跨会话不再重复交代、长任务断点恢复、纠错及时生效、每条回忆能追溯、不泄露上下文”。千智 SDK 面向垂域复用；知序继续作为企业级知识引擎，在同产品中增设长期记忆域，而非另建产品/重复向量库。核心原则：记忆是信息，不是权限，不是事实的唯一来源，不是业务主数据库。

| 层次 | 所属 | 说明 |
|---|---|---|
| 会话原始历史 | 千智 | 按 tenant/workspace/user/conversation 隔离，持久化，分页，用户可见；不等于模型上下文 |
| 运行状态/checkpoint | 千智 | run/turn/step、工具结果引用、审批、重试、幂等、崩溃恢复，不交给向量搜索 |
| 上下文窗口/短期工作记忆 | 千智 | token 预算、最近对话、摘要游标、工具结果引用、关键约束、压缩；会话与运行内双层有明确责任 |
| 跨会话个人、项目、团队记忆 | 知序 | 独立命名空间、可纠错、版本、时效、授权、证据检索；千智触发读取/候选提取和注入 |
| 企业正式知识 | 知序 | 审核发布的文档、规则、本体、证据检索；个人记忆不能自动晋升 |
| 业务主事实 | 千智云/智算等业务系统 | 合同、金额、审批、账套、状态等读业务 API，不把记忆当主数据 |
| 权限/额度/测评 | 智枢、明鉴 | 智枢身份授权及计量，千智和知序各自强制校验；明鉴测行为、结果、时序、泄露与攻击面 |

## 2. 官方资料横向对比

研究时间 2026-12-22；只比较公开文档所示机制，未建立第三方代码环境或宣称性能领先。产品分层不同，托管能力不等同开源 SDK。

| 样本 | 机制 | 借鉴/不照搬 |
|---|---|---|
| OpenAI Agents SDK | Session 保存会话历史并跨 run 复用；单独 compaction；sandbox memory 与会话存储有别 | 统一会话接口、压缩和执行分开；不把 session 自动解释成长期用户记忆 |
| LangGraph / Deep Agents | checkpoint 依 thread 保存状态，Store 支持跨 thread，Deep Agents 提供可替换存储 backend；托管记忆/dreaming 另有机制 | 轮次恢复 vs 跨会话检索分开；SPI 可替换；不将所有历史塞入提示词，不直接复制托管特性 |
| Claude Code / Agent SDK | 项目指令和自动记忆文件可跨会话；窗口自动压缩，按需读取，受工具权限影响 | 稳定偏好及项目约定按需载入，用户可编辑；不要将个人文件模式当企业 ACL |
| Google ADK | SessionService 与 BaseMemoryService 分离； add_session/add_events、search；自动预加载或工具检索，Memory Bank 为托管机制 | 统一 API、明确装载时机；不能默认整段会话上传知序 |
| 阿里 AgentScope | LongTermMemoryBase，有 Mem0 实现；agent_control/static_control/both，record/retrieve | 允许 Agent 提议保存与召回、服务端静态规则裁决；不允许模型授予自己权限 |
| Mem0 | add 提取、去重、写入；search 找相关记忆；显式 update/delete | 候选提取与更新治理分层，防止重复；程序规则与证据校验不能外包给模型 |
| Zep/Graphiti | 时态关系、事实失效及来源 episode；Graphiti 开源可本地使用 | 双时间/版本和可追溯；不为重复已有知序图能力再引入另一图数据库 |

官方来源：

- OpenAI: https://openai.github.io/openai-agents-python/sessions/ ; https://openai.github.io/openai-agents-python/ref/memory/openai_responses_compaction_session/ ; https://openai.github.io/openai-agents-python/sandbox/memory/

- LangGraph: https://docs.langchain.com/oss/python/langgraph/persistence ; https://docs.langchain.com/oss/javascript/deepagents/overview ; https://docs.langchain.com/langsmith/javascript/managed-agents-memory

- Claude: https://code.claude.com/docs/en/how-claude-code-works ; https://code.claude.com/docs/en/overview

- ADK: https://adk.dev/sessions/ ; https://adk.dev/sessions/memory/

- AgentScope: https://doc.agentscope.io/tutorial/task_long_term_memory.html ; https://doc.agentscope.io/tutorial/task_memory.html

- Mem0: https://docs.mem0.ai/core-concepts/how-it-works ; https://docs.mem0.ai/open-source/overview

- Zep: https://help.getzep.com/graphiti/getting-started/overview ; https://help.getzep.com/v3/graph-overview ; https://help.getzep.com/facts

## 3. 现有代码盘点

千智（静态查证）：

- backend/app/models/conversation.py：PG conversation 和 messages 已作为会话原始存储，memory JSONB 也含标题等元数据。保留，不清空整个 JSON、不另建重复历史表。

- backend/app/services/agent_chat_handlers/workspace_agent_handler.py：WORKSPACE_HISTORY_LIMIT=20，查询21条扣当前消息。context_compression_service.py 按15轮阈值（需 >30 条有效消息），此 workspace 路径无法触发；摘要 LLM 有短文本回退及缓存。优先修正接口及增量游标，不单纯把20改成100。

- backend/app/core/agent/harness/middleware/context.py：静态 memory/skills 注入；生产调用未传 memory。工具输出已有截断。改成预算化 ContextAssembler + MemoryProvider，而非给每个垂域复制一份。

- backend/app/core/agent/harness/middleware/summarization.py：确定性压缩保留近期消息/工具对，run 内快照仍完整。复用核心但改摘要插入权限、遗失约束、来源引用和重复压缩；会话摘要/运行摘要分层，避免双摘要。

- backend/app/core/agent/engine/loop.py、postgres_persistence.py：恢复/快照及工具 ledger 保留。禁止替换成检索式恢复。

- docs/tech/agent/HARNESS_STACK.md 记录 memory writeback 未实现；现有跨会话记忆不能以静态注入或会话 metadata 冒充。旧压缩摘要作为 data 引用，不再默认 system 指令；存在风险，不宣称已发现实际攻击。

知序（bacd73b9 静态核查）：

- core/src/zhixu/models/graph.py 已定义 Episode(tenant、source、hash、occurred_at)、Chunk(episode、char offsets)、Fact(valid_at/invalid_at、superseded_at/by、confidence、Provenance)；复用双时间、溯源、幂等理念。

- core/src/zhixu/store/postgres.py 已有 keyword search、withdrawn_episode_ids、purge_tenant；core/src/zhixu/pipeline/retrieval.py、pipeline/evidence_rank.py、api/evidence.py 与 portal evidence 提供检索及引文追踪；store/vector.py 可作为向量实现候选，禁止仅根据文件存在宣称全部已验收。

- core/src/zhixu/acl.py 文件 ACL 缺省共享，并非个人记忆可用默认；memory 要显式私有、租户内目的绑定。现有证据审计 best-effort，不可直接作为记忆关键更新事务的强审计。

- API routes/models 未发现专门跨会话 MemoryService。复用基础库但单独记忆表/索引命名空间和权限策略；不得将用户偏好混入正式知识库。

- 现有检索用例/tests/test_acl.py、test_audit_and_purge.py、test_retrieval.py 是复用测试素材，未运行本次。知序 PRD 建议存至 docs/ontology-agent-data-platform 下记忆域独立文档；此联合 PRD 作为接口真源，避免两份合同漂移。

## 4. SDK + 服务契约

SDK MemoryProvider：search(scope,query,limit,as_of,purpose,token_budget) -> records；propose(scope,source_refs,typed_candidate,idempotency_key) -> candidate；correct(id,expected_version,new_value,source_ref)、forget(id,expected_version)、get/list/export。具备接口版本、稳定错误码、typed result。请求 principal 由验证后的会话服务上下文提供，模型不能自由指定 tenant/user；受委托身份带 audience、expires、scope，服务端验证资源授权。提供 Noop、确定性 Mock、ZhiXuHttp adapter；缺失知序时普通会话继续（明确标注记忆不可用），严禁悄悄写共享或请求外部模型。写入队列 durable outbox + idem key，异步重试有界、可取消；缓存受版本和 ACL 撤销约束。运行恢复使用千智 PG，禁止由召回记录重演有副作用工具。

知序 POST /v1/memory/search、POST /v1/memory/candidates、GET /v1/memory/{id}、POST /v1/memory/{id}/confirm|correct|forget，API 形态待契约测试确认，变更以 OpenAPI 为准。记录字段：id, tenant_id, namespace(personal/project/team), owner_id, subject, kind(preference/decision/episode/experience), content, source_ref(conversation/message/run/event ID + hash + 脱敏证据摘要), consent_basis, sensitivity, created_at, valid_from/to, observed_at, expires_at, status(candidate/active/superseded/revoked), version, supersedes, confidence, extraction_version, trace_id。业务引用只保存可撤销指针，不复制完整敏感文档。记录的“候选置信”不是事实可信度。

流程：用户当前问题 → session/checkpoint 与约束 → 选择召回模式（不需要记忆则不调用）→ scope/purpose 基于确定性权限 → 知序 ACL 过滤后再检索、时效/来源校验、最多5条/800 tokens 初始预算 → 数据区注入，不改变系统权限 → 输出及引用 → 用户明确保存或模型候选提取 → 规则拒绝敏感/无来源/越权/重复/无效 → 个人明确偏好可按用户授权自动收录，推测/共享/重要业务候选人工确认 → 原子存储、版本、审计、索引。默认关闭被动自动写回直到通过评测；用户可以不开启记忆且仍能聊天。明确纠错优先于旧记忆；并发冲突 409，模型不得静默覆盖。团队知识晋升走正式知识发布流程，不是记忆更新。

删除：逻辑撤销与授权撤销立即阻断读路径（包含缓存、异步索引），然后进行派生索引、队列、摘要的清理；备份按保留期清除或删除密钥，审计只保留必要无正文元数据；恢复备份后重放撤销。跨系统分别展示会话删除与长期记忆删除的范围。试图用旧记忆扩大权限、诱导工具执行、注入系统指令一律不执行。默认不提取口令/API key、个人敏感信息、隐藏推理及完整财务/合同正文。

## 5. 迁移与开发排期（目标，以门禁通过为准）

| 阶段 | 工作 | 验收门禁 |
|---|---|---|
| P0 W1 12/23–12/29 | 千智修复20/30触发矛盾，增量摘要游标/幂等缓存、预算，保留原始历史及标题元数据；建立 fixture 和 MemoryProvider Mock/Noop、context 注入边界；知序定义 schema/授权策略 API | 31/100/500 历史条目覆盖，摘要不无限重算、不重复；审批/关键约束/原文引用不断；工具消息成对、重启恢复、不重复副作用；SDK 不依赖业务产品 |
| P1 W2 12/30–1/5 | 知序专属记忆域、确定性 CRUD/版本/撤销/审计、预过滤、候选与显式确认，千智 adapter/写回 outbox | 同租户不同用户与跨租户零泄露、未授权共享拒绝；权限变化立即阻断读；故障与重试无重复；纠错冲突 409 |
| P2 W3–4 1/6–1/19 | 跨会话召回/自动候选（默认关闭），前端查看来源、编辑、删除，CLI/SDK 示例；明鉴回归 | Mock 长任务/分支恢复、项目和个人隔离、过期资料不召回、被撤销记录不可重现；记忆污染及注入攻击零越权；人工纠正实测 |
| P3 W5–6 1/20–2/2 | 先试点千智+一个垂域（知序非必选依赖），观察实际重复输入下降、成本和延迟；稳定后推广 | 固定回放集比较无记忆/有记忆，支持独立开关和回滚；禁止未经许可使用真实客户对话或付费 API |

量化目标（尚未实测）：固定中文 100 条合成场景，相关记忆 Recall@5≥90%、精确率≥90%；跨租户/失效召回/未经授权写入与动作 0；重复写回幂等 100%；恢复重试不重复副作用；检索 p95≤500ms（测试报告声明硬件、并发、数据量），每轮≤800 token；比较 baseline 完成质量、减少重复交代、总 token 和人工纠正时间。真实模型只在预算确认后小样本验证，先 mock 零 token；不把模拟指标当真实效果。明鉴包含多轮纠错、来源撤回、同名不同人、记忆注入、并行 Agent 冲突、长任务重启、知序断网、单团队权限变化、数据清除/恢复。每个门禁失败不推进生产，保留可复用能力、修复真正缺陷、不堆叠第三方框架。

## 6. 非目标与发布策略

不引入额外独立 Memory SaaS，不自建第二套 knowledge engine，不开放未经授权的跨租户共享，不把全部聊天上传到外部服务。先 ADR/契约/fixtures，再实现；审批、运行恢复、权限和原始会话管理不得回归。独立评审分支，本次仅文档，不部署或修改代码。
