from datetime import UTC, datetime
import hashlib
from contextvars import ContextVar

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.session_factory import session_factory
from app.models.identity import AuthSession, User, Workspace, WorkspaceInvitation, WorkspaceMember
from app.schemas.identity import AcceptInvitationRequest, AddWorkspaceMemberRequest, AuthResponse, ChangePasswordRequest, CreateInvitationRequest, CreateWorkspaceRequest, ForgotPasswordRequest, LoginRequest, RefreshTokenRequest, RegisterRequest, ResetPasswordRequest, UpdateWorkspaceMemberRequest, UserResponse, WorkspaceResponse
from app.services import identity_service

router = APIRouter()
_workspace_id: ContextVar[str] = ContextVar("workspace_id", default="default")


def current_workspace_id() -> str:
    return _workspace_id.get()


class WorkspaceContext:
    """Server-trusted actor and workspace scope for protected resource APIs."""

    def __init__(self, workspace_id: str, user: User | None, role: str = "owner"):
        self.workspace_id = workspace_id
        self.user = user
        self.role = role


async def get_session():
    session = session_factory.create_session()
    try:
        yield session
    finally:
        await session.close()


async def current_user(authorization: str | None = Header(None), session: AsyncSession = Depends(get_session)) -> User:
    if not settings.auth_enabled:
        raise HTTPException(status_code=503, detail="认证功能未启用")
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="缺少 Bearer Token", headers={"WWW-Authenticate": "Bearer"})
    return await identity_service.current_user_from_token(session, authorization[7:].strip())


async def current_workspace_context(
    x_workspace_id: str | None = Header(None, alias="X-Workspace-ID"),
    authorization: str | None = Header(None),
    session: AsyncSession = Depends(get_session),
) -> WorkspaceContext:
    """Never trust a client workspace id until it is checked against membership.

    Development keeps the legacy single workspace available only while auth is
    explicitly disabled. Production callers must authenticate and select one
    of their own workspaces.
    """
    if not settings.auth_enabled:
        _workspace_id.set("default")
        return WorkspaceContext("default", None)
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="缺少 Bearer Token", headers={"WWW-Authenticate": "Bearer"})
    user = await identity_service.current_user_from_token(session, authorization[7:].strip())
    workspace_id = (x_workspace_id or "").strip()
    if not workspace_id:
        raise HTTPException(status_code=400, detail="缺少 X-Workspace-ID")
    member = await identity_service.require_member(session, user.id, workspace_id)
    _workspace_id.set(workspace_id)
    return WorkspaceContext(workspace_id, user, member.role)


async def require_workspace_editor(context: WorkspaceContext = Depends(current_workspace_context)) -> WorkspaceContext:
    """Allow mutations only to editor, admin, or owner roles."""
    if context.role not in {"owner", "admin", "editor"}:
        raise HTTPException(status_code=403, detail="当前角色无修改工作区资源的权限")
    return context


@router.post("/register", response_model=AuthResponse, status_code=201)
async def register(body: RegisterRequest, session: AsyncSession = Depends(get_session)):
    if not settings.auth_allow_registration:
        raise HTTPException(status_code=403, detail="当前环境不允许注册")
    user, _ = await identity_service.register(session, **body.model_dump())
    auth = await identity_service.issue_session(session, user)
    await session.commit()
    return {**auth, "user": identity_service.user_response(user), "workspaces": await identity_service.list_workspaces(session, user.id)}


@router.post("/login", response_model=AuthResponse)
async def login(body: LoginRequest, session: AsyncSession = Depends(get_session)):
    user = await identity_service.authenticate(session, body.email, body.password)
    auth = await identity_service.issue_session(session, user)
    await session.commit()
    return {**auth, "user": identity_service.user_response(user), "workspaces": await identity_service.list_workspaces(session, user.id)}


@router.post("/refresh", response_model=AuthResponse)
async def refresh(body: RefreshTokenRequest, session: AsyncSession = Depends(get_session)):
    user, auth = await identity_service.rotate_refresh_token(session, body.refresh_token)
    await session.commit()
    return {**auth, "user": identity_service.user_response(user), "workspaces": await identity_service.list_workspaces(session, user.id)}


@router.post("/password/forgot", status_code=202)
async def forgot_password(body: ForgotPasswordRequest, tasks: BackgroundTasks, session: AsyncSession = Depends(get_session)):
    user, token = await identity_service.create_password_reset(session, body.email)
    await session.commit()
    if user and token:
        tasks.add_task(identity_service.send_password_reset_email, user.email, token)
    # Always respond identically to avoid account enumeration.
    return {"ok": True}


