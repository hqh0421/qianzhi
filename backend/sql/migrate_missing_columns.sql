-- 迁移脚本：为已有表补充缺失字段
-- 用法：psql -U postgres -d qianzhi -f sql/migrate_missing_columns.sql

-- ============================================
-- model_configs 表补列
-- ============================================
ALTER TABLE model_configs ADD COLUMN IF NOT EXISTS context_window  INTEGER NOT NULL DEFAULT 128000;
ALTER TABLE model_configs ADD COLUMN IF NOT EXISTS dimension       INTEGER;
ALTER TABLE model_configs ADD COLUMN IF NOT EXISTS thinking_mode   BOOLEAN NOT NULL DEFAULT false;

-- 修正 max_tokens 默认值（旧版 init.sql 写了 1600，应为 80000）
ALTER TABLE model_configs ALTER COLUMN max_tokens SET DEFAULT 80000;

-- ============================================
-- knowledge_queries 表补列
-- ============================================
ALTER TABLE knowledge_queries ADD COLUMN IF NOT EXISTS hit_results  JSONB DEFAULT '[]'::jsonb;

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
-- 完成
-- ============================================
DO $$
BEGIN
    RAISE NOTICE '迁移完成：缺失列已补充';
END $$;
