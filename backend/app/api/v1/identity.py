from datetime import UTC, datetime
import csv
import hashlib
import io
import json
import secrets
from urllib.parse import quote
from contextvars import ContextVar

from fastapi import APIRouter, BackgroundTasks, Cookie, Depends, Header, HTTPException, Request, Response, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.db.session_factory import session_factory
from app.models.identity import AuditLog, AuthSession, User, Workspace, WorkspaceInvitation, WorkspaceMember
from app.schemas.identity import AcceptInvitationRequest, AddWorkspaceMemberRequest, AuditLogResponse, AuthResponse, ChangePasswordRequest, CreateInvitationRequest, CreateWorkspaceRequest, ForgotPasswordRequest, LoginRequest, OidcBindRequest, OidcCallbackRequest, RefreshTokenRequest, RegisterRequest, ResetPasswordRequest, UpdateProfileRequest, UpdateWorkspaceMemberRequest, UserResponse, WorkspaceCapabilitiesResponse, WorkspaceResponse
from app.services import casdoor_oidc_service as casdoor_oidc
from app.services import identity_service
from app.services.casdoor_oidc_service import CasdoorOidcError

router = APIRouter()
_workspace_id: ContextVar[str] = ContextVar("workspace_id", default="default")


class ActorContext:
    """当前请求的调用者快照，供知序 principal/审计头使用（弱身份，不做认证）。"""

    def __init__(self, user_id: str | None = None, role: str = "owner"):
        self.user_id = user_id
        self.role = role


_actor_context: ContextVar[ActorContext | None] = ContextVar("actor_context", default=None)


def current_actor_context() -> ActorContext | None:
    return _actor_context.get()


def set_actor_context(user_id: str | None, role: str = "member") -> None:
    """后台执行路径（工作流节点/后台任务）显式注入操作者身份。

    供归属写入（05/FR-1）与可见性解析（05/FR-2）在无 HTTP 请求上下文时使用；
    自动化流程一律按 member 视角（不携带 Owner/Admin 越权视角，fail-closed）。
    """
    _actor_context.set(ActorContext(user_id=user_id, role=role) if user_id else None)
ACCESS_COOKIE = "qianzhi_access_token"
REFRESH_COOKIE = "qianzhi_refresh_token"
WORKSPACE_COOKIE = "qianzhi_workspace_id"
CSRF_COOKIE = "qianzhi_csrf_token"


def _is_https_request(request: Request | None) -> bool:
    if request is None:
        return False
    forwarded_proto = request.headers.get("x-forwarded-proto")
    if forwarded_proto:
        return forwarded_proto.lower() == "https"
    return request.url.scheme == "https"


def _cookie_secure(request: Request | None = None) -> bool:
    if settings.app_env.lower() not in {"production", "prod"}:
        return False
    # 生产环境下仅当请求明确为 HTTPS 时才标记 Secure；
    # 这样 HTTP（如 IP 临时访问）和 HTTPS（域名 + Cloudflare）都能正常工作。
    return _is_https_request(request)


def _set_auth_cookies(response: Response, auth: dict, workspace_id: str | None = None, request: Request | None = None) -> None:
    secure = _cookie_secure(request)
    response.set_cookie(
        ACCESS_COOKIE,
        auth["access_token"],
        max_age=settings.auth_session_hours * 60 * 60,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
    )
    if workspace_id:
        response.set_cookie(
            WORKSPACE_COOKIE,
            workspace_id,
            max_age=settings.auth_refresh_session_days * 24 * 60 * 60,
            httponly=True,
            secure=secure,
            samesite="lax",
            path="/",
        )
    response.set_cookie(
        REFRESH_COOKIE,
        auth["refresh_token"],
        max_age=settings.auth_refresh_session_days * 24 * 60 * 60,
        httponly=True,
        secure=secure,
        samesite="lax",
        path="/",
    )
    response.set_cookie(
        CSRF_COOKIE,
        secrets.token_urlsafe(32),
        max_age=settings.auth_refresh_session_days * 24 * 60 * 60,
        httponly=False,
        secure=secure,
        samesite="lax",
        path="/",
    )


def _clear_auth_cookies(response: Response, request: Request | None = None) -> None:
    secure = _cookie_secure(request)
    response.delete_cookie(ACCESS_COOKIE, httponly=True, secure=secure, samesite="lax", path="/")
    response.delete_cookie(REFRESH_COOKIE, httponly=True, secure=secure, samesite="lax", path="/")
    response.delete_cookie(WORKSPACE_COOKIE, httponly=True, secure=secure, samesite="lax", path="/")
    response.delete_cookie(CSRF_COOKIE, secure=secure, samesite="lax", path="/")


