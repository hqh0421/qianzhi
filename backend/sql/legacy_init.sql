-- =============================================
-- Qianzhi (千智) 数据库初始化脚本
-- 用法: 
-- 1. 在 Docker 容器中执行:
--    docker exec -i qianzhi-db psql -U postgres -d qianzhi -f /docker-entrypoint-initdb.d/legacy_init.sql
-- 2. 或在本地直接执行（需要有 psql）:
--    psql -h localhost -p 15432 -U postgres -d qianzhi -f backend/sql/legacy_init.sql
-- =============================================

-- 统一数据库默认时区为北京时间。PostgreSQL TIMESTAMPTZ 内部仍保存绝对时间，
-- 但数据库会话、NOW() 和直接查询显示统一按 Asia/Shanghai 输出。
SET TIME ZONE 'Asia/Shanghai';
ALTER DATABASE qianzhi SET timezone TO 'Asia/Shanghai';
ALTER ROLE postgres SET timezone TO 'Asia/Shanghai';

-- 向量扩展（pgvector）
CREATE EXTENSION IF NOT EXISTS vector;

-- =============================================
-- 用户、工作区与认证
-- =============================================
CREATE TABLE IF NOT EXISTS users (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    email           VARCHAR(255) NOT NULL UNIQUE,
    avatar          TEXT,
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

ALTER TABLE auth_sessions ADD COLUMN IF NOT EXISTS ip_address VARCHAR(64) NOT NULL DEFAULT '';
ALTER TABLE auth_sessions ADD COLUMN IF NOT EXISTS user_agent VARCHAR(512) NOT NULL DEFAULT '';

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
-- 模型配置表
-- =============================================
CREATE TABLE IF NOT EXISTS model_configs (
    id              VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    provider_id     VARCHAR(64)   NOT NULL DEFAULT 'mock',
    model_type      VARCHAR(50)   NOT NULL DEFAULT 'llm',
    name            VARCHAR(200)  NOT NULL DEFAULT '',
    base_url        VARCHAR(500)  NOT NULL DEFAULT 'local://mock',
    is_full_url     BOOLEAN       NOT NULL DEFAULT false,
    model           VARCHAR(255)  NOT NULL DEFAULT 'mock-deepseek-chat',
    api_key         VARCHAR(2048) NOT NULL DEFAULT '',
    temperature     FLOAT         NOT NULL DEFAULT 0.7,
    max_tokens      INTEGER       NOT NULL DEFAULT 12000,
    context_window  INTEGER       NOT NULL DEFAULT 128000,
    thinking_mode   BOOLEAN       NOT NULL DEFAULT false,
    multimodal_enabled BOOLEAN    NOT NULL DEFAULT false,
    is_default      BOOLEAN       NOT NULL DEFAULT false,
    enabled         BOOLEAN       NOT NULL DEFAULT true,
    workspace_id    VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_model_configs_workspace_provider_type_model
        UNIQUE (workspace_id, provider_id, model_type, model)
        DEFERRABLE INITIALLY DEFERRED
);

CREATE INDEX IF NOT EXISTS idx_model_configs_type_default ON model_configs(model_type, is_default, enabled);
CREATE INDEX IF NOT EXISTS idx_model_configs_provider_model ON model_configs(provider_id, model, model_type);
CREATE INDEX IF NOT EXISTS ix_model_configs_workspace_id ON model_configs(workspace_id);
CREATE UNIQUE INDEX IF NOT EXISTS uq_model_configs_workspace_default_type
    ON model_configs(workspace_id, model_type)
    WHERE is_default = true AND enabled = true;

-- 供应商级连接配置；具体模型可继承或覆盖这里的地址和 API Key。
CREATE TABLE IF NOT EXISTS model_provider_configs (
    id                      VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id            VARCHAR(36)   NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    provider_id             VARCHAR(64)   NOT NULL,
    name                    VARCHAR(100)  NOT NULL,
    description             VARCHAR(500)  NOT NULL DEFAULT '',
    short_label             VARCHAR(12)   NOT NULL DEFAULT 'AI',
    vendor                  VARCHAR(100)  NOT NULL DEFAULT 'openai-compatible',
    supported_types         JSON          NOT NULL DEFAULT '["llm", "text-embedding", "rerank"]'::json,
    credential_base_url     VARCHAR(500)  NOT NULL DEFAULT '',
    credential_full_url     BOOLEAN       NOT NULL DEFAULT false,
    credential_api_key      VARCHAR(2048) NOT NULL DEFAULT '',
    docs_url                VARCHAR(500)  NOT NULL DEFAULT '',
    created_at              TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at              TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_model_provider_configs_workspace_provider UNIQUE (workspace_id, provider_id)
);

CREATE INDEX IF NOT EXISTS ix_model_provider_configs_workspace_id ON model_provider_configs(workspace_id);
CREATE INDEX IF NOT EXISTS ix_model_provider_configs_provider_id ON model_provider_configs(provider_id);

-- =============================================
-- =============================================
-- 工作流表
-- =============================================
CREATE TABLE IF NOT EXISTS workflows (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    name            VARCHAR(200)  NOT NULL,
    description     TEXT          NOT NULL DEFAULT '',
    prompt          TEXT          NOT NULL DEFAULT '',
    nodes           JSONB         NOT NULL DEFAULT '[]'::jsonb,
    edges           JSONB         NOT NULL DEFAULT '[]'::jsonb,
    settings        JSONB         NOT NULL DEFAULT '{"manualReviewRequired": true}'::jsonb,
    tenant_id       VARCHAR(100),
    pinned_at       TIMESTAMPTZ,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_workflows_pinned_at ON workflows(pinned_at);

-- =============================================
-- 工作流节点表
-- =============================================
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

-- =============================================
-- 工作流连线表（DAG 边）
-- =============================================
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

-- =============================================
-- Workflow-as-Tool 发布与不可变版本
-- =============================================
CREATE TABLE IF NOT EXISTS workflow_tools (
    id                  VARCHAR(64) PRIMARY KEY,
    workspace_id        VARCHAR(36)   NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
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
    created_by          VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL,
    updated_by          VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL,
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
    published_by          VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL,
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


-- =============================================
-- =============================================
-- 动态工具注册表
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

-- =============================================
-- Workspace Skills 表
-- =============================================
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
    verified_at     TIMESTAMPTZ,
    verified_by     VARCHAR(36),
    enabled         BOOLEAN       NOT NULL DEFAULT true,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_workspace_skills_workspace_name UNIQUE (workspace_id, name)
);

CREATE INDEX IF NOT EXISTS idx_workspace_skills_workspace_id ON workspace_skills(workspace_id);
CREATE INDEX IF NOT EXISTS idx_workspace_skills_enabled ON workspace_skills(workspace_id, enabled);

-- =============================================
-- Workspace MCP Servers / Tools 表
-- =============================================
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
-- Official integration installation records (M1)
-- =============================================
CREATE TABLE IF NOT EXISTS integration_installations (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id    VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    plugin_id       VARCHAR(64) NOT NULL,
    version         VARCHAR(32) NOT NULL DEFAULT '1.0.0',
    status          VARCHAR(32) NOT NULL DEFAULT 'configuration_required',
    enabled         BOOLEAN NOT NULL DEFAULT true,
    config          JSONB NOT NULL DEFAULT '{}'::jsonb,
    installed_by    VARCHAR(36) REFERENCES users(id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_integration_installations_workspace_plugin UNIQUE (workspace_id, plugin_id)
);

CREATE INDEX IF NOT EXISTS ix_integration_installations_workspace_id ON integration_installations(workspace_id);
CREATE INDEX IF NOT EXISTS ix_integration_installations_plugin_id ON integration_installations(plugin_id);
CREATE INDEX IF NOT EXISTS ix_integration_installations_workspace_status ON integration_installations(workspace_id, status);
CREATE INDEX IF NOT EXISTS ix_integration_installations_installed_by ON integration_installations(installed_by);

-- =============================================
-- Encrypted first-party application credentials (M2 foundation)
-- =============================================
CREATE TABLE IF NOT EXISTS integration_provider_configs (
    id                 VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id       VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    provider           VARCHAR(32) NOT NULL,
    client_id          VARCHAR(512) NOT NULL DEFAULT '',
    client_secret      VARCHAR(2048) NOT NULL DEFAULT '',
    authorization_mode VARCHAR(32) NOT NULL DEFAULT 'workspace_app',
    enabled            BOOLEAN NOT NULL DEFAULT true,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at         TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_integration_provider_configs_workspace_provider UNIQUE (workspace_id, provider)
);

CREATE INDEX IF NOT EXISTS ix_integration_provider_configs_workspace_id ON integration_provider_configs(workspace_id);
CREATE INDEX IF NOT EXISTS ix_integration_provider_configs_provider ON integration_provider_configs(provider);

-- =============================================
-- Personal OAuth connections and encrypted token material (M2 Gmail)
-- =============================================
CREATE TABLE IF NOT EXISTS integration_oauth_states (
    id              VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id    VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    user_id         VARCHAR(36) NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    provider        VARCHAR(32) NOT NULL,
    state_hash      VARCHAR(64) NOT NULL UNIQUE,
    code_verifier   VARCHAR(256) NOT NULL,
    display_name    VARCHAR(120) NOT NULL DEFAULT 'Gmail',
    expires_at      TIMESTAMPTZ NOT NULL,
    used_at         TIMESTAMPTZ,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_integration_oauth_states_workspace_id ON integration_oauth_states(workspace_id);
CREATE INDEX IF NOT EXISTS ix_integration_oauth_states_user_id ON integration_oauth_states(user_id);
CREATE INDEX IF NOT EXISTS ix_integration_oauth_states_provider_expires ON integration_oauth_states(provider, expires_at);

CREATE TABLE IF NOT EXISTS integration_connections (
    id               VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id     VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    installation_id  VARCHAR(36) NOT NULL REFERENCES integration_installations(id) ON DELETE CASCADE,
    owner_user_id    VARCHAR(36) REFERENCES users(id) ON DELETE CASCADE,
    provider         VARCHAR(32) NOT NULL,
    auth_mode        VARCHAR(32) NOT NULL DEFAULT 'user_oauth',
    display_name     VARCHAR(120) NOT NULL DEFAULT 'Gmail',
    status           VARCHAR(32) NOT NULL DEFAULT 'active',
    granted_scopes   JSONB NOT NULL DEFAULT '[]'::jsonb,
    expires_at       TIMESTAMPTZ,
    last_verified_at TIMESTAMPTZ,
    created_at       TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at       TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_integration_connections_workspace_id ON integration_connections(workspace_id);
CREATE INDEX IF NOT EXISTS ix_integration_connections_installation_id ON integration_connections(installation_id);
CREATE INDEX IF NOT EXISTS ix_integration_connections_owner_user_id ON integration_connections(owner_user_id);
CREATE INDEX IF NOT EXISTS ix_integration_connections_provider ON integration_connections(provider);
CREATE INDEX IF NOT EXISTS ix_integration_connections_workspace_provider_owner ON integration_connections(workspace_id, provider, owner_user_id);

CREATE TABLE IF NOT EXISTS integration_credentials (
    id             VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    connection_id  VARCHAR(36) NOT NULL UNIQUE REFERENCES integration_connections(id) ON DELETE CASCADE,
    secret_payload VARCHAR(8192) NOT NULL,
    refresh_after  TIMESTAMPTZ,
    created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_integration_credentials_connection_id ON integration_credentials(connection_id);

-- =============================================
-- Explicit per-connection Agent action exposure (M3)
-- =============================================
CREATE TABLE IF NOT EXISTS integration_action_bindings (
    id            VARCHAR(36) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id  VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    connection_id VARCHAR(36) NOT NULL REFERENCES integration_connections(id) ON DELETE CASCADE,
    owner_user_id VARCHAR(36) REFERENCES users(id) ON DELETE CASCADE,
    action_id     VARCHAR(96) NOT NULL,
    enabled       BOOLEAN NOT NULL DEFAULT false,
    exposed       BOOLEAN NOT NULL DEFAULT false,
    approval_mode VARCHAR(32) NOT NULL DEFAULT 'not_required',
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at    TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_integration_action_bindings_connection_action UNIQUE (connection_id, action_id)
);
CREATE INDEX IF NOT EXISTS ix_integration_action_bindings_workspace_id ON integration_action_bindings(workspace_id);
CREATE INDEX IF NOT EXISTS ix_integration_action_bindings_connection_id ON integration_action_bindings(connection_id);
CREATE INDEX IF NOT EXISTS ix_integration_action_bindings_owner_user_id ON integration_action_bindings(owner_user_id);
CREATE INDEX IF NOT EXISTS ix_integration_action_bindings_workspace_owner ON integration_action_bindings(workspace_id, owner_user_id);

-- =============================================
-- 对话会话表（Agent/Copilot 通用）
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

CREATE INDEX IF NOT EXISTS idx_conversations_workflow_id ON conversations(workflow_id);
CREATE INDEX IF NOT EXISTS idx_conversations_workspace_id ON conversations(workspace_id);
CREATE INDEX IF NOT EXISTS idx_conversations_surface_scope ON conversations(surface, scope_type, scope_id);
CREATE INDEX IF NOT EXISTS ix_conversations_pinned_at ON conversations(pinned_at);

-- =============================================
-- 对话消息表
-- =============================================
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

CREATE INDEX IF NOT EXISTS idx_conversation_messages_conversation_id ON conversation_messages(conversation_id);
CREATE INDEX IF NOT EXISTS idx_conversation_messages_workflow_id ON conversation_messages(workflow_id);
CREATE INDEX IF NOT EXISTS idx_conversation_messages_surface_scope ON conversation_messages(surface, scope_type, scope_id);

-- =============================================
-- 工作流运行记录表
-- =============================================
CREATE TABLE IF NOT EXISTS workflow_runs (
    id              VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workflow_id     VARCHAR(128)  NOT NULL,
    workflow_name   VARCHAR(200)  NOT NULL DEFAULT '',
    workflow_hash   VARCHAR(64),
    target_node_id  VARCHAR(128),
    invocation_source VARCHAR(32) NOT NULL DEFAULT 'platform',
    actor_user_id   VARCHAR(100),
    approval_id     VARCHAR(96),
    approval_status VARCHAR(24),
    approval_key    VARCHAR(128),
    approval_expires_at TIMESTAMPTZ,
    checkpoint      JSONB         NOT NULL DEFAULT '{}'::jsonb,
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

-- =============================================
-- 工作流步骤运行记录表
-- =============================================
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

-- =============================================
-- 知识库表
-- =============================================
CREATE TABLE IF NOT EXISTS knowledge_bases (
    id                  VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id        VARCHAR(64)   NOT NULL,
    name                VARCHAR(200)  NOT NULL,
    description         TEXT          NOT NULL DEFAULT '',
    embedding_model     VARCHAR(100)  NOT NULL DEFAULT '',
    embedding_provider  VARCHAR(100)  NOT NULL DEFAULT '',
    embedding_dimension INT,
    retrieval_config    JSONB         NOT NULL DEFAULT '{}'::jsonb,
    indexing_technique  VARCHAR(20)   NOT NULL DEFAULT 'high_quality',
    enabled             BOOLEAN       NOT NULL DEFAULT true,
    created_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_knowledge_bases_workspace_id ON knowledge_bases(workspace_id);

-- =============================================
-- 知识库文档表
-- =============================================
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

-- =============================================
-- 文档分段表（chunk）
-- =============================================
CREATE TABLE IF NOT EXISTS document_segments (
    id                  VARCHAR(64)   NOT NULL,
    knowledge_base_id   VARCHAR(64)   NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    document_id         VARCHAR(64)   NOT NULL REFERENCES knowledge_documents(id) ON DELETE CASCADE,
    workspace_id        VARCHAR(64)   NOT NULL,
    content             TEXT          NOT NULL,
    content_type        VARCHAR(32)   NOT NULL DEFAULT 'text',  -- text|table|figure|figure_caption|title|table_caption|header|footer|reference|equation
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

-- =============================================
-- 知识库处理规则表
-- =============================================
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

-- =============================================
-- 知识库查询日志表
-- =============================================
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

-- =============================================
-- 向量检索表（pgvector）
-- =============================================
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

-- =============================================
-- 关键词检索表（tsvector 全文检索）
-- =============================================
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

-- =============================================
-- Embedding 缓存表
-- =============================================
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
-- 知识图谱实体表（Graph RAG）
-- =============================================
CREATE TABLE IF NOT EXISTS graph_entities (
    id                  VARCHAR(64) PRIMARY KEY,
    workspace_id        VARCHAR(64)   NOT NULL,
    knowledge_base_id   VARCHAR(64)   NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    canonical_name      VARCHAR(300)  NOT NULL,
    entity_type         VARCHAR(80)   NOT NULL DEFAULT 'unknown',
    description         TEXT          NOT NULL DEFAULT '',
    metadata_json       JSONB         NOT NULL DEFAULT '{}'::jsonb,
    mention_count       INTEGER       NOT NULL DEFAULT 0,
    enabled             BOOLEAN       NOT NULL DEFAULT true,
    created_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_graph_entity_natural_key UNIQUE (workspace_id, knowledge_base_id, canonical_name, entity_type)
);

CREATE INDEX IF NOT EXISTS idx_graph_entities_scope ON graph_entities(workspace_id, knowledge_base_id, enabled);
CREATE INDEX IF NOT EXISTS ix_graph_entities_workspace_id ON graph_entities(workspace_id);
CREATE INDEX IF NOT EXISTS ix_graph_entities_knowledge_base_id ON graph_entities(knowledge_base_id);

-- =============================================
-- 知识图谱关系表
-- =============================================
CREATE TABLE IF NOT EXISTS graph_relations (
    id                  VARCHAR(64) PRIMARY KEY,
    workspace_id        VARCHAR(64)   NOT NULL,
    knowledge_base_id   VARCHAR(64)   NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    relation_key        VARCHAR(64)   NOT NULL,
    subject_entity_id   VARCHAR(64)   NOT NULL REFERENCES graph_entities(id) ON DELETE CASCADE,
    predicate           VARCHAR(160)  NOT NULL,
    object_entity_id    VARCHAR(64)   NOT NULL REFERENCES graph_entities(id) ON DELETE CASCADE,
    confidence          FLOAT         NOT NULL DEFAULT 1.0,
    metadata_json       JSONB         NOT NULL DEFAULT '{}'::jsonb,
    enabled             BOOLEAN       NOT NULL DEFAULT true,
    created_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_graph_relation_key UNIQUE (workspace_id, knowledge_base_id, relation_key)
);

CREATE INDEX IF NOT EXISTS idx_graph_relations_scope ON graph_relations(workspace_id, knowledge_base_id, enabled);
CREATE INDEX IF NOT EXISTS idx_graph_relations_subject ON graph_relations(subject_entity_id);
CREATE INDEX IF NOT EXISTS idx_graph_relations_object ON graph_relations(object_entity_id);
CREATE INDEX IF NOT EXISTS ix_graph_relations_workspace_id ON graph_relations(workspace_id);
CREATE INDEX IF NOT EXISTS ix_graph_relations_knowledge_base_id ON graph_relations(knowledge_base_id);

-- =============================================
-- 知识图谱事实表
-- =============================================
CREATE TABLE IF NOT EXISTS graph_facts (
    id                  VARCHAR(64) PRIMARY KEY,
    workspace_id        VARCHAR(64)   NOT NULL,
    knowledge_base_id   VARCHAR(64)   NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    relation_id         VARCHAR(64)   NOT NULL REFERENCES graph_relations(id) ON DELETE CASCADE,
    fact_key            VARCHAR(64)   NOT NULL,
    source_document_id  VARCHAR(64)   NOT NULL,
    source_segment_id   VARCHAR(64)   NOT NULL,
    evidence_text       TEXT          NOT NULL,
    valid_from          TIMESTAMPTZ,
    valid_to            TIMESTAMPTZ,
    metadata_json       JSONB         NOT NULL DEFAULT '{}'::jsonb,
    enabled             BOOLEAN       NOT NULL DEFAULT true,
    created_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_graph_fact_key UNIQUE (workspace_id, knowledge_base_id, fact_key)
);

CREATE INDEX IF NOT EXISTS idx_graph_facts_scope ON graph_facts(workspace_id, knowledge_base_id, enabled);
CREATE INDEX IF NOT EXISTS idx_graph_facts_segment ON graph_facts(knowledge_base_id, source_segment_id);
CREATE INDEX IF NOT EXISTS ix_graph_facts_workspace_id ON graph_facts(workspace_id);
CREATE INDEX IF NOT EXISTS ix_graph_facts_knowledge_base_id ON graph_facts(knowledge_base_id);
CREATE INDEX IF NOT EXISTS ix_graph_facts_relation_id ON graph_facts(relation_id);
CREATE INDEX IF NOT EXISTS ix_graph_facts_source_document_id ON graph_facts(source_document_id);
CREATE INDEX IF NOT EXISTS ix_graph_facts_source_segment_id ON graph_facts(source_segment_id);

-- =============================================
-- 知识图谱构建记录表
-- =============================================
CREATE TABLE IF NOT EXISTS graph_build_runs (
    id                  VARCHAR(64) PRIMARY KEY,
    workspace_id        VARCHAR(64)   NOT NULL,
    knowledge_base_id   VARCHAR(64)   NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
    extractor_version   VARCHAR(100)  NOT NULL DEFAULT 'p0-explicit-v1',
    status              VARCHAR(20)   NOT NULL DEFAULT 'running',
    source_document_ids JSONB         NOT NULL DEFAULT '[]'::jsonb,
    stats               JSONB         NOT NULL DEFAULT '{}'::jsonb,
    error_message       TEXT          NOT NULL DEFAULT '',
    created_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_graph_build_runs_scope ON graph_build_runs(workspace_id, knowledge_base_id, created_at);
CREATE INDEX IF NOT EXISTS ix_graph_build_runs_workspace_id ON graph_build_runs(workspace_id);
CREATE INDEX IF NOT EXISTS ix_graph_build_runs_knowledge_base_id ON graph_build_runs(knowledge_base_id);

-- ------------------------------------------
-- 内容类型区分（10 种版面类型，对标 RAGFlow）
-- ------------------------------------------
-- 为已有数据库添加/修改 content_type 字段（如果不存在或长度不足）
DO $$
BEGIN
    -- 添加字段（如果不存在）
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.columns
        WHERE table_schema = 'public'
        AND table_name = 'document_segments'
        AND column_name = 'content_type'
    ) THEN
        ALTER TABLE document_segments
        ADD COLUMN content_type VARCHAR(32) NOT NULL DEFAULT 'text';

        -- 为已有表格内容设置类型
        UPDATE document_segments
        SET content_type = 'table'
        WHERE content LIKE '<table%';

        RAISE NOTICE 'Added content_type column to document_segments';
    ELSE
        -- 扩展字段长度（如果已有但长度不足）
        ALTER TABLE document_segments
        ALTER COLUMN content_type TYPE VARCHAR(32);
    END IF;
END $$;

-- 父子分块及通用预览元数据（兼容已有数据库）
ALTER TABLE document_segments ADD COLUMN IF NOT EXISTS block_type VARCHAR(16) NOT NULL DEFAULT 'chunk';
ALTER TABLE document_segments ADD COLUMN IF NOT EXISTS parent_id VARCHAR(64) NOT NULL DEFAULT '';
ALTER TABLE document_segments ADD COLUMN IF NOT EXISTS start_position INTEGER NOT NULL DEFAULT 0;
CREATE INDEX IF NOT EXISTS idx_segments_parent ON document_segments(document_id, parent_id);

-- ------------------------------------------
-- 处理规则表（对标 RAGFlow parser_config）
-- ------------------------------------------
-- 为已有数据库添加 knowledge_process_rules 表（如果不存在）
DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM information_schema.tables
        WHERE table_schema = 'public'
        AND table_name = 'knowledge_process_rules'
    ) THEN
        CREATE TABLE knowledge_process_rules (
            id                  VARCHAR(64)   NOT NULL,
            knowledge_base_id   VARCHAR(64)   NOT NULL REFERENCES knowledge_bases(id) ON DELETE CASCADE,
            workspace_id        VARCHAR(64)   NOT NULL,
            mode                VARCHAR(20)   NOT NULL DEFAULT 'automatic',  -- automatic / custom
            rules               JSONB         NOT NULL DEFAULT '{}'::jsonb,  -- {chunk_token_num, chunk_overlap, separator}
            created_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
            updated_at          TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
            PRIMARY KEY (knowledge_base_id, id)
        );
        CREATE INDEX IF NOT EXISTS idx_knowledge_process_rules_knowledge_base_id ON knowledge_process_rules(knowledge_base_id);
        CREATE INDEX IF NOT EXISTS idx_knowledge_process_rules_workspace_id ON knowledge_process_rules(workspace_id);
        RAISE NOTICE 'Added knowledge_process_rules table';
    END IF;
END $$;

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

-- =============================================
-- 工作区文件表（文件库）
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
    deleted_at      TIMESTAMPTZ,
    created_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ  NOT NULL DEFAULT NOW()
);

-- ============================================
-- 表级说明：供数据库管理工具、运维与数据分析直接读取
-- ============================================
COMMENT ON TABLE model_configs IS '模型供应商与模型调用配置，包含连接参数、能力和上下文窗口。';
COMMENT ON TABLE workflows IS '工作流主记录，保存工作流元数据、画布状态和配置。';
COMMENT ON TABLE workflow_nodes IS '工作流中的节点定义、节点配置和画布位置。';
COMMENT ON TABLE workflow_edges IS '工作流节点之间的有向连接及端口信息。';
COMMENT ON TABLE dynamic_tools IS '工作区动态注册的 HTTP、MCP、Skill 等工具定义。';
COMMENT ON TABLE workspace_skills IS '工作区可供智能体按需加载的 Skill 配置。';
COMMENT ON TABLE workspace_mcp_servers IS '工作区 MCP 服务端连接与认证配置。';
COMMENT ON TABLE workspace_mcp_tools IS '从 MCP 服务发现并缓存的工具元数据。';
COMMENT ON TABLE conversations IS '按 surface 和 scope 隔离的智能体或 Copilot 会话。';
COMMENT ON TABLE conversation_messages IS '会话内用户、助手和系统消息，以及工具调用和工作流变更审计。';
COMMENT ON TABLE workflow_runs IS '工作流一次运行的总体状态、输入、输出和追踪摘要。';
COMMENT ON TABLE workflow_step_runs IS '工作流运行过程中每个节点步骤的状态、输入、输出和错误。';
COMMENT ON TABLE knowledge_bases IS '知识库主记录及其索引、嵌入和处理配置。';
COMMENT ON TABLE knowledge_documents IS '知识库中的原始文档与处理状态。';
COMMENT ON TABLE document_segments IS '知识库文档切分后的文本片段及其向量索引关联。';
COMMENT ON TABLE knowledge_process_rules IS '知识库文档解析、切分和索引处理规则。';
COMMENT ON TABLE knowledge_queries IS '知识库检索请求、命中结果和性能审计记录。';
COMMENT ON TABLE rag_vectors IS '知识库文本片段的向量及向量检索元数据。';
COMMENT ON TABLE rag_keywords IS '知识库全文检索或关键词召回索引。';
COMMENT ON TABLE embedding_caches IS '文本嵌入结果缓存，避免重复调用嵌入模型。';
COMMENT ON TABLE graph_entities IS '按工作区和知识库隔离的知识图谱实体。';
COMMENT ON TABLE graph_relations IS '知识图谱实体之间的规范化关系。';
COMMENT ON TABLE graph_facts IS '带来源片段和有效时间的知识图谱事实。';
COMMENT ON TABLE graph_build_runs IS '知识图谱构建任务及构建统计。';
COMMENT ON TABLE workflow_checkpoints IS 'Copilot 编辑前的工作流快照，用于回滚和审计。';
COMMENT ON TABLE agent_runtime_states IS '可恢复的智能体运行时状态、步骤与上下文快照。';
COMMENT ON TABLE workspace_files IS '工作区上传、生成或引用的文件元数据和存储定位信息。';
COMMENT ON TABLE users IS '用户账号、密码哈希与账号状态。';
COMMENT ON TABLE workspaces IS '租户工作区及其唯一标识。';
COMMENT ON TABLE workspace_members IS '用户与工作区的成员关系及角色。';
COMMENT ON TABLE auth_sessions IS '用户访问令牌、刷新令牌及撤销状态。';
COMMENT ON TABLE password_reset_tokens IS '密码重置令牌的有效期和使用状态。';
COMMENT ON TABLE workspace_invitations IS '工作区成员邀请、角色和令牌状态。';
COMMENT ON TABLE model_provider_configs IS '工作区模型供应商实例及可被模型继承的连接凭据。';
COMMENT ON TABLE workflow_tools IS '工作流发布为工具的主记录，关联到工作区和源工作流。';
COMMENT ON TABLE workflow_tool_revisions IS '工作流工具的不可变版本快照，包含发布时的工作流定义和输入输出Schema。';
COMMENT ON TABLE workflow_tool_api_keys IS '工作流工具外部API访问密钥，支持第三方调用已发布的工具。';
COMMENT ON TABLE audit_logs IS '工作区关键操作的审计日志，包含主体、动作和资源。';
COMMENT ON TABLE integration_installations IS '工作区插件安装记录，关联到插件ID和版本。';
COMMENT ON TABLE integration_provider_configs IS '工作区集成供应商应用凭据，用于OAuth等认证场景。';
COMMENT ON TABLE integration_oauth_states IS '集成OAuth临时状态，用于验证OAuth回调的完整性。';
COMMENT ON TABLE integration_connections IS '用户与第三方服务的集成连接记录，包含权限范围和状态。';
COMMENT ON TABLE integration_credentials IS '加密存储的集成连接敏感凭据，用于API调用。';
COMMENT ON TABLE integration_action_bindings IS '显式配置的集成动作暴露设置，控制Agent可调用哪些第三方动作。';
COMMENT ON TABLE data_tables IS '工作区数据表定义，包含Schema和元数据。';
COMMENT ON TABLE data_table_rows IS '工作区数据表的行数据，支持草稿状态。';
COMMENT ON TABLE alembic_version IS 'Alembic 数据库迁移版本记录，跟踪已应用的迁移版本号。';

CREATE INDEX IF NOT EXISTS idx_workspace_files_workspace ON workspace_files(workspace_id);
CREATE INDEX IF NOT EXISTS idx_workspace_files_folder ON workspace_files(folder_id);
CREATE INDEX IF NOT EXISTS idx_workspace_files_ws_deleted ON workspace_files(workspace_id, deleted_at);

-- 旧版数据库结构兼容；与上面的新库完整建表保持一致。
ALTER TABLE model_configs ALTER COLUMN provider_id TYPE VARCHAR(64);
ALTER TABLE model_configs ALTER COLUMN model TYPE VARCHAR(255);
ALTER TABLE model_configs ALTER COLUMN api_key TYPE VARCHAR(2048);
ALTER TABLE model_configs ADD COLUMN IF NOT EXISTS context_window INTEGER NOT NULL DEFAULT 128000;
ALTER TABLE model_configs ADD COLUMN IF NOT EXISTS thinking_mode BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE model_configs ADD COLUMN IF NOT EXISTS multimodal_enabled BOOLEAN NOT NULL DEFAULT false;
ALTER TABLE model_configs ALTER COLUMN max_tokens SET DEFAULT 12000;
UPDATE model_configs SET max_tokens = 12000 WHERE max_tokens = 80000;
UPDATE model_configs SET model_type = 'text-embedding' WHERE model_type = 'embedding';
UPDATE model_configs SET is_default = false WHERE enabled = false AND is_default = true;

DELETE FROM model_configs AS duplicate
USING model_configs AS keeper
WHERE duplicate.workspace_id = keeper.workspace_id
  AND duplicate.provider_id = keeper.provider_id
  AND duplicate.model_type = keeper.model_type
  AND duplicate.model = keeper.model
  AND (duplicate.updated_at, duplicate.id) < (keeper.updated_at, keeper.id);

WITH ranked_defaults AS (
    SELECT id, row_number() OVER (
        PARTITION BY workspace_id, model_type
        ORDER BY updated_at DESC, id DESC
    ) AS position
    FROM model_configs
    WHERE is_default = true AND enabled = true
)
UPDATE model_configs
SET is_default = false
WHERE id IN (SELECT id FROM ranked_defaults WHERE position > 1);

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_constraint
        WHERE conname = 'uq_model_configs_workspace_provider_type_model'
          AND conrelid = 'model_configs'::regclass
    ) THEN
        ALTER TABLE model_configs
            ADD CONSTRAINT uq_model_configs_workspace_provider_type_model
            UNIQUE (workspace_id, provider_id, model_type, model)
            DEFERRABLE INITIALLY DEFERRED;
    END IF;
END $$;

CREATE UNIQUE INDEX IF NOT EXISTS uq_model_configs_workspace_default_type
    ON model_configs(workspace_id, model_type)
    WHERE is_default = true AND enabled = true;

INSERT INTO model_provider_configs (
    id, workspace_id, provider_id, name, description, short_label, vendor,
    supported_types, credential_base_url, credential_full_url,
    credential_api_key, docs_url, created_at, updated_at
)
SELECT DISTINCT ON (workspace_id, provider_id)
    md5(workspace_id || ':' || provider_id), workspace_id, provider_id,
    CASE provider_id
        WHEN 'openai' THEN 'OpenAI'
        WHEN 'anthropic' THEN 'Anthropic'
        WHEN 'ollama' THEN 'Ollama'
        ELSE initcap(replace(replace(provider_id, '-', ' '), '_', ' '))
    END,
    CASE WHEN provider_id IN ('openai', 'anthropic', 'ollama')
        THEN '' ELSE '工作区自定义 OpenAI 兼容模型服务。' END,
    CASE provider_id WHEN 'openai' THEN 'O' WHEN 'anthropic' THEN 'A' WHEN 'ollama' THEN 'Ol' ELSE 'API' END,
    CASE WHEN provider_id = 'anthropic' THEN 'anthropic' WHEN provider_id = 'ollama' THEN 'ollama'
        WHEN provider_id = 'openai' THEN 'openai' ELSE 'openai-compatible' END,
    CASE provider_id
        WHEN 'openai' THEN '["llm", "text-embedding"]'::json
        WHEN 'anthropic' THEN '["llm"]'::json
        WHEN 'ollama' THEN '["llm", "text-embedding"]'::json
        ELSE '["llm", "text-embedding", "rerank"]'::json
    END,
    base_url, is_full_url, api_key, '', created_at, updated_at
FROM model_configs
ORDER BY workspace_id, provider_id, updated_at DESC
ON CONFLICT (workspace_id, provider_id) DO NOTHING;

ALTER TABLE workflows ADD COLUMN IF NOT EXISTS settings JSONB NOT NULL DEFAULT '{"manualReviewRequired": true}'::jsonb;
ALTER TABLE knowledge_queries ADD COLUMN IF NOT EXISTS hit_results JSONB DEFAULT '[]'::jsonb;
ALTER TABLE knowledge_queries ADD COLUMN IF NOT EXISTS retrieval_config JSONB DEFAULT '{}'::jsonb;

INSERT INTO workspace_members (id, workspace_id, user_id, role, created_at)
SELECT gen_random_uuid()::text, 'default', users.id, 'owner', NOW()
FROM users
WHERE NOT EXISTS (
    SELECT 1
    FROM workspace_members AS member
    WHERE member.workspace_id = 'default'
      AND member.user_id = users.id
)
  AND EXISTS (
    SELECT 1
    FROM (
        SELECT workspace_id FROM model_configs
        UNION ALL SELECT workspace_id FROM knowledge_bases
        UNION ALL SELECT tenant_id AS workspace_id FROM workflows
        UNION ALL SELECT workspace_id FROM workspace_files
    ) AS resource
    WHERE resource.workspace_id = 'default'
);

ALTER TABLE conversations ADD COLUMN IF NOT EXISTS surface VARCHAR(50) NOT NULL DEFAULT 'workflow_copilot';
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS scope_type VARCHAR(32) NOT NULL DEFAULT 'workflow';
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS scope_id VARCHAR(128) NOT NULL DEFAULT '';
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS workspace_id VARCHAR(36);
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS user_id VARCHAR(100);
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS pinned_at TIMESTAMPTZ;
ALTER TABLE workflows ADD COLUMN IF NOT EXISTS pinned_at TIMESTAMPTZ;
CREATE INDEX IF NOT EXISTS ix_workflows_pinned_at ON workflows(pinned_at);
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

-- 数据表草稿行与资源归属：兼容由初始化 SQL 启动的旧环境。
CREATE TABLE IF NOT EXISTS data_tables (
    id VARCHAR(64) PRIMARY KEY,
    workspace_id VARCHAR(36) NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
    name VARCHAR(120) NOT NULL,
    description TEXT NOT NULL DEFAULT '',
    schema JSONB NOT NULL DEFAULT '{"columns": []}'::jsonb,
    metadata JSONB NOT NULL DEFAULT '{}'::jsonb,
    row_count INTEGER NOT NULL DEFAULT 0,
    max_rows INTEGER NOT NULL DEFAULT 100000,
    created_by VARCHAR(64),
    resource_scope VARCHAR(16) NOT NULL DEFAULT 'team',
    archived_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE TABLE IF NOT EXISTS data_table_rows (
    id VARCHAR(64) PRIMARY KEY,
    table_id VARCHAR(64) NOT NULL REFERENCES data_tables(id) ON DELETE CASCADE,
    workspace_id VARCHAR(36) NOT NULL,
    data JSONB NOT NULL DEFAULT '{}'::jsonb,
    position INTEGER NOT NULL DEFAULT 0,
    order_key VARCHAR(64) NOT NULL DEFAULT '',
    is_draft BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);
CREATE INDEX IF NOT EXISTS ix_data_tables_workspace_archived ON data_tables(workspace_id, archived_at);
CREATE INDEX IF NOT EXISTS ix_data_table_rows_workspace_table ON data_table_rows(workspace_id, table_id);
ALTER TABLE knowledge_bases ADD COLUMN IF NOT EXISTS created_by VARCHAR(64);
ALTER TABLE knowledge_bases ADD COLUMN IF NOT EXISTS resource_scope VARCHAR(16) NOT NULL DEFAULT 'team';
ALTER TABLE workspace_files ADD COLUMN IF NOT EXISTS resource_scope VARCHAR(16) NOT NULL DEFAULT 'team';
ALTER TABLE data_tables ADD COLUMN IF NOT EXISTS resource_scope VARCHAR(16) NOT NULL DEFAULT 'team';
ALTER TABLE data_table_rows ADD COLUMN IF NOT EXISTS is_draft BOOLEAN NOT NULL DEFAULT FALSE;

COMMENT ON TABLE data_tables IS '工作区用户自定义数据表定义、字段结构与生命周期信息';
COMMENT ON TABLE data_table_rows IS '工作区用户自定义数据表中的数据行';
COMMENT ON COLUMN data_tables.schema IS '数据表字段定义与约束 JSON';
COMMENT ON COLUMN data_tables.metadata IS '数据表扩展元数据 JSON';
COMMENT ON COLUMN data_tables.resource_scope IS '资源范围：team 或 private';
COMMENT ON COLUMN data_table_rows.data IS '数据行单元格值 JSON';
COMMENT ON COLUMN data_table_rows.order_key IS '数据行稳定排序键';
COMMENT ON COLUMN data_table_rows.is_draft IS '是否为尚未完成必填字段校验的草稿行';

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
    RAISE NOTICE 'Qianzhi database initialized successfully';
END $$;
