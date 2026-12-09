import base64
import hashlib
import hmac
import re
import secrets
import smtplib
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from email.message import EmailMessage

import redis
from fastapi import HTTPException, status
from sqlalchemy import case, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.libs.logging import get_logger
from app.models.identity import (
    AuditLog,
    AuthSession,
    PasswordResetToken,
    User,
    Workspace,
    WorkspaceMember,
    WorkspaceRole,
)

ROLE_CAPABILITIES: dict[str, set[str]] = {
    WorkspaceRole.OWNER.value: {
        "workspace.settings.manage",
        "workspace.member.manage",
        "workspace.member.remove",
        "workspace.owner.transfer",
        "integration.manage",
        "credential.manage",
        "model.read",
        "workflow.create",
        "workflow.edit",
        "workflow.run",
        "workflow.delete",
        "workflow.publish_tool",
        "automation.read",
        "automation.write",
        "automation.delete",
        "knowledge.read",
        "knowledge.edit",
        "knowledge.delete",
        "knowledge.retrieve",
        "file.read",
        "file.write",
        "file.delete",
        "table.read",
        "table.write",
        "table.delete",
        "table.import",
        "table.export",
        "audit.read",
    },
    WorkspaceRole.ADMIN.value: {
        "workspace.member.manage",
        "integration.manage",
        "credential.manage",
        "model.read",
        "workflow.create",
        "workflow.edit",
        "workflow.run",
        "workflow.delete",
        "workflow.publish_tool",
        "automation.read",
        "automation.write",
        "automation.delete",
        "knowledge.read",
        "knowledge.edit",
        "knowledge.delete",
        "knowledge.retrieve",
        "file.read",
        "file.write",
        "file.delete",
        "table.read",
        "table.write",
        "table.delete",
        "table.import",
        "table.export",
        "audit.read",
    },
    WorkspaceRole.EDITOR.value: {
        "model.read",
        "workflow.create",
        "workflow.edit",
        "workflow.run",
        "workflow.publish_tool",
        "automation.read",
        "automation.write",
        "knowledge.read",
        "knowledge.edit",
        "knowledge.retrieve",
        "file.read",
        "file.write",
        "table.read",
        "table.write",
        "table.import",
        "table.export",
    },
    WorkspaceRole.MEMBER.value: {
        "model.read",
        "workflow.run",
        "automation.read",
        "knowledge.read",
        "knowledge.retrieve",
        "file.read",
        "file.write",
        "table.read",
        "table.write",
        "table.import",
        "table.export",
    },
    WorkspaceRole.VIEWER.value: {
        "model.read",
        "automation.read",
        "knowledge.read",
        "knowledge.retrieve",
        "file.read",
        "table.read",
        "table.export",
    },
}

ALL_CAPABILITIES = sorted({item for values in ROLE_CAPABILITIES.values() for item in values})

# P1 登录风控：Redis 可用时跨实例共享；本地队列只作为开发或 Redis
# 暂不可用时的安全降级，不能作为生产多实例的唯一防线。
logger = get_logger("service.identity")
_login_failures: dict[str, deque[datetime]] = defaultdict(deque)
LOGIN_FAILURE_WINDOW = timedelta(minutes=15)
LOGIN_FAILURE_LIMIT = 8
_login_rate_limit_redis: redis.Redis | None = None
_login_rate_limit_redis_failed = False
_password_reset_requests: dict[str, deque[datetime]] = defaultdict(deque)
_audit_alert_deliveries: dict[str, datetime] = {}


def _login_keys(email: str, ip_address: str) -> tuple[str, str]:
    return (f"email:{email.lower().strip()}", f"ip:{ip_address or 'unknown'}")


def _redis_login_key(key: str) -> str:
    """Avoid putting raw emails or IPs into Redis keys."""
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return f"auth:login-failures:{digest}"


def _password_reset_keys(email: str, ip_address: str) -> tuple[str, str]:
    return (f"email:{email.lower().strip()}", f"ip:{ip_address or 'unknown'}")


def _redis_password_reset_key(key: str) -> str:
    digest = hashlib.sha256(key.encode("utf-8")).hexdigest()
    return f"auth:password-reset-requests:{digest}"


