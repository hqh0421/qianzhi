-- 迁移脚本：为已有表补充缺失字段
-- 用法：psql -U postgres -d qianzhi -f sql/migrate_missing_columns.sql

-- ============================================
-- model_configs 表补列
-- ============================================
ALTER TABLE model_configs ADD COLUMN IF NOT EXISTS context_window  INTEGER NOT NULL DEFAULT 128000;
ALTER TABLE model_configs ADD COLUMN IF NOT EXISTS dimension       INTEGER;
ALTER TABLE model_configs ADD COLUMN IF NOT EXISTS thinking_mode   BOOLEAN NOT NULL DEFAULT false;

-- 修正 max_tokens 默认值，避免默认输出过大导致上游模型 read timeout
ALTER TABLE model_configs ALTER COLUMN max_tokens SET DEFAULT 12000;
UPDATE model_configs SET max_tokens = 12000 WHERE max_tokens = 80000;

-- ============================================
-- knowledge_queries 表补列
-- ============================================
ALTER TABLE knowledge_queries ADD COLUMN IF NOT EXISTS hit_results  JSONB DEFAULT '[]'::jsonb;

-- ============================================
-- workflows 表补列
-- ============================================
ALTER TABLE workflows ADD COLUMN IF NOT EXISTS settings JSONB NOT NULL DEFAULT '{"manualReviewRequired": true}'::jsonb;

-- document_segments 分块元数据补列
-- ============================================
ALTER TABLE document_segments ADD COLUMN IF NOT EXISTS content_type VARCHAR(32) NOT NULL DEFAULT 'text';
ALTER TABLE document_segments ADD COLUMN IF NOT EXISTS block_type VARCHAR(16) NOT NULL DEFAULT 'chunk';
ALTER TABLE document_segments ADD COLUMN IF NOT EXISTS parent_id VARCHAR(64) NOT NULL DEFAULT '';
ALTER TABLE document_segments ADD COLUMN IF NOT EXISTS start_position INTEGER NOT NULL DEFAULT 0;
CREATE INDEX IF NOT EXISTS idx_segments_parent ON document_segments(document_id, parent_id);

-- ============================================
-- rag_vectors 维度修正（删旧表重建，使用 1024 维）
-- ============================================
-- 如果旧表维度不是 1024，需要删掉重建
DO $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.columns
               WHERE table_name = 'rag_vectors' AND column_name = 'embedding')
    THEN
        -- 检查维度是否为 1024
        IF NOT EXISTS (SELECT 1 FROM information_schema.columns
                       WHERE table_name = 'rag_vectors'
                         AND column_name = 'embedding'
                         AND udt_name = 'vector(1024)')
        THEN
            DROP TABLE IF EXISTS rag_vectors CASCADE;
            RAISE NOTICE 'rag_vectors 表已删除（维度不匹配，将由应用重启时重建）';
        END IF;
    END IF;
END $$;

-- 确保 rag_vectors 存在且维度正确（应用重启时会通过 Base.metadata.create_all 重建）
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

-- ============================================
-- 表级说明：可重复执行，补齐已有数据库的表注释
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

-- ============================================
-- 完成
-- ============================================
DO $$
BEGIN
    RAISE NOTICE '迁移完成：缺失列已补充';
END $$;
ALTER TABLE knowledge_queries ADD COLUMN IF NOT EXISTS retrieval_config JSONB DEFAULT '{}'::jsonb;
