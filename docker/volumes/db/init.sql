-- 千智 (Qianzhi) 数据库初始化脚本
-- 用法：连接 PostgreSQL 后执行此脚本
-- psql -U postgres -d qianzhi -f sql/init.sql

-- 统一数据库默认时区为北京时间。PostgreSQL TIMESTAMPTZ 内部仍保存绝对时间，
-- 但数据库会话、NOW() 和直接查询显示统一按 Asia/Shanghai 输出。
SET TIME ZONE 'Asia/Shanghai';
ALTER DATABASE qianzhi SET timezone TO 'Asia/Shanghai';
ALTER ROLE postgres SET timezone TO 'Asia/Shanghai';

-- 启用 pgvector 扩展
CREATE EXTENSION IF NOT EXISTS vector;

-- ------------------------------------------
-- 用户、工作区与认证
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS users (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    email           VARCHAR(255) NOT NULL UNIQUE,
    name            VARCHAR(120) NOT NULL,
    password_hash   TEXT         NOT NULL,
    is_active       BOOLEAN      NOT NULL DEFAULT true,
    is_superuser    BOOLEAN      NOT NULL DEFAULT false,
    last_login_at   TIMESTAMPTZ,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_users_email ON users(email);

CREATE TABLE IF NOT EXISTS workspaces (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    name            VARCHAR(120) NOT NULL,
    slug            VARCHAR(80)  NOT NULL UNIQUE,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_workspaces_slug ON workspaces(slug);

CREATE TABLE IF NOT EXISTS workspace_members (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id    VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id         VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    role            VARCHAR(20) NOT NULL DEFAULT 'member',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_workspace_member UNIQUE (workspace_id, user_id)
);

CREATE INDEX IF NOT EXISTS ix_workspace_members_workspace_id ON workspace_members(workspace_id);
CREATE INDEX IF NOT EXISTS ix_workspace_members_user_id ON workspace_members(user_id);

CREATE TABLE IF NOT EXISTS auth_sessions (
    id                   VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id              VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash           VARCHAR(64) NOT NULL UNIQUE,
    expires_at           TIMESTAMPTZ NOT NULL,
    refresh_token_hash   VARCHAR(64) UNIQUE,
    refresh_expires_at   TIMESTAMPTZ,
    revoked_at           TIMESTAMPTZ,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

ALTER TABLE auth_sessions
    ADD COLUMN IF NOT EXISTS refresh_token_hash VARCHAR(64),
    ADD COLUMN IF NOT EXISTS refresh_expires_at TIMESTAMPTZ;

CREATE INDEX IF NOT EXISTS ix_auth_sessions_user_id ON auth_sessions(user_id);
CREATE INDEX IF NOT EXISTS ix_auth_sessions_token_hash ON auth_sessions(token_hash);
CREATE INDEX IF NOT EXISTS ix_auth_sessions_expires_at ON auth_sessions(expires_at);
CREATE UNIQUE INDEX IF NOT EXISTS ix_auth_sessions_refresh_token_hash ON auth_sessions(refresh_token_hash);
CREATE INDEX IF NOT EXISTS ix_auth_sessions_refresh_expires_at ON auth_sessions(refresh_expires_at);

CREATE TABLE IF NOT EXISTS password_reset_tokens (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    user_id         VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    token_hash      VARCHAR(64) NOT NULL UNIQUE,
    expires_at      TIMESTAMPTZ NOT NULL,
    used_at         TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_password_reset_tokens_user_id ON password_reset_tokens(user_id);
CREATE INDEX IF NOT EXISTS ix_password_reset_tokens_token_hash ON password_reset_tokens(token_hash);

CREATE TABLE IF NOT EXISTS workspace_invitations (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id    VARCHAR(36)  NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    email           VARCHAR(255) NOT NULL,
    role            VARCHAR(20)  NOT NULL DEFAULT 'member',
    token_hash      VARCHAR(64)  NOT NULL UNIQUE,
    invited_by      VARCHAR(36)  NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    expires_at      TIMESTAMPTZ  NOT NULL,
    accepted_at     TIMESTAMPTZ,
    revoked_at      TIMESTAMPTZ,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS ix_workspace_invitations_workspace_id ON workspace_invitations(workspace_id);
CREATE INDEX IF NOT EXISTS ix_workspace_invitations_email ON workspace_invitations(email);
CREATE INDEX IF NOT EXISTS ix_workspace_invitations_token_hash ON workspace_invitations(token_hash);

INSERT INTO workspaces (id, name, slug)
VALUES ('default', '默认工作区', 'default')
ON CONFLICT (id) DO NOTHING;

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
    workspace_id    VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_model_configs_type_default ON model_configs(model_type, is_default, enabled);
CREATE INDEX IF NOT EXISTS idx_model_configs_provider_model ON model_configs(provider_id, model, model_type);
CREATE INDEX IF NOT EXISTS ix_model_configs_workspace_id ON model_configs(workspace_id);

-- ------------------------------------------
-- Agent 定义表
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS agents (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    name            VARCHAR(200)  NOT NULL,
    description     TEXT          NOT NULL DEFAULT '',
    priority        VARCHAR(10)   NOT NULL DEFAULT 'P2',
    audience        VARCHAR(200)  NOT NULL DEFAULT '',
    promise         TEXT          NOT NULL DEFAULT '',
    prompt_template TEXT          NOT NULL DEFAULT '',
    tenant_id       VARCHAR(100),
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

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
-- Agent 运行记录表
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS agent_runs (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    agent_id        VARCHAR(36)   NOT NULL,
    agent_name      VARCHAR(200)  NOT NULL DEFAULT '',
    input_goal      TEXT          NOT NULL DEFAULT '',
    input_context   TEXT          NOT NULL DEFAULT '',
    input_tone      VARCHAR(100)  NOT NULL DEFAULT '',
    output          TEXT          NOT NULL DEFAULT '',
    status          VARCHAR(20)   NOT NULL DEFAULT 'pending',
    model           VARCHAR(100)  NOT NULL DEFAULT '',
    tokens          INTEGER       NOT NULL DEFAULT 0,
    cost_cents      INTEGER       NOT NULL DEFAULT 0,
    duration_ms     INTEGER       NOT NULL DEFAULT 0,
    tenant_id       VARCHAR(100),
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_agent_runs_agent_id ON agent_runs(agent_id);
CREATE INDEX IF NOT EXISTS idx_agent_runs_created_at ON agent_runs(created_at DESC);

-- ------------------------------------------
-- 动态工具 / Skills / MCP 注册表
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS dynamic_tools (
    id              VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id    VARCHAR(36)   NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    name            VARCHAR(128)  NOT NULL,
    title           VARCHAR(200)  NOT NULL DEFAULT '',
    description     TEXT          NOT NULL DEFAULT '',
    category        VARCHAR(64)   NOT NULL DEFAULT 'integration',
    service         VARCHAR(64)   NOT NULL DEFAULT 'dynamic',
    tool_type       VARCHAR(32)   NOT NULL DEFAULT 'http',
    input_schema    JSONB         NOT NULL DEFAULT '{}'::jsonb,
    config          JSONB         NOT NULL DEFAULT '{}'::jsonb,
    auth_config     JSONB         NOT NULL DEFAULT '{}'::jsonb,
    enabled         BOOLEAN       NOT NULL DEFAULT true,
    exposed         BOOLEAN       NOT NULL DEFAULT true,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_dynamic_tools_workspace_name UNIQUE (workspace_id, name)
);

CREATE INDEX IF NOT EXISTS idx_dynamic_tools_workspace_id ON dynamic_tools(workspace_id);
CREATE INDEX IF NOT EXISTS idx_dynamic_tools_enabled ON dynamic_tools(enabled, exposed);

CREATE TABLE IF NOT EXISTS workspace_skills (
    id              VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id    VARCHAR(64)   NOT NULL,
    name            VARCHAR(128)  NOT NULL,
    description     VARCHAR(500)  NOT NULL DEFAULT '',
    content         TEXT          NOT NULL DEFAULT '',
    source_type     VARCHAR(32)   NOT NULL DEFAULT 'manual',
    source_url      VARCHAR(2000) NOT NULL DEFAULT '',
    source_ref      VARCHAR(255)  NOT NULL DEFAULT '',
    source_path     VARCHAR(1000) NOT NULL DEFAULT '',
    version         VARCHAR(64)   NOT NULL DEFAULT '',
    content_hash    VARCHAR(64)   NOT NULL DEFAULT '',
    package_manifest JSONB        NOT NULL DEFAULT '{}'::jsonb,
    package_files   JSONB         NOT NULL DEFAULT '{}'::jsonb,
    trust_status    VARCHAR(32)   NOT NULL DEFAULT 'unverified',
    enabled         BOOLEAN       NOT NULL DEFAULT true,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_workspace_skills_workspace_name UNIQUE (workspace_id, name)
);

CREATE INDEX IF NOT EXISTS idx_workspace_skills_workspace_id ON workspace_skills(workspace_id);
CREATE INDEX IF NOT EXISTS idx_workspace_skills_enabled ON workspace_skills(workspace_id, enabled);

CREATE TABLE IF NOT EXISTS workspace_mcp_servers (
    id              VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id    VARCHAR(64)   NOT NULL,
    name            VARCHAR(128)  NOT NULL,
    description     TEXT          NOT NULL DEFAULT '',
    endpoint        VARCHAR(1000) NOT NULL DEFAULT '',
    headers         JSONB         NOT NULL DEFAULT '{}'::jsonb,
    enabled         BOOLEAN       NOT NULL DEFAULT true,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_workspace_mcp_servers_workspace_name UNIQUE (workspace_id, name)
);

CREATE INDEX IF NOT EXISTS idx_workspace_mcp_servers_workspace_id ON workspace_mcp_servers(workspace_id);
CREATE INDEX IF NOT EXISTS idx_workspace_mcp_servers_enabled ON workspace_mcp_servers(workspace_id, enabled);

CREATE TABLE IF NOT EXISTS workspace_mcp_tools (
    id              VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    server_id       VARCHAR(64)   NOT NULL REFERENCES workspace_mcp_servers(id) ON DELETE CASCADE,
    workspace_id    VARCHAR(64)   NOT NULL,
    name            VARCHAR(128)  NOT NULL,
    title           VARCHAR(200)  NOT NULL DEFAULT '',
    description     TEXT          NOT NULL DEFAULT '',
    tool_name       VARCHAR(128)  NOT NULL DEFAULT '',
    input_schema    JSONB         NOT NULL DEFAULT '{}'::jsonb,
    config          JSONB         NOT NULL DEFAULT '{}'::jsonb,
    enabled         BOOLEAN       NOT NULL DEFAULT true,
    exposed         BOOLEAN       NOT NULL DEFAULT true,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_workspace_mcp_tools_server_name UNIQUE (server_id, name)
);

CREATE INDEX IF NOT EXISTS idx_workspace_mcp_tools_server_id ON workspace_mcp_tools(server_id);
CREATE INDEX IF NOT EXISTS idx_workspace_mcp_tools_workspace_id ON workspace_mcp_tools(workspace_id);
CREATE INDEX IF NOT EXISTS idx_workspace_mcp_tools_enabled ON workspace_mcp_tools(workspace_id, enabled, exposed);

-- ------------------------------------------
-- Agent/Copilot 工作流级会话表
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS conversations (
    id              VARCHAR(80) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workflow_id     VARCHAR(128)  NOT NULL,
    workspace_id    VARCHAR(36)   NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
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
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_workflow_step_runs_run_id ON workflow_step_runs(run_id);
CREATE INDEX IF NOT EXISTS idx_workflow_step_runs_workflow_id ON workflow_step_runs(workflow_id);
CREATE INDEX IF NOT EXISTS idx_workflow_step_runs_node_id ON workflow_step_runs(node_id);

-- ------------------------------------------
-- 知识库定义表
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS knowledge_bases (
    id                  VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id        VARCHAR(64)   NOT NULL,
    name                VARCHAR(200)  NOT NULL,
    description         TEXT          NOT NULL DEFAULT '',
    embedding_model     VARCHAR(100)  NOT NULL DEFAULT '',
    embedding_provider  VARCHAR(100)  NOT NULL DEFAULT '',
    retrieval_config    JSONB         NOT NULL DEFAULT '{}'::jsonb,
    indexing_technique  VARCHAR(20)   NOT NULL DEFAULT 'high_quality',
    enabled             BOOLEAN       NOT NULL DEFAULT true,
    created_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_knowledge_bases_workspace_id ON knowledge_bases(workspace_id);

-- ------------------------------------------
-- 知识库文档表
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS knowledge_documents (
    id                  VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    knowledge_base_id   VARCHAR(64)   NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    workspace_id        VARCHAR(64)   NOT NULL,
    name                VARCHAR(500)  NOT NULL,
    content             TEXT          NOT NULL DEFAULT '',
    file_id             VARCHAR(64),
    path                VARCHAR(1000) NOT NULL DEFAULT '',
    source_type         VARCHAR(50)   NOT NULL DEFAULT 'manual',
    status              VARCHAR(20)   NOT NULL DEFAULT 'pending',
    word_count          INTEGER       NOT NULL DEFAULT 0,
    token_count         INTEGER       NOT NULL DEFAULT 0,
    error_message       TEXT          NOT NULL DEFAULT '',
    enabled             BOOLEAN       NOT NULL DEFAULT true,
    created_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_knowledge_documents_knowledge_base_id ON knowledge_documents(knowledge_base_id);
CREATE INDEX IF NOT EXISTS idx_knowledge_documents_workspace_id ON knowledge_documents(workspace_id);

-- ------------------------------------------
-- 文档片段表（索引后的 chunk）
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS document_segments (
    id                  VARCHAR(64)   NOT NULL,
    knowledge_base_id   VARCHAR(64)   NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    document_id         VARCHAR(64)   NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
    workspace_id        VARCHAR(64)   NOT NULL,
    content             TEXT          NOT NULL,
    content_type        VARCHAR(32)   NOT NULL DEFAULT 'text',
    token_count         INTEGER       NOT NULL DEFAULT 0,
    keywords            JSONB         NOT NULL DEFAULT '[]'::jsonb,
    vector_id           VARCHAR(100)  NOT NULL DEFAULT '',
    hit_count           INTEGER       NOT NULL DEFAULT 0,
    score               FLOAT,
    enabled             BOOLEAN       NOT NULL DEFAULT true,
    position            INTEGER       NOT NULL DEFAULT 0,
    block_type          VARCHAR(16)   NOT NULL DEFAULT 'chunk',
    parent_id           VARCHAR(64)   NOT NULL DEFAULT '',
    start_position      INTEGER       NOT NULL DEFAULT 0,
    created_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    PRIMARY KEY (knowledge_base_id, id)
);

CREATE INDEX IF NOT EXISTS idx_segments_knowledge ON document_segments(knowledge_base_id, enabled);
CREATE INDEX IF NOT EXISTS idx_segments_document ON document_segments(document_id);
CREATE INDEX IF NOT EXISTS idx_segments_workspace ON document_segments(workspace_id);
CREATE INDEX IF NOT EXISTS idx_segments_parent ON document_segments(document_id, parent_id);

-- 兼容已创建的数据卷：CREATE TABLE IF NOT EXISTS 不会为旧表补列，必须显式迁移。
ALTER TABLE document_segments ADD COLUMN IF NOT EXISTS content_type VARCHAR(32) NOT NULL DEFAULT 'text';
ALTER TABLE document_segments ADD COLUMN IF NOT EXISTS block_type VARCHAR(16) NOT NULL DEFAULT 'chunk';
ALTER TABLE document_segments ADD COLUMN IF NOT EXISTS parent_id VARCHAR(64) NOT NULL DEFAULT '';
ALTER TABLE document_segments ADD COLUMN IF NOT EXISTS start_position INTEGER NOT NULL DEFAULT 0;

-- ------------------------------------------
-- 知识库处理规则表
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS knowledge_process_rules (
    id                  VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    knowledge_base_id   VARCHAR(64)   NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    workspace_id        VARCHAR(64)   NOT NULL,
    mode                VARCHAR(20)   NOT NULL DEFAULT 'automatic',
    rules               JSONB         NOT NULL DEFAULT '{}'::jsonb,
    created_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_knowledge_process_rules_knowledge_base_id ON knowledge_process_rules(knowledge_base_id);
CREATE INDEX IF NOT EXISTS idx_knowledge_process_rules_workspace_id ON knowledge_process_rules(workspace_id);

-- ------------------------------------------
-- 知识库查询记录表
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS knowledge_queries (
    id                  VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    knowledge_base_id   VARCHAR(64)   NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    workspace_id        VARCHAR(64)   NOT NULL,
    content             TEXT          NOT NULL,
    source              VARCHAR(50)   NOT NULL DEFAULT 'api',
    source_app_id       VARCHAR(64),
    created_by_role     VARCHAR(50)   NOT NULL DEFAULT 'user',
    created_by          VARCHAR(64)   NOT NULL DEFAULT '',
    hit_results         JSONB         DEFAULT '[]'::jsonb,
    retrieval_config    JSONB         DEFAULT '{}'::jsonb,
    created_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_knowledge_queries_knowledge_base_id ON knowledge_queries(knowledge_base_id);
CREATE INDEX IF NOT EXISTS idx_knowledge_queries_workspace_id ON knowledge_queries(workspace_id);
CREATE INDEX IF NOT EXISTS idx_knowledge_queries_created_at ON knowledge_queries(created_at DESC);
ALTER TABLE knowledge_queries ADD COLUMN IF NOT EXISTS retrieval_config JSONB DEFAULT '{}'::jsonb;

-- ------------------------------------------
-- 统一向量总表（所有知识库共享）
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS rag_vectors (
    id                  VARCHAR(64) PRIMARY KEY,
    knowledge_base_id   VARCHAR(64)   NOT NULL,
    embedding           vector(1024),
    content             TEXT          NOT NULL,
    metadata            JSONB         NOT NULL DEFAULT '{}'::jsonb,
    created_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_vectors_kb ON rag_vectors(knowledge_base_id);
CREATE INDEX IF NOT EXISTS idx_vectors_kb_embedding
    ON rag_vectors USING hnsw (embedding vector_cosine_ops)
    WHERE knowledge_base_id IS NOT NULL;

-- ------------------------------------------
-- 统一关键词总表（所有知识库共享）
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS rag_keywords (
    id                  VARCHAR(64) PRIMARY KEY,
    knowledge_base_id   VARCHAR(64)   NOT NULL,
    content             TEXT          NOT NULL,
    tsv                 tsvector,
    metadata            JSONB         NOT NULL DEFAULT '{}'::jsonb,
    created_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_keywords_kb ON rag_keywords(knowledge_base_id);
CREATE INDEX IF NOT EXISTS idx_keywords_tsv ON rag_keywords USING GIN(tsv);

-- ------------------------------------------
-- Embedding 缓存表
-- ------------------------------------------
CREATE TABLE IF NOT EXISTS embedding_caches (
    model_name          VARCHAR(255)  NOT NULL,
    hash                VARCHAR(32)   NOT NULL,
    provider_name       VARCHAR(255)  NOT NULL,
    embedding           BYTEA,
    created_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    PRIMARY KEY (model_name, hash, provider_name)
);

-- ------------------------------------------

-- =============================================
-- 工作流检查点表（对齐 Sim）
-- =============================================
CREATE TABLE IF NOT EXISTS workflow_checkpoints (
    id              VARCHAR(80) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workflow_id     VARCHAR(64)   NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    conversation_id VARCHAR(80)   NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    message_id      VARCHAR(80),
    user_id         VARCHAR(100),
    label           VARCHAR(200)  NOT NULL DEFAULT '',
    workflow_state  JSONB         NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_workflow_checkpoints_workflow_id ON workflow_checkpoints(workflow_id);
CREATE INDEX IF NOT EXISTS idx_workflow_checkpoints_conversation_id ON workflow_checkpoints(conversation_id);
CREATE INDEX IF NOT EXISTS idx_workflow_checkpoints_user_id ON workflow_checkpoints(user_id);
CREATE INDEX IF NOT EXISTS idx_workflow_checkpoints_created_at ON workflow_checkpoints(created_at DESC);

-- =============================================
-- Agent 运行时状态表（支持 Resume 功能）
-- =============================================
CREATE TABLE IF NOT EXISTS agent_runtime_states (
    id              VARCHAR(80) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    conversation_id VARCHAR(80)   NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    workflow_id     VARCHAR(64)   REFERENCES workflows(id) ON DELETE CASCADE,
    user_id         VARCHAR(100),
    status          VARCHAR(20)   NOT NULL DEFAULT 'running',
    current_step    INTEGER       NOT NULL DEFAULT 0,
    messages        JSONB         NOT NULL DEFAULT '[]'::jsonb,
    tool_results    JSONB         NOT NULL DEFAULT '{}'::jsonb,
    error_message   TEXT,
    extra           JSONB         NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_agent_runtime_states_conversation_id ON agent_runtime_states(conversation_id);
CREATE INDEX IF NOT EXISTS idx_agent_runtime_states_workflow_id ON agent_runtime_states(workflow_id);
CREATE INDEX IF NOT EXISTS idx_agent_runtime_states_user_id ON agent_runtime_states(user_id);
CREATE INDEX IF NOT EXISTS idx_agent_runtime_states_created_at ON agent_runtime_states(created_at DESC);

-- 旧版数据库结构兼容；与上面的新库完整建表保持一致。
ALTER TABLE model_configs ADD COLUMN IF NOT EXISTS context_window INTEGER NOT NULL DEFAULT 128000;
ALTER TABLE model_configs ADD COLUMN IF NOT EXISTS thinking_mode BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE model_configs ALTER COLUMN max_tokens SET DEFAULT 12000;
UPDATE model_configs SET max_tokens = 12000 WHERE max_tokens = 80000;

ALTER TABLE workflows ADD COLUMN IF NOT EXISTS settings JSONB NOT NULL DEFAULT '{"manualReviewRequired": true}'::jsonb;
ALTER TABLE knowledge_queries ADD COLUMN IF NOT EXISTS hit_results JSONB DEFAULT '[]'::jsonb;
ALTER TABLE knowledge_queries ADD COLUMN IF NOT EXISTS retrieval_config JSONB DEFAULT '{}'::jsonb;

ALTER TABLE conversations ADD COLUMN IF NOT EXISTS surface VARCHAR(50) NOT NULL DEFAULT 'workflow_copilot';
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS scope_type VARCHAR(32) NOT NULL DEFAULT 'workflow';
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS scope_id VARCHAR(128) NOT NULL DEFAULT '';
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS workspace_id VARCHAR(36);
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS user_id VARCHAR(100);
ALTER TABLE conversations ALTER COLUMN id TYPE VARCHAR(80);
ALTER TABLE conversations ALTER COLUMN workflow_id DROP NOT NULL;
ALTER TABLE conversations ALTER COLUMN workflow_id TYPE VARCHAR(128);
UPDATE conversations SET scope_id = workflow_id WHERE scope_id = '' AND workflow_id IS NOT NULL;
UPDATE conversations AS conversation
SET workspace_id = workflow.tenant_id
FROM workflows AS workflow
JOIN workspaces AS workspace ON workspace.id = workflow.tenant_id
WHERE conversation.workflow_id = workflow.id
  AND conversation.workspace_id IS DISTINCT FROM workflow.tenant_id;
UPDATE conversations AS conversation
SET workspace_id = 'default'
WHERE conversation.workspace_id IS NULL
   OR conversation.workspace_id = ''
   OR NOT EXISTS (SELECT 1 FROM workspaces AS workspace WHERE workspace.id = conversation.workspace_id);
ALTER TABLE conversations ALTER COLUMN workspace_id TYPE VARCHAR(36);
ALTER TABLE conversations ALTER COLUMN workspace_id SET NOT NULL;
ALTER TABLE conversations DROP CONSTRAINT IF EXISTS uq_conversations_workflow_key;
ALTER TABLE conversations DROP CONSTRAINT IF EXISTS uq_conversations_scope_key;
ALTER TABLE conversations DROP CONSTRAINT IF EXISTS uq_conversations_workspace_scope_key;
ALTER TABLE conversations ADD CONSTRAINT uq_conversations_workspace_scope_key UNIQUE (workspace_id, surface, scope_type, scope_id, key);
ALTER TABLE conversations DROP CONSTRAINT IF EXISTS fk_conversations_workspace_id_workspaces;
ALTER TABLE conversations ADD CONSTRAINT fk_conversations_workspace_id_workspaces FOREIGN KEY (workspace_id) REFERENCES workspaces(id) ON DELETE CASCADE;
CREATE INDEX IF NOT EXISTS idx_conversations_surface_scope ON conversations(surface, scope_type, scope_id);
CREATE INDEX IF NOT EXISTS idx_conversations_workspace_id ON conversations(workspace_id);

ALTER TABLE conversation_messages ADD COLUMN IF NOT EXISTS surface VARCHAR(50) NOT NULL DEFAULT 'workflow_copilot';
ALTER TABLE conversation_messages ADD COLUMN IF NOT EXISTS scope_type VARCHAR(32) NOT NULL DEFAULT 'workflow';
ALTER TABLE conversation_messages ADD COLUMN IF NOT EXISTS scope_id VARCHAR(128) NOT NULL DEFAULT '';
ALTER TABLE conversation_messages ALTER COLUMN id TYPE VARCHAR(80);
ALTER TABLE conversation_messages ALTER COLUMN conversation_id TYPE VARCHAR(80);
ALTER TABLE conversation_messages ALTER COLUMN workflow_id DROP NOT NULL;
ALTER TABLE conversation_messages ALTER COLUMN workflow_id TYPE VARCHAR(128);
UPDATE conversation_messages SET scope_id = workflow_id WHERE scope_id = '' AND workflow_id IS NOT NULL;
CREATE INDEX IF NOT EXISTS idx_conversation_messages_surface_scope ON conversation_messages(surface, scope_type, scope_id);

-- 将旧的单工作区数据幂等绑定到默认工作区。
DO $$
DECLARE
    binding RECORD;
BEGIN
    FOR binding IN
        SELECT * FROM (VALUES
            ('workflows', 'tenant_id'),
            ('workflow_runs', 'tenant_id'),
            ('model_configs', 'workspace_id'),
            ('knowledge_bases', 'workspace_id'),
            ('knowledge_documents', 'workspace_id'),
            ('document_segments', 'workspace_id'),
            ('knowledge_process_rules', 'workspace_id'),
            ('knowledge_queries', 'workspace_id'),
            ('workspace_files', 'workspace_id'),
            ('workspace_skills', 'workspace_id'),
            ('workspace_mcp_servers', 'workspace_id'),
            ('workspace_mcp_tools', 'workspace_id'),
            ('conversations', 'workspace_id')
        ) AS bindings(table_name, column_name)
    LOOP
        IF EXISTS (
            SELECT 1
            FROM information_schema.columns
            WHERE table_schema = 'public'
              AND table_name = binding.table_name
              AND column_name = binding.column_name
        ) THEN
            EXECUTE format(
                'UPDATE %I SET %I = %L WHERE %I IS NULL OR %I = %L',
                binding.table_name,
                binding.column_name,
                'default',
                binding.column_name,
                binding.column_name,
                ''
            );
        END IF;
    END LOOP;
END $$;

-- ------------------------------------------
-- 完成
-- ------------------------------------------
DO $$
BEGIN
    RAISE NOTICE 'Qianzhi database initialized successfully';
END $$;