@router.post("/password/reset", status_code=204)
async def reset_password(body: ResetPasswordRequest, session: AsyncSession = Depends(get_session)):
    await identity_service.reset_password(session, body.token, body.new_password)
    await session.commit()


@router.post("/logout", status_code=204)
async def logout(authorization: str | None = Header(None), session: AsyncSession = Depends(get_session)):
    if authorization and authorization.lower().startswith("bearer "):
        row = await session.scalar(select(AuthSession).where(AuthSession.token_hash == hashlib.sha256(authorization[7:].strip().encode()).hexdigest()))
        if row:
            row.revoked_at = datetime.now(UTC)
            await session.commit()


@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(current_user)):
    return identity_service.user_response(user)


@router.patch("/me/password", status_code=204)
async def change_password(
    body: ChangePasswordRequest,
    authorization: str | None = Header(None),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    if not identity_service.verify_password(body.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="当前密码错误")
    user.password_hash = identity_service._password_hash(body.new_password)
    if authorization and authorization.lower().startswith("bearer "):
        await identity_service.revoke_other_sessions(session, user.id, authorization[7:].strip())
    await session.commit()


@router.get("/sessions")
async def list_sessions(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(AuthSession).where(AuthSession.user_id == user.id).order_by(AuthSession.created_at.desc()))).scalars().all()
    return {"sessions": [{"id": row.id, "expiresAt": row.expires_at, "revokedAt": row.revoked_at, "createdAt": row.created_at} for row in rows]}


@router.delete("/sessions/{session_id}", status_code=204)
async def revoke_session(session_id: str, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    row = await session.get(AuthSession, session_id)
    if not row or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="会话不存在")
    row.revoked_at = datetime.now(UTC)
    await session.commit()


