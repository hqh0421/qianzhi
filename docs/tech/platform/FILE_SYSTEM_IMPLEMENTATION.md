# 文件系统技术实现

> 补充证据 / 需专项复核（2026-12-25）：非 V3 默认上下文；保留原始设计和验收记录供追溯。历史实现、旧版本状态及排期不作现行结论，使用前必须与 [现行索引](../../ACTIVE_DOCUMENTS.md)、当前代码和新验收核对。


> 文档元数据：文档版本 1.0｜适用产品版本 历史 V2（V3 待专项复核）｜状态 当前维护｜更新时间 2026-09-02｜上级入口 [技术架构总入口](../README.md)

更新时间：2026-08-23（补充删除前引用影响分析与并发确认门禁）

## 1. 概述

千智文件系统提供工作区级别的文件存储、管理和 Agent 工具操作能力，后端基于 MinIO（S3 兼容）对象存储，前端提供文件库管理页面。

所有新对象统一使用 `workspace/{workspace_id}/{domain}/...`。当前 domain 包括 `files`、`knowledge` 和 `temp`；后续新增 MinIO 资产必须复用统一对象键构造器。工作区名称可能修改或重名，因此只用于展示，存储权限边界使用稳定的 `workspace_id`。

核心能力：
- 工作区文件 CRUD（上传、列表、读取、重命名、移动、删除）
- 文件夹管理（创建、嵌套）
- 14 个 Agent 文件工具（对齐 Sim Copilot 服务端文件操作）
- 文件节点（工作流中可调用）
- 临时文件上传；对话附件直接创建正式工作区文件资产
- 删除前影响分析：知识库、工作流、用户智能体和会话附件元数据引用 + 确定性 `impactHash`

删除协议采用“查询影响 → 用户确认 → 携带相同 `impactHash` 删除”。服务端在引用集合变化时返回 409 和新影响快照，避免检查与删除之间的竞态；确认删除后，直接关联的知识库文档进入带恢复说明的 `error` 状态，不保留伪可用索引。

## 2. 架构

```text
前端文件库页面 (frontend/app/files/page.tsx)
  → /api/v1/files/* (API 路由)
  → FileService (backend/app/core/file_system/service.py)
  → FileStorageService (backend/app/core/file_system/storage.py)
  → ObjectStorageService (MinIO)

Agent 文件工具
  → AgentRuntime tool calling
  → core/agent/tools/file/* (14 个工具)
  → FileService / ObjectStorageService

主页面会话附件
  → POST /api/v1/files/upload-attachment
  → FileService.upload_file(context="chat_attachment")
  → workspace_files + workspace/{workspace_id}/files/... MinIO 对象
  → 会话携带真实 file_* ID
  → Agent 按 workspace_id + file_id 校验后下载并解析
```

## 3. 数据模型

### WorkspaceFile (`workspace_files` 表)

| 字段 | 类型 | 说明 |
| :--- | :--- | :--- |
| `id` | String(64) | 主键，格式 `file_{uuid_hex12}` |
| `workspace_id` | String(64) | 工作区 ID |
| `name` | String(500) | 文件名 |
| `key` | String(1000) | MinIO 对象 key，格式 `workspace/{ws_id}/files/{subfolder}/{file_id}_{name}` |
| `mime_type` | String(200) | MIME 类型，文件夹为 `folder` |
| `size` | BigInteger | 文件大小（字节），文件夹为 0 |
| `folder_id` | String(64) | 父文件夹 ID（null 表示根目录） |
| `context` | String(50) | 上下文标识，默认 `workspace` |
| `md5` | String(32) | 文件 MD5 校验值 |
| `metadata` | JSONB | 扩展元数据 |
| `created_by` | String(64) | 创建者 ID |
| `deleted_at` | DateTime | 软删除时间戳（null 表示未删除） |

索引：
- `idx_workspace_files_workspace` on `workspace_id`
- `idx_workspace_files_folder` on `folder_id`
- `idx_workspace_files_ws_deleted` on (`workspace_id`, `deleted_at`)

## 4. 存储层

### MinIO 对象存储

