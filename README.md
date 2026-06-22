# Qianzhi

本仓库当前的模型配置已经从单条配置升级为按模型类型管理的目录。

## 模型配置

模型供应商页现在支持三类默认供应商入口：

- `openai`
- `anthropic`
- `ollama`

每个供应商下可维护三类模型：

- `llm`
- `text-embedding`
- `rerank`

保存链路：

1. 前端页面保存到 `apps/web/app/api/model-catalog/route.ts`
2. 前端路由转发到后端 `backend/app/api/v1/model.py`
3. 后端写入数据库表 `model_configs`

## 数据库字段

`model_configs` 当前新增字段：

- `model_type`
- `name`
- `is_full_url`
- `is_default`
- `enabled`

数据库启动时会自动补字段并创建索引，定义在：

- `backend/sql/init.sql`
- `backend/app/main.py`

## 运行时取值规则

- 聊天、Agent、工作流默认读取 `llm`
- 知识库嵌入默认读取 `text-embedding`
- `rerank` 预留给后续检索重排模块

## 测试连接

模型卡片上的 `测试连接` 会按模型类型调用不同测试逻辑：

- `llm`：聊天补全测试
- `text-embedding`：embedding 测试
- `rerank`：重排测试

## 当前页面能力

- 模型供应商页已拆成独立设置页，不再复用工作台侧边栏
- 支持供应商级凭据和模型级配置
- 支持模型新增、编辑、删除、测试连接
- 支持模型地址两种模式：
  - 根地址补全模式
  - 完整地址直连模式
- 默认保留 `openai`、`anthropic`、`ollama` 三个供应商入口

### 地址填写规则

- 默认模式：填写服务根地址，通常到 `/v1`，由后端按模型类型补全具体请求路径
- 完整地址模式：打开“完整地址”开关后，填写内容会被当作最终请求地址，后端不再补全路径
