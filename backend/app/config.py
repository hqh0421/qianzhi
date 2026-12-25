from typing import Literal
from urllib.parse import urlparse

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env."""

    app_name: str = "Qianzhi API"
    app_public_url: str = "http://localhost:3000"
    # OAuth 回调统一由前端开发服务器转发到后端，需与 Google OAuth 控制台完全一致。
    integration_oauth_callback_base_url: str = "http://localhost:3000"
    # Optional HTTP(S) proxy used only for third-party OAuth token/revoke calls.
    integration_oauth_proxy_url: str = ""
    integration_oauth_refresh_lock_enabled: bool = True
    integration_oauth_refresh_lock_wait_seconds: float = 8.0
    integration_oauth_refresh_lock_lease_seconds: int = 30
    integration_oauth_refresh_lock_redis_timeout_seconds: float = 0.5
    # 模型市场目录同步（models.dev 开源数据库，MIT）。
    # 国内通道优先：npmmirror 的 @opencode-ai/models 官方 SDK 包内含全量离线快照；
    # 直连 api.json 作为备用通道（海外/代理环境下可用，国内实测周期性 stall）。
    catalog_sync_enabled: bool = True
    catalog_sync_interval_hours: float = 24.0
    catalog_sync_check_interval_seconds: int = 1800
    catalog_sync_first_check_delay_seconds: int = 30
    catalog_sync_npm_registry: str = "https://registry.npmmirror.com"
    catalog_sync_npm_package: str = "@opencode-ai/models"
    catalog_sync_direct_url: str = "https://models.dev/api.json"
    catalog_sync_timeout_seconds: int = 120
    catalog_sync_proxy_url: str = ""  # 仅直连通道使用；空 = 不走代理
    dingtalk_dws_poc_enabled: bool = False
    dingtalk_dws_executable: str = "dws"
    app_env: str = "development"
    secret_key: str = "change-me-in-production"
    auth_enabled: bool = True
    # 安全默认: 生产不允许匿名自助注册(2026-08-27 审计: 注册即得工作区 owner)。
    # 开发/内网如需开放, 由 AUTH_ALLOW_REGISTRATION=true 显式开启。
    auth_allow_registration: bool = False
    auth_session_hours: int = 168
    auth_refresh_session_days: int = 30
    auth_password_reset_minutes: int = 30
    auth_password_reset_request_window_seconds: int = 60
    auth_password_reset_request_limit: int = 1
    auth_invitation_days: int = 7
    auth_login_rate_limit_redis_enabled: bool = True
    auth_login_rate_limit_redis_timeout_seconds: float = 0.2
    # Casdoor 统一登录（P25 试点）：三项齐备才启用；留空 = 行为与接入前完全一致
    casdoor_origin: str = ""
    casdoor_client_id: str = ""
    casdoor_client_secret: str = ""
    # 统一账号首登无匹配本地用户时是否自动建档（默认关：走绑定确认流程，防账号接管）
    casdoor_auto_provision: bool = False
    # 目录源（01/FR-V2-3）：Casdoor Admin API（组织/部门树）——留空则目录功能未启用
    casdoor_admin_username: str = ""
    casdoor_admin_password: str = ""
    casdoor_directory_cache_ttl_seconds: int = 60
    # 模型网关（06/FR-2）：ZhiShu（LiteLLM fork）Proxy Admin API——留空则集成未启用
    model_gateway_origin: str = ""
    model_gateway_master_key: str = ""
    model_gateway_default_models: str = ""  # 逗号分隔的默认可用模型白名单
    model_gateway_default_budget_usd: float = 0.0  # 每凭据默认预算（USD），0=不限
    # 自动建档落到的默认工作区 slug（不存在则给该用户建独立工作区，角色 owner）
    casdoor_default_workspace_slug: str = "default"
    casdoor_default_role: str = "member"
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True
    smtp_use_ssl: bool = False
    # Comma-separated security recipients. Empty keeps alerts disabled.
    audit_alert_emails: str = ""
    audit_alert_actions: str = (
        "auth.password_reset_completed,auth.password_changed,auth.session_revoked,"
        "workspace.member.removed,workspace.owner.transferred,workspace.invitation.revoked"
    )
    audit_alert_dedup_seconds: int = 300
    api_encryption_key: str = ""
    debug: bool = True
    app_timezone: str = "Asia/Shanghai"

    database_url: str = "postgresql+asyncpg://postgres:postgres@localhost:15432/qianzhi"

    redis_url: str = "redis://localhost:16379/0"
    celery_broker_url: str = "redis://localhost:16379/1"
    celery_result_backend: str = "redis://localhost:16379/2"

    # MinIO 对象存储配置
    minio_endpoint: str = "localhost:19000"
    minio_access_key: str = "minioadmin"
    minio_secret_key: str = "minioadmin"
    minio_bucket: str = "qianzhi"
    minio_secure: bool = False

    default_model_provider: str = "mock"
    default_model_name: str = "mock-deepseek-chat"

    model_http_connect_timeout: float = 15
    model_http_read_timeout: float = 300
    model_http_write_timeout: float = 30
    model_http_pool_timeout: float = 30
    model_http_max_retries: int = 2
    model_http_retry_base_delay_ms: int = 500
    model_http_retry_max_delay_ms: int = 8000
    model_http_trust_env: bool = False
    agent_max_completion_tokens: int = 12000
    agent_run_timeout_seconds: float = Field(default=600, gt=0, le=3600)
    agent_event_retention_days: int = 30
    agent_event_retention_interval_seconds: int = 6 * 60 * 60
    agent_event_retention_batch_size: int = 5000
    # 编排行 reaper：worker 强杀后卡在 running 的编排/实验行由 API 进程兜底落失败。
    # stale_after 必须大于 harness 编排任务的 Celery 硬限（110 分钟），否则误杀慢任务。
    harness_reaper_interval_seconds: int = Field(default=600, ge=60, le=86400)
    harness_reaper_stale_after_seconds: int = Field(default=2 * 60 * 60, ge=300, le=7 * 24 * 3600)
    agent_runtime_schema: str = "qianzhi_agent_runtime"
    agent_native_approval_modes: str = Field(
        default="risk_only",
        # Native 链路支持的审批模式（逗号分隔，首个为降级兜底）。
        # 当前仅实现 risk_only；扩展新模式后在此登记，前端选项即可同步放开。
        description="Native 审批模式（逗号分隔，首个为降级兜底）；当前仅 risk_only，扩展后在此登记。",
    )
    agent_native_max_concurrent_runs: int = Field(default=32, gt=0, le=1024)
    agent_native_capacity_wait_seconds: float = Field(default=1, ge=0, le=30)
    # 工作流执行模式（V30-WP-03-2，v3.0）：inprocess = API 进程内执行（既有
    # 语义，应急回退口径）；queued = 写 run + 入队后返回，独立 worker 认领
    # 执行（重启不丢在途任务）。仅作部署开关，不做运行时切换。
    workflow_execution_mode: str = Field(default="inprocess")
    workflow_worker_lease_ttl_seconds: int = Field(default=90, ge=10, le=600)
    workflow_worker_heartbeat_seconds: int = Field(default=30, ge=5, le=120)
    workflow_worker_claim_batch: int = Field(default=3, ge=1, le=20)
    workflow_worker_concurrency: int = Field(default=4, ge=1, le=32)
    # Bounded caller wait; never cancels or retries the admitted workflow.
    workflow_published_wait_seconds: float = Field(default=30, gt=0, le=300)
    # 单条工具结果进入模型上下文的字符上限；超出留头留尾并标注省略量。
    # 0 表示关闭截断。各工具自身还有更细的 maxChars 参数，这里是全局兜底。
    agent_harness_tool_result_max_chars: int = Field(default=8000, ge=0, le=200000)
    # 历史压缩触发比例：可用输入预算 = 模型 context_window - max_tokens，
    # 估算输入超过该预算的此比例时，把早期轮次压成确定性摘录。0 表示关闭。
    agent_harness_compaction_ratio: float = Field(default=0.8, ge=0, le=1)
    # 18/FR-9 内核观测开关：开启后内核事件镜像为 OTel GenAI spans（生产灰度窗口用）。
    otel_enabled: bool = False
    # 19/FR-4 约束档位：guarded(弱模型全脚手架) / balanced(现状) / autonomous(
    # 强模型档：plan_and_execute 降级 react，计划类脚手架退役；围栏/地基永驻)。
    constraint_profile: Literal["guarded", "balanced", "autonomous"] = "balanced"
    # Per-run environment resource quotas (file ops / write bytes / network calls)
    # enforced inside AgentToolRegistry.execute before any tool side effect.
    agent_environment_quota_enabled: bool = False
    agent_environment_quota_max_file_operations: int = 40
    agent_environment_quota_max_file_bytes: int = 4_000_000
    agent_environment_quota_max_network_requests: int = 10
    # Versioned system prompts: baseline-v1 is replayable; v2 uses PromptBlock composition.
    agent_prompt_profile_version: str = "v2"

    # SearXNG 联网搜索配置
    searxng_url: str = "http://searxng:8080"

    code_sandbox_enabled: bool = True
    code_sandbox_provider: str = "qianzhi"
    code_execution_endpoint: str = "http://127.0.0.1:18194"
    code_execution_api_key: str = "dify-sandbox"
    code_execution_ssl_verify: bool = True
    code_execution_connect_timeout: float = 10
    code_execution_read_timeout: float = 60
    code_execution_write_timeout: float = 10
    code_execution_enable_network: bool = True

    # 外部 Skill/MCP 接入默认只允许公网 HTTPS；私网接入需由部署者显式开启。
    integration_allow_private_network: bool = False
    integration_max_response_bytes: int = 2 * 1024 * 1024
    skill_import_max_bytes: int = 20 * 1024 * 1024
    skill_load_require_verified: bool = True
    agent_allow_full_access: bool = False
    mcp_stdio_enabled: bool = False
    mcp_propagate_caller_context: bool = True

    # skill filePath 能力的本地文件根目录(绝对路径)。留空 = 禁用该能力。
    # 安全要求: 不得为文件系统根目录;文件按 <root>/<workspace_id>/ 隔离。
    workspace_files_root: str = ""

    # 独立 Skill Runner。用户脚本不在 backend/worker 进程内执行。
    skill_runner_enabled: bool = True
    skill_runner_endpoint: str = "http://127.0.0.1:18295"
    skill_runner_internal_token: str = "change-me-skill-runner"
    skill_runner_connect_timeout_seconds: float = 5
    skill_runner_response_grace_seconds: float = 15
    skill_runner_max_timeout_seconds: int = 120
    skill_runner_max_package_bytes: int = 20 * 1024 * 1024
    skill_runner_max_input_bytes: int = 1024 * 1024
    skill_runner_max_output_files: int = 50
    skill_runner_max_artifact_bytes: int = 20 * 1024 * 1024
    skill_runner_max_total_artifact_bytes: int = 50 * 1024 * 1024

    # 受控 RPA Worker：只执行白名单 agent-browser 命令，并连接自托管 Steel CDP。
    rpa_worker_enabled: bool = True
    rpa_worker_endpoint: str = "http://127.0.0.1:18310"
    rpa_worker_internal_token: str = "change-me-rpa-worker"
    rpa_worker_connect_timeout_seconds: float = 5
    rpa_worker_max_timeout_seconds: int = 120
    # 正则未命中登录文案时，用多模态模型看截图兜底判断是否为登录页。
    rpa_vision_login_detection: bool = True

    # OCR 服务配置
    ocr_service_url: str = "http://127.0.0.1:18765"  # 开发环境默认映射端口

    # MinerU 在线 PDF 解析器
    mineru_api_key: str = ""

    # 知序可信知识记忆层（替换内置 RAG 的检索腿）。
    # 默认关闭：存量租户行为零变化；开启前必须先把该 workspace 的文档灌进知序对应租户，
    # 且严格按「先全量传 principal.labels → 再打 meta.acl」灰度，反序会让受限文档谁都看不到。
    zhixu_enabled: bool = False
    zhixu_core_url: str = ""
    zhixu_api_key: str = ""
    # 多租户 Key 映射：tenantId:key,...；tenantId 只用于选 Key，绝不进请求体（否则 403）。
    zhixu_tenant_key_map: str = ""
    zhixu_query_path: str = "/v1/knowledge/query"
    zhixu_top_k: int = 20
    zhixu_timeout_seconds: float = 15.0

    # 明鉴评测平台（MingJian / Opik 2.2.42）。RSI 期一用它固化任务集、下发评测任务；
    # 关闭时 RSI 走离线自测，实验照常执行，只是不归档到明鉴（fail-open）。
    mingjian_eval_enabled: bool = False
    # Java 后端地址（前缀含 /api）：dev.ps1 起的是 localhost:8080，nginx 代理路径为 /api。
    mingjian_api_base_url: str = "http://localhost:8080/api"
    mingjian_api_key: str = ""
    mingjian_workspace: str = "default"
    mingjian_project_name: str = "qianzhi-rsi"
    mingjian_timeout_seconds: float = 20.0
    # 明鉴通常部署在内网/本机，地址由部署方配置而非租户输入，故默认允许私有网段。
    mingjian_allow_private_network: bool = True

    # 支付宝 AI 付（Vibe Pay · AI 网页应用收款）
    alipay_env: Literal["sandbox", "production"] = "sandbox"
    alipay_sandbox_config_path: str = ""
    alipay_gateway_url: str = ""
    alipay_app_id: str = ""
    alipay_app_private_key: str = ""
    alipay_public_key: str = ""
    alipay_seller_id: str = ""
    alipay_seller_email: str = ""
    alipay_notify_url: str = ""
    alipay_return_url: str = ""

    model_config = {"env_file": ".env", "env_file_encoding": "utf-8"}

    @model_validator(mode="after")
    def validate_production_secrets(self):
        if self.app_env.lower() in {"production", "prod"} and not self.api_encryption_key:
            raise ValueError("生产环境必须配置 API_ENCRYPTION_KEY，用于加密用户凭据")
        if (
            self.app_env.lower() in {"production", "prod"}
            and self.skill_runner_enabled
            and self.skill_runner_internal_token == "change-me-skill-runner"
        ):
            raise ValueError("生产环境必须配置 SKILL_RUNNER_INTERNAL_TOKEN")
        if (
            self.app_env.lower() in {"production", "prod"}
            and self.rpa_worker_enabled
            and self.rpa_worker_internal_token == "change-me-rpa-worker"
        ):
            raise ValueError("生产环境必须配置 RPA_WORKER_INTERNAL_TOKEN")
        callback_url = urlparse(self.integration_oauth_callback_base_url)
        if callback_url.scheme not in {"http", "https"} or not callback_url.netloc:
            raise ValueError("INTEGRATION_OAUTH_CALLBACK_BASE_URL 必须是完整的 HTTP(S) 地址")
        if self.app_env.lower() in {"production", "prod"} and callback_url.scheme != "https":
            raise ValueError("生产环境必须使用 HTTPS OAuth 回调地址")
        return self


settings = Settings()
