import asyncio
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.api.v1.identity import _audit_logs_csv
from app.models.identity import AuditLog
from app.services import identity_service
from app.services.identity_service import append_audit_log


class _Session:
    def __init__(self) -> None:
        self.added: list[AuditLog] = []

    def add(self, value: AuditLog) -> None:
        self.added.append(value)


class AuditLogTests(unittest.TestCase):
    def test_knowledge_mutations_emit_safe_resource_audit_events(self) -> None:
        source = (Path(__file__).parents[1] / "app" / "api" / "v1" / "knowledge.py").read_text(encoding="utf-8")
        for action in (
            "knowledge_base.created",
            "knowledge_base.updated",
            "knowledge_base.deleted",
            "knowledge_document.uploaded",
            "knowledge_document.created",
            "knowledge_document.deleted",
            "knowledge_document.reindexed",
            "knowledge_base.reindex_requested",
            "knowledge_base.process_rule_updated",
        ):
            self.assertIn(f'action="{action}"', source)
        self.assertNotIn('metadata={"content"', source)
        self.assertNotIn('metadata={"file_name"', source)

    def test_audit_log_api_supports_scoped_operational_filters(self) -> None:
        source = (Path(__file__).parents[1] / "app" / "api" / "v1" / "identity.py").read_text(encoding="utf-8")
        for parameter in ("action: str | None", "resource_type: str | None", "actor_id: str | None"):
            self.assertIn(parameter, source)
        self.assertIn(".where(*filters)", source)
        self.assertIn("filename*=UTF-8''", source)
        self.assertIn('filename = f"审计日志-', source)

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

    def test_high_risk_alert_uses_configured_recipients_without_metadata(self) -> None:
        original = (
            identity_service.settings.audit_alert_emails,
            identity_service.settings.smtp_host,
            identity_service.settings.smtp_from,
            identity_service.settings.audit_alert_actions,
        )
        identity_service.settings.audit_alert_emails = "security@example.test, ops@example.test"
        identity_service.settings.smtp_host = "smtp.example.test"
        identity_service.settings.smtp_from = "no-reply@example.test"
        identity_service.settings.audit_alert_actions = "workspace.owner.transferred"
        try:
            with patch("app.services.identity_service._send_smtp_message") as send:
                identity_service.send_audit_alert(
                    action="workspace.owner.transferred",
                    workspace_id="workspace-a",
                    resource_type="workspace_member",
                    resource_id="member-b",
                )
            send.assert_called_once()
            message = send.call_args.args[0]
            self.assertEqual(message["To"], "security@example.test, ops@example.test")
            self.assertNotIn("metadata", message.get_content().lower())
        finally:
            (
                identity_service.settings.audit_alert_emails,
                identity_service.settings.smtp_host,
                identity_service.settings.smtp_from,
                identity_service.settings.audit_alert_actions,
            ) = original

    def test_high_risk_alert_is_deduplicated_per_resource(self) -> None:
        original = (
            identity_service.settings.audit_alert_emails,
            identity_service.settings.smtp_host,
            identity_service.settings.smtp_from,
            identity_service.settings.audit_alert_dedup_seconds,
            identity_service.settings.audit_alert_actions,
        )
        identity_service.settings.audit_alert_emails = "security@example.test"
        identity_service.settings.smtp_host = "smtp.example.test"
        identity_service.settings.smtp_from = "no-reply@example.test"
        identity_service.settings.audit_alert_dedup_seconds = 300
        identity_service.settings.audit_alert_actions = "workspace.owner.transferred"
        identity_service._audit_alert_deliveries.clear()
        try:
            with patch("app.services.identity_service._send_smtp_message") as send:
                for _ in range(2):
                    identity_service.send_audit_alert(
                        action="workspace.owner.transferred",
                        workspace_id="workspace-a",
                        resource_type="workspace_member",
                        resource_id="member-b",
                    )
            send.assert_called_once()
        finally:
            identity_service._audit_alert_deliveries.clear()
            (
                identity_service.settings.audit_alert_emails,
                identity_service.settings.smtp_host,
                identity_service.settings.smtp_from,
                identity_service.settings.audit_alert_dedup_seconds,
                identity_service.settings.audit_alert_actions,
            ) = original
