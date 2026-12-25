-- 千智 (Qianzhi) 数据库初始化脚本（已同步 20260811_0048）
-- 用法：连接 PostgreSQL 后执行此脚本
-- psql -U postgres -d qianzhi -f sql/init.sql

-- 启用 pgvector 扩展
CREATE EXTENSION IF NOT EXISTS vector;

-- ------------------------------------------
-- 模型配置表
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS model_configs (
    id              VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    provider_id     VARCHAR(50)   NOT NULL DEFAULT 'mock',
    model_type      VARCHAR(50)   NOT NULL DEFAULT 'llm',
    name            VARCHAR(200)  NOT NULL DEFAULT '',
    base_url        VARCHAR(500)  NOT NULL DEFAULT 'local://mock',
    is_full_url     BOOLEAN       NOT NULL DEFAULT false,
    model           VARCHAR(100)  NOT NULL DEFAULT 'mock-deepseek-chat',
    api_key         VARCHAR(500)  NOT NULL DEFAULT '',
    temperature     FLOAT         NOT NULL DEFAULT 0.7,
    max_tokens      INTEGER       NOT NULL DEFAULT 1600,
    multimodal_enabled BOOLEAN    NOT NULL DEFAULT false,
    is_default      BOOLEAN       NOT NULL DEFAULT false,
    enabled         BOOLEAN       NOT NULL DEFAULT true,
    tenant_id       VARCHAR(100),
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_model_configs_type_default ON model_configs(model_type, is_default, enabled);
CREATE INDEX IF NOT EXISTS idx_model_configs_provider_model ON model_configs(provider_id, model, model_type);

-- ------------------------------------------
-- 工作流定义表
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS workflows (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    name            VARCHAR(200)  NOT NULL,
    description     TEXT          NOT NULL DEFAULT '',
    prompt          TEXT          NOT NULL DEFAULT '',
    nodes           JSONB         NOT NULL DEFAULT '[]'::jsonb,
    edges           JSONB         NOT NULL DEFAULT '[]'::jsonb,
    tenant_id       VARCHAR(100),
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

-- ------------------------------------------
-- 工作流节点表（后续 DAG 升级用）
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS workflow_nodes (
    id              VARCHAR(64)   NOT NULL,
    workflow_id     VARCHAR(64)   NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    node_type       VARCHAR(50)   NOT NULL,
    title           VARCHAR(200)  NOT NULL,
    description     TEXT          NOT NULL DEFAULT '',
    config          JSONB         NOT NULL DEFAULT '{}'::jsonb,
    position_x      FLOAT         NOT NULL DEFAULT 0,
    position_y      FLOAT         NOT NULL DEFAULT 0,
    enabled         BOOLEAN       NOT NULL DEFAULT true,
    outputs         JSONB         NOT NULL DEFAULT '{}'::jsonb,
    data            JSONB         NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    PRIMARY KEY (workflow_id, id)
);

CREATE INDEX IF NOT EXISTS idx_workflow_nodes_workflow_id ON workflow_nodes(workflow_id);

-- ------------------------------------------
-- 工作流边表（后续 DAG 升级用）
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS workflow_edges (
    id              VARCHAR(128) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workflow_id     VARCHAR(64)   NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    source_node_id  VARCHAR(64)   NOT NULL,
    target_node_id  VARCHAR(64)   NOT NULL,
    source_handle   VARCHAR(100),
    target_handle   VARCHAR(100),
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_workflow_edges_workflow_id ON workflow_edges(workflow_id);

-- ------------------------------------------
-- Workflow-as-Tool 发布与不可变版本
-- ------------------------------------------
-- 发行包初始化脚本不包含工作区/用户表，因此对应 ID 保留为逻辑关联；
-- source_workflow_id 仍使用数据库外键保护源工作流删除。
CREATE TABLE IF NOT EXISTS workflow_tools (
    id                  VARCHAR(64) PRIMARY KEY,
    workspace_id        VARCHAR(36)   NOT NULL,
    source_workflow_id  VARCHAR(64)   NOT NULL REFERENCES workflows(id) ON DELETE RESTRICT,
    tool_key            VARCHAR(64)   NOT NULL,
    display_name        VARCHAR(200)  NOT NULL,
    description         TEXT          NOT NULL DEFAULT '',
    enabled             BOOLEAN       NOT NULL DEFAULT true,
    tool_enabled        BOOLEAN       NOT NULL DEFAULT true,
    assistant_enabled   BOOLEAN       NOT NULL DEFAULT false,
    api_enabled         BOOLEAN       NOT NULL DEFAULT false,
    assistant_welcome_message TEXT    NOT NULL DEFAULT '',
    active_revision_id  VARCHAR(64),
    created_by          VARCHAR(36),
    updated_by          VARCHAR(36),
    created_at          TIMESTAMPTZ    NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ    NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_workflow_tool_workspace_key UNIQUE (workspace_id, tool_key),
    CONSTRAINT uq_workflow_tool_workspace_workflow UNIQUE (workspace_id, source_workflow_id)
);

CREATE INDEX IF NOT EXISTS ix_workflow_tools_workspace_id ON workflow_tools(workspace_id);
CREATE INDEX IF NOT EXISTS ix_workflow_tools_source_workflow_id ON workflow_tools(source_workflow_id);

CREATE TABLE IF NOT EXISTS workflow_tool_revisions (
    id                    VARCHAR(64) PRIMARY KEY,
    workflow_tool_id      VARCHAR(64)  NOT NULL REFERENCES workflow_tools(id) ON DELETE CASCADE,
    version               INTEGER      NOT NULL,
    source_workflow_hash  VARCHAR(64)  NOT NULL,
    workflow_snapshot     JSONB        NOT NULL DEFAULT '{}'::jsonb,
    input_schema          JSONB        NOT NULL DEFAULT '{}'::jsonb,
    output_schema         JSONB        NOT NULL DEFAULT '{}'::jsonb,
    field_mapping         JSONB        NOT NULL DEFAULT '{}'::jsonb,
    risk_summary          JSONB        NOT NULL DEFAULT '{}'::jsonb,
    successful_run_id     VARCHAR(64),
    published_by          VARCHAR(36),
    published_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_workflow_tool_revision_version UNIQUE (workflow_tool_id, version)
);

CREATE INDEX IF NOT EXISTS ix_workflow_tool_revisions_workflow_tool_id
    ON workflow_tool_revisions(workflow_tool_id);

CREATE TABLE IF NOT EXISTS workflow_tool_api_keys (
    id VARCHAR(64) PRIMARY KEY, workspace_id VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    workflow_tool_id VARCHAR(64) NOT NULL REFERENCES workflow_tools(id) ON DELETE CASCADE,
    name VARCHAR(100) NOT NULL, key_prefix VARCHAR(20) NOT NULL, key_hash VARCHAR(64) NOT NULL UNIQUE,
    enabled BOOLEAN NOT NULL DEFAULT TRUE, created_by VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL,
    last_used_at TIMESTAMPTZ, created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(), updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_workflow_tool_api_keys_workspace_id ON workflow_tool_api_keys(workspace_id);
CREATE INDEX IF NOT EXISTS ix_workflow_tool_api_keys_workflow_tool_id ON workflow_tool_api_keys(workflow_tool_id);
CREATE INDEX IF NOT EXISTS ix_workflow_tool_api_keys_key_prefix ON workflow_tool_api_keys(key_prefix);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint WHERE conname = 'fk_workflow_tools_active_revision'
    ) THEN
        ALTER TABLE workflow_tools
            ADD CONSTRAINT fk_workflow_tools_active_revision
            FOREIGN KEY (active_revision_id)
            REFERENCES workflow_tool_revisions(id)
            ON DELETE RESTRICT;
    END IF;
END $$;

-- ------------------------------------------
-- Agent/Copilot 工作流级会话表
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS conversations (
    id              VARCHAR(80) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workflow_id     VARCHAR(128)  NOT NULL,
    workspace_id    VARCHAR(100),
    user_id         VARCHAR(100),
    key             VARCHAR(100)  NOT NULL DEFAULT 'default',
    title           VARCHAR(200)  NOT NULL DEFAULT '新对话',
    summary         TEXT          NOT NULL DEFAULT '',
    memory          JSONB         NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_conversations_workflow_key UNIQUE (workflow_id, key)
);

CREATE INDEX IF NOT EXISTS idx_conversations_workflow_id ON conversations(workflow_id);
CREATE INDEX IF NOT EXISTS idx_conversations_workspace_id ON conversations(workspace_id);

CREATE TABLE IF NOT EXISTS conversation_messages (
    id              VARCHAR(80) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    conversation_id VARCHAR(80)   NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    workflow_id     VARCHAR(128)  NOT NULL,
    role            VARCHAR(20)   NOT NULL,
    content         TEXT          NOT NULL DEFAULT '',
    tool_calls      JSONB         NOT NULL DEFAULT '[]'::jsonb,
    workflow_diff   JSONB         NOT NULL DEFAULT '{}'::jsonb,
    metadata        JSONB         NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_conversation_messages_conversation_id ON conversation_messages(conversation_id);
CREATE INDEX IF NOT EXISTS idx_conversation_messages_workflow_id ON conversation_messages(workflow_id);

-- ------------------------------------------
-- 工作流运行记录表
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS workflow_runs (
    id              VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workflow_id     VARCHAR(128)  NOT NULL,
    workflow_name   VARCHAR(200)  NOT NULL DEFAULT '',
    workflow_hash   VARCHAR(64),
    target_node_id  VARCHAR(128),
    invocation_source VARCHAR(32) NOT NULL DEFAULT 'platform',
    input           TEXT          NOT NULL DEFAULT '',
    output          TEXT          NOT NULL DEFAULT '',
    status          VARCHAR(20)   NOT NULL DEFAULT 'pending',
    steps           JSONB         NOT NULL DEFAULT '[]'::jsonb,
    model           VARCHAR(100)  NOT NULL DEFAULT '',
    tokens          INTEGER       NOT NULL DEFAULT 0,
    duration_ms     INTEGER       NOT NULL DEFAULT 0,
    tenant_id       VARCHAR(100),
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_workflow_runs_workflow_id ON workflow_runs(workflow_id);
CREATE INDEX IF NOT EXISTS idx_workflow_runs_created_at ON workflow_runs(created_at DESC);
ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS workflow_hash VARCHAR(64);
CREATE INDEX IF NOT EXISTS ix_workflow_runs_workflow_hash ON workflow_runs(workflow_hash);
ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS target_node_id VARCHAR(128);
CREATE INDEX IF NOT EXISTS ix_workflow_runs_target_node_id ON workflow_runs(target_node_id);
ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS invocation_source VARCHAR(32) NOT NULL DEFAULT 'platform';
CREATE INDEX IF NOT EXISTS ix_workflow_runs_invocation_source ON workflow_runs(invocation_source);

-- Skill execution trust audit fields (workspace_skills exists in full baselines).
ALTER TABLE IF EXISTS workspace_skills ADD COLUMN IF NOT EXISTS verified_at TIMESTAMPTZ;
ALTER TABLE IF EXISTS workspace_skills ADD COLUMN IF NOT EXISTS verified_by VARCHAR(36);

-- ------------------------------------------
-- 工作流节点级运行记录表
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS workflow_step_runs (
    id              VARCHAR(160) PRIMARY KEY,
    run_id          VARCHAR(64)   NOT NULL REFERENCES workflow_runs(id) ON DELETE CASCADE,
    workflow_id     VARCHAR(128)  NOT NULL,
    node_id         VARCHAR(128)  NOT NULL,
    node_title      VARCHAR(200)  NOT NULL DEFAULT '',
    node_type       VARCHAR(50)   NOT NULL DEFAULT '',
    status          VARCHAR(20)   NOT NULL DEFAULT 'pending',
    input           TEXT          NOT NULL DEFAULT '',
    output          TEXT          NOT NULL DEFAULT '',
    error           TEXT          NOT NULL DEFAULT '',
    duration_ms     INTEGER       NOT NULL DEFAULT 0,
    data            JSONB         NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_workflow_step_runs_run_id ON workflow_step_runs(run_id);
CREATE INDEX IF NOT EXISTS idx_workflow_step_runs_workflow_id ON workflow_step_runs(workflow_id);
CREATE INDEX IF NOT EXISTS idx_workflow_step_runs_node_id ON workflow_step_runs(node_id);

-- ============================================
-- 表级说明：供数据库管理工具、运维与数据分析直接读取
-- ============================================
COMMENT ON TABLE model_configs IS '模型供应商与模型调用配置，包含连接参数、能力和上下文窗口。';
COMMENT ON TABLE agents IS '内置或用户配置的智能体定义与运行参数。';
COMMENT ON TABLE workflows IS '工作流主记录，保存工作流元数据、画布状态和配置。';
COMMENT ON TABLE workflow_nodes IS '工作流中的节点定义、节点配置和画布位置。';
COMMENT ON TABLE workflow_edges IS '工作流节点之间的有向连接及端口信息。';
COMMENT ON TABLE workflow_tools IS '工作流发布为工具的主记录，关联到工作区和源工作流。';
COMMENT ON TABLE workflow_tool_revisions IS '工作流工具的不可变版本快照，包含发布时的工作流定义和输入输出Schema。';
COMMENT ON TABLE workflow_tool_api_keys IS '工作流工具外部API访问密钥，支持第三方调用已发布的工具。';
COMMENT ON TABLE agent_runs IS '智能体单次执行的记录、状态、输入和输出。';
COMMENT ON TABLE conversations IS '按 surface 和 scope 隔离的智能体或 Copilot 会话。';
COMMENT ON TABLE conversation_messages IS '会话内用户、助手和系统消息，以及工具调用和工作流变更审计。';
COMMENT ON TABLE workflow_runs IS '工作流一次运行的总体状态、输入、输出和追踪摘要。';
COMMENT ON TABLE workflow_step_runs IS '工作流运行过程中每个节点步骤的状态、输入、输出和错误。';

-- ------------------------------------------
-- Graph LLM 抽取灰度配置（基础知识库表由完整基线/Alembic 创建）
ALTER TABLE IF EXISTS knowledge_bases
    ADD COLUMN IF NOT EXISTS graph_extraction_config JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE IF EXISTS knowledge_documents
    ADD COLUMN IF NOT EXISTS graph_extraction_config JSONB NOT NULL DEFAULT '{}'::jsonb;
COMMENT ON COLUMN knowledge_bases.graph_extraction_config
    IS '知识库级 Graph LLM 抽取灰度、模型和预算配置';
COMMENT ON COLUMN knowledge_documents.graph_extraction_config
    IS '文档级 Graph LLM 抽取灰度覆盖配置';
-- Graph RAG 知识图谱表
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS graph_entities (
    id VARCHAR(64) PRIMARY KEY,
    workspace_id VARCHAR(64) NOT NULL,
    knowledge_base_id VARCHAR(64) NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    canonical_name VARCHAR(300) NOT NULL,
    entity_type VARCHAR(80) NOT NULL DEFAULT 'unknown',
    description TEXT NOT NULL DEFAULT '',
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    mention_count INTEGER NOT NULL DEFAULT 0,
    enabled BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (workspace_id, knowledge_base_id, canonical_name, entity_type)
);

CREATE TABLE IF NOT EXISTS graph_relations (
    id VARCHAR(64) PRIMARY KEY,
    workspace_id VARCHAR(64) NOT NULL,
    knowledge_base_id VARCHAR(64) NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    relation_key VARCHAR(64) NOT NULL,
    subject_entity_id VARCHAR(64) NOT NULL REFERENCES graph_entities(id) ON DELETE CASCADE,
    predicate VARCHAR(160) NOT NULL,
    object_entity_id VARCHAR(64) NOT NULL REFERENCES graph_entities(id) ON DELETE CASCADE,
    confidence FLOAT NOT NULL DEFAULT 1.0,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    enabled BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (workspace_id, knowledge_base_id, relation_key)
);

CREATE TABLE IF NOT EXISTS graph_build_runs (
    id VARCHAR(64) PRIMARY KEY,
    workspace_id VARCHAR(64) NOT NULL,
    knowledge_base_id VARCHAR(64) NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    extractor_version VARCHAR(100) NOT NULL DEFAULT 'p0-explicit-v1',
    status VARCHAR(20) NOT NULL DEFAULT 'running',
    source_document_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    stats JSONB NOT NULL DEFAULT '{}'::jsonb,
    error_message TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS graph_document_versions (
    id VARCHAR(64) PRIMARY KEY,
    workspace_id VARCHAR(64) NOT NULL,
    knowledge_base_id VARCHAR(64) NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    document_id VARCHAR(64) NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
    build_run_id VARCHAR(64) NOT NULL REFERENCES graph_build_runs(id) ON DELETE RESTRICT,
    previous_version_id VARCHAR(64) REFERENCES graph_document_versions(id) ON DELETE SET NULL,
    version_number INTEGER NOT NULL,
    status VARCHAR(20) NOT NULL DEFAULT 'active',
    fact_count INTEGER NOT NULL DEFAULT 0,
    activated_at TIMESTAMPTZ,
    superseded_at TIMESTAMPTZ,
    rolled_back_at TIMESTAMPTZ,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (workspace_id, knowledge_base_id, document_id, version_number)
);

CREATE TABLE IF NOT EXISTS graph_facts (
    id VARCHAR(64) PRIMARY KEY,
    workspace_id VARCHAR(64) NOT NULL,
    knowledge_base_id VARCHAR(64) NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    relation_id VARCHAR(64) NOT NULL REFERENCES graph_relations(id) ON DELETE CASCADE,
    document_version_id VARCHAR(64) REFERENCES graph_document_versions(id) ON DELETE CASCADE,
    build_run_id VARCHAR(64) REFERENCES graph_build_runs(id) ON DELETE SET NULL,
    fact_key VARCHAR(64) NOT NULL,
    source_document_id VARCHAR(64) NOT NULL,
    source_segment_id VARCHAR(64) NOT NULL,
    evidence_text TEXT NOT NULL,
    valid_from TIMESTAMPTZ,
    valid_to TIMESTAMPTZ,
    metadata_json JSONB NOT NULL DEFAULT '{}'::jsonb,
    enabled BOOLEAN NOT NULL DEFAULT true,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (workspace_id, knowledge_base_id, fact_key)
);

CREATE TABLE IF NOT EXISTS graph_extraction_candidates (
    id VARCHAR(64) PRIMARY KEY,
    workspace_id VARCHAR(64) NOT NULL,
    knowledge_base_id VARCHAR(64) NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    build_run_id VARCHAR(64) REFERENCES graph_build_runs(id) ON DELETE SET NULL,
    candidate_key VARCHAR(64) NOT NULL,
    source_document_id VARCHAR(64) NOT NULL,
    source_segment_id VARCHAR(64) NOT NULL,
    subject VARCHAR(300) NOT NULL,
    predicate VARCHAR(160) NOT NULL,
    object VARCHAR(300) NOT NULL,
    subject_type VARCHAR(80) NOT NULL DEFAULT 'unknown',
    object_type VARCHAR(80) NOT NULL DEFAULT 'unknown',
    evidence_text TEXT NOT NULL,
    confidence FLOAT NOT NULL DEFAULT 0,
    status VARCHAR(20) NOT NULL DEFAULT 'pending',
    extractor_version VARCHAR(100) NOT NULL DEFAULT 'llm-candidate-v1',
    raw_payload JSONB NOT NULL DEFAULT '{}'::jsonb,
    review_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    reviewed_by VARCHAR(64),
    reviewed_at TIMESTAMPTZ,
    accepted_fact_id VARCHAR(64) REFERENCES graph_facts(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_graph_extraction_candidate_run_key
        UNIQUE (workspace_id, knowledge_base_id, build_run_id, candidate_key)
);

CREATE INDEX IF NOT EXISTS idx_graph_extraction_candidates_scope
    ON graph_extraction_candidates (workspace_id, knowledge_base_id, status, created_at);
CREATE INDEX IF NOT EXISTS idx_graph_extraction_candidates_source
    ON graph_extraction_candidates (knowledge_base_id, source_document_id, source_segment_id);
CREATE INDEX IF NOT EXISTS ix_graph_extraction_candidates_workspace_id
    ON graph_extraction_candidates (workspace_id);
CREATE INDEX IF NOT EXISTS ix_graph_extraction_candidates_knowledge_base_id
    ON graph_extraction_candidates (knowledge_base_id);
CREATE INDEX IF NOT EXISTS ix_graph_extraction_candidates_build_run_id
    ON graph_extraction_candidates (build_run_id);
CREATE INDEX IF NOT EXISTS ix_graph_extraction_candidates_source_document_id
    ON graph_extraction_candidates (source_document_id);
CREATE INDEX IF NOT EXISTS ix_graph_extraction_candidates_source_segment_id
    ON graph_extraction_candidates (source_segment_id);
CREATE INDEX IF NOT EXISTS idx_graph_entities_scope ON graph_entities (workspace_id, knowledge_base_id, enabled);
CREATE INDEX IF NOT EXISTS idx_graph_relations_scope ON graph_relations (workspace_id, knowledge_base_id, enabled);
CREATE INDEX IF NOT EXISTS idx_graph_build_runs_scope ON graph_build_runs (workspace_id, knowledge_base_id, created_at);
CREATE INDEX IF NOT EXISTS idx_graph_document_versions_scope ON graph_document_versions (workspace_id, knowledge_base_id, document_id, status);
CREATE UNIQUE INDEX IF NOT EXISTS uq_graph_document_version_active ON graph_document_versions (workspace_id, knowledge_base_id, document_id) WHERE status = 'active';
CREATE INDEX IF NOT EXISTS idx_graph_facts_scope ON graph_facts (workspace_id, knowledge_base_id, enabled);
CREATE INDEX IF NOT EXISTS idx_graph_facts_segment ON graph_facts (knowledge_base_id, source_segment_id);
CREATE INDEX IF NOT EXISTS idx_graph_facts_document_version ON graph_facts (document_version_id);
CREATE INDEX IF NOT EXISTS idx_graph_facts_build_run ON graph_facts (build_run_id);

COMMENT ON TABLE graph_entities IS '按工作区和知识库隔离的知识图谱实体';
COMMENT ON TABLE graph_relations IS '知识图谱实体之间的规范化关系';
COMMENT ON TABLE graph_build_runs IS '知识图谱构建、失败和回滚审计任务';
COMMENT ON TABLE graph_document_versions IS '文档级图谱事实版本、活动状态和回滚血缘';
COMMENT ON TABLE graph_facts IS '绑定构建版本、来源片段和有效时间的知识图谱事实';
COMMENT ON TABLE graph_extraction_candidates IS 'LLM 图谱抽取的可审查候选、来源和接受/拒绝审计';
COMMENT ON COLUMN graph_extraction_candidates.id IS '候选 ID';
COMMENT ON COLUMN graph_extraction_candidates.workspace_id IS '工作区 ID';
COMMENT ON COLUMN graph_extraction_candidates.knowledge_base_id IS '知识库 ID';
COMMENT ON COLUMN graph_extraction_candidates.build_run_id IS 'LLM 抽取任务 ID';
COMMENT ON COLUMN graph_extraction_candidates.candidate_key IS '任务内稳定去重键';
COMMENT ON COLUMN graph_extraction_candidates.source_document_id IS '来源文档 ID';
COMMENT ON COLUMN graph_extraction_candidates.source_segment_id IS '来源片段 ID';
COMMENT ON COLUMN graph_extraction_candidates.subject IS '模型提取的原始主体';
COMMENT ON COLUMN graph_extraction_candidates.predicate IS '模型提取的原始关系';
COMMENT ON COLUMN graph_extraction_candidates.object IS '模型提取的原始客体';
COMMENT ON COLUMN graph_extraction_candidates.subject_type IS '主体类型候选';
COMMENT ON COLUMN graph_extraction_candidates.object_type IS '客体类型候选';
COMMENT ON COLUMN graph_extraction_candidates.evidence_text IS '必须能回溯到来源片段的证据文本';
COMMENT ON COLUMN graph_extraction_candidates.confidence IS '模型置信度';
COMMENT ON COLUMN graph_extraction_candidates.status IS 'pending/accepted/rejected';
COMMENT ON COLUMN graph_extraction_candidates.extractor_version IS '抽取器版本';
COMMENT ON COLUMN graph_extraction_candidates.raw_payload IS '原始模型候选及解析信息';
COMMENT ON COLUMN graph_extraction_candidates.review_metadata IS '消歧、冲突和人工审核记录';
COMMENT ON COLUMN graph_extraction_candidates.reviewed_by IS '服务端可信审核人 ID';
COMMENT ON COLUMN graph_extraction_candidates.reviewed_at IS '审核时间';
COMMENT ON COLUMN graph_extraction_candidates.accepted_fact_id IS '接受后生成或复用的事实 ID';
COMMENT ON COLUMN graph_extraction_candidates.created_at IS '创建时间';
COMMENT ON COLUMN graph_extraction_candidates.updated_at IS '更新时间';

-- 20260811_0048: Notion hosted MCP OAuth dynamic-client metadata.
-- Existing deployments use Alembic; this guard keeps packaged bootstrap SQL compatible.
DO $$
BEGIN
    IF to_regclass('public.integration_oauth_states') IS NOT NULL
       AND NOT EXISTS (
           SELECT 1
           FROM information_schema.columns
           WHERE table_schema = 'public'
             AND table_name = 'integration_oauth_states'
             AND column_name = 'oauth_metadata'
       ) THEN
        ALTER TABLE integration_oauth_states
            ADD COLUMN oauth_metadata VARCHAR(4096) NOT NULL DEFAULT '';
    END IF;
END $$;
-- ------------------------------------------
-- 20260811_0049: durable idempotency for side-effecting integration actions.
-- Alembic is canonical; this guard only covers packaged databases that already include integration tables.
DO $$
BEGIN
    IF to_regclass('public.workspaces') IS NOT NULL
       AND to_regclass('public.users') IS NOT NULL
       AND to_regclass('public.integration_connections') IS NOT NULL THEN
        EXECUTE $ddl$
            CREATE TABLE IF NOT EXISTS integration_action_executions (
                id VARCHAR(36) PRIMARY KEY,
                workspace_id VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
                connection_id VARCHAR(36) NOT NULL REFERENCES integration_connections(id) ON DELETE CASCADE,
                actor_user_id VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                action_id VARCHAR(96) NOT NULL,
                idempotency_key_hash VARCHAR(64) NOT NULL,
                request_hash VARCHAR(64) NOT NULL,
                status VARCHAR(24) NOT NULL DEFAULT 'in_progress',
                attempt_count INTEGER NOT NULL DEFAULT 1,
                result_payload JSON NOT NULL DEFAULT '{}'::json,
                error_code VARCHAR(64) NOT NULL DEFAULT '',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                CONSTRAINT uq_integration_action_executions_connection_action_key
                    UNIQUE (connection_id, action_id, idempotency_key_hash)
            )
        $ddl$;
        CREATE INDEX IF NOT EXISTS ix_integration_action_executions_workspace_id
            ON integration_action_executions(workspace_id);
        CREATE INDEX IF NOT EXISTS ix_integration_action_executions_connection_id
            ON integration_action_executions(connection_id);
        CREATE INDEX IF NOT EXISTS ix_integration_action_executions_actor_user_id
            ON integration_action_executions(actor_user_id);
        CREATE INDEX IF NOT EXISTS ix_integration_action_executions_workspace_status
            ON integration_action_executions(workspace_id, status);
    END IF;
END $$;

-- 工作区用户智能体（Agent Draft Spec V1）
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS workspace_agents (
    id VARCHAR(64) PRIMARY KEY,
    workspace_id VARCHAR(64) NOT NULL,
    name VARCHAR(128) NOT NULL,
    description VARCHAR(1000) NOT NULL DEFAULT '',
    category VARCHAR(64) NOT NULL DEFAULT '通用',
    status VARCHAR(32) NOT NULL DEFAULT 'draft',
    schema_version VARCHAR(16) NOT NULL DEFAULT '1',
    revision INTEGER NOT NULL DEFAULT 1,
    draft_spec JSONB NOT NULL DEFAULT '{}'::jsonb,
    published_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_by VARCHAR(64),
    published_by VARCHAR(64),
    disabled_reason TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_workspace_agents_workspace_name UNIQUE (workspace_id, name)
);

CREATE INDEX IF NOT EXISTS ix_workspace_agents_workspace_id ON workspace_agents (workspace_id);
CREATE INDEX IF NOT EXISTS ix_workspace_agents_name ON workspace_agents (name);
CREATE INDEX IF NOT EXISTS ix_workspace_agents_status ON workspace_agents (status);

COMMENT ON TABLE workspace_agents IS '工作区用户智能体的 V1 草稿、状态和不可变发布快照';

CREATE TABLE IF NOT EXISTS workspace_agent_revisions (
    id VARCHAR(64) PRIMARY KEY,
    agent_id VARCHAR(64) NOT NULL REFERENCES workspace_agents(id) ON DELETE CASCADE,
    workspace_id VARCHAR(64) NOT NULL,
    revision INTEGER NOT NULL,
    schema_version VARCHAR(16) NOT NULL DEFAULT '1',
    snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
    published_by VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_workspace_agent_revision UNIQUE (agent_id, revision)
);

CREATE INDEX IF NOT EXISTS ix_workspace_agent_revisions_agent_id ON workspace_agent_revisions (agent_id);
CREATE INDEX IF NOT EXISTS ix_workspace_agent_revisions_workspace_id ON workspace_agent_revisions (workspace_id);
COMMENT ON TABLE workspace_agent_revisions IS '工作流和超级智能体可绑定的不可变用户智能体发布版本';

CREATE TABLE IF NOT EXISTS workspace_agent_bindings (
    id VARCHAR(64) PRIMARY KEY,
    workspace_id VARCHAR(64) NOT NULL,
    agent_id VARCHAR(64) NOT NULL REFERENCES workspace_agents(id) ON DELETE CASCADE,
    revision INTEGER NOT NULL,
    enabled BOOLEAN NOT NULL DEFAULT true,
    created_by VARCHAR(64),
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_workspace_agent_binding UNIQUE (workspace_id, agent_id)
);
CREATE INDEX IF NOT EXISTS ix_workspace_agent_bindings_workspace_id ON workspace_agent_bindings (workspace_id);
CREATE INDEX IF NOT EXISTS ix_workspace_agent_bindings_agent_id ON workspace_agent_bindings (agent_id);
COMMENT ON TABLE workspace_agent_bindings IS '用户智能体加入超级智能体可调用集合的版本绑定';

-- ------------------------------------------
-- 20260811_0050: durable integration upgrade/rollback recovery records.
-- Alembic is canonical; this guard keeps packaged bootstrap SQL compatible.
DO $$
BEGIN
    IF to_regclass('public.workspaces') IS NOT NULL
       AND to_regclass('public.users') IS NOT NULL
       AND to_regclass('public.integration_installations') IS NOT NULL THEN
        EXECUTE $ddl$
            CREATE TABLE IF NOT EXISTS integration_release_operations (
                id VARCHAR(36) PRIMARY KEY,
                workspace_id VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
                installation_id VARCHAR(36) NOT NULL REFERENCES integration_installations(id) ON DELETE CASCADE,
                actor_user_id VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL,
                plugin_id VARCHAR(64) NOT NULL,
                operation_type VARCHAR(16) NOT NULL,
                status VARCHAR(16) NOT NULL DEFAULT 'in_progress',
                from_version VARCHAR(32) NOT NULL,
                target_version VARCHAR(32) NOT NULL,
                impact_hash VARCHAR(64) NOT NULL,
                error_code VARCHAR(64) NOT NULL DEFAULT '',
                recovery_action VARCHAR(32) NOT NULL DEFAULT 'wait',
                created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
                CONSTRAINT ck_integration_release_operations_type
                    CHECK (operation_type IN ('upgrade', 'rollback')),
                CONSTRAINT ck_integration_release_operations_status
                    CHECK (status IN ('in_progress', 'succeeded', 'failed'))
            )
        $ddl$;
        CREATE INDEX IF NOT EXISTS ix_integration_release_operations_workspace_id
            ON integration_release_operations(workspace_id);
        CREATE INDEX IF NOT EXISTS ix_integration_release_operations_installation_id
            ON integration_release_operations(installation_id);
        CREATE INDEX IF NOT EXISTS ix_integration_release_operations_actor_user_id
            ON integration_release_operations(actor_user_id);
        CREATE INDEX IF NOT EXISTS ix_integration_release_ops_workspace_installation_created
            ON integration_release_operations(workspace_id, installation_id, created_at);
        CREATE INDEX IF NOT EXISTS ix_integration_release_ops_workspace_status
            ON integration_release_operations(workspace_id, status);
    END IF;
END $$;
-- ------------------------------------------
-- 完成
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS rpa_browser_tasks (
    id VARCHAR(64) PRIMARY KEY, workspace_id VARCHAR(100) NOT NULL, actor_user_id VARCHAR(100) NOT NULL,
    conversation_id VARCHAR(100), browser_session_hash VARCHAR(64) NOT NULL, origin VARCHAR(500) NOT NULL,
    objective TEXT NOT NULL, status VARCHAR(32) NOT NULL, execution_mode VARCHAR(32) NOT NULL DEFAULT 'agent_planned',
    failure_code VARCHAR(64), checkpoint JSONB NOT NULL DEFAULT '{}'::jsonb,
    workflow_definition JSONB NOT NULL DEFAULT '{}'::jsonb, created_at TIMESTAMPTZ DEFAULT NOW(), updated_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS rpa_browser_steps (
    id VARCHAR(96) PRIMARY KEY, task_id VARCHAR(64) NOT NULL REFERENCES rpa_browser_tasks(id) ON DELETE CASCADE,
    sequence INTEGER NOT NULL, action VARCHAR(40) NOT NULL, status VARCHAR(24) NOT NULL, target_hash VARCHAR(32),
    snapshot_id VARCHAR(128), navigation_version INTEGER, failure_code VARCHAR(64), postcondition_passed BOOLEAN,
    duration_ms INTEGER NOT NULL DEFAULT 0, metadata JSONB NOT NULL DEFAULT '{}'::jsonb, created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS rpa_browser_checkpoints (
    id VARCHAR(96) PRIMARY KEY, task_id VARCHAR(64) NOT NULL REFERENCES rpa_browser_tasks(id) ON DELETE CASCADE,
    sequence INTEGER NOT NULL, state JSONB NOT NULL DEFAULT '{}'::jsonb, resumable BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_rpa_browser_tasks_workspace_id ON rpa_browser_tasks(workspace_id);
CREATE INDEX IF NOT EXISTS ix_rpa_browser_steps_task_id ON rpa_browser_steps(task_id);
CREATE INDEX IF NOT EXISTS ix_rpa_browser_checkpoints_task_id ON rpa_browser_checkpoints(task_id);
DO $$
BEGIN
    RAISE NOTICE 'Qianzhi database initialized successfully';
END $$;