- 存储路径：`workspace/{workspace_id}/files/{subfolder}/{file_id}_{safe_name}`
- 子文件夹通过 `folder_id` 关联，MinIO key 中包含子文件夹路径
- 临时文件：`workspace/{workspace_id}/temp/{file_id}_upload.{ext}`（最大 50MB）
- 新对话附件：与文件库一致，使用 `workspace/{workspace_id}/files/{file_id}_{safe_name}`，数据库标记 `context=chat_attachment`、`metadata.source=chat_attachment`
- 历史对话附件：旧 `chat_attachments/{date}/...` 没有可验证的工作区归属，生产 Agent 请求会要求用户重新上传，不允许它绕过当前工作区边界

### FileStorageService

`backend/app/core/file_system/storage.py`

- `upload_file(workspace_id, file_id, filename, data, mime_type, subfolder)` → key
- `download_file(key)` → bytes
- `delete_file(key)` → None
- `get_presigned_url(key, expires_hours=24)` → URL
- `ensure_bucket()` → None

## 5. 文件服务 (FileService)

`backend/app/core/file_system/service.py`

### 核心方法

| 方法 | 说明 |
| :--- | :--- |
| `upload_file()` | 上传文件到 MinIO + 创建 DB 记录，支持文件夹嵌套 |
| `list_files()` | 分页列表，支持文件夹过滤、关键词搜索、软删除过滤 |
| `get_file()` | 按 ID 获取文件记录 |
| `get_file_content(file_id)` | 校验文件记录后从 MinIO 下载原始 bytes |
| `update_file_content()` | 覆盖写入文件内容（删除旧 key，上传新 key） |
| `rename_file()` | 重命名（重新上传到新 key，删除旧 key） |
| `move_file()` | 移动到目标文件夹 |
| `delete_file()` | 软删除（设置 `deleted_at`） |
| `permanent_delete_file()` | 永久删除（DB + MinIO） |
| `create_folder()` | 创建文件夹（DB 记录，不占存储） |
| `create_file()` | 创建新文件（上传内容 + DB 记录） |
| `download_as_temp()` | 下载到临时文件（供解析器使用） |

### 关键设计决策

- **重命名 = 重新上传**：MinIO 不支持直接重命名，通过 "下载 → 新 key 上传 → 删除旧 key" 实现
- **软删除**：`delete_file()` 仅设置 `deleted_at`，`permanent_delete_file()` 才彻底删除
- **文件夹为 DB 记录**：`mime_type="folder"`, `size=0`, `key=""`，无需存储操作
- **子文件夹路径**：通过 `_extract_subfolder()` 从 MinIO key 中解析子目录名
- **工作区授权**：API 和 Agent 读取必须传递已验证的 `workspace_id`；聊天附件的新 `file_*` ID 不能靠客户端 URL 绕过归属校验
- **会话附件资产化**：聊天上传与文件库共用 `workspace_files`，因此文件工具、文件库页面和 Agent 附件解析使用同一个身份

## 6. Agent 文件工具（14 个）

`backend/app/core/agent/tools/file/`

对齐 Sim Copilot 服务端文件操作，所有工具 executor 签名为 `(payload: dict, session=None) -> AgentToolExecutionResult`。

| 工具 | 文件 | 说明 |
| :--- | :--- | :--- |
| `file_read` | `file_read.py` | 读取文件元数据 |
| `file_get_content` | `file_get_content.py` | 提取文件文本内容 |
| `file_write` | `file_write.py` | 创建文件（支持 `content_type` 参数） |
| `file_fetch` | `file_fetch.py` | 从 URL 下载文件（支持 `headers` 认证） |
| `file_append` | `file_append.py` | 追加内容到文件末尾 |
| `file_compress` | `file_compress.py` | 压缩文件/目录 |
| `file_decompress` | `file_decompress.py` | 解压文件 |
| `file_rename` | `file_rename.py` | 重命名文件 |
| `file_delete` | `file_delete.py` | 删除文件 |
| `file_move` | `file_move.py` | 移动文件到目标文件夹 |
| `file_list` | `file_list.py` | 列出目录文件 |
| `file_create_folder` | `file_create_folder.py` | 创建文件夹 |
| `file_patch` | `file_patch.py` | 文件编辑（search_replace / anchored 两种模式） |
| `file_manage_sharing` | `file_manage_sharing.py` | 管理文件分享权限 |