def _access_token(authorization: str | None, cookie_token: str | None) -> str:
    if authorization and authorization.lower().startswith("bearer "):
        return authorization[7:].strip()
    if cookie_token:
        return cookie_token
    raise HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="缺少登录凭证",
        headers={"WWW-Authenticate": "Bearer"},
    )


def current_workspace_id() -> str:
    return _workspace_id.get()


def set_workspace_context(workspace_id: str) -> None:
    """后台/外部端点路径显式注入工作区上下文（与 set_actor_context 同用途）。"""
    _workspace_id.set(workspace_id or "default")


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


async def require_csrf_token(
    authorization: str | None = Header(None),
    csrf_header: str | None = Header(None, alias="X-CSRF-Token"),
    csrf_cookie: str | None = Cookie(None, alias=CSRF_COOKIE),
) -> None:
    if not settings.auth_enabled:
        return
    if authorization and authorization.lower().startswith("bearer "):
        return
    if not csrf_header or not csrf_cookie or not secrets.compare_digest(csrf_header, csrf_cookie):
        raise HTTPException(status_code=403, detail="CSRF 校验失败，请刷新页面后重试")


async def current_user(
    authorization: str | None = Header(None),
    access_cookie: str | None = Cookie(None, alias=ACCESS_COOKIE),
    session: AsyncSession = Depends(get_session),
) -> User:
    if not settings.auth_enabled:
        raise HTTPException(status_code=503, detail="认证功能未启用")
    return await identity_service.current_user_from_token(session, _access_token(authorization, access_cookie))


async def current_workspace_context(
    x_workspace_id: str | None = Header(None, alias="X-Workspace-ID"),
    workspace_cookie: str | None = Cookie(None, alias=WORKSPACE_COOKIE),
    authorization: str | None = Header(None),
    access_cookie: str | None = Cookie(None, alias=ACCESS_COOKIE),
    session: AsyncSession = Depends(get_session),
) -> WorkspaceContext:
    """Never trust a client workspace id until it is checked against membership.

    Development keeps the legacy single workspace available only while auth is
    explicitly disabled. Production callers must authenticate and select one
    of their own workspaces.
    """
    if not settings.auth_enabled:
        _workspace_id.set("default")
        _actor_context.set(ActorContext(None, "owner"))
        return WorkspaceContext("default", None)
    user = await identity_service.current_user_from_token(session, _access_token(authorization, access_cookie))
    workspace_id = (x_workspace_id or workspace_cookie or "").strip()
    if not workspace_id:
        raise HTTPException(status_code=400, detail="缺少 X-Workspace-ID")
    member = await identity_service.require_member(session, user.id, workspace_id)
    _workspace_id.set(workspace_id)
    _actor_context.set(ActorContext(user.id, member.role))
    return WorkspaceContext(workspace_id, user, member.role)


async def require_workspace_editor(context: WorkspaceContext = Depends(current_workspace_context)) -> WorkspaceContext:
    """Allow mutations only to editor, admin, or owner roles."""
    if context.role not in {"owner", "admin", "editor"}:
        raise HTTPException(status_code=403, detail="当前角色无修改工作区资源的权限")
    return context


def require_workspace_capability(capability: str):
    """Create a reusable dependency for a fixed workspace capability.

    Resource routers use this instead of comparing role names themselves, so
    the server-side permission matrix remains the single source of truth.
    """
    if capability not in identity_service.ALL_CAPABILITIES:
        raise ValueError(f"未知工作区能力：{capability}")

    async def dependency(context: WorkspaceContext = Depends(current_workspace_context)) -> WorkspaceContext:
        if not identity_service.has_capability(context.role, capability):
            raise HTTPException(status_code=403, detail=f"当前角色无 {capability} 权限")
        return context

    return dependency


def ensure_workspace_context(context: WorkspaceContext, workspace_id: str) -> None:
    """Bind path-scoped identity routes to the authenticated workspace header."""
    if context.workspace_id != workspace_id:
        raise HTTPException(status_code=403, detail="请求工作区与当前工作区上下文不一致")


def _audit_csv_cell(value: object) -> str:
    """Render audit data safely for spreadsheet applications."""
    text = "" if value is None else str(value)
    return f"'{text}" if text.startswith(("=", "+", "-", "@")) else text


def _audit_logs_csv(rows: list[AuditLog]) -> str:
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["时间", "动作", "资源类型", "资源 ID", "操作者 ID", "元数据"])
    for row in rows:
        writer.writerow([
            row.created_at.isoformat() if row.created_at else "",
            _audit_csv_cell(row.action),
            _audit_csv_cell(row.resource_type),
            _audit_csv_cell(row.resource_id),
            _audit_csv_cell(row.actor_id),
            _audit_csv_cell(json.dumps(row.metadata_ or {}, ensure_ascii=False, sort_keys=True)),
        ])
    return output.getvalue()


