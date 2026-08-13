"""pytest 配置和共享 fixtures。

用法:
    cd backend
    python -m pytest ../tests/ -v
"""

import os
import sys
from pathlib import Path

# 确保 backend 在 Python path 中
backend_dir = Path(__file__).resolve().parent.parent / "backend"
sys.path.insert(0, str(backend_dir))

# 将 tests 目录自身也加入 path（方便导入 test helpers）
tests_dir = Path(__file__).resolve().parent
sys.path.insert(0, str(tests_dir))

import pytest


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


@pytest.fixture
def sample_mcp_initialize_response():
    """返回一个标准的 MCP initialize 响应。"""
    return {
        "jsonrpc": "2.0",
        "id": "test-123",
        "result": {
            "protocolVersion": "2024-11-05",
            "capabilities": {
                "tools": {},
            },
            "serverInfo": {
                "name": "test-server",
                "version": "1.0.0",
            },
        },
    }


@pytest.fixture
def sample_mcp_tools_list_response():
    """返回一个标准的 MCP tools/list 响应。"""
    return {
        "jsonrpc": "2.0",
        "id": "test-456",
        "result": {
            "tools": [
                {
                    "name": "read_file",
                    "description": "Read a file from the filesystem",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string", "description": "File path"},
                        },
                        "required": ["path"],
                    },
                },
                {
                    "name": "write_file",
                    "description": "Write content to a file",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "path": {"type": "string", "description": "File path"},
                            "content": {"type": "string", "description": "File content"},
                        },
                        "required": ["path", "content"],
                    },
                },
                {
                    "name": "search_code",
                    "description": "Search code in the project",
                    "inputSchema": {
                        "type": "object",
                        "properties": {
                            "query": {"type": "string", "description": "Search query"},
                            "max_results": {"type": "integer", "description": "Max results"},
                        },
                        "required": ["query"],
                    },
                },
            ],
        },
    }


@pytest.fixture
def sample_mcp_tool_call_response():
    """返回一个标准的 MCP tools/call 响应。"""
    return {
        "jsonrpc": "2.0",
        "id": "test-789",
        "result": {
            "content": [
                {
                    "type": "text",
                    "text": "File content here...",
                },
            ],
            "isError": False,
        },
    }


@pytest.fixture
def sample_mcp_error_response():
    """返回一个 MCP 错误响应。"""
    return {
        "jsonrpc": "2.0",
        "id": "test-999",
        "error": {
            "code": -32602,
            "message": "Invalid params",
            "data": {"details": "Missing required parameter: path"},
        },
    }