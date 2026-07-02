-- 迁移脚本：为 conversations 和 conversation_messages 表补上缺失的列
-- 在已有的旧版数据库上执行此脚本即可

-- conversations 补列
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS surface VARCHAR(50) NOT NULL DEFAULT 'workflow_copilot';
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS scope_type VARCHAR(32) NOT NULL DEFAULT 'workflow';
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS scope_id VARCHAR(128) NOT NULL DEFAULT '';
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS workspace_id VARCHAR(100);
ALTER TABLE conversations ADD COLUMN IF NOT EXISTS user_id VARCHAR(100);
ALTER TABLE conversations ALTER COLUMN id TYPE VARCHAR(80);
ALTER TABLE conversations ALTER COLUMN workflow_id DROP NOT NULL;
ALTER TABLE conversations ALTER COLUMN workflow_id TYPE VARCHAR(128);

-- 填充 scope_id
UPDATE conversations SET scope_id = workflow_id WHERE (scope_id IS NULL OR scope_id = '') AND workflow_id IS NOT NULL;

-- 删除旧的唯一约束（如果有），重建新的
ALTER TABLE conversations DROP CONSTRAINT IF EXISTS uq_conversations_workflow_key;
ALTER TABLE conversations DROP CONSTRAINT IF EXISTS uq_conversations_scope_key;
ALTER TABLE conversations ADD CONSTRAINT uq_conversations_scope_key UNIQUE (surface, scope_type, scope_id, key);

-- 索引
CREATE INDEX IF NOT EXISTS idx_conversations_surface_scope ON conversations(surface, scope_type, scope_id);
CREATE INDEX IF NOT EXISTS idx_conversations_workspace_id ON conversations(workspace_id);

-- conversation_messages 补列
ALTER TABLE conversation_messages ADD COLUMN IF NOT EXISTS surface VARCHAR(50) NOT NULL DEFAULT 'workflow_copilot';
ALTER TABLE conversation_messages ADD COLUMN IF NOT EXISTS scope_type VARCHAR(32) NOT NULL DEFAULT 'workflow';
ALTER TABLE conversation_messages ADD COLUMN IF NOT EXISTS scope_id VARCHAR(128) NOT NULL DEFAULT '';
ALTER TABLE conversation_messages ALTER COLUMN id TYPE VARCHAR(80);
ALTER TABLE conversation_messages ALTER COLUMN conversation_id TYPE VARCHAR(80);
ALTER TABLE conversation_messages ALTER COLUMN workflow_id DROP NOT NULL;
ALTER TABLE conversation_messages ALTER COLUMN workflow_id TYPE VARCHAR(128);

-- 填充 scope_id
UPDATE conversation_messages SET scope_id = workflow_id WHERE (scope_id IS NULL OR scope_id = '') AND workflow_id IS NOT NULL;

-- 索引
CREATE INDEX IF NOT EXISTS idx_conversation_messages_surface_scope ON conversation_messages(surface, scope_type, scope_id);
