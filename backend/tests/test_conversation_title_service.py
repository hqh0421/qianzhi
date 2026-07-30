from app.services.conversation_title_service import _sanitize_title


def test_sanitize_title_removes_numbering_and_markdown() -> None:
    assert _sanitize_title("1. **分析请求**：浙江采购公告") == "分析请求：浙江采购公告"


def test_sanitize_title_removes_model_title_prefix() -> None:
    assert _sanitize_title("对话标题：`浙江采购公告查询`") == "浙江采购公告查询"
