"""联网抓取的稳定失败原因码（模块 10 W1）。

目标（10/W1 验收：报错可归入稳定原因码）：所有 web_fetch 失败出口都携带
``errorCode``（稳定枚举）+ ``stage``（请求阶段 trace）+ ``recoverable``（该工具
口径下是否值得重试）+ ``outcome``（下游处置建议）。既有消费者依赖的键
（``recoverable`` / ``outcome=source_skipped`` / ``errors[0]``）保持不变，只增不改。

分类口径：
- ``permanent``：换参数/换来源才有意义，同 URL 重试无意义（404、内网拒绝、
  类型不支持……）→ outcome=source_skipped
- ``retry_later``：站点侧瞬态（429/5xx/超时/连接失败）→ outcome=retry_later
- ``policy_blocked``：平台安全策略拦截（SSRF），非站点问题，不重试
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from app.core.agent.tools.registry import AgentToolExecutionResult
from app.core.agent.tools.url_contract import url_fingerprint

# 请求阶段（stage trace 用；一个失败出口恰好一个阶段）
STAGE_VALIDATE = "validate"
STAGE_DNS_CONNECT = "dns_connect"
STAGE_TLS = "tls"
STAGE_REDIRECT = "redirect"
STAGE_READ = "read"
STAGE_STATUS = "status"
STAGE_DECODE = "decode"
STAGE_EXTRACT = "extract"


@dataclass(frozen=True)
class ReasonCode:
    code: str
    recoverable: bool
    outcome: str
    summary_template: str


#: 稳定原因码表（新增只追加，不改既有 code 字符串——前端/审计已消费）
REASON_CODES: dict[str, ReasonCode] = {
    "invalid_url": ReasonCode("invalid_url", False, "source_skipped", "仅支持完整的 http/https URL"),
    "private_host_blocked": ReasonCode("private_host_blocked", False, "source_skipped", "拒绝访问本地或内网地址"),
    "redirect_insecure": ReasonCode("redirect_insecure", False, "source_skipped", "重定向目标不是公网 http/https 地址"),
    "redirect_loop": ReasonCode("redirect_loop", False, "source_skipped", "重定向次数超过上限"),
    "response_too_large": ReasonCode("response_too_large", False, "source_skipped", "响应体积超过抓取上限"),
    "http_auth_blocked": ReasonCode("http_auth_blocked", False, "source_skipped", "站点要求登录（{status}）"),
    "http_forbidden": ReasonCode("http_forbidden", False, "source_skipped", "目标站点拒绝抓取（403）"),
    "http_not_found": ReasonCode("http_not_found", False, "source_skipped", "目标页面不存在（{status}）"),
    "http_rate_limited": ReasonCode("http_rate_limited", True, "retry_later", "目标站点限流（429），稍后重试"),
    "http_server_error": ReasonCode("http_server_error", True, "retry_later", "站点服务端错误（{status}）"),
    "http_client_error": ReasonCode("http_client_error", False, "source_skipped", "站点返回客户端错误（{status}）"),
    "unsupported_content_type": ReasonCode("unsupported_content_type", False, "source_skipped", "内容类型不支持抽取"),
    "connect_timeout": ReasonCode("connect_timeout", True, "retry_later", "连接目标站点超时"),
    "read_timeout": ReasonCode("read_timeout", True, "retry_later", "等待目标站点响应超时"),
    "pool_timeout": ReasonCode("pool_timeout", True, "retry_later", "联网请求并发繁忙"),
    "request_timeout": ReasonCode("request_timeout", True, "retry_later", "联网请求超时"),
    "tls_error": ReasonCode("tls_error", True, "retry_later", "TLS/证书握手失败"),
    "connect_error": ReasonCode("connect_error", True, "retry_later", "无法连接目标站点"),
    "request_error": ReasonCode("request_error", True, "retry_later", "联网请求失败"),
    "unexpected_fetch_error": ReasonCode("unexpected_fetch_error", False, "source_skipped", "网页读取失败"),
    # web_api_fetch 请求校验与 JSON 接口特有（模块 10 W1 收尾追加，稳定码只增不改）
    "sensitive_params_blocked": ReasonCode(
        "sensitive_params_blocked", False, "source_skipped", "请求包含凭据或敏感参数"
    ),
    "unsafe_request_header": ReasonCode("unsafe_request_header", False, "source_skipped", "包含不允许的请求头"),
    "invalid_method_body": ReasonCode("invalid_method_body", False, "source_skipped", "HTTP 方法与请求体组合不合法"),
    "redirect_missing_location": ReasonCode(
        "redirect_missing_location", False, "source_skipped", "重定向缺少 Location"
    ),
    "non_json_response": ReasonCode("non_json_response", False, "source_skipped", "接口响应不是有效 JSON"),
    # 10/W4 降级链收口：全部确定性升级出口（站内 API/浏览器发现/只读 RPA）均未取到
    # 有效正文时的最终失败码——空壳页面不再标成成功
    "content_extraction_failed": ReasonCode(
        "content_extraction_failed", False, "source_skipped", "未能获取有效正文：静态抓取与动态降级链均未通过质量门槛"
    ),
}


def classify_http_status(status_code: int) -> ReasonCode:
    """HTTP 状态码 → 稳定原因码（429/5xx 可重试，401/403/404/410/4xx 分型）。"""
    if status_code == 429:
        return REASON_CODES["http_rate_limited"]
    if status_code in {401, 403}:
        return REASON_CODES["http_auth_blocked" if status_code == 401 else "http_forbidden"]
    if status_code in {404, 410}:
        return REASON_CODES["http_not_found"]
    if status_code >= 500:
        return REASON_CODES["http_server_error"]
    if status_code >= 400:
        return REASON_CODES["http_client_error"]
    raise ValueError(f"非失败状态码不该进入分类器：{status_code}")


def fetch_failure(
    code: str,
    *,
    stage: str,
    url: str,
    summary_detail: str = "",
    final_url: str | None = None,
    status_code: int | None = None,
    content_type: str | None = None,
    max_response_bytes: int | None = None,
    extra_data: dict[str, Any] | None = None,
    errors: list[str] | None = None,
) -> AgentToolExecutionResult:
    """按稳定原因码构造失败结果。

    消费者契约（保持稳定）：``ok=False``；``data.errorCode`` 稳定枚举；
    ``data.stage`` 请求阶段；``data.recoverable`` / ``data.outcome`` 处置口径；
    ``errors[0]``（存在时）= errorCode。``summary`` 是给人看的文案，允许变化。
    """
    reason = REASON_CODES.get(code)
    if reason is None:
        raise ValueError(f"未登记的抓取原因码：{code}（只允许 REASON_CODES 内的稳定码）")
    summary_template = reason.summary_template
    try:
        summary = summary_template.format(status=status_code, content_type=content_type or "unknown")
    except (KeyError, IndexError):
        summary = summary_template
    if summary_detail:
        summary = f"{summary}：{summary_detail[:160]}"
    fingerprint = url_fingerprint(url)
    data: dict[str, Any] = {
        "url": url,
        "errorCode": reason.code,
        "stage": stage,
        "recoverable": reason.recoverable,
        "outcome": reason.outcome,
    }
    if fingerprint:
        data["urlFingerprint"] = fingerprint
    if final_url is not None:
        data["finalUrl"] = final_url
    if status_code is not None:
        data["statusCode"] = status_code
    if content_type is not None:
        data["contentType"] = content_type
    if max_response_bytes is not None:
        data["maxResponseBytes"] = max_response_bytes
    if extra_data:
        data.update(extra_data)
    return AgentToolExecutionResult(
        ok=False,
        summary=summary,
        data=data,
        errors=[reason.code] if errors is None else errors,
    )