def _audit_log_filters(workspace_id: str, action: str | None, resource_type: str | None, actor_id: str | None):
    filters = [AuditLog.workspace_id == workspace_id]
    if action and action.strip():
        filters.append(AuditLog.action == action.strip())
    if resource_type and resource_type.strip():
        filters.append(AuditLog.resource_type == resource_type.strip())
    if actor_id and actor_id.strip():
        filters.append(AuditLog.actor_id == actor_id.strip())
    return filters


@router.post("/register", response_model=AuthResponse, status_code=201)
async def register(body: RegisterRequest, request: Request, response: Response, session: AsyncSession = Depends(get_session)):
    if not settings.auth_allow_registration:
        raise HTTPException(status_code=403, detail="当前环境不允许注册")
    user, _ = await identity_service.register(session, **body.model_dump())
    auth = await identity_service.issue_session(session, user)
    await session.commit()
    user_workspaces = await identity_service.list_workspaces(session, user.id)
    _set_auth_cookies(response, auth, user_workspaces[0]["id"] if user_workspaces else None, request)
    return {**auth, "user": identity_service.user_response(user), "workspaces": user_workspaces}


@router.post("/login", response_model=AuthResponse)
async def login(body: LoginRequest, request: Request, response: Response, session: AsyncSession = Depends(get_session)):
    ip_address = request.client.host if request.client else ""
    user_agent = request.headers.get("user-agent", "")
    user = await identity_service.authenticate(session, body.email, body.password, ip_address=ip_address)
    auth = await identity_service.issue_session(session, user, ip_address=ip_address, user_agent=user_agent)
    await session.commit()
    user_workspaces = await identity_service.list_workspaces(session, user.id)
    _set_auth_cookies(response, auth, user_workspaces[0]["id"] if user_workspaces else None, request)
    return {**auth, "user": identity_service.user_response(user), "workspaces": user_workspaces}


@router.post("/refresh", response_model=AuthResponse)
async def refresh(
    request: Request,
    response: Response,
    body: RefreshTokenRequest | None = None,
    refresh_cookie: str | None = Cookie(None, alias=REFRESH_COOKIE),
    workspace_cookie: str | None = Cookie(None, alias=WORKSPACE_COOKIE),
    session: AsyncSession = Depends(get_session),
):
    refresh_token = body.refresh_token if body else refresh_cookie
    if not refresh_token:
        _clear_auth_cookies(response, request)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录已过期")
    user, auth = await identity_service.rotate_refresh_token(session, refresh_token)
    await session.commit()
    user_workspaces = await identity_service.list_workspaces(session, user.id)
    workspace_ids = {workspace["id"] for workspace in user_workspaces}
    selected_workspace = workspace_cookie if workspace_cookie in workspace_ids else (user_workspaces[0]["id"] if user_workspaces else None)
    _set_auth_cookies(response, auth, selected_workspace, request)
    return {**auth, "user": identity_service.user_response(user), "workspaces": user_workspaces}


# ---------------- Casdoor 统一登录（P25 试点，见 战略决策/统一登录改造方案_2026-11-25.md） ----------------

async def _issue_auth_reply(request: Request, response: Response, session: AsyncSession, user) -> dict:
    """统一登录成功后的会话签发：与密码登录完全同构（同 cookie、同响应形状）。"""
    ip_address = request.client.host if request.client else ""
    user_agent = request.headers.get("user-agent", "")
    auth = await identity_service.issue_session(session, user, ip_address=ip_address, user_agent=user_agent)
    await session.commit()
    user_workspaces = await identity_service.list_workspaces(session, user.id)
    _set_auth_cookies(response, auth, user_workspaces[0]["id"] if user_workspaces else None, request)
    return {**auth, "user": identity_service.user_response(user), "workspaces": user_workspaces}


@router.post("/oidc/callback")
async def oidc_callback(
    body: OidcCallbackRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    """授权码换本地会话：已绑定/可自动建档 → AuthReply；否则返回一次性绑定票据。"""
    try:
        profile = await casdoor_oidc.exchange_and_fetch_profile(body.code, body.code_verifier, body.redirect_uri)
    except CasdoorOidcError as exc:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail=str(exc)) from exc
    user = await identity_service.find_casdoor_user(session, profile["sub"])
    if user is None and settings.casdoor_auto_provision:
        action, created = await identity_service.provision_casdoor_user(session, profile)
        if action == "created" and created is not None:
            user = created
    if user is None:
        # 未绑定且未开自动建档（或邮箱撞车）：前端引导密码确认绑定，绝不按 email 自动关联
        ticket = await casdoor_oidc.create_binding_ticket(session, profile)
        await session.commit()
        return {
            "needs_binding": True,
            "ticket": ticket,
            "display_name": profile["name"] or profile["username"],
        }
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="账号已禁用")
    return await _issue_auth_reply(request, response, session, user)


