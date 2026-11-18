"""Qianzhi code sandbox client for workflow code nodes."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx

from app.config import settings
from app.libs.logging import get_logger, safe_log_preview


logger = get_logger("service.sandbox")
RESULT_PATTERN = re.compile(r"<<RESULT>>(.*?)<<RESULT>>", re.DOTALL)
SANDBOX_RETRYABLE_STATUS_CODES = {502, 503}
SANDBOX_MAX_ATTEMPTS = 3
SANDBOX_RETRY_DELAY_SECONDS = 0.25


@dataclass
class CodeSandboxResult:
    ok: bool
    stdout: str = ""
    result: Any = None
    error: str | None = None
    traceback: str | None = None
    runtime: str = "dify-sandbox"
    image: str = "langgenius/dify-sandbox"


class CodeSandboxError(RuntimeError):
    pass


def _encode_inputs(input_data: dict[str, Any]) -> str:
    raw = json.dumps(input_data, ensure_ascii=False).encode("utf-8")
    return base64.b64encode(raw).decode("ascii")


def _build_http_error_message(status_code: int, body: str) -> str:
    body_preview = (body or "")[:300]
    if status_code == 502 and not body_preview.strip():
        return "Qianzhi sandbox returned HTTP 502 with empty body; the sandbox service is reachable, but the runtime or upstream network request failed"
    return f"Qianzhi sandbox returned HTTP {status_code}: {body_preview}"


_SSL_CERT_INIT = """\
import os as _os, ssl as _ssl
for _p in ('/etc/ssl/certs/ca-certificates.crt', '/etc/ssl/cert.pem'):
    if _os.path.isfile(_p):
        _os.environ.setdefault('SSL_CERT_FILE', _p)
        _os.environ.setdefault('REQUESTS_CA_BUNDLE', _p)
        try: _ssl._DEFAULT_CERT_FILE = _p
        except AttributeError: pass
        break
