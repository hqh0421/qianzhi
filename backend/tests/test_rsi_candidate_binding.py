"""QE-RSI-01 候选会话绑定：服务与 schema 的确定性单测。

DB 行为用最小假会话覆盖分支判断；真实 PostgreSQL 的迁移与并发读验证
按 PRD 模块 16 §8.1 放到批二之前，不在本文件冒充已通过。
"""

from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from app.models.harness_candidate_binding import (
    BINDING_STATUS_ACTIVE,
    BINDING_STATUS_INVALIDATED,
    HarnessCandidateBinding,
)
from app.schemas.harness_candidate_binding import (
    CandidateBindingCreateRequest,
    CandidateBindingInvalidateRequest,
)
from app.services.harness_candidate_binding_service import (
    CandidateBindingConflictError,
    CandidateSpecRejectedError,
    binding_is_live,
    create_bindings,
    invalidate_bindings,
    resolve_candidate_spec,
    spec_fingerprint,
)

NOW = datetime.now(timezone.utc)
LATER = NOW + timedelta(hours=2)
SPEC = {"instructions": "更严格的检索流程", "maxSteps": 12}


class FakeScalars:
    def __init__(self, rows):
        self._rows = list(rows)

    def all(self):
        return list(self._rows)

    def first(self):
        return self._rows[0] if self._rows else None


class FakeResult:
    def __init__(self, rows):
        self._rows = list(rows)

    def scalars(self):
        return FakeScalars(self._rows)


class FakeSession:
    def __init__(self, rows=(), *, fail=False):
        self.rows = list(rows)
        self.fail = fail
        self.added = []
        self.commits = 0

    async def execute(self, _stmt):
        if self.fail:
            raise RuntimeError("binding store unavailable")
        return FakeResult(self.rows)

    def add(self, row):
        self.added.append(row)

    async def commit(self):
        self.commits += 1


def make_binding(*, status=BINDING_STATUS_ACTIVE, expires_at=LATER, spec=None):
    return HarnessCandidateBinding(
        id="b-1",
        workspace_id="ws-1",
        conversation_id="conv-1",
        candidate_id="cand-1",
        experiment_id="exp-1",
        subagent_id="research",
        spec_override=dict(spec or SPEC),
        spec_fingerprint="fp",
        status=status,
        expires_at=expires_at,
        invalidated_reason="",
    )


def test_spec_fingerprint_is_stable_and_content_sensitive():
    assert spec_fingerprint(SPEC) == spec_fingerprint(dict(reversed(list(SPEC.items()))))
    assert spec_fingerprint(SPEC) != spec_fingerprint({"instructions": "别的东西"})


@pytest.mark.parametrize(
    ("status", "expires_at", "expected"),
    [
        (BINDING_STATUS_ACTIVE, LATER, True),
        (BINDING_STATUS_ACTIVE, NOW - timedelta(seconds=1), False),
        (BINDING_STATUS_INVALIDATED, LATER, False),
    ],
)
def test_binding_is_live(status, expires_at, expected):
    assert binding_is_live(make_binding(status=status, expires_at=expires_at), NOW) is expected


def test_binding_is_live_tolerates_naive_expiry():
    naive = (LATER).replace(tzinfo=None)
    assert binding_is_live(make_binding(expires_at=naive), NOW) is True


@pytest.mark.asyncio
async def test_create_rejects_boundary_violation_before_touching_store():
    session = FakeSession()
    with pytest.raises(CandidateSpecRejectedError) as raised:
        await create_bindings(
            session,
            workspace_id="ws-1",
            candidate_id="cand-1",
            experiment_id="exp-1",
            subagent_id="research",
            spec_override={"systemPrompt": "绕过审批"},
            conversation_ids=["conv-1"],
            expires_at=LATER,
            actor_id="u-1",
        )
    assert "systemPrompt" in raised.value.violations[0]["field"]
    assert session.commits == 0
    assert session.added == []


@pytest.mark.asyncio
async def test_create_rejects_live_conflict_on_same_conversation():
    session = FakeSession(rows=[make_binding()])
    with pytest.raises(CandidateBindingConflictError):
        await create_bindings(
            session,
            workspace_id="ws-1",
            candidate_id="cand-2",
            experiment_id="exp-2",
            subagent_id="research",
            spec_override=SPEC,
            conversation_ids=["conv-1"],
            expires_at=LATER,
            actor_id="u-1",
        )
    assert session.added == []


