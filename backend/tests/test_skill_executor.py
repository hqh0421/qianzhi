"""Skill 工具执行器单元测试。

覆盖:
- YAML frontmatter 解析
- 参数占位符提取
- 参数替换
- Skill 内容加载 (inline / filePath)
- Skill entry 解析 (按名称 / 默认)
- load_user_skill 工具

运行:
    cd backend
    python -m pytest tests/test_skill_executor.py -v
"""

from __future__ import annotations

import pytest

from app.config import settings
from app.core.agent.dynamic_tools.executors.skill_executor import (
    _load_skill_content,
    _normalize_skill_entry,
    _resolve_skill_entry,
    apply_skill_params,
    execute_skill_tool,
    extract_skill_params,
    parse_frontmatter,
)


@pytest.fixture
def sample_skill_content():
    """返回一个带 frontmatter 和参数占位符的 skill 内容。"""
    return """---
name: code-reviewer
description: 代码审查助手
version: 1.0
---

# {{role}} 审查指南

你是一个专业的代码审查助手，请按照以下规范审查代码：

## 审查重点
- 语言: {{language}}
- 重点检查: {{focus_areas}}

## 审查步骤
1. 检查代码结构和命名规范
2. 检查潜在的 bug 和安全问题
3. 检查性能优化机会
4. 给出改进建议

## 输出格式
请以 markdown 格式输出审查结果，包含:
- 严重程度 (🔴 高 / 🟡 中 / 🟢 低)
- 文件位置和行号
- 问题描述和修复建议
"""


@pytest.fixture
def sample_skill_without_frontmatter():
    """返回一个没有 frontmatter 的 skill 内容。"""
    return """你是一个 {{assistant_role}}。

你的任务是帮助用户 {{task_description}}。

请遵循以下规则:
1. {{rule_1}}
2. {{rule_2}}
3. {{rule_3}}
"""


# ---------------------------------------------------------------------------
# Frontmatter 解析
# ---------------------------------------------------------------------------

class TestFrontmatterParsing:
    """YAML frontmatter 解析测试。"""

    def test_parse_with_frontmatter(self, sample_skill_content):
        metadata, body = parse_frontmatter(sample_skill_content)
        assert metadata["name"] == "code-reviewer"
        assert metadata["description"] == "代码审查助手"
        assert metadata["version"] == "1.0"
        assert "{{role}}" in body
        assert body.startswith("# ")

    def test_parse_without_frontmatter(self, sample_skill_without_frontmatter):
        metadata, body = parse_frontmatter(sample_skill_without_frontmatter)
        assert metadata == {}
        assert body == sample_skill_without_frontmatter

    def test_parse_empty_string(self):
        metadata, body = parse_frontmatter("")
        assert metadata == {}
        assert body == ""

    def test_parse_dash_in_content_not_frontmatter(self):
        """确保内容中的 --- 不会被误解析为 frontmatter。"""
        content = "Hello\n---\nWorld"
        metadata, body = parse_frontmatter(content)
        assert metadata == {}
        assert body == content  # frontmatter 要求第一行就是 ---

    def test_parse_standard_claude_code_skill_format(self):
        """测试 Claude Code 风格的 skill 文件格式。"""
        content = """---
name: my-skill
description: A test skill
allowed-tools: Read, Write, Bash
---

# Skill Instructions

You are an expert at {{task}}. Follow these rules:

1. Always check {{precondition}} before proceeding
2. Output results in {{format}} format
"""
        metadata, body = parse_frontmatter(content)
        assert metadata["name"] == "my-skill"
        assert metadata["description"] == "A test skill"
        assert metadata["allowed-tools"] == "Read, Write, Bash"
        assert "{{task}}" in body
        assert "{{precondition}}" in body
        assert "{{format}}" in body


# ---------------------------------------------------------------------------
# 参数提取
# ---------------------------------------------------------------------------

class TestExtractSkillParams:
    """参数占位符提取测试。"""

    def test_extract_params(self, sample_skill_content):
        params = extract_skill_params(sample_skill_content)
        assert "role" in params
        assert "language" in params
        assert "focus_areas" in params

    def test_extract_params_no_params(self):
        params = extract_skill_params("Hello world, no params here.")
        assert params == set()

    def test_extract_params_multiple_occurrences(self):
        """验证重复出现的参数只记录一次。"""
        text = "{{name}} {{name}} {{name}}"
        params = extract_skill_params(text)
        assert params == {"name"}


# ---------------------------------------------------------------------------
# 参数替换
# ---------------------------------------------------------------------------