@router.post("/oidc/bind")
async def oidc_bind(
    body: OidcBindRequest,
    request: Request,
    response: Response,
    session: AsyncSession = Depends(get_session),
):
    """绑定确认：本地账号密码校验通过后落 casdoor_sub 并签发本地会话。"""
    if not casdoor_oidc.enabled():
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="统一登录未配置")
    profile = await casdoor_oidc.consume_binding_ticket(session, body.ticket)
    await session.commit()
    if not profile:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="绑定票据无效或已过期，请重新发起统一登录")
    user = await identity_service.bind_casdoor_user(session, profile, body.email, body.password)
    return await _issue_auth_reply(request, response, session, user)


@router.post("/password/forgot", status_code=202)
async def forgot_password(
    body: ForgotPasswordRequest,
    request: Request,
    tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_session),
):
    ip_address = request.client.host if request.client else ""
    if not identity_service.ensure_password_reset_request_allowed(body.email, ip_address):
        # Preserve the same response for known and unknown accounts, while
        # ensuring repeated requests cannot fan out reset mails.
        return {"ok": True}
    identity_service.record_password_reset_request(body.email, ip_address)
    user, token = await identity_service.create_password_reset(session, body.email)
    if user:
        await identity_service.append_audit_log(
            session,
            workspace_id=None,
            actor_id=user.id,
            action="auth.password_reset_requested",
            resource_type="user",
            resource_id=user.id,
        )
    await session.commit()
    if user and token:
        tasks.add_task(identity_service.send_password_reset_email, user.email, token)
    # Always respond identically to avoid account enumeration.
    return {"ok": True}


@router.post("/password/reset", status_code=204)
async def reset_password(body: ResetPasswordRequest, session: AsyncSession = Depends(get_session)):
    user = await identity_service.reset_password(session, body.token, body.new_password)
    await identity_service.append_audit_log(
        session,
        workspace_id=None,
        actor_id=user.id,
        action="auth.password_reset_completed",
        resource_type="user",
        resource_id=user.id,
    )
    await session.commit()


@router.post("/logout", status_code=204, dependencies=[Depends(require_csrf_token)])
async def logout(
    request: Request,
    response: Response,
    authorization: str | None = Header(None),
    access_cookie: str | None = Cookie(None, alias=ACCESS_COOKIE),
    session: AsyncSession = Depends(get_session),
):
    token = authorization[7:].strip() if authorization and authorization.lower().startswith("bearer ") else access_cookie
    if token:
        row = await session.scalar(select(AuthSession).where(AuthSession.token_hash == hashlib.sha256(token.encode()).hexdigest()))
        if row:
            row.revoked_at = datetime.now(UTC)
            await session.commit()
    _clear_auth_cookies(response, request)


@router.get("/me", response_model=UserResponse)
async def me(user: User = Depends(current_user)):
    return identity_service.user_response(user)


