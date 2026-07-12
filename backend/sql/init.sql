-- =============================================
-- Qianzhi (千智) 数据库初始化脚本
-- 用法: psql -U postgres -d qianzhi -f db/init.sql
-- =============================================

-- 统一数据库默认时区为北京时间。PostgreSQL TIMESTAMPTZ 内部仍保存绝对时间，
-- 但数据库会话、NOW() 和直接查询显示统一按 Asia/Shanghai 输出。
SET TIME ZONE 'Asia/Shanghai';
ALTER DATABASE qianzhi SET timezone TO 'Asia/Shanghai';
ALTER ROLE postgres SET timezone TO 'Asia/Shanghai';

-- 向量扩展（pgvector）
CREATE EXTENSION IF NOT EXISTS vector;

-- =============================================
-- 模型配置表
-- =============================================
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
    max_tokens      INTEGER       NOT NULL DEFAULT 12000,
    context_window  INTEGER       NOT NULL DEFAULT 128000,
    thinking_mode   BOOLEAN       NOT NULL DEFAULT false,
    is_default      BOOLEAN       NOT NULL DEFAULT false,
    enabled         BOOLEAN       NOT NULL DEFAULT true,
    tenant_id       VARCHAR(100),
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_model_configs_type_default ON model_configs(model_type, is_default, enabled);
CREATE INDEX IF NOT EXISTS idx_model_configs_provider_model ON model_configs(provider_id, model, model_type);

-- =============================================
-- Agent 定义表
-- =============================================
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
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
);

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
-- Agent 运行记录表
-- =============================================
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

-- =============================================
-- 动态工具注册表
-- =============================================
CREATE TABLE IF NOT EXISTS dynamic_tools (
    id              VARCHAR(64) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    workspace_id    VARCHAR(64)   NOT NULL DEFAULT 'default',
    name            VARCHAR(128)  NOT NULL UNIQUE,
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
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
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
-- 对话会话表（Agent/Copilot 通用）
-- =============================================
CREATE TABLE IF NOT EXISTS conversations (
    id              VARCHAR(80) PRIMARY KEY DEFAULT gen_random_uuid()::text,
    surface         VARCHAR(50)   NOT NULL DEFAULT 'workflow_copilot',
    scope_type      VARCHAR(32)   NOT NULL DEFAULT 'workflow',
    scope_id        VARCHAR(128)  NOT NULL DEFAULT '',
    workflow_id     VARCHAR(128),
    workspace_id    VARCHAR(100),
    user_id         VARCHAR(100),
    key             VARCHAR(100)  NOT NULL DEFAULT 'default',
    title           VARCHAR(200)  NOT NULL DEFAULT '新对话',
    summary         TEXT          NOT NULL DEFAULT '',
    memory          JSONB         NOT NULL DEFAULT '{}'::jsonb,
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    CONSTRAINT uq_conversations_scope_key UNIQUE (surface, scope_type, scope_id, key)
);

CREATE INDEX IF NOT EXISTS idx_conversations_workflow_id ON conversations(workflow_id);
CREATE INDEX IF NOT EXISTS idx_conversations_workspace_id ON conversations(workspace_id);
CREATE INDEX IF NOT EXISTS idx_conversations_surface_scope ON conversations(surface, scope_type, scope_id);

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
    created_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW(),
    updated_at      TIMESTAMPTZ   NOT NULL DEFAULT NOW()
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
COMMENT ON TABLE agents IS '内置或用户配置的智能体定义与运行参数。';
COMMENT ON TABLE workflows IS '工作流主记录，保存工作流元数据、画布状态和配置。';
COMMENT ON TABLE workflow_nodes IS '工作流中的节点定义、节点配置和画布位置。';
COMMENT ON TABLE workflow_edges IS '工作流节点之间的有向连接及端口信息。';
COMMENT ON TABLE agent_runs IS '智能体单次执行的记录、状态、输入和输出。';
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
COMMENT ON TABLE workflow_checkpoints IS 'Copilot 编辑前的工作流快照，用于回滚和审计。';
COMMENT ON TABLE agent_runtime_states IS '可恢复的智能体运行时状态、步骤与上下文快照。';
COMMENT ON TABLE workspace_files IS '工作区上传、生成或引用的文件元数据和存储定位信息。';

CREATE INDEX IF NOT EXISTS idx_workspace_files_workspace ON workspace_files(workspace_id);
CREATE INDEX IF NOT EXISTS idx_workspace_files_folder ON workspace_files(folder_id);
CREATE INDEX IF NOT EXISTS idx_workspace_files_ws_deleted ON workspace_files(workspace_id, deleted_at);

-- =============================================
-- 完成
-- =============================================
DO $$
BEGIN
    RAISE NOTICE 'Qianzhi database initialized successfully';
END $$;
