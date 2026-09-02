-- =============================================
-- Qianzhi (千智) 数据库初始化脚本 v2
-- 用法:
-- 1. 在 Docker 容器中执行:
--    docker exec -i qianzhi-db psql -U postgres -d qianzhi -f /docker-entrypoint-initdb.d/legacy_init.sql
-- 2. 或在本地直接执行:
--    psql -h localhost -p 15432 -U postgres -d qianzhi -f docker/volumes/db/legacy_init.sql
--
-- 特性:
-- - 全部使用 CREATE TABLE IF NOT EXISTS / ADD COLUMN IF NOT EXISTS
-- - 可安全重复执行，不会报错也不会覆盖已有数据
-- - 覆盖全部 52 张表
-- =============================================

-- 统一数据库默认时区为北京时间。
SET TIME ZONE 'Asia/Shanghai';
ALTER DATABASE qianzhi SET timezone TO 'Asia/Shanghai';
ALTER ROLE postgres SET timezone TO 'Asia/Shanghai';

-- 向量扩展（pgvector）
CREATE EXTENSION IF NOT EXISTS vector;

-- =============================================
-- 1. 用户、工作区与认证
-- =============================================

CREATE TABLE IF NOT EXISTS users (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    email           VARCHAR(255) NOT NULL UNIQUE,
    name            VARCHAR(120) NOT NULL,
    avatar          TEXT,
    password_hash   TEXT         NOT NULL,
    is_active       BOOLEAN      NOT NULL DEFAULT true,
    is_superuser    BOOLEAN      NOT NULL DEFAULT false,
    last_login_at   TIMESTAMPTZ,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
ALTER TABLE users ADD COLUMN IF NOT EXISTS avatar TEXT;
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
    ip_address           VARCHAR(64) NOT NULL DEFAULT '',
    user_agent           VARCHAR(512) NOT NULL DEFAULT '',
    revoked_at           TIMESTAMPTZ,
    created_at           TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
ALTER TABLE auth_sessions ADD COLUMN IF NOT EXISTS ip_address VARCHAR(64) NOT NULL DEFAULT '';
ALTER TABLE auth_sessions ADD COLUMN IF NOT EXISTS user_agent VARCHAR(512) NOT NULL DEFAULT '';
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

CREATE TABLE IF NOT EXISTS audit_logs (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id    VARCHAR(36) REFERENCES workspaces(id) ON DELETE SET NULL,
    actor_id        VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL,
    action          VARCHAR(80) NOT NULL,
    resource_type   VARCHAR(80) NOT NULL,
    resource_id     VARCHAR(80),
    metadata        JSONB       NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_audit_logs_workspace_id ON audit_logs(workspace_id);
CREATE INDEX IF NOT EXISTS ix_audit_logs_actor_id ON audit_logs(actor_id);
CREATE INDEX IF NOT EXISTS ix_audit_logs_action ON audit_logs(action);
CREATE INDEX IF NOT EXISTS ix_audit_logs_resource_type ON audit_logs(resource_type);
CREATE INDEX IF NOT EXISTS ix_audit_logs_resource_id ON audit_logs(resource_id);
CREATE INDEX IF NOT EXISTS ix_audit_logs_created_at ON audit_logs(created_at);

INSERT INTO workspaces (id, name, slug)
VALUES ('default', '默认工作区', 'default')
ON CONFLICT (id) DO NOTHING;

-- =============================================
-- 2. 模型配置表
-- =============================================

CREATE TABLE IF NOT EXISTS model_configs (
    id              VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    provider_id     VARCHAR(64)  NOT NULL DEFAULT 'mock',
    model_type      VARCHAR(50)  NOT NULL DEFAULT 'llm',
    name            VARCHAR(200) NOT NULL DEFAULT '',
    base_url        VARCHAR(500) NOT NULL DEFAULT 'local://mock',
    is_full_url     BOOLEAN      NOT NULL DEFAULT false,
    model           VARCHAR(255) NOT NULL DEFAULT 'mock-deepseek-chat',
    api_key         VARCHAR(2048) NOT NULL DEFAULT '',
    temperature     FLOAT        NOT NULL DEFAULT 0.7,
    max_tokens      INTEGER      NOT NULL DEFAULT 12000,
    context_window  INTEGER      NOT NULL DEFAULT 128000,
    thinking_mode   BOOLEAN      NOT NULL DEFAULT false,
    multimodal_enabled BOOLEAN   NOT NULL DEFAULT false,
    is_default      BOOLEAN      NOT NULL DEFAULT false,
    enabled         BOOLEAN      NOT NULL DEFAULT true,
    workspace_id    VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
ALTER TABLE model_configs ADD COLUMN IF NOT EXISTS context_window INTEGER NOT NULL DEFAULT 128000;
ALTER TABLE model_configs ADD COLUMN IF NOT EXISTS thinking_mode BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE model_configs ADD COLUMN IF NOT EXISTS multimodal_enabled BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE model_configs ALTER COLUMN max_tokens SET DEFAULT 12000;
CREATE INDEX IF NOT EXISTS idx_model_configs_type_default ON model_configs(model_type, is_default, enabled);
CREATE INDEX IF NOT EXISTS idx_model_configs_provider_model ON model_configs(provider_id, model, model_type);
CREATE INDEX IF NOT EXISTS ix_model_configs_workspace_id ON model_configs(workspace_id);

CREATE TABLE IF NOT EXISTS model_provider_configs (
    id                  VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id        VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    provider_id         VARCHAR(64) NOT NULL,
    name                VARCHAR(100) NOT NULL,
    description         VARCHAR(500) NOT NULL DEFAULT '',
    short_label         VARCHAR(12) NOT NULL DEFAULT 'AI',
    vendor              VARCHAR(100) NOT NULL DEFAULT 'openai-compatible',
    supported_types      JSON NOT NULL DEFAULT '["llm","text-embedding","rerank"]'::jsonb,
    credential_base_url VARCHAR(500) NOT NULL DEFAULT '',
    credential_full_url BOOLEAN NOT NULL DEFAULT false,
    credential_api_key  VARCHAR(2048) NOT NULL DEFAULT '',
    docs_url            VARCHAR(500) NOT NULL DEFAULT '',
    created_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_model_provider_configs_workspace_provider UNIQUE (workspace_id, provider_id)
);
CREATE INDEX IF NOT EXISTS ix_model_provider_configs_workspace_id ON model_provider_configs(workspace_id);
CREATE INDEX IF NOT EXISTS ix_model_provider_configs_provider_id ON model_provider_configs(provider_id);

-- =============================================
-- 3. 工作流系列
-- =============================================

CREATE TABLE IF NOT EXISTS workflows (
    id              VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    name            VARCHAR(200) NOT NULL,
    description     TEXT         NOT NULL DEFAULT '',
    prompt          TEXT         NOT NULL DEFAULT '',
    nodes            JSONB        NOT NULL DEFAULT '[]'::jsonb,
    edges            JSONB        NOT NULL DEFAULT '[]'::jsonb,
    settings         JSONB        NOT NULL DEFAULT '{"manualReviewRequired": true}'::jsonb,
    tenant_id       VARCHAR(100),
    pinned_at       TIMESTAMPTZ,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
ALTER TABLE workflows ADD COLUMN IF NOT EXISTS settings JSONB NOT NULL DEFAULT '{"manualReviewRequired": true}'::jsonb;
ALTER TABLE workflows ADD COLUMN IF NOT EXISTS pinned_at TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS ix_workflows_pinned_at ON workflows(pinned_at);

CREATE TABLE IF NOT EXISTS workflow_nodes (
    id              VARCHAR(64)   NOT NULL,
    workflow_id     VARCHAR(64)  NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    node_type       VARCHAR(50)  NOT NULL,
    title           VARCHAR(200) NOT NULL,
    description     TEXT         NOT NULL DEFAULT '',
    config          JSONB        NOT NULL DEFAULT '{}'::jsonb,
    position_x      FLOAT        NOT NULL DEFAULT 0,
    position_y      FLOAT        NOT NULL DEFAULT 0,
    enabled         BOOLEAN      NOT NULL DEFAULT true,
    outputs         JSONB        NOT NULL DEFAULT '{}'::jsonb,
    data            JSONB        NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    PRIMARY KEY (workflow_id, id)
);
CREATE INDEX IF NOT EXISTS idx_workflow_nodes_workflow_id ON workflow_nodes(workflow_id);

CREATE TABLE IF NOT EXISTS workflow_edges (
    id              VARCHAR(128) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workflow_id     VARCHAR(64)  NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    source_node_id  VARCHAR(64)  NOT NULL,
    target_node_id  VARCHAR(64)  NOT NULL,
    source_handle   VARCHAR(100),
    target_handle   VARCHAR(100),
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_workflow_edges_workflow_id ON workflow_edges(workflow_id);

CREATE TABLE IF NOT EXISTS workflow_tools (
    id                  VARCHAR(64) PRIMARY KEY,
    workspace_id        VARCHAR(36)  NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    source_workflow_id  VARCHAR(64)  NOT NULL REFERENCES workflows(id) ON DELETE RESTRICT,
    tool_key            VARCHAR(64)  NOT NULL,
    display_name        VARCHAR(200) NOT NULL,
    description         TEXT         NOT NULL DEFAULT '',
    enabled             BOOLEAN      NOT NULL DEFAULT true,
    tool_enabled        BOOLEAN      NOT NULL DEFAULT true,
    assistant_enabled   BOOLEAN      NOT NULL DEFAULT false,
    api_enabled         BOOLEAN      NOT NULL DEFAULT false,
    assistant_welcome_message TEXT    NOT NULL DEFAULT '',
    active_revision_id  VARCHAR(64),
    created_by          VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL,
    updated_by          VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL,
    created_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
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
    published_by          VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL,
    published_at          TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_workflow_tool_revision_version UNIQUE (workflow_tool_id, version)
);
CREATE INDEX IF NOT EXISTS ix_workflow_tool_revisions_workflow_tool_id ON workflow_tool_revisions(workflow_tool_id);

CREATE TABLE IF NOT EXISTS workflow_tool_api_keys (
    id              VARCHAR(64) PRIMARY KEY,
    workspace_id    VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    workflow_tool_id VARCHAR(64) NOT NULL REFERENCES workflow_tools(id) ON DELETE CASCADE,
    name            VARCHAR(100) NOT NULL,
    key_prefix      VARCHAR(20) NOT NULL,
    key_hash        VARCHAR(64) NOT NULL UNIQUE,
    enabled         BOOLEAN NOT NULL DEFAULT TRUE,
    created_by      VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL,
    last_used_at    TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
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
    trace_spans     JSONB         NOT NULL DEFAULT '[]'::jsonb,
    trace_summary   JSONB         NOT NULL DEFAULT '{}'::jsonb,
    model           VARCHAR(100)  NOT NULL DEFAULT '',
    tokens          INTEGER       NOT NULL DEFAULT 0,
    duration_ms     INTEGER       NOT NULL DEFAULT 0,
    tenant_id       VARCHAR(100),
    actor_user_id   VARCHAR(100),
    approval_id     VARCHAR(96) UNIQUE,
    approval_status VARCHAR(24),
    approval_key    VARCHAR(128),
    approval_expires_at TIMESTAMPTZ,
    checkpoint      JSONB         NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS workflow_hash VARCHAR(64);
ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS target_node_id VARCHAR(128);
ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS invocation_source VARCHAR(32) NOT NULL DEFAULT 'platform';
ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS actor_user_id VARCHAR(100);
ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS approval_id VARCHAR(96) UNIQUE;
ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS approval_status VARCHAR(24);
ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS approval_key VARCHAR(128);
ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS approval_expires_at TIMESTAMPTZ;
ALTER TABLE workflow_runs ADD COLUMN IF NOT EXISTS checkpoint JSONB NOT NULL DEFAULT '{}'::jsonb;
CREATE INDEX IF NOT EXISTS idx_workflow_runs_workflow_id ON workflow_runs(workflow_id);
CREATE INDEX IF NOT EXISTS idx_workflow_runs_created_at ON workflow_runs(created_at DESC);
CREATE INDEX IF NOT EXISTS ix_workflow_runs_workflow_hash ON workflow_runs(workflow_hash);
CREATE INDEX IF NOT EXISTS ix_workflow_runs_target_node_id ON workflow_runs(target_node_id);
CREATE INDEX IF NOT EXISTS ix_workflow_runs_invocation_source ON workflow_runs(invocation_source);
CREATE INDEX IF NOT EXISTS ix_workflow_runs_actor_user_id ON workflow_runs(actor_user_id);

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

CREATE TABLE IF NOT EXISTS workflow_schedules (
    id              VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id    VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    workflow_id     VARCHAR(64) NOT NULL REFERENCES workflows(id) ON DELETE CASCADE,
    source_node_id  VARCHAR(64),
    name            VARCHAR(120) NOT NULL,
    enabled         BOOLEAN NOT NULL DEFAULT true,
    schedule_type   VARCHAR(16) NOT NULL,
    interval_minutes INTEGER,
    time_of_day     VARCHAR(5),
    weekdays        JSONB NOT NULL DEFAULT '[]'::jsonb,
    timezone        VARCHAR(64) NOT NULL DEFAULT 'Asia/Shanghai',
    inputs          JSONB NOT NULL DEFAULT '{}'::jsonb,
    next_run_at     TIMESTAMPTZ,
    last_run_at     TIMESTAMPTZ,
    last_run_id     VARCHAR(64),
    last_status     VARCHAR(20),
    last_error      TEXT NOT NULL DEFAULT '',
    recent_runs     JSONB NOT NULL DEFAULT '[]'::jsonb,
    created_by      VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_workflow_schedules_workflow_source_node UNIQUE (workflow_id, source_node_id)
);
CREATE INDEX IF NOT EXISTS ix_workflow_schedules_workspace_id ON workflow_schedules(workspace_id);
CREATE INDEX IF NOT EXISTS ix_workflow_schedules_workflow_id ON workflow_schedules(workflow_id);
CREATE INDEX IF NOT EXISTS ix_workflow_schedules_source_node_id ON workflow_schedules(source_node_id);
CREATE INDEX IF NOT EXISTS ix_workflow_schedules_enabled ON workflow_schedules(enabled);
CREATE INDEX IF NOT EXISTS ix_workflow_schedules_next_run_at ON workflow_schedules(next_run_at);

-- =============================================
-- 4. 对话系列
-- =============================================

CREATE TABLE IF NOT EXISTS conversations (
    id              VARCHAR(80) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    surface         VARCHAR(50)   NOT NULL DEFAULT 'workflow_copilot',
    scope_type      VARCHAR(32)   NOT NULL DEFAULT 'workflow',
    scope_id        VARCHAR(128)  NOT NULL DEFAULT '',
    workflow_id     VARCHAR(128),
    workspace_id    VARCHAR(36)   NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id         VARCHAR(100),
    key             VARCHAR(100)  NOT NULL DEFAULT 'default',
    title           VARCHAR(200)  NOT NULL DEFAULT '新对话',
    summary         TEXT          NOT NULL DEFAULT '',
    memory          JSONB         NOT NULL DEFAULT '{}'::jsonb,
    pinned_at       TIMESTAMPTZ,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_conversations_workspace_scope_key UNIQUE (workspace_id, surface, scope_type, scope_id, key)
);
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS surface VARCHAR(50) NOT NULL DEFAULT 'workflow_copilot';
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS scope_type VARCHAR(32) NOT NULL DEFAULT 'workflow';
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS scope_id VARCHAR(128) NOT NULL DEFAULT '';
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS workspace_id VARCHAR(36);
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS user_id VARCHAR(100);
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS pinned_at TIMESTAMPTZ;
ALTER TABLE conversations ALTER COLUMN id TYPE VARCHAR(80);
ALTER TABLE conversations ALTER COLUMN workflow_id DROP NOT NULL;
ALTER TABLE conversations ALTER COLUMN workflow_id TYPE VARCHAR(128);
CREATE INDEX IF NOT EXISTS idx_conversations_workflow_id ON conversations(workflow_id);
CREATE INDEX IF NOT EXISTS idx_conversations_workspace_id ON conversations(workspace_id);
CREATE INDEX IF NOT EXISTS idx_conversations_surface_scope ON conversations(surface, scope_type, scope_id);
CREATE INDEX IF NOT EXISTS ix_conversations_pinned_at ON conversations(pinned_at);

CREATE TABLE IF NOT EXISTS conversation_messages (
    id              VARCHAR(80) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    conversation_id VARCHAR(80)   NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    surface         VARCHAR(50)   NOT NULL DEFAULT 'workflow_copilot',
    scope_type      VARCHAR(32)   NOT NULL DEFAULT 'workflow',
    scope_id        VARCHAR(128)  NOT NULL DEFAULT '',
    workflow_id     VARCHAR(128),
    role            VARCHAR(20)   NOT NULL,
    content         TEXT          NOT NULL DEFAULT '',
    tool_calls      JSONB         NOT NULL DEFAULT '[]'::jsonb,
    workflow_diff   JSONB         NOT NULL DEFAULT '{}'::jsonb,
    metadata        JSONB         NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
ALTER TABLE conversation_messages ADD COLUMN IF NOT EXISTS surface VARCHAR(50) NOT NULL DEFAULT 'workflow_copilot';
ALTER TABLE conversation_messages ADD COLUMN IF NOT EXISTS scope_type VARCHAR(32) NOT NULL DEFAULT 'workflow';
ALTER TABLE conversation_messages ADD COLUMN IF NOT EXISTS scope_id VARCHAR(128) NOT NULL DEFAULT '';
ALTER TABLE conversation_messages ALTER COLUMN id TYPE VARCHAR(80);
ALTER TABLE conversation_messages ALTER COLUMN conversation_id TYPE VARCHAR(80);
ALTER TABLE conversation_messages ALTER COLUMN workflow_id DROP NOT NULL;
ALTER TABLE conversation_messages ALTER COLUMN workflow_id TYPE VARCHAR(128);
CREATE INDEX IF NOT EXISTS idx_conversation_messages_conversation_id ON conversation_messages(conversation_id);
CREATE INDEX IF NOT EXISTS idx_conversation_messages_workflow_id ON conversation_messages(workflow_id);
CREATE INDEX IF NOT EXISTS idx_conversation_messages_surface_scope ON conversation_messages(surface, scope_type, scope_id);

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

-- =============================================
-- 5. 知识库系列
-- =============================================

CREATE TABLE IF NOT EXISTS knowledge_bases (
    id                  VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id        VARCHAR(64)   NOT NULL,
    name                VARCHAR(200)  NOT NULL,
    description         TEXT          NOT NULL DEFAULT '',
    embedding_model     VARCHAR(100)  NOT NULL DEFAULT '',
    embedding_provider  VARCHAR(100)  NOT NULL DEFAULT '',
    embedding_dimension INT,
    parser_id           VARCHAR(32)   NOT NULL DEFAULT 'paddle_ocr',
    retrieval_config    JSONB         NOT NULL DEFAULT '{}'::jsonb,
    graph_extraction_config JSONB      NOT NULL DEFAULT '{}'::jsonb,
    indexing_technique  VARCHAR(20)   NOT NULL DEFAULT 'high_quality',
    enabled             BOOLEAN       NOT NULL DEFAULT true,
    created_by          VARCHAR(64),
    resource_scope      VARCHAR(16)   NOT NULL DEFAULT 'team',
    created_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
ALTER TABLE knowledge_bases ADD COLUMN IF NOT EXISTS parser_id VARCHAR(32) NOT NULL DEFAULT 'paddle_ocr';
ALTER TABLE knowledge_bases ADD COLUMN IF NOT EXISTS graph_extraction_config JSONB NOT NULL DEFAULT '{}'::jsonb;
ALTER TABLE knowledge_bases ADD COLUMN IF NOT EXISTS created_by VARCHAR(64);
ALTER TABLE knowledge_bases ADD COLUMN IF NOT EXISTS resource_scope VARCHAR(16) NOT NULL DEFAULT 'team';
CREATE INDEX IF NOT EXISTS idx_knowledge_bases_workspace_id ON knowledge_bases(workspace_id);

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
    graph_extraction_config JSONB      NOT NULL DEFAULT '{}'::jsonb,
    enabled             BOOLEAN       NOT NULL DEFAULT true,
    created_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
ALTER TABLE knowledge_documents ADD COLUMN IF NOT EXISTS graph_extraction_config JSONB NOT NULL DEFAULT '{}'::jsonb;
CREATE INDEX IF NOT EXISTS idx_knowledge_documents_knowledge_base_id ON knowledge_documents(knowledge_base_id);
CREATE INDEX IF NOT EXISTS idx_knowledge_documents_workspace_id ON knowledge_documents(workspace_id);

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
ALTER TABLE document_segments ADD COLUMN IF NOT EXISTS content_type VARCHAR(32) NOT NULL DEFAULT 'text';
ALTER TABLE document_segments ADD COLUMN IF NOT EXISTS block_type VARCHAR(16) NOT NULL DEFAULT 'chunk';
ALTER TABLE document_segments ADD COLUMN IF NOT EXISTS parent_id VARCHAR(64) NOT NULL DEFAULT '';
ALTER TABLE document_segments ADD COLUMN IF NOT EXISTS start_position INTEGER NOT NULL DEFAULT 0;
CREATE INDEX IF NOT EXISTS idx_segments_knowledge ON document_segments(knowledge_base_id, enabled);
CREATE INDEX IF NOT EXISTS idx_segments_document ON document_segments(document_id);
CREATE INDEX IF NOT EXISTS idx_segments_workspace ON document_segments(workspace_id);
CREATE INDEX IF NOT EXISTS idx_segments_parent ON document_segments(document_id, parent_id);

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
ALTER TABLE knowledge_queries ADD COLUMN IF NOT EXISTS hit_results JSONB DEFAULT '[]'::jsonb;
ALTER TABLE knowledge_queries ADD COLUMN IF NOT EXISTS retrieval_config JSONB DEFAULT '{}'::jsonb;
CREATE INDEX IF NOT EXISTS idx_knowledge_queries_knowledge_base_id ON knowledge_queries(knowledge_base_id);
CREATE INDEX IF NOT EXISTS idx_knowledge_queries_workspace_id ON knowledge_queries(workspace_id);
CREATE INDEX IF NOT EXISTS idx_knowledge_queries_created_at ON knowledge_queries(created_at DESC);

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

CREATE TABLE IF NOT EXISTS embedding_caches (
    model_name          VARCHAR(255)  NOT NULL,
    hash                VARCHAR(32)   NOT NULL,
    provider_name       VARCHAR(255)  NOT NULL,
    embedding           BYTEA,
    created_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    PRIMARY KEY (model_name, hash, provider_name)
);

-- =============================================
-- 6. 知识图谱系列
-- =============================================

CREATE TABLE IF NOT EXISTS graph_entities (
    id              VARCHAR(64) PRIMARY KEY,
    workspace_id    VARCHAR(64) NOT NULL,
    knowledge_base_id VARCHAR(64) NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    canonical_name  VARCHAR(300) NOT NULL,
    entity_type      VARCHAR(80) NOT NULL DEFAULT 'unknown',
    description      TEXT        NOT NULL DEFAULT '',
    metadata_json    JSONB       NOT NULL DEFAULT '{}'::jsonb,
    mention_count    INTEGER     NOT NULL DEFAULT 0,
    enabled          BOOLEAN     NOT NULL DEFAULT true,
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_graph_entity_natural_key UNIQUE (workspace_id, knowledge_base_id, canonical_name, entity_type)
);
CREATE INDEX IF NOT EXISTS idx_graph_entities_scope ON graph_entities(workspace_id, knowledge_base_id, enabled);

CREATE TABLE IF NOT EXISTS graph_relations (
    id              VARCHAR(64) PRIMARY KEY,
    workspace_id    VARCHAR(64) NOT NULL,
    knowledge_base_id VARCHAR(64) NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    relation_key     VARCHAR(64) NOT NULL,
    subject_entity_id VARCHAR(64) NOT NULL REFERENCES graph_entities(id) ON DELETE CASCADE,
    predicate        VARCHAR(160) NOT NULL,
    object_entity_id VARCHAR(64) NOT NULL REFERENCES graph_entities(id) ON DELETE CASCADE,
    confidence       FLOAT       NOT NULL DEFAULT 1.0,
    metadata_json    JSONB       NOT NULL DEFAULT '{}'::jsonb,
    enabled          BOOLEAN     NOT NULL DEFAULT true,
    created_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_graph_relation_key UNIQUE (workspace_id, knowledge_base_id, relation_key)
);
CREATE INDEX IF NOT EXISTS idx_graph_relations_scope ON graph_relations(workspace_id, knowledge_base_id);
CREATE INDEX IF NOT EXISTS ix_graph_relations_subject ON graph_relations(subject_entity_id);
CREATE INDEX IF NOT EXISTS ix_graph_relations_object ON graph_relations(object_entity_id);

CREATE TABLE IF NOT EXISTS graph_build_runs (
    id              VARCHAR(64) PRIMARY KEY,
    workspace_id    VARCHAR(64) NOT NULL,
    knowledge_base_id VARCHAR(64) NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    extractor_version VARCHAR(100) NOT NULL DEFAULT 'p0-explicit-v1',
    status          VARCHAR(20) NOT NULL DEFAULT 'running',
    source_document_ids JSONB NOT NULL DEFAULT '[]'::jsonb,
    stats           JSONB       NOT NULL DEFAULT '{}'::jsonb,
    error_message   TEXT        NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS idx_graph_build_runs_scope ON graph_build_runs(workspace_id, knowledge_base_id, created_at);

CREATE TABLE IF NOT EXISTS graph_document_versions (
    id              VARCHAR(64) PRIMARY KEY,
    workspace_id    VARCHAR(64) NOT NULL,
    knowledge_base_id VARCHAR(64) NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    document_id     VARCHAR(64) NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
    build_run_id    VARCHAR(64) NOT NULL REFERENCES graph_build_runs(id) ON DELETE RESTRICT,
    previous_version_id VARCHAR(64) REFERENCES graph_document_versions(id) ON DELETE SET NULL,
    version_number  INTEGER NOT NULL,
    status          VARCHAR(20) NOT NULL DEFAULT 'active',
    fact_count      INTEGER NOT NULL DEFAULT 0,
    activated_at    TIMESTAMPTZ,
    superseded_at   TIMESTAMPTZ,
    rolled_back_at  TIMESTAMPTZ,
    metadata_json   JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_graph_document_version_number UNIQUE (workspace_id, knowledge_base_id, document_id, version_number)
);
CREATE INDEX IF NOT EXISTS idx_graph_document_versions_scope ON graph_document_versions(workspace_id, knowledge_base_id);
CREATE INDEX IF NOT EXISTS ix_graph_document_versions_build_run ON graph_document_versions(build_run_id);
CREATE INDEX IF NOT EXISTS ix_graph_document_versions_previous ON graph_document_versions(previous_version_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_graph_document_version_active
    ON graph_document_versions(workspace_id, knowledge_base_id, document_id)
    WHERE status = 'active';

CREATE TABLE IF NOT EXISTS graph_facts (
    id              VARCHAR(64) PRIMARY KEY,
    workspace_id    VARCHAR(64) NOT NULL,
    knowledge_base_id VARCHAR(64) NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    relation_id     VARCHAR(64) NOT NULL REFERENCES graph_relations(id) ON DELETE CASCADE,
    document_version_id VARCHAR(64) REFERENCES graph_document_versions(id) ON DELETE CASCADE,
    build_run_id    VARCHAR(64) REFERENCES graph_build_runs(id) ON DELETE SET NULL,
    fact_key        VARCHAR(64) NOT NULL,
    source_document_id VARCHAR(64) NOT NULL,
    source_segment_id VARCHAR(64) NOT NULL,
    evidence_text   TEXT NOT NULL,
    valid_from      TIMESTAMPTZ,
    valid_to        TIMESTAMPTZ,
    metadata_json   JSONB NOT NULL DEFAULT '{}'::jsonb,
    enabled         BOOLEAN NOT NULL DEFAULT true,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_graph_fact_key UNIQUE (workspace_id, knowledge_base_id, fact_key)
);
CREATE INDEX IF NOT EXISTS idx_graph_facts_scope ON graph_facts(workspace_id, knowledge_base_id);
CREATE INDEX IF NOT EXISTS ix_graph_facts_relation ON graph_facts(relation_id);
CREATE INDEX IF NOT EXISTS ix_graph_facts_document_version ON graph_facts(document_version_id);
CREATE INDEX IF NOT EXISTS ix_graph_facts_build_run ON graph_facts(build_run_id);

CREATE TABLE IF NOT EXISTS graph_extraction_candidates (
    id              VARCHAR(64) PRIMARY KEY,
    workspace_id    VARCHAR(64) NOT NULL,
    knowledge_base_id VARCHAR(64) NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    build_run_id    VARCHAR(64) REFERENCES graph_build_runs(id) ON DELETE SET NULL,
    candidate_key   VARCHAR(64) NOT NULL,
    source_document_id VARCHAR(64) NOT NULL,
    source_segment_id VARCHAR(64) NOT NULL,
    subject         VARCHAR(300) NOT NULL,
    predicate       VARCHAR(160) NOT NULL,
    object          VARCHAR(300) NOT NULL,
    subject_type    VARCHAR(80) NOT NULL DEFAULT 'unknown',
    object_type     VARCHAR(80) NOT NULL DEFAULT 'unknown',
    evidence_text   TEXT NOT NULL,
    confidence      FLOAT NOT NULL DEFAULT 0.0,
    status          VARCHAR(20) NOT NULL DEFAULT 'pending',
    extractor_version VARCHAR(100) NOT NULL DEFAULT 'llm-candidate-v1',
    raw_payload     JSONB NOT NULL DEFAULT '{}'::jsonb,
    review_metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    reviewed_by     VARCHAR(64),
    reviewed_at     TIMESTAMPTZ,
    accepted_fact_id VARCHAR(64) REFERENCES graph_facts(id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_graph_extraction_candidate_run_key UNIQUE (workspace_id, knowledge_base_id, build_run_id, candidate_key)
);
CREATE INDEX IF NOT EXISTS idx_graph_extraction_candidates_scope ON graph_extraction_candidates(workspace_id, knowledge_base_id);
CREATE INDEX IF NOT EXISTS ix_graph_extraction_candidates_source ON graph_extraction_candidates(source_document_id, source_segment_id);

-- =============================================
-- 7. 动态工具与工作区 Skill/MCP
-- =============================================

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
    package_object_key VARCHAR(1200) NOT NULL DEFAULT '',
    package_filename VARCHAR(255) NOT NULL DEFAULT '',
    package_size    BIGINT        NOT NULL DEFAULT 0,
    package_mime_type VARCHAR(100) NOT NULL DEFAULT 'application/zip',
    trust_status    VARCHAR(32)   NOT NULL DEFAULT 'unverified',
    verified_at     TIMESTAMPTZ,
    verified_by     VARCHAR(36),
    enabled         BOOLEAN       NOT NULL DEFAULT true,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_workspace_skills_workspace_name UNIQUE (workspace_id, name)
);
ALTER TABLE workspace_skills ADD COLUMN IF NOT EXISTS package_object_key VARCHAR(1200) NOT NULL DEFAULT '';
ALTER TABLE workspace_skills ADD COLUMN IF NOT EXISTS package_filename VARCHAR(255) NOT NULL DEFAULT '';
ALTER TABLE workspace_skills ADD COLUMN IF NOT EXISTS package_size BIGINT NOT NULL DEFAULT 0;
ALTER TABLE workspace_skills ADD COLUMN IF NOT EXISTS package_mime_type VARCHAR(100) NOT NULL DEFAULT 'application/zip';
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

-- =============================================
-- 8. 工作区文件与数据表
-- =============================================

CREATE TABLE IF NOT EXISTS workspace_files (
    id              VARCHAR(64)  PRIMARY KEY DEFAULT ('file_' || substr(md5(random()::text), 1, 12)),
    workspace_id    VARCHAR(64)  NOT NULL,
    name            VARCHAR(500) NOT NULL,
    key             VARCHAR(1000) NOT NULL,
    mime_type       VARCHAR(200) NOT NULL DEFAULT '',
    size            BIGINT       NOT NULL DEFAULT 0,
    folder_id       VARCHAR(64),
    context         VARCHAR(50)  NOT NULL DEFAULT 'workspace',
    md5             VARCHAR(32),
    metadata        JSONB        NOT NULL DEFAULT '{}'::jsonb,
    created_by      VARCHAR(64),
    resource_scope  VARCHAR(16)  NOT NULL DEFAULT 'team',
    deleted_at      TIMESTAMPTZ,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);
ALTER TABLE workspace_files ADD COLUMN IF NOT EXISTS resource_scope VARCHAR(16) NOT NULL DEFAULT 'team';
CREATE INDEX IF NOT EXISTS idx_workspace_files_workspace ON workspace_files(workspace_id);
CREATE INDEX IF NOT EXISTS idx_workspace_files_folder ON workspace_files(folder_id);
CREATE INDEX IF NOT EXISTS idx_workspace_files_ws_deleted ON workspace_files(workspace_id, deleted_at);

CREATE TABLE IF NOT EXISTS data_tables (
    id              VARCHAR(64) PRIMARY KEY,
    workspace_id    VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    name            VARCHAR(120) NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    schema          JSONB NOT NULL DEFAULT '{"columns": []}'::jsonb,
    metadata        JSONB NOT NULL DEFAULT '{}'::jsonb,
    row_count       INTEGER NOT NULL DEFAULT 0,
    max_rows        INTEGER NOT NULL DEFAULT 100000,
    created_by      VARCHAR(64),
    resource_scope  VARCHAR(16) NOT NULL DEFAULT 'team',
    archived_at     TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
ALTER TABLE data_tables ADD COLUMN IF NOT EXISTS resource_scope VARCHAR(16) NOT NULL DEFAULT 'team';
CREATE INDEX IF NOT EXISTS ix_data_tables_workspace_archived ON data_tables(workspace_id, archived_at);

CREATE TABLE IF NOT EXISTS data_table_rows (
    id              VARCHAR(64) PRIMARY KEY,
    table_id        VARCHAR(64) NOT NULL REFERENCES data_tables(id) ON DELETE CASCADE,
    workspace_id    VARCHAR(36) NOT NULL,
    data            JSONB NOT NULL DEFAULT '{}'::jsonb,
    position        INTEGER NOT NULL DEFAULT 0,
    order_key       VARCHAR(64) NOT NULL DEFAULT '',
    is_draft        BOOLEAN NOT NULL DEFAULT FALSE,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
ALTER TABLE data_table_rows ADD COLUMN IF NOT EXISTS is_draft BOOLEAN NOT NULL DEFAULT FALSE;
CREATE INDEX IF NOT EXISTS ix_data_table_rows_workspace_table ON data_table_rows(workspace_id, table_id);
CREATE INDEX IF NOT EXISTS ix_data_table_rows_table_position ON data_table_rows(table_id, position);

-- =============================================
-- 9. 工作区 Agent 系列
-- =============================================

CREATE TABLE IF NOT EXISTS workspace_agents (
    id              VARCHAR(64) PRIMARY KEY,
    workspace_id    VARCHAR(64) NOT NULL,
    name            VARCHAR(128) NOT NULL,
    description     VARCHAR(1000) NOT NULL DEFAULT '',
    category        VARCHAR(64) NOT NULL DEFAULT '通用',
    status          VARCHAR(32) NOT NULL DEFAULT 'draft',
    schema_version  VARCHAR(16) NOT NULL DEFAULT '1',
    revision        INTEGER NOT NULL DEFAULT 1,
    draft_spec       JSONB NOT NULL DEFAULT '{}'::jsonb,
    published_snapshot JSONB NOT NULL DEFAULT '{}'::jsonb,
    created_by      VARCHAR(64),
    published_by    VARCHAR(64),
    disabled_reason TEXT NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_workspace_agents_workspace_name UNIQUE (workspace_id, name)
);
CREATE INDEX IF NOT EXISTS ix_workspace_agents_workspace_id ON workspace_agents(workspace_id);
CREATE INDEX IF NOT EXISTS ix_workspace_agents_name ON workspace_agents(name);
CREATE INDEX IF NOT EXISTS ix_workspace_agents_status ON workspace_agents(status);

CREATE TABLE IF NOT EXISTS workspace_agent_revisions (
    id              VARCHAR(64) PRIMARY KEY,
    agent_id        VARCHAR(64) NOT NULL REFERENCES workspace_agents(id) ON DELETE CASCADE,
    workspace_id    VARCHAR(64) NOT NULL,
    revision        INTEGER NOT NULL,
    schema_version  VARCHAR(16) NOT NULL DEFAULT '1',
    snapshot        JSONB NOT NULL DEFAULT '{}'::jsonb,
    published_by    VARCHAR(64),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_workspace_agent_revision UNIQUE (agent_id, revision)
);
CREATE INDEX IF NOT EXISTS ix_workspace_agent_revisions_agent_id ON workspace_agent_revisions(agent_id);
CREATE INDEX IF NOT EXISTS ix_workspace_agent_revisions_workspace_id ON workspace_agent_revisions(workspace_id);

CREATE TABLE IF NOT EXISTS workspace_agent_bindings (
    id              VARCHAR(64) PRIMARY KEY,
    workspace_id    VARCHAR(64) NOT NULL,
    agent_id        VARCHAR(64) NOT NULL REFERENCES workspace_agents(id) ON DELETE CASCADE,
    revision        INTEGER NOT NULL,
    enabled         BOOLEAN NOT NULL DEFAULT true,
    created_by       VARCHAR(64),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_workspace_agent_binding UNIQUE (workspace_id, agent_id)
);
CREATE INDEX IF NOT EXISTS ix_workspace_agent_bindings_workspace_id ON workspace_agent_bindings(workspace_id);
CREATE INDEX IF NOT EXISTS ix_workspace_agent_bindings_agent_id ON workspace_agent_bindings(agent_id);

-- =============================================
-- 10. 集成系列
-- =============================================

CREATE TABLE IF NOT EXISTS integration_installations (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id    VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    plugin_id       VARCHAR(64) NOT NULL,
    version         VARCHAR(32) NOT NULL DEFAULT '1.0.0',
    status          VARCHAR(32) NOT NULL DEFAULT 'configuration_required',
    enabled         BOOLEAN NOT NULL DEFAULT true,
    config          JSON NOT NULL DEFAULT '{}'::jsonb,
    installed_by    VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_integration_installations_workspace_plugin UNIQUE (workspace_id, plugin_id)
);
CREATE INDEX IF NOT EXISTS ix_integration_installations_workspace_status ON integration_installations(workspace_id, status);
CREATE INDEX IF NOT EXISTS ix_integration_installations_plugin_id ON integration_installations(plugin_id);
CREATE INDEX IF NOT EXISTS ix_integration_installations_installed_by ON integration_installations(installed_by);

CREATE TABLE IF NOT EXISTS integration_connections (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id    VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    installation_id VARCHAR(36) NOT NULL REFERENCES integration_installations(id) ON DELETE CASCADE,
    owner_user_id   VARCHAR(36) REFERENCES users(id) ON DELETE CASCADE,
    provider        VARCHAR(32) NOT NULL,
    auth_mode       VARCHAR(32) NOT NULL DEFAULT 'user_oauth',
    display_name    VARCHAR(120) NOT NULL DEFAULT 'Gmail',
    status          VARCHAR(32) NOT NULL DEFAULT 'active',
    granted_scopes  JSON NOT NULL DEFAULT '[]'::jsonb,
    expires_at      TIMESTAMPTZ,
    last_verified_at TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_integration_connections_workspace_provider_owner ON integration_connections(workspace_id, provider, owner_user_id);
CREATE INDEX IF NOT EXISTS ix_integration_connections_installation_id ON integration_connections(installation_id);

CREATE TABLE IF NOT EXISTS integration_credentials (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    connection_id   VARCHAR(36) NOT NULL REFERENCES integration_connections(id) ON DELETE CASCADE,
    secret_payload  VARCHAR(8192) NOT NULL,
    refresh_after   TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_integration_credentials_connection UNIQUE (connection_id)
);
CREATE INDEX IF NOT EXISTS ix_integration_credentials_connection_id ON integration_credentials(connection_id);

CREATE TABLE IF NOT EXISTS integration_oauth_states (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id    VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id         VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    provider        VARCHAR(32) NOT NULL,
    state_hash      VARCHAR(64) NOT NULL,
    code_verifier   VARCHAR(256) NOT NULL,
    oauth_metadata  VARCHAR(4096) NOT NULL DEFAULT '',
    display_name    VARCHAR(120) NOT NULL DEFAULT 'Gmail',
    expires_at      TIMESTAMPTZ NOT NULL,
    used_at         TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE UNIQUE INDEX IF NOT EXISTS ix_integration_oauth_states_state_hash ON integration_oauth_states(state_hash);
CREATE INDEX IF NOT EXISTS ix_integration_oauth_states_provider_expires ON integration_oauth_states(provider, expires_at);
CREATE INDEX IF NOT EXISTS ix_integration_oauth_states_workspace_id ON integration_oauth_states(workspace_id);
CREATE INDEX IF NOT EXISTS ix_integration_oauth_states_user_id ON integration_oauth_states(user_id);

CREATE TABLE IF NOT EXISTS integration_provider_configs (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id    VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    provider        VARCHAR(32) NOT NULL,
    client_id       VARCHAR(512) NOT NULL DEFAULT '',
    client_secret   VARCHAR(2048) NOT NULL DEFAULT '',
    authorization_mode VARCHAR(32) NOT NULL DEFAULT 'workspace_app',
    enabled         BOOLEAN NOT NULL DEFAULT true,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_integration_provider_configs_workspace_provider UNIQUE (workspace_id, provider)
);
CREATE INDEX IF NOT EXISTS ix_integration_provider_configs_workspace_id ON integration_provider_configs(workspace_id);
CREATE INDEX IF NOT EXISTS ix_integration_provider_configs_provider ON integration_provider_configs(provider);

CREATE TABLE IF NOT EXISTS integration_action_bindings (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id    VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    connection_id   VARCHAR(36) NOT NULL REFERENCES integration_connections(id) ON DELETE CASCADE,
    owner_user_id   VARCHAR(36) REFERENCES users(id) ON DELETE CASCADE,
    action_id       VARCHAR(96) NOT NULL,
    enabled         BOOLEAN NOT NULL DEFAULT false,
    exposed         BOOLEAN NOT NULL DEFAULT false,
    approval_mode   VARCHAR(32) NOT NULL DEFAULT 'not_required',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_integration_action_bindings_connection_action UNIQUE (connection_id, action_id)
);
CREATE INDEX IF NOT EXISTS ix_integration_action_bindings_workspace_owner ON integration_action_bindings(workspace_id, owner_user_id);
CREATE INDEX IF NOT EXISTS ix_integration_action_bindings_connection_id ON integration_action_bindings(connection_id);

CREATE TABLE IF NOT EXISTS integration_action_executions (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id    VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    connection_id   VARCHAR(36) NOT NULL REFERENCES integration_connections(id) ON DELETE CASCADE,
    actor_user_id   VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    action_id       VARCHAR(96) NOT NULL,
    idempotency_key_hash VARCHAR(64) NOT NULL,
    request_hash    VARCHAR(64) NOT NULL,
    status          VARCHAR(24) NOT NULL DEFAULT 'in_progress',
    attempt_count   INTEGER NOT NULL DEFAULT 1,
    result_payload  JSON NOT NULL DEFAULT '{}'::jsonb,
    error_code      VARCHAR(64) NOT NULL DEFAULT '',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_integration_action_executions_connection_action_key UNIQUE (connection_id, action_id, idempotency_key_hash)
);
CREATE INDEX IF NOT EXISTS ix_integration_action_executions_workspace_status ON integration_action_executions(workspace_id, status);
CREATE INDEX IF NOT EXISTS ix_integration_action_executions_connection_id ON integration_action_executions(connection_id);
CREATE INDEX IF NOT EXISTS ix_integration_action_executions_actor_user_id ON integration_action_executions(actor_user_id);

CREATE TABLE IF NOT EXISTS integration_release_operations (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id    VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    installation_id VARCHAR(36) NOT NULL REFERENCES integration_installations(id) ON DELETE CASCADE,
    actor_user_id   VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL,
    plugin_id       VARCHAR(64) NOT NULL,
    operation_type  VARCHAR(16) NOT NULL,
    status          VARCHAR(16) NOT NULL DEFAULT 'in_progress',
    from_version    VARCHAR(32) NOT NULL,
    target_version  VARCHAR(32) NOT NULL,
    impact_hash     VARCHAR(64) NOT NULL,
    error_code      VARCHAR(64) NOT NULL DEFAULT '',
    recovery_action VARCHAR(32) NOT NULL DEFAULT 'wait',
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_integration_release_operations_workspace_installation ON integration_release_operations(workspace_id, installation_id, created_at);
CREATE INDEX IF NOT EXISTS ix_integration_release_operations_workspace_status ON integration_release_operations(workspace_id, status);

-- =============================================
-- 11. 数据迁移与兼容
-- =============================================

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

-- 确保所有已有用户都被加入默认工作区。
INSERT INTO workspace_members (id, workspace_id, user_id, role, created_at)
SELECT gen_random_uuid()::text, 'default', users.id, 'owner', NOW()
FROM users
WHERE NOT EXISTS (
    SELECT 1
    FROM workspace_members AS member
    WHERE member.workspace_id = 'default'
      AND member.user_id = users.id
)
ON CONFLICT DO NOTHING;

-- =============================================
-- 12. 表注释
-- =============================================
COMMENT ON TABLE users IS '用户账号、密码哈希与账号状态。';
COMMENT ON TABLE workspaces IS '租户工作区及其唯一标识。';
COMMENT ON TABLE workspace_members IS '用户与工作区的成员关系及角色。';
COMMENT ON TABLE auth_sessions IS '用户访问令牌、刷新令牌及撤销状态。';
COMMENT ON TABLE password_reset_tokens IS '密码重置令牌的有效期和使用状态。';
COMMENT ON TABLE workspace_invitations IS '工作区成员邀请、角色和令牌状态。';
COMMENT ON TABLE audit_logs IS '工作区内关键操作的审计日志。';
COMMENT ON TABLE model_configs IS '模型供应商与模型调用配置。';
COMMENT ON TABLE model_provider_configs IS '模型供应商级配置（base_url、密钥等）。';
COMMENT ON TABLE workflows IS '工作流主记录。';
COMMENT ON TABLE workflow_nodes IS '工作流节点定义。';
COMMENT ON TABLE workflow_edges IS '工作流节点间的有向连接。';
COMMENT ON TABLE workflow_tools IS '工作流发布为工具的主记录。';
COMMENT ON TABLE workflow_tool_revisions IS '工作流工具不可变版本快照。';
COMMENT ON TABLE workflow_tool_api_keys IS '工作流工具外部API访问密钥。';
COMMENT ON TABLE workflow_runs IS '工作流运行总体状态。';
COMMENT ON TABLE workflow_step_runs IS '工作流运行中各节点步骤状态。';
COMMENT ON TABLE workflow_schedules IS '工作流定时调度配置。';
COMMENT ON TABLE workflow_checkpoints IS 'Copilot编辑前工作流快照。';
COMMENT ON TABLE conversations IS '按surface和scope隔离的会话。';
COMMENT ON TABLE conversation_messages IS '会话消息记录。';
COMMENT ON TABLE agent_runtime_states IS '可恢复的智能体运行时状态。';
COMMENT ON TABLE dynamic_tools IS '工作区动态注册工具定义。';
COMMENT ON TABLE workspace_skills IS '工作区Skill配置。';
COMMENT ON TABLE workspace_mcp_servers IS '工作区MCP服务端连接。';
COMMENT ON TABLE workspace_mcp_tools IS '从MCP服务发现的工具。';
COMMENT ON TABLE workspace_files IS '工作区文件元数据。';
COMMENT ON TABLE data_tables IS '工作区自定义数据表定义。';
COMMENT ON TABLE data_table_rows IS '工作区自定义数据表行数据。';
COMMENT ON TABLE knowledge_bases IS '知识库主记录。';
COMMENT ON TABLE knowledge_documents IS '知识库文档与处理状态。';
COMMENT ON TABLE document_segments IS '文档切分后的文本片段。';
COMMENT ON TABLE knowledge_process_rules IS '知识库处理规则。';
COMMENT ON TABLE knowledge_queries IS '知识库检索审计记录。';
COMMENT ON TABLE rag_vectors IS '知识库向量索引。';
COMMENT ON TABLE rag_keywords IS '知识库全文检索索引。';
COMMENT ON TABLE embedding_caches IS '嵌入结果缓存。';
COMMENT ON TABLE graph_entities IS '知识图谱实体。';
COMMENT ON TABLE graph_relations IS '知识图谱关系。';
COMMENT ON TABLE graph_build_runs IS '图谱构建运行记录。';
COMMENT ON TABLE graph_document_versions IS '文档图谱版本。';
COMMENT ON TABLE graph_facts IS '知识图谱事实。';
COMMENT ON TABLE graph_extraction_candidates IS '图谱抽取候选。';
COMMENT ON TABLE workspace_agents IS '工作区Agent草稿与发布快照。';
COMMENT ON TABLE workspace_agent_revisions IS 'Agent历史修订快照。';
COMMENT ON TABLE workspace_agent_bindings IS '工作区Agent绑定关系。';
COMMENT ON TABLE integration_installations IS '集成插件安装记录。';
COMMENT ON TABLE integration_connections IS '集成连接与授权状态。';
COMMENT ON TABLE integration_credentials IS '集成凭证加密存储。';
COMMENT ON TABLE integration_oauth_states IS 'OAuth流程状态。';
COMMENT ON TABLE integration_provider_configs IS '集成供应商配置。';
COMMENT ON TABLE integration_action_bindings IS '集成动作绑定。';
COMMENT ON TABLE integration_action_executions IS '集成动作执行记录。';
COMMENT ON TABLE integration_release_operations IS '集成发布操作记录。';

-- =============================================
-- 完成
-- =============================================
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
    RAISE NOTICE 'Qianzhi database initialized successfully (v2, 52 tables)';
END $$;