@router.patch("/me/profile", response_model=UserResponse, dependencies=[Depends(require_csrf_token)])
async def update_profile(
    body: UpdateProfileRequest,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    changed_fields: list[str] = []
    name = body.name.strip()
    if name != user.name:
        user.name = name
        changed_fields.append("name")
    if "avatar" in body.model_fields_set and body.avatar != user.avatar:
        user.avatar = body.avatar
        changed_fields.append("avatar")
    if changed_fields:
        await identity_service.append_audit_log(
            session,
            workspace_id=None,
            actor_id=user.id,
            action="auth.profile_updated",
            resource_type="user",
            resource_id=user.id,
            metadata={"fields": changed_fields},
        )
        await session.commit()
    return identity_service.user_response(user)


@router.patch("/me/password", status_code=204, dependencies=[Depends(require_csrf_token)])
async def change_password(
    body: ChangePasswordRequest,
    authorization: str | None = Header(None),
    access_cookie: str | None = Cookie(None, alias=ACCESS_COOKIE),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    # v3.0.1 P3：scrypt 出事件循环线程
    if not await identity_service.verify_password_async(body.current_password, user.password_hash):
        raise HTTPException(status_code=400, detail="当前密码错误")
    user.password_hash = await identity_service._password_hash_async(body.new_password)
    current_token = authorization[7:].strip() if authorization and authorization.lower().startswith("bearer ") else (access_cookie or "")
    await identity_service.revoke_other_sessions(session, user.id, current_token)
    await identity_service.append_audit_log(
        session,
        workspace_id=None,
        actor_id=user.id,
        action="auth.password_changed",
        resource_type="user",
        resource_id=user.id,
    )
    await session.commit()


@router.get("/sessions")
async def list_sessions(user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    rows = (await session.execute(select(AuthSession).where(AuthSession.user_id == user.id).order_by(AuthSession.created_at.desc()))).scalars().all()
    return {"sessions": [{"id": row.id, "expiresAt": row.expires_at, "revokedAt": row.revoked_at, "createdAt": row.created_at, "ipAddress": row.ip_address, "userAgent": row.user_agent} for row in rows]}


@router.delete("/sessions/{session_id}", status_code=204, dependencies=[Depends(require_csrf_token)])
async def revoke_session(session_id: str, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    row = await session.get(AuthSession, session_id)
    if not row or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="会话不存在")
    row.revoked_at = datetime.now(UTC)
    await identity_service.append_audit_log(
        session,
        workspace_id=None,
        actor_id=user.id,
        action="auth.session_revoked",
        resource_type="auth_session",
        resource_id=row.id,
    )
    await session.commit()


@router.get("/workspaces", response_model=list[WorkspaceResponse])
async def workspaces(
    response: Response,
    csrf_cookie: str | None = Cookie(None, alias=CSRF_COOKIE),
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    if settings.auth_enabled and not csrf_cookie:
        response.set_cookie(
            CSRF_COOKIE,
            secrets.token_urlsafe(32),
            max_age=settings.auth_refresh_session_days * 24 * 60 * 60,
            httponly=False,
            secure=_cookie_secure(),
            samesite="lax",
            path="/",
        )
    return await identity_service.list_workspaces(session, user.id)


@router.post("/switch-workspace", response_model=WorkspaceResponse, dependencies=[Depends(require_csrf_token)])
async def switch_workspace(workspace_id: str, response: Response, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    member = await identity_service.require_member(session, user.id, workspace_id)
    workspace = await session.get(Workspace, workspace_id)
    if not workspace:
        raise HTTPException(status_code=404, detail="工作区不存在")
    response.set_cookie(
        WORKSPACE_COOKIE,
        workspace.id,
        max_age=settings.auth_refresh_session_days * 24 * 60 * 60,
        httponly=True,
        secure=_cookie_secure(),
        samesite="lax",
        path="/",
    )
    await identity_service.append_audit_log(
        session,
        workspace_id=workspace.id,
        actor_id=user.id,
        action="workspace.switched",
        resource_type="workspace",
        resource_id=workspace.id,
    )
    await session.commit()
    return {"id": workspace.id, "name": workspace.name, "slug": workspace.slug, "role": member.role}


@router.post("/workspaces", response_model=WorkspaceResponse, status_code=201, dependencies=[Depends(require_csrf_token)])
async def create_workspace(body: CreateWorkspaceRequest, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    workspace = Workspace(name=body.name.strip(), slug=await identity_service.unique_slug(session, body.name))
    session.add(workspace)
    await session.flush()
    session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role="owner"))
    await identity_service.append_audit_log(
        session,
        workspace_id=workspace.id,
        actor_id=user.id,
        action="workspace.created",
        resource_type="workspace",
        resource_id=workspace.id,
        metadata={"name": workspace.name},
    )
    await session.commit()
    return {"id": workspace.id, "name": workspace.name, "slug": workspace.slug, "role": "owner"}


@router.get("/workspaces/{workspace_id}/capabilities", response_model=WorkspaceCapabilitiesResponse)
async def workspace_capabilities(workspace_id: str, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    member = await identity_service.require_member(session, user.id, workspace_id)
    return {
        "workspace_id": workspace_id,
        "role": member.role,
        "capabilities": identity_service.capabilities_for_role(member.role),
    }


@router.get("/workspaces/{workspace_id}/audit-logs")
async def list_audit_logs(
    workspace_id: str,
    limit: int = 50,
    action: str | None = None,
    resource_type: str | None = None,
    actor_id: str | None = None,
    context: WorkspaceContext = Depends(require_workspace_capability("audit.read")),
    session: AsyncSession = Depends(get_session),
):
    ensure_workspace_context(context, workspace_id)
    safe_limit = max(1, min(limit, 200))
    filters = _audit_log_filters(workspace_id, action, resource_type, actor_id)
    rows = (
        await session.execute(
            select(AuditLog)
            .where(*filters)
            .order_by(AuditLog.created_at.desc())
            .limit(safe_limit)
        )
    ).scalars().all()
    return {
        "logs": [
            AuditLogResponse(
                id=row.id,
                workspace_id=row.workspace_id,
                actor_id=row.actor_id,
                action=row.action,
                resource_type=row.resource_type,
                resource_id=row.resource_id,
                metadata=row.metadata_ or {},
                created_at=row.created_at,
            )
            for row in rows
        ]
    }


@router.post(
    "/workspaces/{workspace_id}/audit-logs/export",
    dependencies=[Depends(require_csrf_token)],
)
async def export_audit_logs(
    workspace_id: str,
    action: str | None = None,
    resource_type: str | None = None,
    actor_id: str | None = None,
    context: WorkspaceContext = Depends(require_workspace_capability("audit.read")),
    session: AsyncSession = Depends(get_session),
):
    """Export one workspace's audit log without exposing other workspaces."""
    ensure_workspace_context(context, workspace_id)
    filters = _audit_log_filters(workspace_id, action, resource_type, actor_id)
    rows = (
        await session.execute(
            select(AuditLog)
            .where(*filters)
            .order_by(AuditLog.created_at.desc())
            .limit(10_000)
        )
    ).scalars().all()
    await identity_service.append_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=context.user.id if context.user else None,
        action="audit.exported",
        resource_type="audit_log",
        metadata={"format": "csv", "rowCount": len(rows)},
    )
    await session.commit()
    filename = f"审计日志-{datetime.now(UTC).strftime('%Y%m%d%H%M%S')}.csv"
    return Response(
        content="\ufeff" + _audit_logs_csv(rows),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(filename)}"},
    )


@router.get("/workspaces/{workspace_id}/members")
async def list_members(workspace_id: str, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    await identity_service.require_member(session, user.id, workspace_id)
    rows = (await session.execute(select(User, WorkspaceMember).join(WorkspaceMember).where(WorkspaceMember.workspace_id == workspace_id))).all()
    # `id` remains the user ID for display and compatibility; mutations must use
    # the workspace-membership ID because a user can belong to many workspaces.
    return {
        "members": [
            {**identity_service.user_response(member), "membershipId": membership.id, "role": membership.role}
            for member, membership in rows
        ]
    }


@router.post("/workspaces/{workspace_id}/members", status_code=201, dependencies=[Depends(require_csrf_token)])
async def add_member(workspace_id: str, body: AddWorkspaceMemberRequest, user: User = Depends(current_user), context: WorkspaceContext = Depends(require_workspace_capability("workspace.member.manage")), session: AsyncSession = Depends(get_session)):
    ensure_workspace_context(context, workspace_id)
    member_user = await session.scalar(select(User).where(User.email == body.email.lower().strip()))
    if not member_user:
        raise HTTPException(status_code=404, detail="用户不存在；请先完成注册")
    if await session.scalar(select(WorkspaceMember.id).where(WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == member_user.id)):
        raise HTTPException(status_code=409, detail="用户已在该工作区")
    row = WorkspaceMember(workspace_id=workspace_id, user_id=member_user.id, role=body.role)
    session.add(row)
    await identity_service.append_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=user.id,
        action="workspace.member.added",
        resource_type="workspace_member",
        resource_id=member_user.id,
        metadata={"role": body.role},
    )
    await session.commit()
    return {**identity_service.user_response(member_user), "role": row.role}


@router.patch("/workspaces/{workspace_id}/members/{member_id}", dependencies=[Depends(require_csrf_token)])
async def update_member(workspace_id: str, member_id: str, body: UpdateWorkspaceMemberRequest, user: User = Depends(current_user), context: WorkspaceContext = Depends(require_workspace_capability("workspace.member.manage")), session: AsyncSession = Depends(get_session)):
    ensure_workspace_context(context, workspace_id)
    actor = context
    member = await session.scalar(select(WorkspaceMember).where(WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.id == member_id))
    if not member or member.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="成员不存在")
    if member.role == "owner":
        raise HTTPException(status_code=403, detail="不能修改工作区所有者")
    if member.user_id == user.id:
        raise HTTPException(status_code=403, detail="管理员不能变更自己的角色")
    if actor.role == "admin" and member.role == "admin":
        raise HTTPException(status_code=403, detail="管理员不能变更其他管理员的角色")
    old_role = member.role
    member.role = body.role
    await identity_service.append_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=user.id,
        action="workspace.member.role_changed",
        resource_type="workspace_member",
        resource_id=member.id,
        metadata={"from": old_role, "to": body.role, "targetUserId": member.user_id},
    )
    await session.commit()
    return {"id": member.id, "role": member.role}


@router.delete("/workspaces/{workspace_id}/leave", status_code=204, dependencies=[Depends(require_csrf_token)])
async def leave_workspace(workspace_id: str, user: User = Depends(current_user), session: AsyncSession = Depends(get_session)):
    """Let a non-owner leave a workspace without affecting other workspaces."""
    membership = await identity_service.require_member(session, user.id, workspace_id)
    if membership.role == "owner":
        raise HTTPException(status_code=403, detail="工作区所有者不能退出；请先转移所有权")
    await session.delete(membership)
    await identity_service.append_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=user.id,
        action="workspace.member.left",
        resource_type="workspace_member",
        resource_id=membership.id,
        metadata={"targetUserId": user.id},
    )
    await session.commit()


