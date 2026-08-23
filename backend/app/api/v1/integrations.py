from __future__ import annotations

import logging
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import RedirectResponse
from sqlalchemy import func, or_, select

from app.api.v1.identity import (
    WorkspaceContext,
    current_workspace_context,
    require_csrf_token,
    require_workspace_capability,
)
from app.config import settings
from app.db.session_factory import session_factory
from app.models.integration_action_trace import IntegrationActionTrace
from app.models.integration_connection import IntegrationConnection
from app.repositories.integration_oauth_repository import IntegrationOAuthRepository
from app.schemas.integration_action_binding import (
    IntegrationActionBindingSchema,
    IntegrationActionBindingUpsertRequest,
)
from app.schemas.integration_action_execution import (
    IntegrationActionExecutionReconcileRequest,
    IntegrationActionExecutionSchema,
)
from app.schemas.integration_action_trace import IntegrationActionTraceSchema
from app.schemas.integration_catalog import CatalogSource, IntegrationCatalogResponse
from app.schemas.integration_connection import (
    GitHubAuthorizationStartRequest,
    GmailAuthorizationStartRequest,
    GmailAuthorizationStartResponse,
    GmailMessageDetail,
    GmailMessageListResponse,
    GoogleCalendarAuthorizationStartRequest,
    IntegrationAcceptanceRequest,
    IntegrationAcceptanceResponse,
    IntegrationConnectionDeleteResponse,
    IntegrationConnectionSchema,
    NotionAuthorizationStartRequest,
    OutlookAuthorizationStartRequest,
    OutlookMessageDetail,
    OutlookMessageListResponse,
    WorkspaceIntegrationConnectionCreateRequest,
)
from app.schemas.integration_installation import (
    IntegrationInstallationCreateRequest,
    IntegrationInstallationDeleteResponse,
    IntegrationInstallationImpact,
    IntegrationInstallationSchema,
    IntegrationInstallationUpdateRequest,
    IntegrationReleaseOperationSchema,
    IntegrationRollbackPreview,
    IntegrationRollbackRequest,
    IntegrationUpgradePreview,
    IntegrationUpgradeRequest,
)
from app.schemas.integration_provider_config import (
    IntegrationProvider,
    IntegrationProviderConfigOverview,
    IntegrationProviderConfigUpsertRequest,
)
from app.schemas.integration_setup import IntegrationSetupStatusResponse
from app.services import identity_service
from app.services.dingtalk_user_poc_service import DingTalkUserPocService
from app.services.github_oauth_service import GitHubOAuthService, GitHubTokenExchangeError
from app.services.gmail_connector_service import GmailConnectorService
from app.services.integration_acceptance_service import IntegrationAcceptanceService
from app.services.integration_action_binding_service import IntegrationActionBindingService
from app.services.integration_action_reconciliation_service import IntegrationActionReconciliationService
from app.services.integration_catalog_service import (
    catalog_has_update,
    get_catalog_item,
    list_catalog_categories,
    list_catalog_items,
    list_catalog_releases,
    list_catalog_sources,
)
from app.services.integration_installation_service import IntegrationInstallationService
from app.services.integration_oauth_service import (
    GmailTokenExchangeError,
    GoogleCalendarTokenExchangeError,
    IntegrationOAuthService,
    OutlookTokenExchangeError,
)
from app.services.integration_provider_config_service import IntegrationProviderConfigService
from app.services.integration_release_artifact_service import IntegrationReleaseArtifactService
from app.services.integration_release_operation_service import (
    IntegrationReleaseOperationService,
    classify_release_operation_error,
)
from app.services.integration_setup_status_service import IntegrationSetupStatusService
from app.services.integration_workspace_connection_service import IntegrationWorkspaceConnectionService
from app.services.notion_oauth_service import NotionOAuthError, NotionOAuthService
from app.services.outlook_connector_service import OutlookConnectorService

router = APIRouter(dependencies=[Depends(current_workspace_context)])
oauth_callback_router = APIRouter()
logger = logging.getLogger(__name__)


@router.get("/action-traces")
async def list_integration_action_traces(
    provider: str = Query(default="", max_length=32),
    action_id: str = Query(default="", alias="actionId", max_length=96),
    connection_id: str = Query(default="", alias="connectionId", max_length=36),
    trace_status: str = Query(default="", alias="status", max_length=16),
    search: str = Query(default="", max_length=120),
    limit: int = Query(default=100, ge=1, le=500),
    _context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
):
    """Search all official connector calls without exposing request/result secrets."""
    session = session_factory.create_session()
    try:
        filters = [IntegrationActionTrace.workspace_id == _context.workspace_id]
        if provider:
            filters.append(IntegrationActionTrace.provider == provider)
        if action_id:
            filters.append(IntegrationActionTrace.action_id == action_id)
        if connection_id:
            filters.append(IntegrationActionTrace.connection_id == connection_id)
        if trace_status:
            filters.append(IntegrationActionTrace.status == trace_status)
        if search:
            pattern = f"%{search}%"
            filters.append(or_(
                IntegrationActionTrace.action_id.ilike(pattern),
                IntegrationActionTrace.summary.ilike(pattern),
                IntegrationActionTrace.error_code.ilike(pattern),
            ))
        rows = list((await session.execute(
            select(IntegrationActionTrace)
            .where(*filters)
            .order_by(IntegrationActionTrace.created_at.desc())
            .limit(limit)
        )).scalars())
        aggregate = (await session.execute(
            select(
                func.count(IntegrationActionTrace.id),
                func.count(IntegrationActionTrace.id).filter(IntegrationActionTrace.status == "succeeded"),
                func.avg(IntegrationActionTrace.duration_ms),
            ).where(*filters)
        )).one()
        total = int(aggregate[0] or 0)
        succeeded = int(aggregate[1] or 0)
        return {
            "items": [IntegrationActionTraceSchema.model_validate(row) for row in rows],
            "summary": {
                "total": total,
                "succeeded": succeeded,
                "failed": total - succeeded,
                "successRate": round(succeeded / total, 4) if total else 0,
                "averageDurationMs": round(float(aggregate[2] or 0), 2),
            },
        }
    finally:
        await session.close()


async def _serialize_connection(session, connection: IntegrationConnection) -> IntegrationConnectionSchema:
    """Load server-managed timestamps before Pydantic reads the ORM object.

    PostgreSQL may expire ``updated_at`` after an UPDATE with ``onupdate``.
    Refreshing inside the active async session prevents response validation
    from attempting implicit IO after the greenlet context has ended.
    """
    await session.refresh(connection)
    return _connection_schema(connection)


def _connection_schema(connection: IntegrationConnection) -> IntegrationConnectionSchema:
    """Build a response from already-loaded values, never from ORM attributes in Pydantic."""
    return IntegrationConnectionSchema.model_validate(
        {
            "id": connection.id,
            "provider": connection.provider,
            "authMode": connection.auth_mode,
            "displayName": connection.display_name,
            "status": connection.status,
            "grantedScopes": connection.granted_scopes,
            "expiresAt": connection.expires_at,
            "lastVerifiedAt": connection.last_verified_at,
            "createdAt": connection.created_at,
            "updatedAt": connection.updated_at,
        }
    )