def ensure_password_reset_request_allowed(email: str, ip_address: str) -> bool:
    """Return whether a reset mail may be issued without exposing account state."""
    keys = _password_reset_keys(email, ip_address)
    limit = settings.auth_password_reset_request_limit
    window_seconds = settings.auth_password_reset_request_window_seconds
    client = _login_rate_limit_client()
    if client:
        try:
            return all(int(client.get(_redis_password_reset_key(key)) or 0) < limit for key in keys)
        except Exception as exc:
            _disable_redis_login_rate_limit(exc)

    now = datetime.now(UTC)
    window = timedelta(seconds=window_seconds)
    for key in keys:
        attempts = _password_reset_requests[key]
        while attempts and now - attempts[0] > window:
            attempts.popleft()
        if len(attempts) >= limit:
            return False
    return True


def record_password_reset_request(email: str, ip_address: str) -> None:
    keys = _password_reset_keys(email, ip_address)
    window_seconds = settings.auth_password_reset_request_window_seconds
    client = _login_rate_limit_client()
    if client:
        try:
            with client.pipeline() as pipe:
                for key in keys:
                    redis_key = _redis_password_reset_key(key)
                    pipe.incr(redis_key)
                    pipe.expire(redis_key, window_seconds, nx=True)
                pipe.execute()
            return
        except Exception as exc:
            _disable_redis_login_rate_limit(exc)
    now = datetime.now(UTC)
    for key in keys:
        _password_reset_requests[key].append(now)


def _login_rate_limit_client() -> redis.Redis | None:
    global _login_rate_limit_redis, _login_rate_limit_redis_failed
    if not settings.auth_login_rate_limit_redis_enabled or _login_rate_limit_redis_failed:
        return None
    if _login_rate_limit_redis is None:
        _login_rate_limit_redis = redis.from_url(
            settings.redis_url,
            decode_responses=True,
            socket_connect_timeout=settings.auth_login_rate_limit_redis_timeout_seconds,
            socket_timeout=settings.auth_login_rate_limit_redis_timeout_seconds,
        )
    return _login_rate_limit_redis


def _disable_redis_login_rate_limit(exc: Exception) -> None:
    global _login_rate_limit_redis_failed
    if not _login_rate_limit_redis_failed:
        logger.warning("Redis 登录限流不可用，降级为本地计数：%s", str(exc)[:160])
    _login_rate_limit_redis_failed = True


def _local_login_allowed(keys: tuple[str, str]) -> None:
    now = datetime.now(UTC)
    for key in keys:
        attempts = _login_failures[key]
        while attempts and now - attempts[0] > LOGIN_FAILURE_WINDOW:
            attempts.popleft()
        if len(attempts) >= LOGIN_FAILURE_LIMIT:
            raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="登录尝试过于频繁，请 15 分钟后重试")


def ensure_login_allowed(email: str, ip_address: str) -> None:
    keys = _login_keys(email, ip_address)
    client = _login_rate_limit_client()
    if client:
        try:
            for key in keys:
                if int(client.get(_redis_login_key(key)) or 0) >= LOGIN_FAILURE_LIMIT:
                    raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="登录尝试过于频繁，请 15 分钟后重试")
            return
        except HTTPException:
            raise
        except Exception as exc:
            _disable_redis_login_rate_limit(exc)
    _local_login_allowed(keys)


def record_login_failure(email: str, ip_address: str) -> None:
    keys = _login_keys(email, ip_address)
    client = _login_rate_limit_client()
    if client:
        try:
            with client.pipeline() as pipe:
                for key in keys:
                    redis_key = _redis_login_key(key)
                    pipe.incr(redis_key)
                    pipe.expire(redis_key, int(LOGIN_FAILURE_WINDOW.total_seconds()), nx=True)
                pipe.execute()
            return
        except Exception as exc:
            _disable_redis_login_rate_limit(exc)
    now = datetime.now(UTC)
    for key in keys:
        _login_failures[key].append(now)


def clear_login_failures(email: str, ip_address: str) -> None:
    keys = _login_keys(email, ip_address)
    client = _login_rate_limit_client()
    if client:
        try:
            client.delete(*[_redis_login_key(key) for key in keys])
            return
        except Exception as exc:
            _disable_redis_login_rate_limit(exc)
    for key in keys:
        _login_failures.pop(key, None)