@pytest.mark.asyncio
async def test_create_reuses_inactive_row_instead_of_duplicating():
    stale = make_binding(status=BINDING_STATUS_INVALIDATED, expires_at=NOW - timedelta(hours=1))
    session = FakeSession(rows=[stale])
    rows = await create_bindings(
        session,
        workspace_id="ws-1",
        candidate_id="cand-2",
        experiment_id="exp-2",
        subagent_id="research",
        spec_override=SPEC,
        conversation_ids=["conv-1"],
        expires_at=LATER,
        actor_id="u-1",
    )
    assert len(rows) == 1
    assert [row for row in session.added if isinstance(row, HarnessCandidateBinding)] == []  # 复用旧行，不新增
    assert stale.candidate_id == "cand-2"
    assert stale.status == BINDING_STATUS_ACTIVE
    assert stale.invalidated_reason == ""
    assert session.commits == 1


@pytest.mark.asyncio
async def test_create_writes_audit_row():
    session = FakeSession()
    await create_bindings(
        session,
        workspace_id="ws-1",
        candidate_id="cand-1",
        experiment_id="exp-1",
        subagent_id="research",
        spec_override=SPEC,
        conversation_ids=["conv-1", "conv-2"],
        expires_at=LATER,
        actor_id="u-1",
    )
    assert session.commits == 1
    assert len(session.added) == 3  # 2 条绑定 + 1 条审计


@pytest.mark.asyncio
async def test_resolve_returns_spec_for_live_binding():
    session = FakeSession(rows=[make_binding()])
    spec = await resolve_candidate_spec(session, workspace_id="ws-1", conversation_id="conv-1")
    assert spec == SPEC


@pytest.mark.asyncio
async def test_resolve_returns_none_for_expired_binding():
    session = FakeSession(rows=[make_binding(expires_at=NOW - timedelta(minutes=1))])
    assert await resolve_candidate_spec(session, workspace_id="ws-1", conversation_id="conv-1") is None


@pytest.mark.asyncio
async def test_resolve_fails_open_when_store_is_broken():
    session = FakeSession(fail=True)
    assert await resolve_candidate_spec(session, workspace_id="ws-1", conversation_id="conv-1") is None


@pytest.mark.asyncio
async def test_resolve_skips_empty_conversation_id():
    session = FakeSession(fail=True)
    assert await resolve_candidate_spec(session, workspace_id="ws-1", conversation_id="") is None


@pytest.mark.asyncio
async def test_invalidate_marks_rows_and_audits():
    row = make_binding()
    session = FakeSession(rows=[row])
    count = await invalidate_bindings(
        session,
        workspace_id="ws-1",
        candidate_id="cand-1",
        reason="experiment succeeded",
        actor_id="u-1",
    )
    assert count == 1
    assert row.status == BINDING_STATUS_INVALIDATED
    assert row.invalidated_at is not None
    assert session.commits == 1


@pytest.mark.asyncio
async def test_invalidate_without_match_is_noop():
    session = FakeSession(rows=[])
    assert (
        await invalidate_bindings(
            session,
            workspace_id="ws-1",
            experiment_id="exp-x",
            reason="cancel",
            actor_id="u-1",
        )
        == 0
    )
    assert session.commits == 0


def test_request_dedupes_conversation_ids_and_forbids_unknown_fields():
    body = CandidateBindingCreateRequest(
        candidateId="cand-1",
        experimentId="exp-1",
        subagentId="research",
        specOverride=SPEC,
        conversationIds=["conv-1", " conv-1 ", "conv-2"],
        expiresAt=LATER,
    )
    assert body.conversation_ids == ["conv-1", "conv-2"]

    with pytest.raises(ValidationError):
        CandidateBindingCreateRequest(
            candidateId="cand-1",
            experimentId="exp-1",
            subagentId="research",
            specOverride=SPEC,
            conversationIds=["conv-1"],
            expiresAt=LATER,
            workspaceId="ws-evil",
        )


def test_request_rejects_expired_ttl_and_blank_conversation():
    with pytest.raises(ValidationError):
        CandidateBindingCreateRequest(
            candidateId="cand-1",
            experimentId="exp-1",
            subagentId="research",
            specOverride=SPEC,
            conversationIds=["conv-1"],
            expiresAt=NOW - timedelta(minutes=1),
        )

    with pytest.raises(ValidationError):
        CandidateBindingCreateRequest(
            candidateId="cand-1",
            experimentId="exp-1",
            subagentId="research",
            specOverride=SPEC,
            conversationIds=["   "],
            expiresAt=LATER,
        )


def test_invalidate_request_requires_selector():
    with pytest.raises(ValidationError):
        CandidateBindingInvalidateRequest(reason="cleanup")
