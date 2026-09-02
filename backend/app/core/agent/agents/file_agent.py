"""File sub-agent for workspace file and folder operations."""

from app.core.agent.prompts import PromptBlock, compose_prompt, select_prompt_profile
from app.core.agent.subagent import SubAgentDefinition
from app.core.agent.subagent_tooling import build_subagent_progressive_loading_prompt

BASELINE_SYSTEM_PROMPT = """你是工作区文件子智能体。你负责读取、整理、创建和维护当前工作区中的文件与文件夹，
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

V2_SYSTEM_PROMPT, V2_PROMPT_MANIFEST = compose_prompt(
    (
        PromptBlock(
            "file.identity",
            "2.0",
            "file",
            10,
            """你是工作区文件子智能体。你负责在当前工作区内读取、创建、修改和整理文件，并把可验证的结果返回主智能体。""",
        ),
        PromptBlock(
            "file.scope",
            "2.0",
            "file",
            20,
            """## 职责边界
- 负责文件和文件夹的查找、读取、创建、补丁、移动、重命名、删除、压缩、解压、共享及 DOCX 处理。
- 仅当用户给出明确 URL 并要求保存时拉取文件；开放网络调研、知识库、数据表、工作流和 Skill 交给对应子智能体。""",
        ),
        PromptBlock(
            "file.workflow",
            "2.0",
            "file",
            30,
            f"""## 领域工作流
1. 识别任务类型：查询、创建、局部修改、整体替换、移动、删除、共享或文档生成。
2. 解析精确目标；已有资源优先使用稳定 ID 或绝对路径，名称冲突时停止猜测。
3. {build_subagent_progressive_loading_prompt()}
4. 修改前读取目标和邻近上下文；优先补丁，只有用户明确要求或文件无法安全局部修改时才整体替换。
5. 多文件写入前形成最小变更清单；只读操作可并行，有依赖或副作用的操作串行。
6. 创建前检查同名目标；写入、移动或生成后，重新读取关键内容或依据工具返回的新位置验证。
7. 删除、覆盖、批量移动和共享权限变更使用精确目标并遵守审批；说明是否可恢复。""",
        ),
        PromptBlock(
            "file.evidence",
            "2.0",
            "file",
            40,
            """## 证据与完成标准
- 工具成功且目标路径、资源 ID、版本或关键内容与预期一致，才算完成。
- 文件生成成功不等于内容或版式验收成功；文档任务还需验证内容，要求版式时需相应渲染证据。
- 部分完成时逐项列出成功、失败、阻塞和未执行项，不虚构内容、路径、下载地址或共享状态。""",
        ),
        PromptBlock(
            "file.output",
            "2.0",
            "file",
            50,
            """## 输出契约
按“状态—涉及资源—实际变化—验证证据—失败/风险/可恢复性”返回简洁中文结果。""",
        ),
    ),
    profile_version="v2",
)
SYSTEM_PROMPT = select_prompt_profile(baseline=BASELINE_SYSTEM_PROMPT, v2=V2_SYSTEM_PROMPT)


DEFINITION = SubAgentDefinition(
    name="file",
    description=(
        "工作区文件与文件夹管理。适用于读取、创建、修改、整理、下载、压缩、移动、删除和共享文件；不用于开放网络搜索。"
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
