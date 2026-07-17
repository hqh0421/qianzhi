import asyncio
from types import SimpleNamespace
import unittest

from app.api.v1.identity import _audit_logs_csv
from app.models.identity import AuditLog
from app.services.identity_service import append_audit_log


class _Session:
    def __init__(self) -> None:
        self.added: list[AuditLog] = []

    def add(self, value: AuditLog) -> None:
        self.added.append(value)


class AuditLogTests(unittest.TestCase):
    def test_resource_audit_log_keeps_actor_workspace_and_safe_metadata(self) -> None:
        session = _Session()

        asyncio.run(
            append_audit_log(
                session,
                workspace_id="workspace-a",
                actor_id="user-a",
                action="workflow.saved",
                resource_type="workflow",
                resource_id="workflow-a",
                metadata={"nodeCount": 3, "edgeCount": 2},
            )
        )

        self.assertEqual(len(session.added), 1)
        record = session.added[0]
        self.assertEqual(record.workspace_id, "workspace-a")
        self.assertEqual(record.actor_id, "user-a")
        self.assertEqual(record.action, "workflow.saved")
        self.assertEqual(record.metadata_, {"nodeCount": 3, "edgeCount": 2})

    def test_csv_export_escapes_spreadsheet_formula_cells(self) -> None:
        csv_content = _audit_logs_csv([
            SimpleNamespace(
                created_at=None,
                action="=IMPORTXML(\"https://example.test\")",
                resource_type="workflow",
                resource_id="-dangerous-id",
                actor_id="@actor",
                metadata_={"note": "+formula"},
            )
        ])

        self.assertIn("'=IMPORTXML", csv_content)
        self.assertIn("'-dangerous-id", csv_content)
        self.assertIn("'@actor", csv_content)
        self.assertIn('""note"": ""+formula""', csv_content)