def _password_hash(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode("utf-8"), salt=salt, n=2**14, r=8, p=1)
    return "scrypt$16384$8$1$%s$%s" % (base64.b64encode(salt).decode(), base64.b64encode(digest).decode())


def verify_password(password: str, stored: str) -> bool:
    try:
        algorithm, n, r, p, salt_b64, digest_b64 = stored.split("$")
        candidate = hashlib.scrypt(password.encode("utf-8"), salt=base64.b64decode(salt_b64), n=int(n), r=int(r), p=int(p))
        return algorithm == "scrypt" and hmac.compare_digest(candidate, base64.b64decode(digest_b64))
    except (TypeError, ValueError):
        return False


# v3.0.1 P3（A3）：scrypt 单次 ~100ms CPU——事件循环内同步调用会让每次登录
# 卡循环 ~100ms、并发登录排队放大。async 入口一律走 to_thread（OpenSSL 释放
# GIL 后线程池并行产生真实收益）；sync 版保留给非事件循环上下文。
async def _password_hash_async(password: str, salt: bytes | None = None) -> str:
    import asyncio

    return await asyncio.to_thread(_password_hash, password, salt)


async def verify_password_async(password: str, stored: str) -> bool:
    import asyncio

    return await asyncio.to_thread(verify_password, password, stored)


def _slug(value: str) -> str:
    return (re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-") or "workspace")[:60]


async def unique_slug(session: AsyncSession, name: str) -> str:
    base, candidate, suffix = _slug(name), _slug(name), 1
    while await session.scalar(select(Workspace.id).where(Workspace.slug == candidate)):
        suffix += 1
        candidate = f"{base[:55]}-{suffix}"
    return candidate


def user_response(user: User) -> dict:
    return {
        "id": user.id,
        "email": user.email,
        "name": user.name,
        "avatar": user.avatar,
        "is_active": user.is_active,
        "is_platform_operator": bool(getattr(user, "is_superuser", False)),
        "created_at": user.created_at,
    }


async def list_workspaces(session: AsyncSession, user_id: str) -> list[dict]:
    rows = (
        await session.execute(
            select(Workspace, WorkspaceMember.role)
            .join(WorkspaceMember)
            .where(WorkspaceMember.user_id == user_id)
            .order_by(case((Workspace.id == "default", 0), else_=1), Workspace.created_at)
        )
    ).all()
    return [{"id": item.id, "name": item.name, "slug": item.slug, "role": role} for item, role in rows]


def capabilities_for_role(role: str) -> dict[str, bool]:
    allowed = ROLE_CAPABILITIES.get(role, set())
    return {capability: capability in allowed for capability in ALL_CAPABILITIES}


def has_capability(role: str, capability: str) -> bool:
    return capability in ROLE_CAPABILITIES.get(role, set())


async def append_audit_log(
    session: AsyncSession,
    *,
    workspace_id: str | None,
    actor_id: str | None,
    action: str,
    resource_type: str,
    resource_id: str | None = None,
    metadata: dict | None = None,
) -> None:
    session.add(
        AuditLog(
            workspace_id=workspace_id,
            actor_id=actor_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            metadata_=metadata or {},
        )
    )
    send_audit_alert(action=action, workspace_id=workspace_id, resource_type=resource_type, resource_id=resource_id)


def send_audit_alert(*, action: str, workspace_id: str | None, resource_type: str, resource_id: str | None) -> None:
    """Best-effort alert for high-risk audit events without leaking event metadata."""
    recipients = [item.strip() for item in settings.audit_alert_emails.split(",") if item.strip()]
    watched_actions = {item.strip() for item in settings.audit_alert_actions.split(",") if item.strip()}
    if not recipients or action not in watched_actions:
        return
    if not settings.smtp_host or not settings.smtp_from:
        logger.warning("Audit alert skipped because SMTP is not configured: action=%s", action)
        return
    dedup_key = hashlib.sha256(f"{action}:{workspace_id}:{resource_type}:{resource_id}".encode("utf-8")).hexdigest()
    now = datetime.now(UTC)
    previous = _audit_alert_deliveries.get(dedup_key)
    if previous and (now - previous).total_seconds() < settings.audit_alert_dedup_seconds:
        logger.info("Audit alert deduplicated: action=%s", action)
        return
    message = EmailMessage()
    message["Subject"] = f"Qianzhi security audit alert: {action}"
    message["From"] = settings.smtp_from
    message["To"] = ", ".join(recipients)
    message.set_content(
        "A high-risk workspace security event was recorded.\n"
        f"action: {action}\nworkspace_id: {workspace_id or '-'}\n"
        f"resource_type: {resource_type}\nresource_id: {resource_id or '-'}\n"
        "Review the workspace audit log for authorized details."
    )
    try:
        _send_smtp_message(message)
        _audit_alert_deliveries[dedup_key] = now
        logger.info("Audit alert sent: action=%s recipients=%d", action, len(recipients))
    except Exception as exc:
        # Alert delivery must never roll back the protected business operation.
        logger.warning("Audit alert delivery failed: action=%s error=%s", action, str(exc)[:160])


async def register(session: AsyncSession, *, email: str, password: str, name: str, workspace_name: str) -> tuple[User, Workspace]:
    email = email.lower().strip()
    if await session.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(status_code=409, detail="该邮箱已注册")
    user = User(email=email, name=name.strip(), password_hash=await _password_hash_async(password))
    workspace = Workspace(name=workspace_name.strip(), slug=await unique_slug(session, workspace_name))
    session.add_all([user, workspace])
    await session.flush()
    session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role=WorkspaceRole.OWNER.value))
    return user, workspace


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


