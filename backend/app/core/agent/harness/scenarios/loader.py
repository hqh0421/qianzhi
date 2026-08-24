"""场景包加载器。"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Any

import yaml

from app.core.agent.harness.backends import MockBackend
from app.core.agent.harness.backends.protocol import BackendProtocol
from app.libs.logging import get_logger

logger = get_logger("agent.harness.scenarios.loader")


@dataclass
class ScenarioPackage:
    """一个场景包的内容。"""

    id: str
    name: str
    version: str
    description: str
    model: str | None
    execution_mode: str
    max_steps: int
    system_prompt: str
    backend: BackendProtocol | None
    subagents: list[dict[str, Any]] = field(default_factory=list)
    skills: list[str] = field(default_factory=list)
    memory: list[str] = field(default_factory=list)
    permissions: list[dict[str, Any]] = field(default_factory=list)
    demo: dict[str, Any] | None = None
    evals: list[dict[str, Any]] = field(default_factory=list)
    path: str = ""


class ScenarioLoader:
    """从目录加载场景包。"""

    def load(self, path: str) -> ScenarioPackage:
        path = os.path.abspath(path)
        agent_yaml_path = os.path.join(path, "agent.yaml")
        if not os.path.exists(agent_yaml_path):
            raise FileNotFoundError(f"场景包缺少 agent.yaml: {path}")

        with open(agent_yaml_path, "r", encoding="utf-8") as f:
            config = yaml.safe_load(f) or {}

        prompt = config.get("prompt") or {}
        prompt_file = prompt.get("file", "prompts/system.md")
        system_prompt = self._read_text(path, prompt_file) or ""

        backend = self._load_backend(path, config.get("backend") or {})

        demo = None
        demo_path = os.path.join(path, "demo.yaml")
        if os.path.exists(demo_path):
            with open(demo_path, "r", encoding="utf-8") as f:
                demo = yaml.safe_load(f) or {}

        evals: list[dict[str, Any]] = []
        evals_dir = os.path.join(path, "evals")
        if os.path.isdir(evals_dir):
            for name in sorted(os.listdir(evals_dir)):
                if name.endswith((".yaml", ".yml")):
                    with open(os.path.join(evals_dir, name), "r", encoding="utf-8") as f:
                        content = yaml.safe_load(f)
                        if isinstance(content, list):
                            evals.extend(content)
                        elif isinstance(content, dict):
                            evals.append(content)

        return ScenarioPackage(
            id=config.get("id", os.path.basename(path)),
            name=config.get("name", ""),
            version=str(config.get("version", "1.0.0")),
            description=config.get("description", ""),
            model=config.get("model"),
            execution_mode=config.get("execution_mode", "react"),
            max_steps=int(config.get("max_steps", 10)),
            system_prompt=system_prompt,
            backend=backend,
            subagents=config.get("subagents") or [],
            skills=config.get("skills") or [],
            memory=config.get("memory") or [],
            permissions=config.get("permissions") or [],
            demo=demo,
            evals=evals,
            path=path,
        )

    def _read_text(self, base_path: str, relative_path: str) -> str | None:
        full = os.path.join(base_path, relative_path)
        if not os.path.exists(full):
            return None
        with open(full, "r", encoding="utf-8") as f:
            return f.read()

    def _load_backend(self, base_path: str, backend_config: dict[str, Any]) -> BackendProtocol | None:
        backend_type = backend_config.get("type")
        if backend_type != "mock":
            logger.warning("Unsupported backend type in scenario package: %s", backend_type)
            return None

        scenario = backend_config.get("scenario")
        if not scenario:
            logger.warning("Mock backend missing scenario name")
            return None

        routes: list[dict[str, Any]] = []
        routes_path = os.path.join(base_path, "mock-routes.yaml")
        if os.path.exists(routes_path):
            with open(routes_path, "r", encoding="utf-8") as f:
                routes = yaml.safe_load(f) or []

        return MockBackend(
            scenario=scenario,
            base_url=backend_config.get("base_url", "http://mock-server:4100"),
            reset_path=backend_config.get("reset_path"),
            routes=routes,
        )