"""


def _build_python_runner(code: str, input_data: dict[str, Any]) -> str:
    encoded_inputs = _encode_inputs(input_data)
    if "def main" not in code:
        code = (
            "def main(input):\n"
            + "\n".join(f"    {line}" if line.strip() else line for line in code.splitlines())
            + "\n    return locals().get('result', locals().get('output'))\n"
        )
    return (
        f"{_SSL_CERT_INIT}\n"
        f"{code}\n"
        "import json\n"
        "import inspect\n"
        "from base64 import b64decode\n\n"
        f"inputs_obj = json.loads(b64decode('{encoded_inputs}').decode('utf-8'))\n\n"
        "signature = inspect.signature(main)\n"
        "parameters = list(signature.parameters.values())\n"
        "can_accept_kwargs = any(param.kind == inspect.Parameter.VAR_KEYWORD for param in parameters)\n"
        "positional_parameters = [\n"
        "    param for param in parameters\n"
        "    if param.kind in (inspect.Parameter.POSITIONAL_ONLY, inspect.Parameter.POSITIONAL_OR_KEYWORD)\n"
        "]\n"
        "keyword_parameters = [\n"
        "    param for param in parameters\n"
        "    if param.kind in (inspect.Parameter.POSITIONAL_OR_KEYWORD, inspect.Parameter.KEYWORD_ONLY)\n"
        "]\n\n"
        "if not parameters:\n"
        "    output_obj = main()\n"
        "elif len(positional_parameters) == 1 and len(keyword_parameters) == 1 and not can_accept_kwargs:\n"
        "    output_obj = main(inputs_obj)\n"
        "else:\n"
        "    call_kwargs = {}\n"
        "    for param in keyword_parameters:\n"
        "        if param.name in inputs_obj:\n"
        "            call_kwargs[param.name] = inputs_obj[param.name]\n"
        "    if can_accept_kwargs:\n"
        "        output_obj = main(**inputs_obj)\n"
        "    elif call_kwargs:\n"
        "        output_obj = main(**call_kwargs)\n"
        "    else:\n"
        "        output_obj = main(inputs_obj)\n\n"
        "output_json = json.dumps(output_obj, ensure_ascii=False, indent=4)\n"
        "print(f'<<RESULT>>{output_json}<<RESULT>>')\n"
    )


def _build_node_runner(code: str, input_data: dict[str, Any]) -> str:
    encoded_inputs = _encode_inputs(input_data)
    if "function main" not in code and "const main" not in code and "let main" not in code:
        code = (
            "async function main(input) {\n"
            + "\n".join(f"  {line}" if line.strip() else line for line in code.splitlines())
            + "\n  return typeof result !== 'undefined' ? result : (typeof output !== 'undefined' ? output : undefined)\n"
            + "}\n"
        )
    return (
        "(async () => {\n"
        f"{code}\n"
        f"const inputsObj = JSON.parse(Buffer.from('{encoded_inputs}', 'base64').toString('utf-8'))\n"
        "const outputObj = await main(inputsObj)\n"
        "const outputJson = JSON.stringify(outputObj)\n"
        "console.log(`<<RESULT>>${outputJson}<<RESULT>>`)\n"
        "})().catch((error) => {\n"
        "  console.error(error && error.stack ? error.stack : error)\n"
        "  process.exit(1)\n"
        "})\n"
    )


class QianzhiCodeSandbox:
    """Execute code through Qianzhi sandbox, backed by the open-source Dify runtime."""

    async def run(
        self,
        *,
        language: str,
        code: str,
        input_data: dict[str, Any],
        timeout_seconds: float | None = None,
        enable_network: bool | None = None,
    ) -> CodeSandboxResult:
        started_at = time.time()
        normalized = language.lower().strip()
        if normalized in {"python", "py", "python3"}:
            running_language = "python3"
            runner = _build_python_runner(code, input_data)
        elif normalized in {"javascript", "js", "node", "nodejs"}:
            running_language = "nodejs"
            runner = _build_node_runner(code, input_data)
        else:
            raise CodeSandboxError(f"Unsupported code language: {language}")

        logger.info(
            "Sandbox run start: provider=%s requestedLanguage=%s runtimeLanguage=%s codeLen=%d inputKeys=%s inputPreview=%s",
            settings.code_sandbox_provider,
            language,
            running_language,
            len(code or ""),
            sorted(input_data.keys()),
            safe_log_preview(input_data),
        )
        response_data = await self._request(
            language=running_language,
            code=runner,
            timeout_seconds=timeout_seconds,
            enable_network=enable_network,
        )
        data = response_data.get("data") or {}
        stdout = str(data.get("stdout") or "")
        error = data.get("error")
        if error:
            logger.warning(
                "Sandbox run failed: language=%s durationMs=%d stdoutLen=%d error=%s",
                running_language,
                int((time.time() - started_at) * 1000),
                len(stdout),
                safe_log_preview(error),
            )
            return CodeSandboxResult(ok=False, stdout=stdout, error=str(error))

        result = self._parse_result(stdout)
        visible_stdout = RESULT_PATTERN.sub("", stdout).strip()
        logger.info(
            "Sandbox run done: language=%s durationMs=%d stdoutLen=%d resultType=%s resultPreview=%s",
            running_language,
            int((time.time() - started_at) * 1000),
            len(visible_stdout),
            type(result).__name__,
            safe_log_preview(result),
        )
        return CodeSandboxResult(ok=True, stdout=visible_stdout, result=result)

    async def _request(
        self,
        *,
        language: str,
        code: str,
        timeout_seconds: float | None = None,
        enable_network: bool | None = None,
    ) -> dict[str, Any]:
        url = settings.code_execution_endpoint.rstrip("/") + "/v1/sandbox/run"
        headers = {"X-Api-Key": settings.code_execution_api_key}
        # None follows the platform default; an explicit False tightens the
        # platform network policy but can never widen it.
        effective_network = (
            settings.code_execution_enable_network if enable_network is None else
            (settings.code_execution_enable_network and enable_network)
        )
        payload = {
            "language": language,
            "code": code,
            "preload": "",
            "enable_network": effective_network,
        }
        read_timeout = timeout_seconds or settings.code_execution_read_timeout
        timeout = httpx.Timeout(
            connect=settings.code_execution_connect_timeout,
            read=read_timeout,
            write=settings.code_execution_write_timeout,
            pool=None,
        )
        logger.info(
            "Sandbox request: url=%s language=%s runnerCodeLen=%d runnerHash=%s network=%s timeout=(connect:%s read:%s write:%s)",
            url,
            language,
            len(code or ""),
            hashlib.sha256((code or "").encode("utf-8")).hexdigest()[:16],
            effective_network,
            settings.code_execution_connect_timeout,
            read_timeout,
            settings.code_execution_write_timeout,
        )
        last_error: CodeSandboxError | None = None
        for attempt in range(1, SANDBOX_MAX_ATTEMPTS + 1):
            try:
                async with httpx.AsyncClient(verify=settings.code_execution_ssl_verify, timeout=timeout, trust_env=False) as client:
                    response = await client.post(url, json=payload, headers=headers)
            except httpx.TimeoutException as exc:
                logger.warning("Sandbox request timeout: url=%s language=%s attempt=%d/%d error=%s", url, language, attempt, SANDBOX_MAX_ATTEMPTS, repr(exc))
                last_error = CodeSandboxError("Qianzhi sandbox request timed out")
            except httpx.HTTPError as exc:
                logger.warning("Sandbox request http error: url=%s language=%s attempt=%d/%d error=%s", url, language, attempt, SANDBOX_MAX_ATTEMPTS, repr(exc))
                last_error = CodeSandboxError(f"Cannot connect to Qianzhi sandbox service: {exc}")
            else:
                if response.status_code == 200:
                    try:
                        response_data = response.json()
                    except ValueError as exc:
                        logger.warning("Sandbox invalid json: url=%s status=%d body=%s", url, response.status_code, safe_log_preview(response.text))
                        raise CodeSandboxError("Qianzhi sandbox returned invalid JSON") from exc

                    if response_data.get("code") != 0:
                        logger.warning("Sandbox execution rejected: url=%s response=%s", url, safe_log_preview(response_data))
                        raise CodeSandboxError(str(response_data.get("message") or "Qianzhi sandbox execution failed"))
                    return response_data

                if response.status_code == 503:
                    logger.warning("Sandbox unavailable: url=%s status=503 attempt=%d/%d body=%s", url, attempt, SANDBOX_MAX_ATTEMPTS, safe_log_preview(response.text))
                    last_error = CodeSandboxError("Qianzhi sandbox service is unavailable")
                else:
                    logger.warning("Sandbox bad status: url=%s status=%d attempt=%d/%d body=%s", url, response.status_code, attempt, SANDBOX_MAX_ATTEMPTS, safe_log_preview(response.text))
                    last_error = CodeSandboxError(_build_http_error_message(response.status_code, response.text))

                if response.status_code not in SANDBOX_RETRYABLE_STATUS_CODES:
                    raise last_error

            if attempt < SANDBOX_MAX_ATTEMPTS:
                await asyncio.sleep(SANDBOX_RETRY_DELAY_SECONDS * attempt)

        raise last_error or CodeSandboxError("Qianzhi sandbox request failed")

    def _parse_result(self, stdout: str) -> Any:
        match = RESULT_PATTERN.search(stdout)
        if not match:
            return None
        raw_result = match.group(1).strip()
        if not raw_result:
            return None
        try:
            return json.loads(raw_result)
        except json.JSONDecodeError as exc:
            raise CodeSandboxError(f"Qianzhi sandbox returned invalid result JSON: {raw_result[:300]}") from exc


async def run_code_in_sandbox(
    *,
    language: str,
    code: str,
    input_data: dict[str, Any],
    timeout_seconds: float | None = None,
) -> CodeSandboxResult:
    if not settings.code_sandbox_enabled:
        raise CodeSandboxError("Code sandbox is disabled")
    if settings.code_sandbox_provider != "qianzhi":
        raise CodeSandboxError(f"Unsupported code sandbox provider: {settings.code_sandbox_provider}")
    return await QianzhiCodeSandbox().run(
        language=language,
        code=code,
        input_data=input_data,
        timeout_seconds=timeout_seconds,
    )