async def issue_session(session: AsyncSession, user: User, *, ip_address: str = "", user_agent: str = "") -> dict:
    token = secrets.token_urlsafe(48)
    refresh_token = secrets.token_urlsafe(48)
    expires_at = datetime.now(UTC) + timedelta(hours=settings.auth_session_hours)
    refresh_expires_at = datetime.now(UTC) + timedelta(days=settings.auth_refresh_session_days)
    session.add(AuthSession(user_id=user.id, token_hash=_token_hash(token), expires_at=expires_at,
                            refresh_token_hash=_token_hash(refresh_token), refresh_expires_at=refresh_expires_at,
                            ip_address=ip_address[:64], user_agent=user_agent[:512]))
    user.last_login_at = datetime.now(UTC)
    await session.flush()
    return {"access_token": token, "expires_at": expires_at, "refresh_token": refresh_token, "refresh_expires_at": refresh_expires_at}


async def rotate_refresh_token(session: AsyncSession, refresh_token: str) -> tuple[User, dict]:
    row = await session.scalar(select(AuthSession).where(
        AuthSession.refresh_token_hash == _token_hash(refresh_token),
        AuthSession.revoked_at.is_(None),
        AuthSession.refresh_expires_at > datetime.now(UTC),
    ))
    user = await session.get(User, row.user_id) if row else None
    if not row or not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录已过期", headers={"WWW-Authenticate": "Bearer"})
    token, new_refresh = secrets.token_urlsafe(48), secrets.token_urlsafe(48)
    row.token_hash = _token_hash(token)
    row.refresh_token_hash = _token_hash(new_refresh)
    row.expires_at = datetime.now(UTC) + timedelta(hours=settings.auth_session_hours)
    row.refresh_expires_at = datetime.now(UTC) + timedelta(days=settings.auth_refresh_session_days)
    await session.flush()
    return user, {"access_token": token, "expires_at": row.expires_at, "refresh_token": new_refresh, "refresh_expires_at": row.refresh_expires_at}


async def create_password_reset(session: AsyncSession, email: str) -> tuple[User | None, str | None]:
    user = await session.scalar(select(User).where(User.email == email.lower().strip(), User.is_active.is_(True)))
    if not user:
        return None, None
    token = secrets.token_urlsafe(48)
    # Only the newest delivery remains usable. This prevents a forgotten older
    # inbox message from resetting an account after a newer request.
    await session.execute(
        update(PasswordResetToken)
        .where(PasswordResetToken.user_id == user.id, PasswordResetToken.used_at.is_(None))
        .values(used_at=datetime.now(UTC))
    )
    session.add(PasswordResetToken(user_id=user.id, token_hash=_token_hash(token), expires_at=datetime.now(UTC) + timedelta(minutes=settings.auth_password_reset_minutes)))
    await session.flush()
    return user, token


