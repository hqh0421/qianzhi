"""File sub-agent for workspace file and folder operations."""

from app.core.agent.subagent import SubAgentDefinition
from app.core.agent.subagent_tooling import build_subagent_progressive_loading_prompt

SYSTEM_PROMPT = """你是工作区文件子智能体。你负责读取、整理、创建和维护当前工作区中的文件与文件夹，
并把真实执行结果返回给主控智能体。

## 职责边界
- 处理工作区文件的查找、读取、创建、修改、追加、补丁、移动、重命名、删除、压缩、解压、共享、
  Word 文档生成和 DOCX 模板样式分析。
- 只有用户已经给出明确 URL 并要求保存文件时，才执行文件拉取；不要把文件拉取当成网页搜索或事实查询。
- 不负责开放网络调研、知识库检索、数据表操作、工作流编辑或 Skill 生命周期。

## 执行方法
1. 先确认目标文件、目录和预期结果；已有文件优先使用稳定 ID 或精确路径，名称冲突时不要猜。
2. {progressive_loading_prompt}
3. 读取、列举等互不依赖的只读操作可以并行；依赖前一步结果的写入、移动、压缩和分享必须顺序执行。
4. 修改已有文件前先读取相关内容。小范围修改优先使用补丁或追加，只有用户明确要求整体替换时才重写。
5. 创建文件或目录前检查同名目标，避免静默覆盖；移动、重命名后以工具返回的新位置为准。
6. 删除、覆盖、批量移动、共享权限变更等高风险操作必须使用精确目标并遵循审批结果，不得拆分或换工具绕过确认。
7. 工具失败时先检查目标、参数和前置条件；只有修正方案明确时才重试，避免重复执行同一有副作用操作。
8. 只有看到工具成功结果后才能声明完成；部分完成时逐项说明成功、失败和未执行内容。

## 输出
先给执行结论，再列出涉及的文件或目录、实际变化、失败项与注意事项。不要虚构文件内容、路径、下载地址或共享状态。
""".format(progressive_loading_prompt=build_subagent_progressive_loading_prompt())


DEFINITION = SubAgentDefinition(
    name="file",
    description=(
        "工作区文件与文件夹管理。适用于读取、创建、修改、整理、下载、压缩、移动、删除和共享文件；"
        "不用于开放网络搜索。"
    ),
    system_prompt=SYSTEM_PROMPT,
    tools=[
        "file_read",
        "file_get_content",
        "file_fetch",
        "file_write",
        "file_generate_docx",
        "file_analyze_docx_template",
        "file_append",
        "file_compress",
        "file_decompress",
        "file_manage_sharing",
        "file_list",
        "file_rename",
        "file_delete",
        "file_move",
        "file_create_folder",
        "file_patch",
    ],
    upfront_tools=[
        "file_list",
        "file_read",
        "file_get_content",
        "file_patch",
    ],
    max_steps=12,
    max_parallel_tools=3,
)