@router.delete("/workspaces/{workspace_id}/members/{member_id}", status_code=204, dependencies=[Depends(require_csrf_token)])
async def remove_member(workspace_id: str, member_id: str, user: User = Depends(current_user), context: WorkspaceContext = Depends(require_workspace_capability("workspace.member.remove")), session: AsyncSession = Depends(get_session)):
    ensure_workspace_context(context, workspace_id)
    member = await session.get(WorkspaceMember, member_id)
    if not member or member.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="成员不存在")
    if member.role == "owner":
        raise HTTPException(status_code=403, detail="不能移除工作区所有者")
    target_user_id = member.user_id
    await identity_service.revoke_all_sessions(session, member.user_id)
    await session.delete(member)
    await identity_service.append_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=user.id,
        action="workspace.member.removed",
        resource_type="workspace_member",
        resource_id=member_id,
        metadata={"targetUserId": target_user_id},
    )
    await session.commit()


@router.post("/workspaces/{workspace_id}/members/{member_id}/transfer-owner", status_code=204, dependencies=[Depends(require_csrf_token)])
async def transfer_workspace_owner(workspace_id: str, member_id: str, user: User = Depends(current_user), context: WorkspaceContext = Depends(require_workspace_capability("workspace.owner.transfer")), session: AsyncSession = Depends(get_session)):
    """Transfer ownership atomically; only the current owner can perform it."""
    ensure_workspace_context(context, workspace_id)
    actor = await identity_service.require_member(session, user.id, workspace_id)
    target = await session.get(WorkspaceMember, member_id)
    if not target or target.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="成员不存在")
    if target.id == actor.id:
        raise HTTPException(status_code=400, detail="不能将所有权转移给自己")
    actor.role = "admin"
    target.role = "owner"
    await identity_service.append_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=user.id,
        action="workspace.owner.transferred",
        resource_type="workspace_member",
        resource_id=target.id,
        metadata={"fromMemberId": actor.id, "toMemberId": target.id, "toUserId": target.user_id},
    )
    await session.commit()