async def _serialize_action_binding(session, binding) -> IntegrationActionBindingSchema:
    """Refresh server-managed timestamps before returning an action binding."""
    await session.refresh(binding)
    return _action_binding_schema(binding)


def _action_binding_schema(binding) -> IntegrationActionBindingSchema:
    """Build a binding response from loaded scalar values, not ORM attributes in Pydantic."""
    return IntegrationActionBindingSchema.model_validate(
        {
            "id": binding.id,
            "connectionId": binding.connection_id,
            "actionId": binding.action_id,
            "enabled": binding.enabled,
            "exposed": binding.exposed,
            "approvalMode": binding.approval_mode,
            "createdAt": binding.created_at,
            "updatedAt": binding.updated_at,
        }
    )


async def _serialize_installation(session, installation) -> IntegrationInstallationSchema:
    """Refresh server-managed timestamps before returning an installation."""
    await session.refresh(installation)
    return _installation_schema(installation)


def _installation_schema(installation) -> IntegrationInstallationSchema:
    """Build an installation response from loaded scalar values."""
    catalog_item = get_catalog_item(installation.plugin_id)
    latest_version = catalog_item.version if catalog_item is not None else installation.version
    previous_version = next(
        (
            release.version
            for release in list_catalog_releases(installation.plugin_id)
            if tuple(int(part) for part in release.version.split("."))
            < tuple(int(part) for part in installation.version.split("."))
        ),
        None,
    )
    try:
        artifact = IntegrationReleaseArtifactService().verify(installation.plugin_id, installation.version)
        signature_status = "verified"
        manifest_sha256 = artifact["manifestSha256"]
    except ValueError:
        signature_status = "invalid"
        manifest_sha256 = None
    return IntegrationInstallationSchema.model_validate(
        {
            "id": installation.id,
            "workspaceId": installation.workspace_id,
            "pluginId": installation.plugin_id,
            "version": installation.version,
            "latestVersion": latest_version,
            "updateAvailable": catalog_has_update(installation.plugin_id, installation.version),
            "rollbackAvailable": previous_version is not None and signature_status == "verified",
            "rollbackTargetVersion": previous_version,
            "releaseSignatureStatus": signature_status,
            "releaseManifestSha256": manifest_sha256,
            "status": installation.status,
            "enabled": installation.enabled,
            "installedBy": installation.installed_by,
            "createdAt": installation.created_at,
            "updatedAt": installation.updated_at,
        }
    )


async def _begin_release_operation(
    *,
    workspace_id: str,
    installation_id: str,
    operation_type: str,
    expected_current_version: str,
    target_version: str,
    impact_hash: str,
    actor_user_id: str | None,
) -> str:
    operation_session = session_factory.create_session()
    try:
        operation = await IntegrationReleaseOperationService(operation_session).start(
            workspace_id=workspace_id,
            installation_id=installation_id,
            operation_type=operation_type,
            expected_current_version=expected_current_version,
            target_version=target_version,
            impact_hash=impact_hash,
            actor_user_id=actor_user_id,
        )
        await identity_service.append_audit_log(
            operation_session,
            workspace_id=workspace_id,
            actor_id=actor_user_id,
            action="integration.release_operation_started",
            resource_type="integration_release_operation",
            resource_id=operation.id,
            metadata={
                "installationId": installation_id,
                "pluginId": operation.plugin_id,
                "operationType": operation_type,
                "fromVersion": expected_current_version,
                "targetVersion": target_version,
            },
        )
        await operation_session.commit()
        return operation.id
    except Exception:
        await operation_session.rollback()
        raise
    finally:
        await operation_session.close()


async def _persist_release_operation_failure(
    *,
    workspace_id: str,
    operation_id: str,
    actor_user_id: str | None,
    error_code: str,
) -> None:
    failure_session = session_factory.create_session()
    try:
        operation = await IntegrationReleaseOperationService(failure_session).mark_failed(
            workspace_id=workspace_id,
            operation_id=operation_id,
            error_code=error_code,
        )
        await identity_service.append_audit_log(
            failure_session,
            workspace_id=workspace_id,
            actor_id=actor_user_id,
            action="integration.release_operation_failed",
            resource_type="integration_release_operation",
            resource_id=operation.id,
            metadata={
                "installationId": operation.installation_id,
                "pluginId": operation.plugin_id,
                "operationType": operation.operation_type,
                "fromVersion": operation.from_version,
                "targetVersion": operation.target_version,
                "errorCode": operation.error_code,
                "recoveryAction": operation.recovery_action,
            },
        )
        await failure_session.commit()
    except Exception:
        await failure_session.rollback()
        logger.exception("Failed to persist integration release operation failure: %s", operation_id)
    finally:
        await failure_session.close()


@router.get("/catalog", response_model=IntegrationCatalogResponse)
async def list_integration_catalog(
    query: str = Query("", max_length=100),
    category: str = Query("", max_length=64),
    source: CatalogSource | None = Query(None),
):
    items = list_catalog_items(query=query, category=category, source=source)
    return IntegrationCatalogResponse(
        items=items,
        totalCount=len(items),
        categories=list_catalog_categories(),
        sources=list_catalog_sources(),
    )


@router.get("/installations", response_model=list[IntegrationInstallationSchema])
async def list_integration_installations(
    context: WorkspaceContext = Depends(current_workspace_context),
):
    session = session_factory.create_session()
    try:
        records = await IntegrationInstallationService(session).list_installations(context.workspace_id)
        return [_installation_schema(record) for record in records]
    finally:
        await session.close()


@router.get("/providers/dingtalk/user-auth-poc")
async def inspect_dingtalk_user_auth_poc(
    _context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
):
    return await DingTalkUserPocService().discover()


@router.get("/provider-configs", response_model=list[IntegrationProviderConfigOverview])
async def list_integration_provider_configs(
    context: WorkspaceContext = Depends(current_workspace_context),
):
    session = session_factory.create_session()
    try:
        return await IntegrationProviderConfigService(session).list_overview(context.workspace_id)
    finally:
        await session.close()


@router.get("/setup-status", response_model=IntegrationSetupStatusResponse)
async def list_integration_setup_status(
    context: WorkspaceContext = Depends(current_workspace_context),
):
    session = session_factory.create_session()
    try:
        items = await IntegrationSetupStatusService(session).list_for_user(context.workspace_id, context.user.id)
        return {"items": items}
    finally:
        await session.close()


