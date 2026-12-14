"""节点执行基础类型。"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass
class NodeExecutionContext:
    """单个节点执行上下文。"""

    node: dict[str, Any]
    workflow: dict[str, Any]
    user_input: str
    step_outputs: dict[str, str]
    variables: dict[str, Any]
    workspace_id: str
    actor_user_id: str | None = None
    workflow_approval_granted: bool = False
    inputs: dict[str, Any] = field(default_factory=dict)
    model_config: Any = None
    session: Any = None
    disallow_http_replay: bool = False


@dataclass
class NodeExecutionResult:
    """单个节点执行结果。"""

    status: str = "succeeded"
    output: str = ""
    selected_handles: set[str] | None = None
    inputs: dict[str, Any] = field(default_factory=dict)
    outputs: dict[str, Any] = field(default_factory=dict)
    error: str | None = None

    def to_step_output(self) -> dict[str, Any]:
        return {
            "status": self.status,
            "output": self.output,
            "selectedHandles": self.selected_handles,
            "inputs": self.inputs,
            "outputs": self.outputs,
            "error": self.error,
        }


class NodeHandler(Protocol):
    """节点处理器契约。"""

    node_type: str

    async def execute(self, context: NodeExecutionContext) -> NodeExecutionResult:
        ...
