"""Agent chat surface handlers."""

from app.schemas.agent_session import AgentSurface
from app.services.agent_chat_handlers.file_agent_handler import handle_file_agent_chat
from app.services.agent_chat_handlers.knowledge_agent_handler import handle_knowledge_agent_chat
from app.services.agent_chat_handlers.workflow_copilot_handler import AgentChatHandler, handle_workflow_copilot_chat
from app.services.agent_chat_handlers.workspace_agent_handler import handle_workspace_agent_chat


def build_agent_chat_handler_registry() -> dict[AgentSurface, AgentChatHandler]:
    return {
        "workflow_copilot": handle_workflow_copilot_chat,
        "workspace_agent": handle_workspace_agent_chat,
        "file_agent": handle_file_agent_chat,
        "knowledge_agent": handle_knowledge_agent_chat,
    }


__all__ = ["AgentChatHandler", "build_agent_chat_handler_registry"]