@router.put("/provider-configs/{provider}", response_model=IntegrationProviderConfigOverview)
async def upsert_integration_provider_config(
    provider: IntegrationProvider,
    body: IntegrationProviderConfigUpsertRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        record = await IntegrationProviderConfigService(session).save_configuration(
            workspace_id=context.workspace_id,
            provider=provider,
            client_id=body.client_id,
            client_secret=body.client_secret,
            authorization_mode=body.authorization_mode,
            enabled=body.enabled,
            credentials=body.credentials,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id if context.user else None,
            action="integration.provider_configured",
            resource_type="integration_provider_config",
            resource_id=record.id,
            metadata={
                "provider": provider,
                "authorizationMode": record.authorization_mode,
                "enabled": record.enabled,
                "credentialFields": sorted(body.credentials),
            },
        )
        await session.commit()
        overview = next(
            item
            for item in await IntegrationProviderConfigService(session).list_overview(context.workspace_id)
            if item["provider"] == provider
        )
        return IntegrationProviderConfigOverview.model_validate(overview)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.get("/connections", response_model=list[IntegrationConnectionSchema])
async def list_integration_connections(
    context: WorkspaceContext = Depends(current_workspace_context),
):
    if context.user is None:
        raise HTTPException(status_code=403, detail="集成连接需要登录用户")
    session = session_factory.create_session()
    try:
        records = await IntegrationOAuthService(session).list_user_connections(context.workspace_id, context.user.id)
        return [_connection_schema(record) for record in records]
    finally:
        await session.close()


@router.get("/action-bindings", response_model=list[IntegrationActionBindingSchema])
async def list_personal_integration_action_bindings(
    context: WorkspaceContext = Depends(current_workspace_context),
):
    if context.user is None:
        raise HTTPException(status_code=403, detail="个人连接动作需要登录用户")
    session = session_factory.create_session()
    try:
        records = await IntegrationActionBindingService(session).list_for_user(context.workspace_id, context.user.id)
        return [_action_binding_schema(record) for record in records]
    finally:
        await session.close()


@router.put(
    "/connections/{connection_id}/actions/gmail.search_messages",
    response_model=IntegrationActionBindingSchema,
)
async def set_gmail_search_messages_binding(
    connection_id: str,
    body: IntegrationActionBindingUpsertRequest,
    context: WorkspaceContext = Depends(current_workspace_context),
    _csrf: None = Depends(require_csrf_token),
):
    if context.user is None:
        raise HTTPException(status_code=403, detail="个人连接动作需要登录用户")
    session = session_factory.create_session()
    try:
        binding = await IntegrationActionBindingService(session).set_gmail_search_messages_enabled(
            workspace_id=context.workspace_id,
            user_id=context.user.id,
            connection_id=connection_id,
            enabled=body.enabled,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id,
            action="integration.action_binding_updated",
            resource_type="integration_action_binding",
            resource_id=binding.id,
            metadata={"provider": "gmail", "actionId": binding.action_id, "enabled": binding.enabled},
        )
        await session.commit()
        return await _serialize_action_binding(session, binding)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.put(
    "/connections/{connection_id}/actions/gmail.read_message",
    response_model=IntegrationActionBindingSchema,
)
async def set_gmail_read_message_binding(
    connection_id: str,
    body: IntegrationActionBindingUpsertRequest,
    context: WorkspaceContext = Depends(current_workspace_context),
    _csrf: None = Depends(require_csrf_token),
):
    if context.user is None:
        raise HTTPException(status_code=403, detail="个人连接动作需要登录用户")
    session = session_factory.create_session()
    try:
        binding = await IntegrationActionBindingService(session).set_gmail_read_message_enabled(
            workspace_id=context.workspace_id,
            user_id=context.user.id,
            connection_id=connection_id,
            enabled=body.enabled,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id,
            action="integration.action_binding_updated",
            resource_type="integration_action_binding",
            resource_id=binding.id,
            metadata={"provider": "gmail", "actionId": binding.action_id, "enabled": binding.enabled},
        )
        await session.commit()
        return await _serialize_action_binding(session, binding)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.put(
    "/connections/{connection_id}/actions/{action_id}",
    response_model=IntegrationActionBindingSchema,
)
async def set_integration_action_binding(
    connection_id: str,
    action_id: str,
    body: IntegrationActionBindingUpsertRequest,
    context: WorkspaceContext = Depends(current_workspace_context),
    _csrf: None = Depends(require_csrf_token),
):
    if context.user is None:
        raise HTTPException(status_code=403, detail="集成动作需要登录用户")
    session = session_factory.create_session()
    try:
        binding = await IntegrationActionBindingService(session).set_action_enabled(
            workspace_id=context.workspace_id,
            user_id=context.user.id,
            connection_id=connection_id,
            action_id=action_id,
            enabled=body.enabled,
            can_manage_workspace=identity_service.has_capability(context.role, "integration.manage"),
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id,
            action="integration.action_binding_updated",
            resource_type="integration_action_binding",
            resource_id=binding.id,
            metadata={
                "provider": action_id.split(".", 1)[0],
                "actionId": binding.action_id,
                "enabled": binding.enabled,
                "approvalMode": binding.approval_mode,
            },
        )
        await session.commit()
        return await _serialize_action_binding(session, binding)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.get("/connections/{connection_id}/gmail/messages", response_model=GmailMessageListResponse)
async def list_gmail_messages(
    connection_id: str,
    query: str = Query("", max_length=512),
    max_results: int = Query(10, alias="maxResults", ge=1, le=20),
    page_token: str = Query("", alias="pageToken", max_length=1024),
    context: WorkspaceContext = Depends(current_workspace_context),
):
    if context.user is None:
        raise HTTPException(status_code=403, detail="个人 Gmail 连接需要登录用户")
    session = session_factory.create_session()
    try:
        result = await GmailConnectorService(session).list_messages(
            workspace_id=context.workspace_id,
            user_id=context.user.id,
            connection_id=connection_id,
            query=query.strip(),
            max_results=max_results,
            page_token=page_token.strip(),
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id,
            action="integration.gmail_messages_read",
            resource_type="integration_connection",
            resource_id=connection_id,
            metadata={"provider": "gmail", "resultCount": len(result["messages"])},
        )
        await session.commit()
        return GmailMessageListResponse.model_validate(result)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.get("/connections/{connection_id}/gmail/messages/{message_id}", response_model=GmailMessageDetail)
async def get_gmail_message(
    connection_id: str,
    message_id: str,
    context: WorkspaceContext = Depends(current_workspace_context),
):
    if context.user is None:
        raise HTTPException(status_code=403, detail="个人 Gmail 连接需要登录用户")
    session = session_factory.create_session()
    try:
        result = await GmailConnectorService(session).get_message(
            workspace_id=context.workspace_id,
            user_id=context.user.id,
            connection_id=connection_id,
            message_id=message_id,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id,
            action="integration.gmail_message_read",
            resource_type="integration_connection",
            resource_id=connection_id,
            metadata={"provider": "gmail"},
        )
        await session.commit()
        return GmailMessageDetail.model_validate(result)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.get("/connections/{connection_id}/outlook/messages", response_model=OutlookMessageListResponse)
async def list_outlook_messages(
    connection_id: str,
    query: str = Query("", max_length=512),
    max_results: int = Query(10, alias="maxResults", ge=1, le=25),
    page_token: str = Query("", alias="pageToken", max_length=16),
    context: WorkspaceContext = Depends(current_workspace_context),
):
    if context.user is None:
        raise HTTPException(status_code=403, detail="个人 Outlook 连接需要登录用户")
    session = session_factory.create_session()
    try:
        result = await OutlookConnectorService(session).list_messages(
            workspace_id=context.workspace_id,
            user_id=context.user.id,
            connection_id=connection_id,
            query=query.strip(),
            max_results=max_results,
            page_token=page_token.strip(),
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id,
            action="integration.outlook_messages_read",
            resource_type="integration_connection",
            resource_id=connection_id,
            metadata={"provider": "outlook", "resultCount": len(result["messages"])},
        )
        await session.commit()
        return OutlookMessageListResponse.model_validate(result)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.get("/connections/{connection_id}/outlook/messages/{message_id}", response_model=OutlookMessageDetail)
async def get_outlook_message(
    connection_id: str,
    message_id: str,
    context: WorkspaceContext = Depends(current_workspace_context),
):
    if context.user is None:
        raise HTTPException(status_code=403, detail="个人 Outlook 连接需要登录用户")
    session = session_factory.create_session()
    try:
        result = await OutlookConnectorService(session).get_message(
            workspace_id=context.workspace_id,
            user_id=context.user.id,
            connection_id=connection_id,
            message_id=message_id,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id,
            action="integration.outlook_message_read",
            resource_type="integration_connection",
            resource_id=connection_id,
            metadata={"provider": "outlook"},
        )
        await session.commit()
        return OutlookMessageDetail.model_validate(result)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.post("/connections/gmail/authorize", response_model=GmailAuthorizationStartResponse)
async def start_gmail_authorization(
    body: GmailAuthorizationStartRequest,
    context: WorkspaceContext = Depends(current_workspace_context),
    _csrf: None = Depends(require_csrf_token),
):
    if context.user is None:
        raise HTTPException(status_code=403, detail="个人 OAuth 连接需要登录用户")
    session = session_factory.create_session()
    try:
        authorization_url = await IntegrationOAuthService(session).start_gmail_authorization(
            workspace_id=context.workspace_id,
            user_id=context.user.id,
            display_name=body.display_name,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id,
            action="integration.oauth_started",
            resource_type="integration_connection",
            resource_id="gmail",
            metadata={"provider": "gmail"},
        )
        await session.commit()
        return GmailAuthorizationStartResponse(authorization_url=authorization_url)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.post("/connections/outlook/authorize", response_model=GmailAuthorizationStartResponse)
async def start_outlook_authorization(
    body: OutlookAuthorizationStartRequest,
    context: WorkspaceContext = Depends(current_workspace_context),
    _csrf: None = Depends(require_csrf_token),
):
    if context.user is None:
        raise HTTPException(status_code=403, detail="个人 OAuth 连接需要登录用户")
    session = session_factory.create_session()
    try:
        authorization_url = await IntegrationOAuthService(session).start_outlook_authorization(
            workspace_id=context.workspace_id,
            user_id=context.user.id,
            display_name=body.display_name,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id,
            action="integration.oauth_started",
            resource_type="integration_connection",
            resource_id="outlook",
            metadata={"provider": "outlook"},
        )
        await session.commit()
        return GmailAuthorizationStartResponse(authorization_url=authorization_url)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.post("/connections/github/authorize", response_model=GmailAuthorizationStartResponse)
async def start_github_authorization(
    body: GitHubAuthorizationStartRequest,
    context: WorkspaceContext = Depends(current_workspace_context),
    _csrf: None = Depends(require_csrf_token),
):
    if context.user is None:
        raise HTTPException(status_code=403, detail="个人 OAuth 连接需要登录用户")
    session = session_factory.create_session()
    try:
        authorization_url = await GitHubOAuthService(session).start_authorization(
            workspace_id=context.workspace_id,
            user_id=context.user.id,
            display_name=body.display_name,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id,
            action="integration.oauth_started",
            resource_type="integration_connection",
            resource_id="github",
            metadata={"provider": "github"},
        )
        await session.commit()
        return GmailAuthorizationStartResponse(authorization_url=authorization_url)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.post("/connections/notion/authorize", response_model=GmailAuthorizationStartResponse)
async def start_notion_authorization(
    body: NotionAuthorizationStartRequest,
    context: WorkspaceContext = Depends(current_workspace_context),
    _csrf: None = Depends(require_csrf_token),
):
    if context.user is None:
        raise HTTPException(status_code=403, detail="个人 OAuth 连接需要登录用户")
    session = session_factory.create_session()
    try:
        authorization_url = await NotionOAuthService(session).start_authorization(
            workspace_id=context.workspace_id,
            user_id=context.user.id,
            display_name=body.display_name,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id,
            action="integration.oauth_started",
            resource_type="integration_connection",
            resource_id="notion",
            metadata={"provider": "notion"},
        )
        await session.commit()
        return GmailAuthorizationStartResponse(authorization_url=authorization_url)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        await session.close()


@router.post("/connections/google-calendar/authorize", response_model=GmailAuthorizationStartResponse)
async def start_google_calendar_authorization(
    body: GoogleCalendarAuthorizationStartRequest,
    context: WorkspaceContext = Depends(current_workspace_context),
    _csrf: None = Depends(require_csrf_token),
):
    if context.user is None:
        raise HTTPException(status_code=403, detail="个人 OAuth 连接需要登录用户")
    session = session_factory.create_session()
    try:
        authorization_url = await IntegrationOAuthService(session).start_google_calendar_authorization(
            workspace_id=context.workspace_id,
            user_id=context.user.id,
            display_name=body.display_name,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id,
            action="integration.oauth_started",
            resource_type="integration_connection",
            resource_id="google-calendar",
            metadata={"provider": "google-calendar"},
        )
        await session.commit()
        return GmailAuthorizationStartResponse(authorization_url=authorization_url)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.post(
    "/connections/{provider}/workspace",
    response_model=IntegrationConnectionSchema,
    status_code=status.HTTP_201_CREATED,
)
async def connect_workspace_integration(
    provider: IntegrationProvider,
    body: WorkspaceIntegrationConnectionCreateRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        connection = await IntegrationWorkspaceConnectionService(session).connect(
            workspace_id=context.workspace_id,
            provider=provider,
            display_name=body.display_name,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id if context.user else None,
            action="integration.connection_authorized",
            resource_type="integration_connection",
            resource_id=connection.id,
            metadata={"provider": provider, "authMode": "workspace_app"},
        )
        await session.commit()
        return await _serialize_connection(session, connection)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.post("/connections/{connection_id}/refresh", response_model=IntegrationConnectionSchema)
async def refresh_integration_connection(
    connection_id: str,
    context: WorkspaceContext = Depends(current_workspace_context),
    _csrf: None = Depends(require_csrf_token),
):
    if context.user is None:
        raise HTTPException(status_code=403, detail="集成连接需要登录用户")
    session = session_factory.create_session()
    try:
        existing = await IntegrationOAuthRepository(session).get_connection_for_user(
            context.workspace_id,
            context.user.id,
            connection_id,
        )
        if existing is None:
            raise ValueError("集成连接不存在")
        if existing.auth_mode == "workspace_app":
            if not identity_service.has_capability(context.role, "integration.manage"):
                raise HTTPException(status_code=403, detail="当前角色无 integration.manage 权限")
            connection = await IntegrationWorkspaceConnectionService(session).refresh(
                workspace_id=context.workspace_id,
                connection_id=connection_id,
            )
        else:
            oauth_service = IntegrationOAuthService(session)
            if existing.provider == "gmail":
                connection = await oauth_service.refresh_gmail_connection(
                    workspace_id=context.workspace_id,
                    user_id=context.user.id,
                    connection_id=connection_id,
                )
            elif existing.provider == "google-calendar":
                connection = await oauth_service.refresh_google_calendar_connection(
                    workspace_id=context.workspace_id,
                    user_id=context.user.id,
                    connection_id=connection_id,
                )
            elif existing.provider == "outlook":
                connection = await oauth_service.refresh_outlook_connection(
                    workspace_id=context.workspace_id,
                    user_id=context.user.id,
                    connection_id=connection_id,
                )
            elif existing.provider == "github":
                connection = await GitHubOAuthService(session).refresh_connection(
                    workspace_id=context.workspace_id,
                    user_id=context.user.id,
                    connection_id=connection_id,
                )
            elif existing.provider == "notion":
                connection = await NotionOAuthService(session).refresh_connection(
                    workspace_id=context.workspace_id,
                    user_id=context.user.id,
                    connection_id=connection_id,
                )
            else:
                raise ValueError("暂不支持刷新该个人 OAuth 连接")
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id,
            action="integration.connection_refreshed"
            if connection.status == "active"
            else "integration.connection_reauth_required",
            resource_type="integration_connection",
            resource_id=connection.id,
            metadata={"provider": connection.provider, "status": connection.status},
        )
        await session.commit()
        return await _serialize_connection(session, connection)
    except HTTPException:
        await session.rollback()
        raise
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.post("/connections/{connection_id}/acceptance", response_model=IntegrationAcceptanceResponse)
async def run_integration_acceptance(
    connection_id: str,
    body: IntegrationAcceptanceRequest | None = None,
    context: WorkspaceContext = Depends(current_workspace_context),
    _csrf: None = Depends(require_csrf_token),
):
    if context.user is None:
        raise HTTPException(status_code=403, detail="租户验收需要登录用户")
    session = session_factory.create_session()
    try:
        existing = await IntegrationOAuthRepository(session).get_connection_for_user(
            context.workspace_id,
            context.user.id,
            connection_id,
        )
        if existing is None:
            raise ValueError("集成连接不存在或无权访问")
        if existing.auth_mode == "workspace_app" and not identity_service.has_capability(
            context.role, "integration.manage"
        ):
            raise HTTPException(status_code=403, detail="当前角色没有 integration.manage 权限")
        result = await IntegrationAcceptanceService(session).run(
            workspace_id=context.workspace_id,
            actor_user_id=context.user.id,
            connection_id=connection_id,
            probe_config=body.model_dump() if body else {},
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id,
            action="integration.connection_acceptance_checked",
            resource_type="integration_connection",
            resource_id=connection_id,
            metadata={
                "provider": result["provider"],
                "status": result["status"],
                "checkIds": [item["id"] for item in result["checks"]],
            },
        )
        await session.commit()
        return IntegrationAcceptanceResponse.model_validate(result)
    except HTTPException:
        await session.rollback()
        raise
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.get(
    "/connections/{connection_id}/outlook/action-executions",
    response_model=list[IntegrationActionExecutionSchema],
)
async def list_outlook_action_executions(
    connection_id: str,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
):
    session = session_factory.create_session()
    try:
        service = IntegrationActionReconciliationService(session)
        rows = await service.list_open(
            workspace_id=context.workspace_id,
            connection_id=connection_id,
        )
        return [IntegrationActionExecutionSchema.model_validate(service.serialize(row)) for row in rows]
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    finally:
        await session.close()


@router.patch(
    "/connections/{connection_id}/outlook/action-executions/{execution_id}",
    response_model=IntegrationActionExecutionSchema,
)
async def reconcile_outlook_action_execution(
    connection_id: str,
    execution_id: str,
    body: IntegrationActionExecutionReconcileRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        service = IntegrationActionReconciliationService(session)
        row = await service.reconcile(
            workspace_id=context.workspace_id,
            connection_id=connection_id,
            execution_id=execution_id,
            resolution=body.resolution,
            verification=body.verification,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id if context.user else None,
            action="integration.action_execution_reconciled",
            resource_type="integration_action_execution",
            resource_id=row.id,
            metadata={
                "provider": "outlook",
                "connectionId": connection_id,
                "actionId": row.action_id,
                "resolution": body.resolution,
                "verification": body.verification,
                "resultingStatus": row.status,
            },
        )
        await session.commit()
        await session.refresh(row)
        return IntegrationActionExecutionSchema.model_validate(service.serialize(row))
    except ValueError as exc:
        await session.rollback()
        message = str(exc)
        status_code = status.HTTP_404_NOT_FOUND if "does not exist" in message else status.HTTP_409_CONFLICT
        raise HTTPException(status_code=status_code, detail=message) from exc
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.delete("/connections/{connection_id}", response_model=IntegrationConnectionDeleteResponse)
async def disconnect_integration_connection(
    connection_id: str,
    context: WorkspaceContext = Depends(current_workspace_context),
    _csrf: None = Depends(require_csrf_token),
):
    if context.user is None:
        raise HTTPException(status_code=403, detail="集成连接需要登录用户")
    session = session_factory.create_session()
    try:
        existing = await IntegrationOAuthRepository(session).get_connection_for_user(
            context.workspace_id,
            context.user.id,
            connection_id,
        )
        if existing is None:
            raise ValueError("集成连接不存在")
        if existing.auth_mode == "workspace_app":
            if not identity_service.has_capability(context.role, "integration.manage"):
                raise HTTPException(status_code=403, detail="当前角色无 integration.manage 权限")
            ok = await IntegrationWorkspaceConnectionService(session).disconnect(
                workspace_id=context.workspace_id,
                connection_id=connection_id,
            )
        else:
            oauth_service = IntegrationOAuthService(session)
            if existing.provider == "gmail":
                ok = await oauth_service.disconnect_gmail_connection(
                    workspace_id=context.workspace_id,
                    user_id=context.user.id,
                    connection_id=connection_id,
                )
            elif existing.provider == "google-calendar":
                ok = await oauth_service.disconnect_google_calendar_connection(
                    workspace_id=context.workspace_id,
                    user_id=context.user.id,
                    connection_id=connection_id,
                )
            elif existing.provider == "outlook":
                ok = await oauth_service.disconnect_outlook_connection(
                    workspace_id=context.workspace_id,
                    user_id=context.user.id,
                    connection_id=connection_id,
                )
            elif existing.provider == "github":
                ok = await GitHubOAuthService(session).disconnect_connection(
                    workspace_id=context.workspace_id,
                    user_id=context.user.id,
                    connection_id=connection_id,
                )
            elif existing.provider == "notion":
                ok = await NotionOAuthService(session).disconnect_connection(
                    workspace_id=context.workspace_id,
                    user_id=context.user.id,
                    connection_id=connection_id,
                )
            else:
                raise ValueError("暂不支持断开该个人 OAuth 连接")
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id,
            action="integration.connection_disconnected",
            resource_type="integration_connection",
            resource_id=connection_id,
            metadata={"provider": existing.provider, "authMode": existing.auth_mode},
        )
        await session.commit()
        return IntegrationConnectionDeleteResponse(ok=ok, id=connection_id)
    except HTTPException:
        await session.rollback()
        raise
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


def _oauth_result_redirect(provider: str, result: str, *, reason: str | None = None) -> RedirectResponse:
    query_values = {"oauth": provider, "oauthResult": result}
    if reason:
        query_values["oauthReason"] = reason
    query = urlencode(query_values)
    return RedirectResponse(
        f"{settings.app_public_url.rstrip('/')}/integrations?{query}", status_code=status.HTTP_303_SEE_OTHER
    )


@oauth_callback_router.get("/oauth/gmail/callback", include_in_schema=False)
async def complete_gmail_authorization(
    code: str = Query("", max_length=4096),
    state_value: str = Query("", alias="state", max_length=512),
    error: str = Query("", max_length=128),
):
    session = session_factory.create_session()
    try:
        service = IntegrationOAuthService(session)
        if error:
            await service.reject_gmail_authorization(state_value)
            await session.commit()
            return _oauth_result_redirect("gmail", "denied")
        connection = await service.complete_gmail_authorization(code=code, raw_state=state_value)
        await identity_service.append_audit_log(
            session,
            workspace_id=connection.workspace_id,
            actor_id=connection.owner_user_id,
            action="integration.connection_authorized",
            resource_type="integration_connection",
            resource_id=connection.id,
            metadata={"provider": "gmail", "authMode": "user_oauth", "scopes": connection.granted_scopes},
        )
        await session.commit()
        return _oauth_result_redirect("gmail", "connected")
    except ValueError as exc:
        logger.info("Gmail OAuth callback rejected: %s", exc)
        await session.rollback()
        message = str(exc)
        reason = (
            exc.reason
            if isinstance(exc, GmailTokenExchangeError)
            else "state_expired"
            if "授权已失效" in message
            else "token_exchange_failed"
            if "授权码交换" in message
            else "configuration_invalid"
            if "OAuth 应用" in message or "客户端" in message
            else "unknown"
        )
        return _oauth_result_redirect("gmail", "failed", reason=reason)
    except Exception:
        logger.exception("Unexpected Gmail OAuth callback failure")
        await session.rollback()
        return _oauth_result_redirect("gmail", "failed", reason="unknown")
    finally:
        await session.close()


@oauth_callback_router.get("/oauth/google-calendar/callback", include_in_schema=False)
async def complete_google_calendar_authorization(
    code: str = Query("", max_length=4096),
    state_value: str = Query("", alias="state", max_length=512),
    error: str = Query("", max_length=128),
):
    session = session_factory.create_session()
    try:
        service = IntegrationOAuthService(session)
        if error:
            await service.reject_google_calendar_authorization(state_value)
            await session.commit()
            return _oauth_result_redirect("google-calendar", "denied")
        connection = await service.complete_google_calendar_authorization(code=code, raw_state=state_value)
        await identity_service.append_audit_log(
            session,
            workspace_id=connection.workspace_id,
            actor_id=connection.owner_user_id,
            action="integration.connection_authorized",
            resource_type="integration_connection",
            resource_id=connection.id,
            metadata={
                "provider": "google-calendar",
                "authMode": "user_oauth",
                "scopes": connection.granted_scopes,
            },
        )
        await session.commit()
        return _oauth_result_redirect("google-calendar", "connected")
    except ValueError as exc:
        logger.info("Google Calendar OAuth callback rejected: %s", exc)
        await session.rollback()
        message = str(exc)
        reason = (
            exc.reason
            if isinstance(exc, GoogleCalendarTokenExchangeError)
            else "state_expired"
            if "授权已失效" in message
            else "token_exchange_failed"
            if "授权码交换" in message
            else "configuration_invalid"
            if "OAuth 应用" in message or "客户端" in message
            else "unknown"
        )
        return _oauth_result_redirect("google-calendar", "failed", reason=reason)
    except Exception:
        logger.exception("Unexpected Google Calendar OAuth callback failure")
        await session.rollback()
        return _oauth_result_redirect("google-calendar", "failed", reason="unknown")
    finally:
        await session.close()


@oauth_callback_router.get("/oauth/github/callback", include_in_schema=False)
async def complete_github_authorization(
    code: str = Query("", max_length=4096),
    state_value: str = Query("", alias="state", max_length=512),
    error: str = Query("", max_length=128),
):
    session = session_factory.create_session()
    try:
        service = GitHubOAuthService(session)
        if error:
            await service.reject_authorization(state_value)
            await session.commit()
            return _oauth_result_redirect("github", "denied")
        connection = await service.complete_authorization(code=code, raw_state=state_value)
        await identity_service.append_audit_log(
            session,
            workspace_id=connection.workspace_id,
            actor_id=connection.owner_user_id,
            action="integration.connection_authorized",
            resource_type="integration_connection",
            resource_id=connection.id,
            metadata={
                "provider": "github",
                "authMode": "user_oauth",
                "scopes": connection.granted_scopes,
            },
        )
        await session.commit()
        return _oauth_result_redirect("github", "connected")
    except ValueError as exc:
        logger.info("GitHub OAuth callback rejected: %s", exc)
        await session.rollback()
        message = str(exc)
        reason = (
            exc.reason
            if isinstance(exc, GitHubTokenExchangeError)
            else "state_expired"
            if "授权已失效" in message
            else "token_exchange_failed"
            if "授权码交换" in message
            else "configuration_invalid"
            if "OAuth App" in message
            else "unknown"
        )
        return _oauth_result_redirect("github", "failed", reason=reason)
    except Exception:
        logger.exception("Unexpected GitHub OAuth callback failure")
        await session.rollback()
        return _oauth_result_redirect("github", "failed", reason="unknown")
    finally:
        await session.close()


@oauth_callback_router.get("/oauth/notion/callback", include_in_schema=False)
async def complete_notion_authorization(
    code: str = Query("", max_length=4096),
    state_value: str = Query("", alias="state", max_length=512),
    error: str = Query("", max_length=128),
):
    session = session_factory.create_session()
    try:
        service = NotionOAuthService(session)
        if error:
            await service.reject_authorization(state_value)
            await session.commit()
            return _oauth_result_redirect("notion", "denied")
        connection = await service.complete_authorization(code=code, raw_state=state_value)
        await identity_service.append_audit_log(
            session,
            workspace_id=connection.workspace_id,
            actor_id=connection.owner_user_id,
            action="integration.connection_authorized",
            resource_type="integration_connection",
            resource_id=connection.id,
            metadata={"provider": "notion", "authMode": "user_oauth"},
        )
        await session.commit()
        return _oauth_result_redirect("notion", "connected")
    except ValueError as exc:
        logger.info("Notion OAuth callback rejected: %s", exc)
        await session.rollback()
        reason = exc.reason if isinstance(exc, NotionOAuthError) else "state_or_configuration_invalid"
        return _oauth_result_redirect("notion", "failed", reason=reason)
    except Exception:
        logger.exception("Unexpected Notion OAuth callback failure")
        await session.rollback()
        return _oauth_result_redirect("notion", "failed", reason="unknown")
    finally:
        await session.close()


@oauth_callback_router.get("/oauth/outlook/callback", include_in_schema=False)
async def complete_outlook_authorization(
    code: str = Query("", max_length=4096),
    state_value: str = Query("", alias="state", max_length=512),
    error: str = Query("", max_length=128),
):
    session = session_factory.create_session()
    try:
        service = IntegrationOAuthService(session)
        if error:
            await service.reject_outlook_authorization(state_value)
            await session.commit()
            return _oauth_result_redirect("outlook", "denied")
        connection = await service.complete_outlook_authorization(code=code, raw_state=state_value)
        await identity_service.append_audit_log(
            session,
            workspace_id=connection.workspace_id,
            actor_id=connection.owner_user_id,
            action="integration.connection_authorized",
            resource_type="integration_connection",
            resource_id=connection.id,
            metadata={
                "provider": "outlook",
                "authMode": "user_oauth",
                "scopes": connection.granted_scopes,
            },
        )
        await session.commit()
        return _oauth_result_redirect("outlook", "connected")
    except ValueError as exc:
        logger.info("Outlook OAuth callback rejected: %s", exc)
        await session.rollback()
        message = str(exc)
        reason = (
            exc.reason
            if isinstance(exc, OutlookTokenExchangeError)
            else "state_expired"
            if "授权已失效" in message
            else "token_exchange_failed"
            if "授权码交换" in message
            else "configuration_invalid"
            if "应用配置" in message or "Tenant" in message or "客户端" in message
            else "unknown"
        )
        return _oauth_result_redirect("outlook", "failed", reason=reason)
    except Exception:
        logger.exception("Unexpected Outlook OAuth callback failure")
        await session.rollback()
        return _oauth_result_redirect("outlook", "failed", reason="unknown")
    finally:
        await session.close()


@router.post("/installations", response_model=IntegrationInstallationSchema, status_code=status.HTTP_201_CREATED)
async def install_integration(
    body: IntegrationInstallationCreateRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        record, created = await IntegrationInstallationService(session).install(
            workspace_id=context.workspace_id,
            plugin_id=body.plugin_id,
            installed_by=context.user.id if context.user else None,
        )
        if created:
            await identity_service.append_audit_log(
                session,
                workspace_id=context.workspace_id,
                actor_id=context.user.id if context.user else None,
                action="integration.installed",
                resource_type="integration_installation",
                resource_id=record.id,
                metadata={"pluginId": record.plugin_id, "version": record.version},
            )
        await session.commit()
        return await _serialize_installation(session, record)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.get("/installations/{installation_id}/impact", response_model=IntegrationInstallationImpact)
async def get_integration_installation_impact(
    installation_id: str,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
):
    session = session_factory.create_session()
    try:
        impact = await IntegrationInstallationService(session).get_impact(
            workspace_id=context.workspace_id,
            installation_id=installation_id,
        )
        return IntegrationInstallationImpact.model_validate(impact)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    finally:
        await session.close()


@router.get(
    "/installations/{installation_id}/release-operations",
    response_model=list[IntegrationReleaseOperationSchema],
)
async def list_integration_release_operations(
    installation_id: str,
    limit: int = Query(20, ge=1, le=50),
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
):
    session = session_factory.create_session()
    try:
        installation = await IntegrationInstallationService(session).get_installation(
            workspace_id=context.workspace_id,
            installation_id=installation_id,
        )
        if installation is None:
            raise HTTPException(status_code=404, detail="Integration installation does not exist.")
        records = await IntegrationReleaseOperationService(session).list_for_installation(
            workspace_id=context.workspace_id,
            installation_id=installation_id,
            limit=limit,
        )
        return [IntegrationReleaseOperationSchema.model_validate(record) for record in records]
    finally:
        await session.close()


@router.get("/installations/{installation_id}/upgrade-preview", response_model=IntegrationUpgradePreview)
async def preview_integration_upgrade(
    installation_id: str,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
):
    session = session_factory.create_session()
    try:
        preview = await IntegrationInstallationService(session).preview_upgrade(
            workspace_id=context.workspace_id,
            installation_id=installation_id,
        )
        return IntegrationUpgradePreview.model_validate(preview)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    finally:
        await session.close()


@router.post("/installations/{installation_id}/upgrade", response_model=IntegrationInstallationSchema)
async def upgrade_integration(
    installation_id: str,
    body: IntegrationUpgradeRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    operation_id: str | None = None
    actor_user_id = context.user.id if context.user else None
    try:
        operation_id = await _begin_release_operation(
            workspace_id=context.workspace_id,
            installation_id=installation_id,
            operation_type="upgrade",
            expected_current_version=body.expected_current_version,
            target_version=body.target_version,
            impact_hash=body.expected_impact_hash,
            actor_user_id=actor_user_id,
        )
        service = IntegrationInstallationService(session)
        preview = await service.preview_upgrade(
            workspace_id=context.workspace_id,
            installation_id=installation_id,
        )
        record = await service.upgrade(
            workspace_id=context.workspace_id,
            installation_id=installation_id,
            expected_current_version=body.expected_current_version,
            target_version=body.target_version,
            expected_impact_hash=body.expected_impact_hash,
            confirmed=body.confirmed,
        )
        await IntegrationReleaseOperationService(session).mark_succeeded(
            workspace_id=context.workspace_id,
            operation_id=operation_id,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=actor_user_id,
            action="integration.upgraded",
            resource_type="integration_installation",
            resource_id=record.id,
            metadata={
                "operationId": operation_id,
                "pluginId": record.plugin_id,
                "fromVersion": body.expected_current_version,
                "toVersion": record.version,
                "riskLevel": preview["diff"]["risk_level"],
                "connectionCount": preview["impact"]["connection_count"],
                "enabledActionCount": preview["impact"]["enabled_action_count"],
                "workflowCount": preview["impact"]["workflow_count"],
            },
        )
        await session.flush()
        response = await _serialize_installation(session, record)
        await session.commit()
        return response
    except ValueError as exc:
        await session.rollback()
        if operation_id is not None:
            await _persist_release_operation_failure(
                workspace_id=context.workspace_id,
                operation_id=operation_id,
                actor_user_id=actor_user_id,
                error_code=classify_release_operation_error(exc),
            )
        message = str(exc)
        conflict = "已变化" in message or "重新审阅" in message or "重新获取" in message
        raise HTTPException(status_code=409 if conflict else 400, detail=message) from exc
    except Exception as exc:
        await session.rollback()
        if operation_id is not None:
            await _persist_release_operation_failure(
                workspace_id=context.workspace_id,
                operation_id=operation_id,
                actor_user_id=actor_user_id,
                error_code=classify_release_operation_error(exc),
            )
        raise
    finally:
        await session.close()


@router.get("/installations/{installation_id}/rollback-preview", response_model=IntegrationRollbackPreview)
async def preview_integration_rollback(
    installation_id: str,
    target_version: str | None = Query(None, alias="targetVersion", pattern=r"^\d+\.\d+\.\d+$"),
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
):
    session = session_factory.create_session()
    try:
        preview = await IntegrationInstallationService(session).preview_rollback(
            workspace_id=context.workspace_id,
            installation_id=installation_id,
            target_version=target_version or "",
        )
        return IntegrationRollbackPreview.model_validate(preview)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    finally:
        await session.close()


@router.post("/installations/{installation_id}/rollback", response_model=IntegrationInstallationSchema)
async def rollback_integration(
    installation_id: str,
    body: IntegrationRollbackRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    operation_id: str | None = None
    actor_user_id = context.user.id if context.user else None
    try:
        operation_id = await _begin_release_operation(
            workspace_id=context.workspace_id,
            installation_id=installation_id,
            operation_type="rollback",
            expected_current_version=body.expected_current_version,
            target_version=body.target_version,
            impact_hash=body.expected_impact_hash,
            actor_user_id=actor_user_id,
        )
        service = IntegrationInstallationService(session)
        preview = await service.preview_rollback(
            workspace_id=context.workspace_id,
            installation_id=installation_id,
            target_version=body.target_version,
        )
        record, disabled_action_count = await service.rollback(
            workspace_id=context.workspace_id,
            installation_id=installation_id,
            expected_current_version=body.expected_current_version,
            target_version=body.target_version,
            expected_impact_hash=body.expected_impact_hash,
            confirmed=body.confirmed,
        )
        await IntegrationReleaseOperationService(session).mark_succeeded(
            workspace_id=context.workspace_id,
            operation_id=operation_id,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=actor_user_id,
            action="integration.rolled_back",
            resource_type="integration_installation",
            resource_id=record.id,
            metadata={
                "operationId": operation_id,
                "pluginId": record.plugin_id,
                "fromVersion": body.expected_current_version,
                "toVersion": record.version,
                "manifestVerified": True,
                "disabledActionCount": disabled_action_count,
                "connectionCount": preview["impact"]["connection_count"],
                "workflowCount": preview["impact"]["workflow_count"],
            },
        )
        await session.flush()
        response = await _serialize_installation(session, record)
        await session.commit()
        return response
    except ValueError as exc:
        await session.rollback()
        if operation_id is not None:
            await _persist_release_operation_failure(
                workspace_id=context.workspace_id,
                operation_id=operation_id,
                actor_user_id=actor_user_id,
                error_code=classify_release_operation_error(exc),
            )
        message = str(exc)
        conflict = "changed" in message or "review" in message
        raise HTTPException(status_code=409 if conflict else 400, detail=message) from exc
    except Exception as exc:
        await session.rollback()
        if operation_id is not None:
            await _persist_release_operation_failure(
                workspace_id=context.workspace_id,
                operation_id=operation_id,
                actor_user_id=actor_user_id,
                error_code=classify_release_operation_error(exc),
            )
        raise
    finally:
        await session.close()


@router.patch("/installations/{installation_id}", response_model=IntegrationInstallationSchema)
async def update_integration_installation(
    installation_id: str,
    body: IntegrationInstallationUpdateRequest,
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        record = await IntegrationInstallationService(session).set_enabled(
            workspace_id=context.workspace_id,
            installation_id=installation_id,
            enabled=body.enabled,
        )
        await identity_service.append_audit_log(
            session,
            workspace_id=context.workspace_id,
            actor_id=context.user.id if context.user else None,
            action="integration.enabled" if body.enabled else "integration.disabled",
            resource_type="integration_installation",
            resource_id=record.id,
            metadata={"pluginId": record.plugin_id},
        )
        await session.commit()
        return await _serialize_installation(session, record)
    except ValueError as exc:
        await session.rollback()
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()


@router.delete("/installations/{installation_id}", response_model=IntegrationInstallationDeleteResponse)
async def uninstall_integration(
    installation_id: str,
    expected_impact_hash: str | None = Query(
        None,
        alias="expectedImpactHash",
        min_length=64,
        max_length=64,
    ),
    confirm_impact: bool = Query(False, alias="confirmImpact"),
    context: WorkspaceContext = Depends(require_workspace_capability("integration.manage")),
    _csrf: None = Depends(require_csrf_token),
):
    session = session_factory.create_session()
    try:
        service = IntegrationInstallationService(session)
        record = await service.get_installation(
            workspace_id=context.workspace_id,
            installation_id=installation_id,
        )
        if record is None:
            raise HTTPException(status_code=404, detail="插件安装记录不存在")
        impact = await service.get_impact(
            workspace_id=context.workspace_id,
            installation_id=installation_id,
        )
        if impact["resources"] and (not confirm_impact or expected_impact_hash != impact["impact_hash"]):
            raise HTTPException(
                status_code=409,
                detail="插件仍被连接、动作或工作流引用，请重新审阅并确认卸载影响",
            )
        ok = await service.uninstall(workspace_id=context.workspace_id, installation_id=installation_id)
        if ok:
            await identity_service.append_audit_log(
                session,
                workspace_id=context.workspace_id,
                actor_id=context.user.id if context.user else None,
                action="integration.uninstalled",
                resource_type="integration_installation",
                resource_id=installation_id,
                metadata={
                    "pluginId": record.plugin_id,
                    "connectionCount": impact["connection_count"],
                    "enabledActionCount": impact["enabled_action_count"],
                    "workflowCount": impact["workflow_count"],
                },
            )
        await session.commit()
        return IntegrationInstallationDeleteResponse(ok=ok, id=installation_id)
    except HTTPException:
        await session.rollback()
        raise
    except Exception:
        await session.rollback()
        raise
    finally:
        await session.close()
