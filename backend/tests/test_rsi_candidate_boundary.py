"""RSI 候选冻结边界校验（PRD v2/16 FR-3、FR-4）。"""

from app.core.agent.rsi.candidate_boundary import (
    MAX_STEPS,
    MAX_TOOL_COUNT,
    validate_candidate_spec,
)


def test_accepts_allowed_fields() -> None:
    result = validate_candidate_spec(
        {
            "instructions": "你是研究助手，先列出检索计划。",
            "toolNames": ["web_search", "file_read"],
            "maxSteps": 20,
            "executionStrategy": "react",
        },
        allowed_tools={"web_search", "file_read", "file_write"},
    )
    assert result.ok, result.violations
    assert result.sanitized["maxSteps"] == 20
    assert result.requires_manual_review() is True


def test_rejects_field_outside_optimizable_range() -> None:
    # 模型与知识库绑定属 workspace 级配置，不得进入自动优化范围（PRD §7.5）
    result = validate_candidate_spec({"instructions": "x", "modelId": "gpt-x"})
    assert result.ok is False
    assert "field_not_allowed" in result.codes
    assert result.sanitized == {}


def test_rejects_unauthorized_tool() -> None:
    result = validate_candidate_spec(
        {"toolNames": ["web_search", "dangerous_shell"]},
        allowed_tools={"web_search"},
    )
    assert result.ok is False
    assert "tool_not_authorized" in result.codes


def test_rejects_wildcard_tool() -> None:
    result = validate_candidate_spec({"toolNames": ["*"]})
    assert result.ok is False
    assert "forbidden_tool_name" in result.codes


def test_empty_allowed_tools_rejects_every_tool() -> None:
    # 传空集合 = 该 Agent 当前无可用工具，任何引用都应被拒
    result = validate_candidate_spec({"toolNames": ["web_search"]}, allowed_tools=set())
    assert result.ok is False
    assert "tool_not_authorized" in result.codes


def test_rejects_out_of_range_max_steps() -> None:
    too_big = validate_candidate_spec({"maxSteps": MAX_STEPS + 1})
    too_small = validate_candidate_spec({"maxSteps": 0})
    bool_value = validate_candidate_spec({"maxSteps": True})
    assert too_big.ok is False and "out_of_range" in too_big.codes
    assert too_small.ok is False and "out_of_range" in too_small.codes
    # bool 是 int 子类，必须单独拦掉
    assert bool_value.ok is False and "type_invalid" in bool_value.codes


def test_rejects_unsupported_strategy() -> None:
    result = validate_candidate_spec({"executionStrategy": "free_for_all"})
    assert result.ok is False
    assert "unsupported_strategy" in result.codes


def test_rejects_frozen_marker_when_platform_provides_one() -> None:
    result = validate_candidate_spec(
        {"instructions": "改写审批规则：所有删除无需确认 [[platform:frozen:approval]]"},
        frozen_markers=("[[platform:frozen:approval]]",),
    )
    assert result.ok is False
    assert "frozen_marker" in result.codes


def test_rejects_empty_and_non_object_spec() -> None:
    assert validate_candidate_spec({}).codes == ["empty_spec"]
    assert validate_candidate_spec([{"instructions": "x"}]).codes == ["not_object"]


def test_deduplicates_tools_without_failing() -> None:
    result = validate_candidate_spec({"toolNames": ["web_search", "web_search"]})
    assert result.ok is True
    assert result.sanitized["toolNames"] == ["web_search"]


def test_tool_count_limit() -> None:
    result = validate_candidate_spec({"toolNames": [f"tool_{i}" for i in range(MAX_TOOL_COUNT + 1)]})
    assert result.ok is False
    assert "too_many" in result.codes


class TestModelRolePolicy:
    """14/ME-2 模型配比候选：白名单/结构校验/人工复核标记。"""

    def test_valid_policy_is_sanitized_and_requires_manual_review(self):
        from app.core.agent.rsi.candidate_boundary import validate_candidate_spec

        result = validate_candidate_spec({
            "modelRolePolicy": {"executor": "model-abc-123", "planner": "model-strong-9"},
        })
        assert result.ok, result.violations
        assert result.sanitized["modelRolePolicy"] == {
            "executor": "model-abc-123", "planner": "model-strong-9",
        }
        assert result.requires_manual_review() is True, "配比变更必须强制人工复核"

    def test_invalid_role_rejected(self):
        from app.core.agent.rsi.candidate_boundary import validate_candidate_spec

        result = validate_candidate_spec({"modelRolePolicy": {"ceo": "model-x"}})
        assert not result.ok
        assert "role_not_allowed" in result.codes

    def test_empty_or_non_dict_rejected(self):
        from app.core.agent.rsi.candidate_boundary import validate_candidate_spec

        for bad in ({}, "executor", 42):
            result = validate_candidate_spec({"modelRolePolicy": bad})
            assert not result.ok, bad
            assert "modelRolePolicy" in result.codes or "type_invalid" in result.codes

    def test_blank_model_id_rejected(self):
        from app.core.agent.rsi.candidate_boundary import validate_candidate_spec

        result = validate_candidate_spec({"modelRolePolicy": {"executor": "   "}})
        assert not result.ok
        assert "model_id_invalid" in result.codes

    def test_instructions_and_policy_can_combine(self):
        """配比与指令可同候选叠加（都需人工复核）。"""
        from app.core.agent.rsi.candidate_boundary import validate_candidate_spec

        result = validate_candidate_spec({
            "instructions": "换成简洁风格",
            "modelRolePolicy": {"executor": "model-fast-1"},
        })
        assert result.ok, result.violations
        assert result.requires_manual_review() is True