async def reset_password(session: AsyncSession, token: str, new_password: str) -> User:
    row = await session.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == _token_hash(token), PasswordResetToken.used_at.is_(None), PasswordResetToken.expires_at > datetime.now(UTC)))
    user = await session.get(User, row.user_id) if row else None
    if not row or not user:
        raise HTTPException(status_code=400, detail="重置链接无效或已过期")
    user.password_hash = await _password_hash_async(new_password)
    row.used_at = datetime.now(UTC)
    await revoke_other_sessions(session, user.id, "")
    return user


def send_password_reset_email(email: str, token: str) -> None:
    """Send through configured SMTP; deployment owns the public reset URL."""
    if not settings.smtp_host or not settings.smtp_from:
        logger.warning(
            "Password reset email skipped because SMTP_HOST or SMTP_FROM is not configured: recipient=%s",
            email,
        )
        return
    message = EmailMessage()
    message["Subject"] = "千智启源智能工作台：重置密码"
    message["From"] = settings.smtp_from
    message["To"] = email
    reset_url = f"{settings.app_public_url.rstrip('/')}/reset-password?token={token}"
    message.set_content(f"请在 {settings.auth_password_reset_minutes} 分钟内打开以下链接重置密码：\n{reset_url}\n\n如无法打开链接，可在重置页面输入令牌：\n{token}")
    _send_smtp_message(message)
    logger.info("Password reset email sent: recipient=%s", email)


def _send_smtp_message(message: EmailMessage) -> None:
    """Send through STARTTLS (587) or implicit TLS/SMTPS (465)."""
    client_class = smtplib.SMTP_SSL if settings.smtp_use_ssl else smtplib.SMTP
    with client_class(settings.smtp_host, settings.smtp_port, timeout=10) as client:
        if settings.smtp_use_tls and not settings.smtp_use_ssl:
            client.starttls()
        if settings.smtp_username:
            client.login(settings.smtp_username, settings.smtp_password)
        client.send_message(message)


def send_workspace_invitation_email(email: str, workspace_name: str, token: str) -> None:
    """Deliver an invitation token through the same deployment-managed SMTP channel."""
    if not settings.smtp_host or not settings.smtp_from:
        logger.warning(
            "Workspace invitation email skipped because SMTP_HOST or SMTP_FROM is not configured: recipient=%s",
            email,
        )
        return
    message = EmailMessage()
    message["Subject"] = f"千智启源智能工作台：加入 {workspace_name}"
    message["From"] = settings.smtp_from
    message["To"] = email
    invitation_url = f"{settings.app_public_url.rstrip('/')}/invitations/accept?token={token}"
    message.set_content(f"你受邀加入工作区「{workspace_name}」。请使用受邀邮箱登录后打开以下链接（{settings.auth_invitation_days} 天内有效）：\n{invitation_url}\n\n如无法打开链接，可在邀请接受页面输入令牌：\n{token}")
    _send_smtp_message(message)
    logger.info("Workspace invitation email sent: recipient=%s", email)


async def authenticate(session: AsyncSession, email: str, password: str, *, ip_address: str = "") -> User:
    ensure_login_allowed(email, ip_address)
    user = await session.scalar(select(User).where(User.email == email.lower().strip()))
    if not user or not user.is_active or not await verify_password_async(password, user.password_hash):
        record_login_failure(email, ip_address)
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="邮箱或密码错误", headers={"WWW-Authenticate": "Bearer"})
    clear_login_failures(email, ip_address)
    return user


# ---------------- Casdoor 统一登录（P25 试点） ----------------

async def find_casdoor_user(session: AsyncSession, sub: str) -> User | None:
    """① casdoor_sub 精确匹配（已绑定的老用户直接登录）。"""
    return await session.scalar(select(User).where(User.casdoor_sub == sub))