class TestApplySkillParams:
    """参数替换测试。"""

    def test_replace_params(self, sample_skill_content):
        _, body = parse_frontmatter(sample_skill_content)
        result = apply_skill_params(body, {
            "role": "安全审计师",
            "language": "Python",
            "focus_areas": "SQL注入、XSS、权限校验",
        })
        assert "安全审计师" in result
        assert "Python" in result
        assert "SQL注入、XSS、权限校验" in result
        assert "{{role}}" not in result
        assert "{{language}}" not in result
        assert "{{focus_areas}}" not in result

    def test_missing_params_kept(self, sample_skill_content):
        """未提供的参数保留原样。"""
        _, body = parse_frontmatter(sample_skill_content)
        result = apply_skill_params(body, {"role": "测试"})
        assert "测试" in result
        assert "{{language}}" in result  # 未提供，保留
        assert "{{focus_areas}}" in result  # 未提供，保留

    def test_none_value_becomes_empty(self):
        """None 值替换为空字符串。"""
        result = apply_skill_params("Hello {{name}}!", {"name": None})
        assert result == "Hello !"

    def test_nested_payload_access(self):
        """测试嵌套 payload 访问: {{payload.field}}。"""
        text = "User: {{payload.name}}, Age: {{payload.age}}"
        result = apply_skill_params(text, {"payload": {"name": "Alice", "age": "30"}})
        assert "Alice" in result
        assert "30" in result

    def test_no_params(self):
        result = apply_skill_params("Hello world", {"name": "test"})
        assert result == "Hello world"


# ---------------------------------------------------------------------------
# Skill entry 解析
# ---------------------------------------------------------------------------

class TestSkillEntryResolution:
    """Skill entry 解析测试。"""

    def test_normalize_dict_entry(self):
        entry = _normalize_skill_entry({"content": "hello", "version": "1"})
        assert entry["content"] == "hello"

    def test_normalize_string_entry(self):
        entry = _normalize_skill_entry("plain text skill")
        assert entry == {"content": "plain text skill"}

    def test_normalize_empty(self):
        assert _normalize_skill_entry(None) == {}
        assert _normalize_skill_entry(123) == {}

    def test_resolve_by_name(self):
        config = {
            "skills": {
                "reviewer": {"content": "review skill"},
                "writer": {"content": "write skill"},
            }
        }
        name, entry = _resolve_skill_entry(config, {"skill_name": "reviewer"})
        assert name == "reviewer"
        assert entry["content"] == "review skill"

    def test_resolve_default(self):
        config = {"content": "default skill"}
        name, entry = _resolve_skill_entry(config, {})
        assert name == "skill"
        assert entry["content"] == "default skill"

    def test_resolve_not_found(self):
        config = {"skills": {"a": {"content": "a"}}}
        name, entry = _resolve_skill_entry(config, {"skill_name": "b"})
        assert name == "b"
        assert entry == {}


# ---------------------------------------------------------------------------
# Skill 内容加载
# ---------------------------------------------------------------------------

class TestLoadSkillContent:
    """Skill 内容加载测试。"""

    def test_load_inline_content(self):
        content, source, metadata = _load_skill_content(
            {"content": "Hello {{name}}"},
            {"name": "World"},
        )
        # _load_skill_content 返回原始内容（参数替换在 execute_skill_tool 中完成）
        assert content == "Hello {{name}}"
        assert source == "inline"
        assert metadata == {}

    def test_load_inline_with_frontmatter(self):
        content, source, metadata = _load_skill_content(
            {"content": "---\nname: test\n---\nHello {{name}}"},
            {"name": "World"},
        )
        # _load_skill_content 返回原始内容，不替换参数
        assert content == "Hello {{name}}"
        assert source == "inline"
        assert metadata["name"] == "test"

    def test_load_file_path(self, tmp_path, monkeypatch):
        """测试从文件路径加载 skill。文件需在 workspace 内。"""
        monkeypatch.setattr(settings, "workspace_files_root", str(tmp_path))
        skill_file = tmp_path / "test_skill_load.md"
        skill_file.write_text("---\nname: file-skill\n---\nFile content: {{param}}", encoding="utf-8")

        content, source, metadata = _load_skill_content(
            {"filePath": "test_skill_load.md"},
            {"param": "test_value"},
        )
        # _load_skill_content 返回原始内容（文件路径不会经过 render_value）
        assert "{{param}}" in content
        assert metadata["name"] == "file-skill"

    def test_load_no_content_or_file(self):
        with pytest.raises(ValueError, match="content or filePath"):
            _load_skill_content({}, {})


# ---------------------------------------------------------------------------
# execute_skill_tool 集成测试
# ---------------------------------------------------------------------------

