from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from app.core.agent.harness import create_agent
from app.core.agent.harness.backends.mock import MockBackend
from app.core.agent.harness.scenarios import ScenarioLoader

SCENARIO_PATH = Path(__file__).resolve().parents[2] / "agent-scenarios" / "forex-assistant"


def test_forex_scenario_package_loads_without_remote_discovery() -> None:
    package = ScenarioLoader().load(str(SCENARIO_PATH))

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
