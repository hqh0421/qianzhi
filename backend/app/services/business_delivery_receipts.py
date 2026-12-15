"""BP-04 internal adapter. No HTTP endpoint, write-back, or authority discovery."""

from __future__ import annotations

import re
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Literal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.agent_plan import PLAN_STATUS_PINNED, AgentPlan
from app.models.agent_trigger import AgentTriggerRun
from app.models.business_delivery_receipt import BusinessDeliveryReceipt
from app.services.agent_plan_service import _existing_delivery_sources, _valid_delivery_snapshot

_IDENTIFIER = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]*")
_DIGEST = re.compile(r"sha256:[0-9a-f]{64}")


def _identifier(value: str, limit: int = 128) -> None:
    if not isinstance(value, str) or len(value) > limit or not _IDENTIFIER.fullmatch(value):
        raise ValueError("invalid internal receipt identifier")


@dataclass(frozen=True)
class DeliveryBinding:
    """The caller supplies the business tenant and object from a trusted mapping."""

    workspace_id: str
    action_id: str
    business_tenant_id: str
    object_type: str
    object_id: str
    business_period: str
    plan_id: str
    plan_revision: int
    run_id: str
    content_hash: str

    def __post_init__(self) -> None:
        for value in (self.workspace_id, self.object_type, self.plan_id, self.run_id):
            _identifier(value, 64)
        for value in (self.business_tenant_id, self.object_id, self.business_period, self.action_id):
            _identifier(value)
        if type(self.plan_revision) is not int or not 1 <= self.plan_revision <= 2**31 - 1:
            raise ValueError("invalid pinned plan revision")
        if not isinstance(self.content_hash, str) or not _DIGEST.fullmatch(self.content_hash):
            raise ValueError("invalid delivery digest")


@dataclass(frozen=True)
class AcceptedBusinessReceipt:
    """Normalized acceptance read from the business authority, not from the agent."""

    binding: DeliveryBinding
    receipt_id: str
    accepted_at: datetime

    def __post_init__(self) -> None:
        _identifier(self.receipt_id)
        if not isinstance(self.accepted_at, datetime) or self.accepted_at.utcoffset() is None:
            raise ValueError("receipt acceptance must carry a timezone")


# This port is intentionally not wired to any remote client. A future trusted adapter
# must verify the origin and live access, resolve the business tenant independently,
# and use a read by the original action id (not retry execution).
ReadAuthority = Callable[[DeliveryBinding], Awaitable[AcceptedBusinessReceipt | None]]


@dataclass(frozen=True)
class ReceiptStatus:
    state: Literal["awaiting_authority", "manual_review", "confirmed"]
    receipt: AcceptedBusinessReceipt | None = None


class BindingConflictError(ValueError):
    """The exact pinned delivery or business key cannot be bound."""


def _binding(row: BusinessDeliveryReceipt) -> DeliveryBinding:
    return DeliveryBinding(**{key: getattr(row, key) for key in DeliveryBinding.__dataclass_fields__})


def _status(row: BusinessDeliveryReceipt) -> ReceiptStatus:
    if row.receipt_id is None or row.accepted_at is None:
        return ReceiptStatus("manual_review" if row.manual_review else "awaiting_authority")
    return ReceiptStatus(
        "confirmed", AcceptedBusinessReceipt(_binding(row), row.receipt_id, row.accepted_at),
    )