### 与 Sim 对齐状态

| 操作 | Sim | 千智 |
| :--- | :--- | :--- |
| 读取元数据 | `file_read` | `file_read` |
| 提取文本 | `file_get_content` | `file_get_content` |
| URL 下载 | `file_fetch` | `file_fetch` |
| 创建文件 | `file_write` | `file_write` |
| 追加内容 | `file_append` | `file_append` |
| 压缩 | `file_compress` | `file_compress` |
| 解压 | `file_decompress` | `file_decompress` |
| 分享管理 | `file_manage_sharing` | `file_manage_sharing` |
| 重命名 | `workspace_file(rename)` | `file_rename` |
| 删除 | `workspace_file(delete)` | `file_delete` |
| 移动 | - | `file_move` |
| 列表 | - | `file_list` |
| 创建文件夹 | `file-folders(create)` | `file_create_folder` |
| Patch 编辑 | `workspace_file(patch)` | `file_patch` |

## 7. 文件节点

`backend/app/core/nodes/handlers/_file.py`

工作流中的文件节点，支持以下操作：
- `read` — 读取文件内容
- `write` — 写入文件
- `list` — 列出文件
- `delete` — 删除文件

## 8. API 路由

`backend/app/api/v1/file.py` (`/api/v1/files`)

| 端点 | 方法 | 说明 |
| :--- | :--- | :--- |
| `/files/upload` | POST | 上传当前工作区临时文件（`workspace/{workspace_id}/temp/`，最大 50MB） |
| `/files/upload-attachment` | POST | 上传对话附件并创建正式 `workspace_files` 资产（最大 50MB） |
| `/files/temp` | DELETE | 只清理当前工作区的临时文件 |
| `/files/workspace/upload` | POST | 上传到工作区文件库（最大 100MB） |
| `/files/workspace/list` | GET | 列出工作区文件（支持文件夹、搜索、分页） |
| `/files/workspace/{file_id}` | GET | 获取文件元数据 |
| `/files/workspace/{file_id}/content` | GET | 读取文件文本内容 |
| `/files/workspace/{file_id}/content` | PUT | 覆盖写入文件内容 |
| `/files/workspace/{file_id}/rename` | PATCH | 重命名文件 |
| `/files/workspace/{file_id}/move` | PATCH | 移动文件 |
| `/files/workspace/{file_id}` | DELETE | 永久删除 |
| `/files/workspace/create` | POST | 创建文本文件 |
| `/files/workspace/folder` | POST | 创建文件夹 |
| `/files/workspace/{file_id}/download` | GET | 获取 presigned 下载 URL |

## 9. 前端页面

`frontend/app/files/page.tsx`

- 文件/文件夹浏览器，支持面包屑导航和文件夹钻取
- 视觉结构与知识库管理页一致：浅灰背景、居中内容区、标题区和白色卡片面板
- 表格展示：文件名（带图标）、大小、类型标签、创建日期、操作
- 会话上传文件显示“会话上传”来源标签
- 操作：上传文件、新建文件、新建文件夹、删除
- 内联文本编辑器（支持 txt/md/json/yaml/xml/csv/js/ts/py/go 等）
- 文件类型检测（`getFileTypeInfo` / `getFileIcon` / `isEditable`）
- 防抖搜索（300ms 延迟）

## 10. 相关文件

- `backend/app/core/file_system/service.py` — 文件 CRUD 服务
- `backend/app/core/file_system/storage.py` — MinIO 存储包装
- `backend/app/core/file_system/schemas.py` — Pydantic 模式
- `backend/app/models/workspace_file.py` — ORM 模型
- `backend/app/api/v1/file.py` — API 路由
- `backend/app/core/agent/tools/file/` — 14 个 Agent 文件工具
- `backend/app/core/nodes/handlers/_file.py` — 工作流文件节点
- `backend/app/services/object_storage_service.py` — MinIO 底层服务
- `frontend/app/files/page.tsx` — 前端文件库页面
