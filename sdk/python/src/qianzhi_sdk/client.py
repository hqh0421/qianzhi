"""Small, synchronous, stdlib-only client. No retries, redirects or implicit calls."""
from __future__ import annotations

import json
from http.client import HTTPException
import math
import re
from collections.abc import Iterator
from typing import Any, TypedDict
from urllib.error import HTTPError as URLHTTPError, URLError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, ProxyHandler, Request, build_opener

MAX_JSON = 8 * 1024 * 1024
MAX_EVENT = 1024 * 1024
MAX_CURSOR = (1 << 53) - 1
PUBLIC_EVENTS = frozenset({
    "route:decided", "route:escalated", "heartbeat", "step:started", "step:updated",
    "step:completed", "tool:started", "tool:completed", "approval:required",
    "approval:rejected", "subagent:started", "subagent:completed",
    "chunk", "chunk:demote", "done", "error", "aborted",
})
TERMINAL = frozenset({"done", "error", "aborted"})


class QianzhiError(Exception):
    """Never embeds a response body, token, or prompt in its message."""


class HttpError(QianzhiError):
    def __init__(self, status: int):
        self.status = status
        super().__init__(f"HTTP {status}: request not replayed; verify outcome if a write may have occurred")


class ProtocolError(QianzhiError):
    pass


class TransportError(QianzhiError):
    pass


class ChatResult(TypedDict):
    conversationId: str
    surface: str
    status: str
    content: str
    toolCalls: list[dict[str, Any]]
    citations: list[dict[str, Any]]
    approvalRequests: list[dict[str, Any]]
    errors: list[str]


class RegistryResult(TypedDict):
    agentId: str
    revision: int
    conversationId: str
    status: str
    content: str
    toolCalls: list[dict[str, Any]]
    approvalRequests: list[dict[str, Any]]
    errors: list[str]
    resumeSnapshot: dict[str, Any] | None


class EventPage(TypedDict):
    events: list[dict[str, Any]]
    nextCursor: int | None
    hasMore: bool


class StreamEvent(TypedDict):
    type: str
    data: dict[str, Any]


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _visible_ascii(value: str, label: str) -> str:
    if not isinstance(value, str) or not value or not all(33 <= ord(c) <= 126 for c in value):
        raise ValueError(f"{label} must be a nonempty visible ASCII string")
    return value


def _origin(base_url: str) -> str:
    if not isinstance(base_url, str) or any(ord(c) <= 32 or ord(c) == 127 for c in base_url):
        raise ValueError("base_url must be an HTTP(S) origin without whitespace")
    try:
        url = urlsplit(base_url)
        if url.port == 0:
            raise ValueError
    except ValueError:
        raise ValueError("invalid base_url origin") from None
    if (
        url.scheme not in {"http", "https"} or not url.hostname or
        url.username is not None or url.password is not None or
        url.path not in {"", "/"} or "?" in base_url or "#" in base_url or
        "\\" in base_url
    ):
        raise ValueError("base_url must be an HTTP(S) origin (no path, credentials, query or fragment)")
    if url.scheme == "http" and url.hostname not in {"127.0.0.1", "::1", "localhost"}:
        raise ValueError("HTTPS required outside loopback")
    return f"{url.scheme}://{url.netloc}"


def _text(value: str, label: str, max_chars: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > max_chars:
        raise ValueError(f"{label} must contain 1..{max_chars} characters")
    return value


def _integer(value: int, label: str, low: int, high: int) -> int:
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"{label} must be an integer in [{low}, {high}]")
    return value


def _object(value: Any) -> dict[str, Any]:
    if not isinstance(value, dict):
        raise ProtocolError("Expected a JSON object; do not replay the request")
    return value


def _json(raw: bytes | str) -> dict[str, Any]:
    try:
        return _object(json.loads(raw))
    except (UnicodeError, ValueError):
        raise ProtocolError("Malformed JSON response; do not replay the request") from None


def _validate_result(value: Any) -> ChatResult:
    obj = _object(value)
    for field in ("conversationId", "status", "content"):
        if not isinstance(obj.get(field), str):
            raise ProtocolError("Missing response contract fields; outcome may be unknown")
    for field in ("toolCalls", "approvalRequests", "errors"):
        if not isinstance(obj.get(field), list):
            raise ProtocolError("Missing response contract arrays; outcome may be unknown")
    return obj  # type: ignore[return-value]


def _public_event(lines: list[str]) -> StreamEvent | None:
    if not lines:
        return None
    value = _json("\n".join(lines))
    kind = value.get("type")
    if not isinstance(kind, str):
        raise ProtocolError("Missing event type; outcome may be unknown")
    if kind not in PUBLIC_EVENTS:
        return None
    data = _object(value.get("data"))
    if kind == "error":
        data = {}  # exception diagnostics can contain sensitive data
    if kind == "done" and (
        not isinstance(data.get("conversationId"), str) or not isinstance(data.get("status"), str)
    ):
        raise ProtocolError("Malformed terminal event; outcome may be unknown")
    return {"type": kind, "data": data}