class BusinessReceiptStore:
    """PostgreSQL adapter for trusted code only; never mutates run/plan/approval state."""

    def __init__(self, sessions: async_sessionmaker[AsyncSession]) -> None:
        self._sessions = sessions

    async def reserve(self, binding: DeliveryBinding) -> ReceiptStatus:
        """Bind one business object+period to one exact, already produced result."""
        async with self._sessions.begin() as session:
            existing = await session.get(BusinessDeliveryReceipt, (binding.workspace_id, binding.action_id))
            if existing is not None:
                if _binding(existing) != binding:
                    raise BindingConflictError("action binding does not match")
                return _status(existing)
            plan = await session.scalar(
                select(AgentPlan)
                .where(
                    AgentPlan.id == binding.plan_id, AgentPlan.workspace_id == binding.workspace_id,
                    AgentPlan.plan_revision == binding.plan_revision, AgentPlan.status == PLAN_STATUS_PINNED,
                )
                .with_for_update(read=True)
            )
            if plan is None:
                raise BindingConflictError("active pinned plan revision not found")
            run = await session.scalar(
                select(AgentTriggerRun)
                .where(
                    AgentTriggerRun.id == binding.run_id, AgentTriggerRun.workspace_id == binding.workspace_id,
                    AgentTriggerRun.trigger_type == "pinned_plan", AgentTriggerRun.trigger_id == f"plan:{plan.id}",
                )
                .with_for_update(read=True)
            )
            if (
                run is None or run.status != "succeeded" or run.run_ref_type != "agent_session"
                or not run.run_ref_id or not _valid_delivery_snapshot(run.delivery_snapshot)
                or run.delivery_snapshot["contentHash"] != binding.content_hash
                or not isinstance(run.input_snapshot, dict)
                or run.input_snapshot.get("planId") != binding.plan_id
                or type(run.input_snapshot.get("planRevision")) is not int
                or run.input_snapshot["planRevision"] != binding.plan_revision
            ):
                raise BindingConflictError("exact run delivery not found")
            sources = await _existing_delivery_sources(session, binding.workspace_id, [run], for_review=True)
            if (run.run_ref_id, run.delivery_snapshot["messageId"]) not in sources:
                raise BindingConflictError("delivery source not found in workspace")

            # The unique keys, not a pre-check, resolve concurrent reservations.
            await session.execute(
                insert(BusinessDeliveryReceipt).values(**asdict(binding)).on_conflict_do_nothing()
            )
            existing = await session.get(BusinessDeliveryReceipt, (binding.workspace_id, binding.action_id))
            if existing is None or _binding(existing) != binding:
                raise BindingConflictError("business object, cycle, action or delivery is already bound")
            return _status(existing)

    async def lookup(
        self, workspace_id: str, *, plan_id: str, plan_revision: int, run_id: str,
    ) -> ReceiptStatus | None:
        """An old result is not read through a newer plan id/revision/run tuple."""
        async with self._sessions() as session:
            row = await session.scalar(select(BusinessDeliveryReceipt).where(
                BusinessDeliveryReceipt.workspace_id == workspace_id,
                BusinessDeliveryReceipt.plan_id == plan_id,
                BusinessDeliveryReceipt.plan_revision == plan_revision,
                BusinessDeliveryReceipt.run_id == run_id,
            ))
            return _status(row) if row is not None else None

    async def _mark_manual_review(self, expected: DeliveryBinding) -> ReceiptStatus:
        async with self._sessions.begin() as session:
            row = await session.get(
                BusinessDeliveryReceipt, (expected.workspace_id, expected.action_id), with_for_update=True,
            )
            if row is None or _binding(row) != expected:
                return ReceiptStatus("manual_review")
            if row.receipt_id is not None:
                return _status(row)
            row.manual_review = True
            return _status(row)

    async def reconcile(
        self, workspace_id: str, action_id: str, *, read_authority: ReadAuthority,
    ) -> ReceiptStatus | None:
        """Read the bounded action by the same ID; no retry of a business operation."""
        async with self._sessions() as session:
            row = await session.get(BusinessDeliveryReceipt, (workspace_id, action_id))
            if row is None:
                return None
            first = _status(row)
            if first.receipt is not None:
                return first
            expected = _binding(row)

        # Do not hold a transaction/connection across the external lookup.
        try:
            observed = await read_authority(expected)
        except (TimeoutError, OSError):
            observed = None
        if not isinstance(observed, AcceptedBusinessReceipt) or observed.binding != expected:
            return await self._mark_manual_review(expected)

        try:
            async with self._sessions.begin() as session:
                row = await session.get(
                    BusinessDeliveryReceipt, (workspace_id, action_id), with_for_update=True,
                )
                if row is None or _binding(row) != expected:
                    return ReceiptStatus("manual_review")
                final = _status(row)
                if final.receipt is not None:
                    return final if final.receipt == observed else ReceiptStatus("manual_review")
                row.manual_review = False
                row.receipt_id = observed.receipt_id
                row.accepted_at = observed.accepted_at
                await session.flush()
                return _status(row)
        except IntegrityError:
            # One authority receipt cannot be reused for another action, even
            # if both replies arrive concurrently. Keep the reservation open.
            return await self._mark_manual_review(expected)
