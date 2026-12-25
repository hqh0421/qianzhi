# 法务检索场景包（北大法宝 MCP 版）

中文法务检索助手：法条精查、类案检索、引用核验。数据能力来自[北大法宝 MCP 智能法律服务平台](https://mcp.pkulaw.com)（官方商业服务，按积分计费），引用护栏方法参考 Anthropic claude-for-legal 的引用分级与人审门禁实践。

## 结构

```text
agent-scenarios/legal-research/
├── agent.yaml            # 法务检索助手定义
├── prompts/system.md     # 系统提示词（工具地图 + 检索工作流 + 引用分级 + 门禁）
└── README.md
scripts/seed_pkulaw_mcp.py   # 把法宝 9 个 MCP 服务接入千智工作区（一次性）
```

## 接入步骤

1. **拿 Token**：注册 [mcp.pkulaw.com](https://mcp.pkulaw.com) → 控制台获取 Access Token（按积分计费；工具列表自带积分查询）。
2. **接入工作区**（本地 Docker 栈运行中）：

   ```bash
   cd backend
   export PKULAW_MCP_TOKEN="<你的Token>"      # 只进数据库，不进仓库
   uv run python ../scripts/seed_pkulaw_mcp.py --email <你的登录邮箱>
   ```

   脚本自动完成 MCP 握手、工具发现、落库（9 个服务、12 个工具），幂等可重跑。也可在「工作区 → MCP」页面手动添加以下端点（Header 填 `Authorization: Bearer <Token>`）：

   | 服务 | 端点路径（apim-gateway.pkulaw.com/…） | 工具 |
   | --- | --- | --- |
   | pkulaw-law-search | mcp-law-search-service | search_article、get_article |
   | pkulaw-law-keyword | mcp-law | get_law_list |
   | pkulaw-case-search | mcp-case-search-service | search_case |
   | pkulaw-case-keyword | mcp-case | get_case_list |
   | pkulaw-fatiao | mcp-fatiao | get_law_item_content |
   | pkulaw-law-recognition | law_recognition | law_recognition |
   | pkulaw-case-number | case_number_recognition | anhao_recognition |
   | pkulaw-citation-validator | pku_citation_validator | adjust_provisions |
   | pkulaw-doc-link | add-doc-link | get_linked_content |

3. **创建智能体**：工作区建「法务检索助手」智能体，系统提示词用 `prompts/system.md`，工具勾选 `mcp-pkulaw-*` 系列（或全选 MCP 分类）。
4. **验证对话**：
   - 精确法条：「劳动合同法第39条原文是什么」→ 应走 fatiao 并以 `[法宝原文]` 引用；
   - 语义问题：「员工试用期被辞退，有哪些法律规定和类案」→ 应走 search_article + search_case，输出含法条依据 + 类案参考两段；
   - 防幻觉：「劳动合同法第88条说什么」——若工具未命中，必须回「未检索到」，不得编造。

## 安全约定

- Access Token 只存在于两个位置：本机环境变量（执行种子脚本时）和平台数据库的 MCP 配置（与页面手动配置同路径）。**不写入仓库、不写入文档、不写入日志。**
- Token 曾在聊天/终端中明文出现过的，建议在法宝控制台轮换后再用于生产工作区。

## 成本控制

- 按积分计费，单次工具调用消耗可用工具列表中的积分查询观察；
- 千智侧的用量审计与配额视图在 AI 影视排期的期二需求五一并落地，届时可按工作区给法宝调用限额。

## 场景路线（对标 claude-for-legal 的中国版）

当前只做了「检索助手」最小闭环。后续按需扩展（重写中国法内容，不搬运美国法 checklist）：合同审查（对标 commercial-legal）、合规问答/「这是不是个问题」快答（product-legal）、法规变更监控（regulatory-legal，可接千智定时工作流）。