@router.get("/workspaces/{workspace_id}/invitations")
async def list_invitations(workspace_id: str, user: User = Depends(current_user), context: WorkspaceContext = Depends(require_workspace_capability("workspace.member.manage")), session: AsyncSession = Depends(get_session)):
    ensure_workspace_context(context, workspace_id)
    rows = (await session.execute(select(WorkspaceInvitation).where(WorkspaceInvitation.workspace_id == workspace_id).order_by(WorkspaceInvitation.created_at.desc()))).scalars().all()
    return {"invitations": [{"id": row.id, "email": row.email, "role": row.role, "expiresAt": row.expires_at, "acceptedAt": row.accepted_at, "revokedAt": row.revoked_at} for row in rows]}


@router.post("/workspaces/{workspace_id}/invitations", status_code=201, dependencies=[Depends(require_csrf_token)])
async def create_invitation(workspace_id: str, body: CreateInvitationRequest, tasks: BackgroundTasks, user: User = Depends(current_user), context: WorkspaceContext = Depends(require_workspace_capability("workspace.member.manage")), session: AsyncSession = Depends(get_session)):
    ensure_workspace_context(context, workspace_id)
    import secrets
    from datetime import timedelta
    token = secrets.token_urlsafe(48)
    invitation = WorkspaceInvitation(workspace_id=workspace_id, email=body.email.lower().strip(), role=body.role, token_hash=hashlib.sha256(token.encode()).hexdigest(), invited_by=user.id, expires_at=datetime.now(UTC) + timedelta(days=settings.auth_invitation_days))
    session.add(invitation)
    await session.flush()
    await identity_service.append_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=user.id,
        action="workspace.invitation.created",
        resource_type="workspace_invitation",
        resource_id=invitation.id,
        metadata={"email": invitation.email, "role": invitation.role},
    )
    await session.commit()
    workspace = await session.get(Workspace, workspace_id)
    tasks.add_task(identity_service.send_workspace_invitation_email, invitation.email, workspace.name if workspace else "千智启源工作区", token)
    # Raw token is returned once as a fallback when SMTP is not configured.
    return {"id": invitation.id, "token": token, "email": invitation.email, "role": invitation.role, "expiresAt": invitation.expires_at}