class QianzhiClient:
    """Use only a valid user Bearer + authorized workspace; auth is verified by the server."""

    api_version = "v1"

    def __init__(self, base_url: str, access_token: str, workspace_id: str, *, timeout: float = 60.0):
        self._origin = _origin(base_url)
        self._token = _visible_ascii(access_token, "access_token")
        self._workspace = _visible_ascii(workspace_id, "workspace_id")
        if not isinstance(timeout, (int, float)) or isinstance(timeout, bool) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError("timeout must be finite and positive")
        self._timeout = timeout
        # No ambient proxies and no redirects carrying credentials onto another host.
        self._opener = build_opener(ProxyHandler({}), NoRedirect())

    def _open(self, path: str, *, body: dict[str, Any] | None = None, sse: bool = False):
        headers = {
            "Authorization": f"Bearer {self._token}",
            "X-Workspace-ID": self._workspace,
            "Accept": "text/event-stream" if sse else "application/json",
        }
        data = None
        if body is not None:
            data = json.dumps(body, ensure_ascii=False, allow_nan=False).encode()
            headers["Content-Type"] = "application/json"
        request = Request(self._origin + "/api/v1/agents" + path, data=data, headers=headers)
        try:
            return self._opener.open(request, timeout=self._timeout)
        except URLHTTPError as exc:
            exc.close()
            raise HttpError(exc.code) from None
        except (URLError, OSError, ValueError):
            raise TransportError("Connection failed; outcome unknown; no retry") from None

    def _request(self, path: str, body: dict[str, Any] | None = None) -> dict[str, Any]:
        with self._open(path, body=body) as response:
            try:
                raw = response.read(MAX_JSON + 1)
            except (OSError, HTTPException):
                raise TransportError("Read failed; outcome unknown; no retry") from None
            if len(raw) > MAX_JSON:
                raise ProtocolError("Response exceeds SDK limit; outcome may be unknown")
            return _json(raw)

    @staticmethod
    def _chat_body(prompt: str, conversation_id: str | None, max_steps: int) -> dict[str, Any]:
        body: dict[str, Any] = {
            "surface": "workspace_agent",
            "prompt": _text(prompt, "prompt", 5000),
            "maxSteps": _integer(max_steps, "max_steps", 1, 20),
            "approvalMode": "risk_only",
        }
        if conversation_id is not None:
            body["conversationId"] = _text(conversation_id, "conversation_id", 80)
        return body

    def chat(self, prompt: str, *, conversation_id: str | None = None, max_steps: int = 5) -> ChatResult:
        wrapper = self._request("/chat", self._chat_body(prompt, conversation_id, max_steps))
        return _validate_result(wrapper.get("result"))

    def stream_chat(self, prompt: str, *, conversation_id: str | None = None,
                    max_steps: int = 5) -> Iterator[StreamEvent]:
        body = self._chat_body(prompt, conversation_id, max_steps)
        with self._open("/chat/stream", body=body, sse=True) as response:
            if response.headers.get_content_type() != "text/event-stream":
                raise ProtocolError("Expected SSE response; outcome may be unknown")
            lines: list[str] = []
            size = 0
            while True:
                try:
                    raw = response.readline(MAX_EVENT + 1)
                except (OSError, HTTPException):
                    raise TransportError("Stream interrupted; outcome unknown; no retry") from None
                if not raw:
                    raise ProtocolError("Stream ended before terminal event; outcome unknown; no retry")
                size += len(raw)
                if size > MAX_EVENT:
                    raise ProtocolError("SSE frame exceeds SDK limit")
                try:
                    line = raw.decode("utf-8").rstrip("\r\n")
                except UnicodeError:
                    raise ProtocolError("Invalid SSE encoding; outcome may be unknown") from None
                if not line:
                    event = _public_event(lines)
                    lines, size = [], 0
                    if event is not None:
                        yield event
                        if event["type"] in TERMINAL:
                            return
                elif line.startswith("data:"):
                    lines.append(line[5:].removeprefix(" "))

    def list_events(self, conversation_id: str, *, after: int = 0, limit: int = 100) -> EventPage:
        after = _integer(after, "after", 0, MAX_CURSOR)
        query = urlencode({
            "conversationId": _text(conversation_id, "conversation_id", 80),
            "after": after, "limit": _integer(limit, "limit", 1, 500),
        })
        result = self._request("/events?" + query)
        events = result.get("events")
        if not isinstance(events, list) or type(result.get("hasMore")) is not bool or "nextCursor" not in result:
            raise ProtocolError("Malformed event page")
        previous = after
        for item in events:
            event_id = _object(item).get("id")
            if type(event_id) is not int or not previous < event_id <= MAX_CURSOR:
                raise ProtocolError("Non-monotonic event cursor")
            previous = event_id
        cursor = result["nextCursor"]
        if (events and (type(cursor) is not int or cursor != previous)) or (
            not events and (cursor is not None or result["hasMore"])
        ):
            raise ProtocolError("Inconsistent event cursor")
        return result  # type: ignore[return-value]

    def run_agent(self, agent_id: str, prompt: str, *, conversation_id: str | None = None) -> RegistryResult:
        if not isinstance(agent_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", agent_id):
            raise ValueError("Invalid registry agent id")
        body: dict[str, Any] = {"prompt": _text(prompt, "prompt", 5000)}
        if conversation_id is not None:
            body["conversationId"] = _text(conversation_id, "conversation_id", 80)
        result = self._request(f"/registry/workspace-agents/{agent_id}/run", body)
        # Registry response intentionally differs (no surface, has agentId/revision). Keep raw aliases.
        _validate_result(result)
        if not isinstance(result.get("agentId"), str) or type(result.get("revision")) is not int:
            raise ProtocolError("Missing registry response identity; outcome may be unknown")
        return result  # type: ignore[return-value]