class TestExecuteSkillTool:
    """execute_skill_tool 集成测试。"""

    @pytest.mark.asyncio
    async def test_execute_basic_skill(self):
        result = await execute_skill_tool(
            "test_skill",
            {"name": "test_skill", "content": "You are a {{role}} assistant."},
            {"role": "code review"},
        )
        assert result.ok is True
        assert "code review" in result.data["content"]
        assert result.data["skillName"] == "test_skill"

    @pytest.mark.asyncio
    async def test_execute_skill_with_frontmatter(self):
        result = await execute_skill_tool(
            "qa_skill",
            {
                "content": "---\nname: qa\nversion: 2.0\n---\nQA task: {{task}}",
            },
            {"task": "test login flow"},
        )
        assert result.ok is True
        assert "test login flow" in result.data["content"]
        assert result.data["metadata"]["name"] == "qa"
        assert result.data["metadata"]["version"] == "2.0"

    @pytest.mark.asyncio
    async def test_execute_skill_by_name(self):
        result = await execute_skill_tool(
            "multi_skill",
            {
                "skills": {
                    "translator": {"content": "Translate to {{language}}: {{text}}"},
                    "summarizer": {"content": "Summarize: {{text}}"},
                }
            },
            {"skill_name": "translator", "language": "zh", "text": "Hello"},
        )
        assert result.ok is True
        assert "zh" in result.data["content"]
        assert "Hello" in result.data["content"]

    @pytest.mark.asyncio
    async def test_execute_skill_not_found(self):
        result = await execute_skill_tool(
            "missing_skill",
            {"skills": {"a": {"content": "a"}}},
            {"skill_name": "nonexistent"},
        )
        assert result.ok is False
        assert "not found" in result.errors[0].lower()

    @pytest.mark.asyncio
    async def test_execute_skill_missing_params_kept(self):
        """未提供的参数保留原样，skill 仍然 ok=True。"""
        result = await execute_skill_tool(
            "partial_skill",
            {"content": "Task: {{task}}, Format: {{format}}"},
            {"task": "analyze"},
        )
        assert result.ok is True
        assert "analyze" in result.data["content"]
        assert "{{format}}" in result.data["content"]  # 保留
        assert result.data["params"] == ["format", "task"]

    @pytest.mark.asyncio
    async def test_execute_skill_returns_params_list(self):
        result = await execute_skill_tool(
            "param_skill",
            {"content": "{{a}} {{b}} {{c}}"},
            {"a": "1", "b": "2", "c": "3"},
        )
        assert result.ok is True
        assert result.data["params"] == ["a", "b", "c"]


# ---------------------------------------------------------------------------
# 开源 Skill 兼容性测试
# ---------------------------------------------------------------------------

class TestOpenSourceSkillCompatibility:
    """测试与开源 Skill 格式的兼容性。"""

    def test_claude_code_skill_format(self):
        """测试 Claude Code 风格的 skill 文件。

        Claude Code skills 使用 YAML frontmatter + markdown body 格式。
        """
        claude_skill = """---
name: web-researcher
description: Research topics on the web and produce reports
allowed-tools: WebSearch, WebFetch, Write
model: claude-sonnet-5
---

# Web Researcher

You are a web research specialist. Your task is to research {{topic}} and produce a comprehensive report.

## Steps
1. Search for information about {{topic}} using multiple queries
2. Fetch and read the most relevant pages
3. Synthesize findings into a structured report
4. Save the report to {{output_file}}

## Output Format
The report should be in {{format}} format with the following sections:
- Executive Summary
- Key Findings
- Detailed Analysis
- Sources
"""
        metadata, body = parse_frontmatter(claude_skill)
        assert metadata["name"] == "web-researcher"
        assert metadata["description"] == "Research topics on the web and produce reports"
        assert metadata["allowed-tools"] == "WebSearch, WebFetch, Write"

        params = extract_skill_params(body)
        assert "topic" in params
        assert "output_file" in params
        assert "format" in params

        rendered = apply_skill_params(body, {
            "topic": "AI safety",
            "output_file": "report.md",
            "format": "markdown",
        })
        assert "AI safety" in rendered
        assert "report.md" in rendered
        assert "markdown" in rendered

    def test_cursor_rule_format(self):
        """测试 Cursor Rules 风格的 skill 文件。

        Cursor 的 .cursorrules / .mdc 文件使用特定格式，但也可以
        转换为我们的 frontmatter 格式。
        """
        cursor_rule = """---
name: api-designer
description: Design REST APIs following best practices
globs: ["**/*.ts", "**/*.py"]
---

# API Designer

When designing APIs for {{project}}, follow these rules:

1. Use RESTful conventions
2. Version all endpoints ({{api_version}})
3. Include proper error handling
4. Document with OpenAPI spec
"""
        metadata, body = parse_frontmatter(cursor_rule)
        assert metadata["name"] == "api-designer"
        assert metadata["globs"] == '["**/*.ts", "**/*.py"]'

        params = extract_skill_params(body)
        assert "project" in params
        assert "api_version" in params

    def test_github_copilot_instructions_format(self):
        """测试 GitHub Copilot 自定义指令格式。

        GitHub Copilot 的 .github/copilot-instructions.md 使用纯 markdown，
        可以包装为我们的 skill 格式。
        """
        copilot_instructions = """---
name: copilot-default
description: Default coding instructions
---

# Coding Instructions

- Always use TypeScript strict mode
- Prefer functional components over class components
- Use {{testing_framework}} for tests
- Follow the {{style_guide}} style guide
"""
        metadata, body = parse_frontmatter(copilot_instructions)
        assert metadata["name"] == "copilot-default"

        params = extract_skill_params(body)
        assert "testing_framework" in params
        assert "style_guide" in params


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
