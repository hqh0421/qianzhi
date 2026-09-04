"""Integration checks in the real backend dependency environment."""

import asyncio

import pytest

pytest.importorskip("langchain", reason="Install the langchain extra to run native adapter integration")


def test_native_highcode_example_in_backend_environment():
    from examples.langgraph_harness import main

    assert asyncio.run(main()).status == "succeeded"


def test_existing_harness_exports_survive_direct_module_import():
    from app.core.agent.harness import create_agent, create_langgraph_agent
    from app.core.agent.harness.create_agent import create_agent as direct

    assert direct is create_agent
    assert callable(create_agent) and callable(create_langgraph_agent)