@router.get("/workspaces", response_model=list[WorkspaceResponse])
async def workspaces(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    return await identity_service.list_workspaces(session, user.id)


@router.post("/switch-workspace", response_model=WorkspaceResponse)
async def switch_workspace(workspace_id: str, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    member = await identity_service.require_member(session, user.id, workspace_id)
    workspace = await session.get(Workspace, workspace_id)
    if not workspace:
        raise HTTPException(status_code=404, detail="工作区不存在")
    return {"id": workspace.id, "name": workspace.name, "slug": workspace.slug, "role": member.role}


@router.post("/workspaces", response_model=WorkspaceResponse, status_code=201)
async def create_workspace(body: CreateWorkspaceRequest, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    workspace = Workspace(name=body.name.strip(), slug=await identity_service.unique_slug(session, body.name))
    session.add(workspace)
    await session.flush()
    session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
    await session.commit()
    return {"id": workspace.id, "name": workspace.name, "slug": workspace.slug, "role": "owner"}


@router.get("/workspaces/{workspace_id}/members")
async def list_members(workspace_id: str, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    await identity_service.require_member(session, user.id, workspace_id)
    rows = (await session.execute(select(User, WorkspaceMember.role).join(WorkspaceMember).where(WorkspaceMember.workspace_id == workspace_id))).all()
    return {"members": [{**identity_service.user_response(member), "role": role} for member, role in rows]}


@router.post("/workspaces/{workspace_id}/members", status_code=201)
async def add_member(workspace_id: str, body: AddWorkspaceMemberRequest, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    await identity_service.require_member(session, user.id, workspace_id, "admin")
    member_user = await session.scalar(select(User).where(User.email == body.email.lower().strip()))
    if not member_user:
        raise HTTPException(status_code=404, detail="用户不存在；请先完成注册")
    if await session.scalar(select(WorkspaceMember.id).where(WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == member_user.id)):
        raise HTTPException(status_code=409, detail="用户已在该工作区")
    row = WorkspaceMember(workspace_id=workspace_id, user_id=member_user.id, role=body.role)
    session.add(row)
    await session.commit()
    return {**identity_service.user_response(member_user), "role": row.role}


@router.patch("/workspaces/{workspace_id}/members/{member_id}")
async def update_member(workspace_id: str, member_id: str, body: UpdateWorkspaceMemberRequest, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    await identity_service.require_member(session, user.id, workspace_id, "admin")
    member = await session.get(WorkspaceMember, member_id)
    if not member or member.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="成员不存在")
    if member.role == "owner":
        raise HTTPException(status_code=403, detail="不能修改工作区所有者")
    member.role = body.role
    await session.commit()
    return {"id": member.id, "role": member.role}


@router.delete("/workspaces/{workspace_id}/members/{member_id}", status_code=204)
async def remove_member(workspace_id: str, member_id: str, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    await identity_service.require_member(session, user.id, workspace_id, "admin")
    member = await session.get(WorkspaceMember, member_id)
    if not member or member.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="成员不存在")
    if member.role == "owner":
        raise HTTPException(status_code=403, detail="不能移除工作区所有者")
    await identity_service.revoke_all_sessions(session, member.user_id)
    await session.delete(member)
    await session.commit()


@router.post("/workspaces/{workspace_id}/members/{member_id}/transfer-owner", status_code=204)
async def transfer_workspace_owner(workspace_id: str, member_id: str, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    """Transfer ownership atomically; only the current owner can perform it."""
    actor = await identity_service.require_member(session, user.id, workspace_id, "owner")
    if actor.role != "owner":
        raise HTTPException(status_code=403, detail="仅工作区所有者可以转移所有权")
    target = await session.get(WorkspaceMember, member_id)
    if not target or target.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="成员不存在")
    if target.id == actor.id:
        raise HTTPException(status_code=400, detail="不能将所有权转移给自己")
    actor.role = "admin"
    target.role = "owner"
    await session.commit()


@router.get("/workspaces/{workspace_id}/invitations")
async def list_invitations(workspace_id: str, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    await identity_service.require_member(session, user.id, workspace_id, "admin")
    rows = (await session.execute(select(WorkspaceInvitation).where(WorkspaceInvitation.workspace_id == workspace_id).order_by(WorkspaceInvitation.created_at.desc()))).scalars().all()
    return {"invitations": [{"id": row.id, "email": row.email, "role": row.role, "expiresAt": row.expires_at, "acceptedAt": row.accepted_at, "revokedAt": row.revoked_at} for row in rows]}


@router.post("/workspaces/{workspace_id}/invitations", status_code=201)
async def create_invitation(workspace_id: str, body: CreateInvitationRequest, tasks: BackgroundTasks, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    await identity_service.require_member(session, user.id, workspace_id, "admin")
    import secrets
    from datetime import timedelta
    token = secrets.token_urlsafe(48)
    invitation = WorkspaceInvitation(workspace_id=workspace_id, email=body.email.lower().strip(), role=body.role, token_hash=hashlib.sha256(token.encode()).hexdigest(), invited_by=user.id, expires_at=datetime.now(UTC) + timedelta(days=settings.auth_invitation_days))
    session.add(invitation)
    await session.commit()
    workspace = await session.get(Workspace, workspace_id)
    tasks.add_task(identity_service.send_workspace_invitation_email, invitation.email, workspace.name if workspace else "千智启源工作区", token)
    # Raw token is returned once as a fallback when SMTP is not configured.
    return {"id": invitation.id, "token": token, "email": invitation.email, "role": invitation.role, "expiresAt": invitation.expires_at}


@router.post("/invitations/accept", status_code=204)
async def accept_invitation(body: AcceptInvitationRequest, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    invitation = await session.scalar(select(WorkspaceInvitation).where(WorkspaceInvitation.token_hash == hashlib.sha256(body.token.encode()).hexdigest(), WorkspaceInvitation.accepted_at.is_(None), WorkspaceInvitation.revoked_at.is_(None), WorkspaceInvitation.expires_at > datetime.now(UTC)))
    if not invitation or invitation.email != user.email.lower():
        raise HTTPException(status_code=400, detail="邀请无效、已过期或与当前邮箱不匹配")
    if not await session.scalar(select(WorkspaceMember.id).where(WorkspaceMember.workspace_id == invitation.workspace_id, WorkspaceMember.user_id == user.id)):
        session.add(WorkspaceMember(workspace_id=invitation.workspace_id, user_id=user.id, role=invitation.role))
    invitation.accepted_at = datetime.now(UTC)
    await session.commit()


@router.delete("/workspaces/{workspace_id}/invitations/{invitation_id}", status_code=204)
async def revoke_invitation(workspace_id: str, invitation_id: str, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    await identity_service.require_member(session, user.id, workspace_id, "admin")
    invitation = await session.get(WorkspaceInvitation, invitation_id)
    if not invitation or invitation.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="邀请不存在")
    invitation.revoked_at = datetime.now(UTC)
    await session.commit()