@router.post("/invitations/accept", response_model=WorkspaceResponse, dependencies=[Depends(require_csrf_token)])
async def accept_invitation(
    body: AcceptInvitationRequest,
    response: Response,
    user: User = Depends(current_user),
    session: AsyncSession = Depends(get_session),
):
    invitation = await session.scalar(select(WorkspaceInvitation).where(WorkspaceInvitation.token_hash == hashlib.sha256(body.token.encode()).hexdigest(), WorkspaceInvitation.accepted_at.is_(None), WorkspaceInvitation.revoked_at.is_(None), WorkspaceInvitation.expires_at > datetime.now(UTC)))
    if not invitation or invitation.email != user.email.lower():
        raise HTTPException(status_code=400, detail="邀请无效、已过期或与当前邮箱不匹配")
    member = await session.scalar(
        select(WorkspaceMember).where(
            WorkspaceMember.workspace_id == invitation.workspace_id,
            WorkspaceMember.user_id == user.id,
        )
    )
    if not member:
        session.add(WorkspaceMember(workspace_id=invitation.workspace_id, user_id=user.id, role=invitation.role))
        role = invitation.role
    else:
        role = member.role
    invitation.accepted_at = datetime.now(UTC)
    await identity_service.append_audit_log(
        session,
        workspace_id=invitation.workspace_id,
        actor_id=user.id,
        action="workspace.invitation.accepted",
        resource_type="workspace_invitation",
        resource_id=invitation.id,
        metadata={"role": invitation.role},
    )
    await session.commit()
    workspace = await session.get(Workspace, invitation.workspace_id)
    if not workspace:
        raise HTTPException(status_code=404, detail="受邀工作区不存在")
    response.set_cookie(
        WORKSPACE_COOKIE,
        workspace.id,
        max_age=settings.auth_refresh_session_days * 24 * 60 * 60,
        httponly=True,
        secure=_cookie_secure(),
        samesite="lax",
        path="/",
    )
    return {"id": workspace.id, "name": workspace.name, "slug": workspace.slug, "role": role}


@router.post("/workspaces/{workspace_id}/invitations/{invitation_id}/resend", dependencies=[Depends(require_csrf_token)])
async def resend_invitation(
    workspace_id: str,
    invitation_id: str,
    tasks: BackgroundTasks,
    user: User = Depends(current_user),
    context: WorkspaceContext = Depends(require_workspace_capability("workspace.member.manage")),
    session: AsyncSession = Depends(get_session),
):
    """Rotate an unaccepted invitation token so administrators can safely resend its link."""
    ensure_workspace_context(context, workspace_id)
    invitation = await session.get(WorkspaceInvitation, invitation_id)
    if not invitation or invitation.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="邀请不存在")
    if invitation.accepted_at or invitation.revoked_at:
        raise HTTPException(status_code=400, detail="只能重新发送等待接受的邀请")

    from datetime import timedelta

    token = secrets.token_urlsafe(48)
    invitation.token_hash = hashlib.sha256(token.encode()).hexdigest()
    invitation.expires_at = datetime.now(UTC) + timedelta(days=settings.auth_invitation_days)
    await identity_service.append_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=user.id,
        action="workspace.invitation.resent",
        resource_type="workspace_invitation",
        resource_id=invitation.id,
        metadata={"email": invitation.email, "role": invitation.role},
    )
    await session.commit()
    workspace = await session.get(Workspace, workspace_id)
    tasks.add_task(identity_service.send_workspace_invitation_email, invitation.email, workspace.name if workspace else "千智启源工作区", token)
    return {"id": invitation.id, "token": token, "email": invitation.email, "role": invitation.role, "expiresAt": invitation.expires_at}


@router.delete("/workspaces/{workspace_id}/invitations/{invitation_id}", status_code=204, dependencies=[Depends(require_csrf_token)])
async def revoke_invitation(workspace_id: str, invitation_id: str, user: User = Depends(current_user), context: WorkspaceContext = Depends(require_workspace_capability("workspace.member.manage")), session: AsyncSession = Depends(get_session)):
    ensure_workspace_context(context, workspace_id)
    invitation = await session.get(WorkspaceInvitation, invitation_id)
    if not invitation or invitation.workspace_id != workspace_id:
        raise HTTPException(status_code=404, detail="邀请不存在")
    invitation.revoked_at = datetime.now(UTC)
    await identity_service.append_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=user.id,
        action="workspace.invitation.revoked",
        resource_type="workspace_invitation",
        resource_id=invitation.id,
        metadata={"email": invitation.email},
    )
    await session.commit()
