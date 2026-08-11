from datetime import datetime
from typing import Literal

from pydantic import Field

from app.schemas.model import BaseSchema

OutlookWriteActionId = Literal["outlook.create_draft", "outlook.send_message"]
IntegrationActionExecutionStatus = Literal["in_progress", "uncertain", "succeeded", "failed"]
IntegrationActionExecutionResolution = Literal["confirmed_succeeded", "confirmed_not_applied"]
IntegrationActionExecutionVerification = Literal["draft_found", "sent_item_found", "not_found"]


class IntegrationActionExecutionSchema(BaseSchema):
    id: str
    connection_id: str = Field(alias="connectionId")
    action_id: OutlookWriteActionId = Field(alias="actionId")
    status: IntegrationActionExecutionStatus
    attempt_count: int = Field(alias="attemptCount")
    error_code: str = Field(alias="errorCode")
    can_reconcile: bool = Field(alias="canReconcile")
    reconcile_after: datetime | None = Field(alias="reconcileAfter")
    created_at: datetime = Field(alias="createdAt")
    updated_at: datetime = Field(alias="updatedAt")


class IntegrationActionExecutionReconcileRequest(BaseSchema):
    resolution: IntegrationActionExecutionResolution
    verification: IntegrationActionExecutionVerification
