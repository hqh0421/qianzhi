-- 千智 (Qianzhi) 数据库初始化脚本（已同步 20260804_0037）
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

-- ------------------------------------------
-- Graph RAG 知识图谱表
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS graph_entities (
    id VARCHAR(64) PRIMARY KEY,
    workspace_id VARCHAR(64) NOT NULL,
    knowledge_base_id VARCHAR(64) NOT NULL,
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
    knowledge_base_id VARCHAR(64) NOT NULL,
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

CREATE TABLE IF NOT EXISTS graph_facts (
    id VARCHAR(64) PRIMARY KEY,
    workspace_id VARCHAR(64) NOT NULL,
    knowledge_base_id VARCHAR(64) NOT NULL,
    relation_id VARCHAR(64) NOT NULL REFERENCES graph_relations(id) ON DELETE CASCADE,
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

CREATE TABLE IF NOT EXISTS graph_build_runs (
    id VARCHAR(64) PRIMARY KEY,
    workspace_id VARCHAR(64) NOT NULL,
    knowledge_base_id VARCHAR(64) NOT NULL,
    extractor_version VARCHAR(100) NOT NULL DEFAULT 'p0-explicit-v1',
    status VARCHAR(20) NOT NULL DEFAULT 'running',
    source_document_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    stats JSONB NOT NULL DEFAULT '{}'::jsonb,
    error_message TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

COMMENT ON TABLE graph_entities IS '按工作区和知识库隔离的知识图谱实体';
COMMENT ON TABLE graph_relations IS '知识图谱实体之间的规范化关系';
COMMENT ON TABLE graph_facts IS '带来源片段和有效时间的知识图谱事实';
COMMENT ON TABLE graph_build_runs IS '知识图谱构建任务及构建统计';

-- ------------------------------------------
-- 完成
-- ------------------------------------------
DO $$
BEGIN
    RAISE NOTICE 'Qianzhi database initialized successfully';
END $$;