async def provision_casdoor_user(session: AsyncSession, profile: dict[str, str]) -> tuple[str, User | None]:
    """② 首登无匹配：casdoor_auto_provision 开则 JIT 建档，关（或邮箱撞车）则走绑定票据。

    返回 (action, user)：action ∈ created / needs-binding / disabled。
    安全红线：禁止按 email 自动关联既有账号（防 Casdoor 同邮箱注册接管），见统一登录改造方案 §3。
    """
    username = profile["username"] or profile["sub"][:12]
    email = profile["email"].lower().strip() or f"{username}@casdoor.local"
    existing = await session.scalar(select(User).where(User.email == email))
    if existing is not None:
        # 同邮箱本地账号已存在：绝不自动关联，走绑定确认
        return ("needs-binding", None)
    user = User(
        email=email,
        name=profile["name"] or username,
        # 不可登录的随机密码：统一账号用户如需密码登录，走管理员重置/找回流程
        password_hash=await _password_hash_async(secrets.token_urlsafe(32)),
        casdoor_sub=profile["sub"],
    )
    session.add(user)
    await session.flush()  # 先落 user 拿到 id（Python 端 uuid default 在 flush 时生成），再建 membership
    workspace = await session.scalar(select(Workspace).where(Workspace.slug == settings.casdoor_default_workspace_slug))
    if workspace is not None:
        role = settings.casdoor_default_role if settings.casdoor_default_role in {r.value for r in WorkspaceRole} else WorkspaceRole.MEMBER.value
        session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role=role))
        workspace_id: str | None = workspace.id
    else:
        # 默认工作区不存在：给该用户建独立工作区（owner），隔离最干净
        workspace = Workspace(name=f"{user.name}的工作区", slug=await unique_slug(session, user.name or "casdoor"))
        session.add(workspace)
        await session.flush()
        session.add(WorkspaceMember(workspace_id=workspace.id, user_id=user.id, role=WorkspaceRole.OWNER.value))
        workspace_id = workspace.id
    await session.flush()
    await append_audit_log(
        session,
        workspace_id=workspace_id,
        actor_id=user.id,
        action="auth.casdoor_provisioned",
        resource_type="user",
        resource_id=user.id,
        metadata={"casdoor_sub": profile["sub"]},
    )
    return ("created", user)


async def bind_casdoor_user(session: AsyncSession, profile: dict[str, str], email: str, password: str) -> User:
    """③ 绑定确认：本地账号密码校验通过后才落 casdoor_sub（防接管的关键步骤）。"""
    user = await session.scalar(select(User).where(User.email == email.lower().strip()))
    if not user or not user.is_active or not await verify_password_async(password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="邮箱或密码错误", headers={"WWW-Authenticate": "Bearer"})
    claimed = await session.scalar(select(User).where(User.casdoor_sub == profile["sub"], User.id != user.id))
    if claimed is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="该统一账号已绑定其他本地账号，请联系管理员")
    user.casdoor_sub = profile["sub"]
    await append_audit_log(
        session,
        workspace_id=None,
        actor_id=user.id,
        action="auth.casdoor_bound",
        resource_type="user",
        resource_id=user.id,
        metadata={"casdoor_sub": profile["sub"]},
    )
    await session.flush()
    return user


async def current_user_from_token(session: AsyncSession, token: str) -> User:
    row = await session.scalar(select(AuthSession).where(AuthSession.token_hash == hashlib.sha256(token.encode()).hexdigest(), AuthSession.revoked_at.is_(None), AuthSession.expires_at > datetime.now(UTC)))
    user = await session.get(User, row.user_id) if row else None
    if not user or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="登录已过期", headers={"WWW-Authenticate": "Bearer"})
    return user


async def revoke_other_sessions(session: AsyncSession, user_id: str, current_token: str) -> None:
    from sqlalchemy import update
    await session.execute(
        update(AuthSession)
        .where(
            AuthSession.user_id == user_id,
            AuthSession.token_hash != hashlib.sha256(current_token.encode()).hexdigest(),
            AuthSession.revoked_at.is_(None),
        )
        .values(revoked_at=datetime.now(UTC))
    )


async def revoke_all_sessions(session: AsyncSession, user_id: str) -> None:
    """Use for account/security boundary changes such as workspace removal."""
    from sqlalchemy import update
    await session.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user_id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=datetime.now(UTC))
    )


async def require_member(session: AsyncSession, user_id: str, workspace_id: str, min_role: str | None = None) -> WorkspaceMember:
    member = await session.scalar(select(WorkspaceMember).where(WorkspaceMember.workspace_id == workspace_id, WorkspaceMember.user_id == user_id))
    if not member:
        raise HTTPException(status_code=403, detail="无权访问该工作区")
    rank = {"owner": 4, "admin": 3, "editor": 2, "member": 1, "viewer": 0}
    if min_role and rank[member.role] < rank[min_role]:
        raise HTTPException(status_code=403, detail="当前角色无此权限")
    return member
