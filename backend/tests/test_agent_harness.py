from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from app.core.agent.harness import create_agent
from app.core.agent.harness.backends.mock import MockBackend
from app.core.agent.harness.scenarios import ScenarioLoader


def test_forex_scenario_package_loads_without_remote_discovery(tmp_path: Path) -> None:
    scenario_dir = tmp_path / "forex-assistant"
    (scenario_dir / "prompts").mkdir(parents=True)
    (scenario_dir / "prompts" / "system.md").write_text("You are a test assistant.\n", encoding="utf-8")
    (scenario_dir / "agent.yaml").write_text(
        "id: forex-assistant\n"
        "name: 外汇询价助手\n"
        "version: 1.0.0\n"
        "model: default-llm\n"
        "execution_mode: react\n"
        "max_steps: 12\n"
        "prompt:\n"
        "  file: prompts/system.md\n"
        "backend:\n"
        "  type: mock\n"
        "  scenario: nbyh_whxjfz\n"
        "  base_url: http://mock-server:4100\n"
        "subagents:\n"
        "  - name: risk-reviewer\n"
        "    description: 专门审查风控规则\n"
        "    system_prompt: Review risks.\n",
        encoding="utf-8",
    )
    (scenario_dir / "mock-routes.yaml").write_text(
        "- name: forex_quote\n"
        "  method: POST\n"
        "  path: /api/forex/quote\n"
        "  description: Quote\n",
        encoding="utf-8",
    )
    (scenario_dir / "demo.yaml").write_text(
        "name: Demo\n"
        "steps:\n"
        "  - id: 1\n"
        "    user: step 1\n"
        "  - id: 2\n"
        "    user: step 2\n",
        encoding="utf-8",
    )

    package = ScenarioLoader().load(str(scenario_dir))

    assert package.id == "forex-assistant"
    assert package.backend is not None
    assert package.demo is not None
    assert len(package.demo["steps"]) == 2
    assert package.subagents[0]["name"] == "risk-reviewer"


def test_create_agent_injects_mock_tools_and_first_level_subagents() -> None:
    backend = MockBackend(
        scenario="test",
        routes=[
            {
                "name": "read_quote",
                "method": "GET",
                "path": "/quotes",
                "description": "Read a quote",
            }
        ],
    )
    with patch.object(backend, "_discover_routes", return_value=[]):
        agent = create_agent(
            backend=backend,
            subagents=[
                {
                    "name": "reviewer",
                    "description": "Review results",
                    "system_prompt": "Review the supplied result.",
                    "tools": ["read_quote"],
                }
            ],
        )

    assert [tool.name for tool in agent.tools] == ["read_quote"]
    assert [subagent.name for subagent in agent.subagents] == ["reviewer"]
    assert agent.subagents[0].tools == ["read_quote"]
