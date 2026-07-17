import asyncio
import unittest

from app.services.agent_runtime_state_service import get_latest_runtime_state


class _Result:
    def scalar_one_or_none(self):
        return None


class _Session:
    def __init__(self) -> None:
        self.statement = None

    async def execute(self, statement):
        self.statement = statement
        return _Result()


class AgentRuntimeStateScopeTests(unittest.TestCase):
    def test_resume_state_query_is_scoped_to_conversation_workspace(self) -> None:
        session = _Session()

        result = asyncio.run(
            get_latest_runtime_state(session, "conversation-a", workspace_id="workspace-a")
        )

        self.assertIsNone(result)
        statement = str(session.statement)
        self.assertIn("JOIN conversations", statement)
        self.assertIn("conversations.workspace_id", statement)

