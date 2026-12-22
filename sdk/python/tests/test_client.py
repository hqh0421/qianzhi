import io
import json
from pathlib import Path
import sys
import unittest
from email.message import Message
from unittest.mock import Mock
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from qianzhi_sdk import QianzhiClient, HttpError, ProtocolError, TransportError

FIXTURE = json.loads((Path(__file__).resolve().parents[2] / "contract/v1.json").read_text(encoding="utf-8"))


class Response(io.BytesIO):
    def __init__(self, raw: bytes, content_type="application/json"):
        super().__init__(raw)
        self.headers = Message()
        self.headers["Content-Type"] = content_type


def frames(values):
    return ("".join("data: " + json.dumps(v, ensure_ascii=False) + "\r\n\r\n" for v in values)).encode()


class ClientTests(unittest.TestCase):
    def setUp(self):
        auth = FIXTURE["auth"]
        self.client = QianzhiClient(auth["baseUrl"], auth["accessToken"], auth["workspaceId"])
        self.transport = Mock()
        self.client._opener = self.transport

    def respond(self, body):
        self.transport.open.return_value = Response(json.dumps(body).encode())

    def check_call(self, path, body=None):
        self.assertEqual(self.transport.open.call_count, 1)
        req = self.transport.open.call_args.args[0]
        self.assertEqual(urlsplit(req.full_url).path, path)
        self.assertEqual(req.get_method(), "POST" if body is not None else "GET")
        self.assertEqual(req.get_header("Authorization"), "Bearer synthetic-token")
        self.assertEqual(req.get_header("X-workspace-id"), "workspace-demo")
        self.assertIsNone(req.get_header("X-idempotency-key"))
        if body is not None:
            self.assertEqual(json.loads(req.data), body)
        else:
            self.assertIsNone(req.data)
        return req

    def test_chat(self):
        c = FIXTURE["chat"]
        self.respond(c["response"])
        result = self.client.chat(c["prompt"], conversation_id=c["options"]["conversationId"], max_steps=7)
        self.assertEqual(result, c["response"]["result"])
        self.check_call(c["path"], c["body"])

    def test_stream_filters_nonpublic_and_preserves_terminal(self):
        c = FIXTURE["chat"]
        s = FIXTURE["stream"]
        self.transport.open.return_value = Response(frames(s["frames"]), "text/event-stream; charset=utf-8")
        result = list(self.client.stream_chat(c["prompt"], conversation_id="conversation-demo", max_steps=7))
        self.assertEqual([event["type"] for event in result], s["expectedTypes"])
        self.assertEqual(result[-1]["data"]["status"], "waiting_approval")
        self.assertEqual(result[1]["data"]["text"], c["response"]["result"]["content"])
        self.check_call(s["path"], c["body"])

    def test_stream_truncation_is_unknown(self):
        self.transport.open.return_value = Response(frames([{"type": "chunk", "data": {"text": "a"}}]), "text/event-stream")
        with self.assertRaisesRegex(ProtocolError, "unknown"):
            list(self.client.stream_chat("synthetic"))
        self.assertEqual(self.transport.open.call_count, 1)

    def test_stream_error_sanitized_and_terminal(self):
        self.transport.open.return_value = Response(frames([{"type": "error", "data": {"error": "secret diag"}}]), "text/event-stream")
        self.assertEqual(list(self.client.stream_chat("synthetic")), [{"type":"error","data":{}}])

    def test_event_cursor_and_encoding(self):
        e = FIXTURE["events"]
        self.respond(e["response"])
        self.assertEqual(self.client.list_events(e["conversationId"], after=e["after"], limit=e["limit"]), e["response"])
        req = self.check_call(e["path"])
        self.assertEqual(parse_qs(urlsplit(req.full_url).query), {"conversationId": [e["conversationId"]], "after": ["10"], "limit": ["2"]})

    def test_nonmonotonic_cursor_rejected(self):
        self.respond({"events": [{"id": 3}, {"id": 3}], "nextCursor": 3, "hasMore": False})
        with self.assertRaises(ProtocolError):
            self.client.list_events("demo")

    def test_registry_requires_explicit_invoke_and_never_auto_approves(self):
        r = FIXTURE["registry"]
        self.respond(r["response"])
        self.assertEqual(self.client.run_agent(r["agentId"], r["body"]["prompt"], conversation_id=r["body"]["conversationId"]), r["response"])
        self.check_call(r["path"], r["body"])

    def test_http_failure_no_retry_or_secret(self):
        self.transport.open.side_effect = HTTPError("https://sdk.test.invalid", 403, "secret diag", {}, io.BytesIO(b"secret diag"))
        with self.assertRaises(HttpError) as exc:
            self.client.chat("secret prompt")
        self.assertEqual(exc.exception.status, 403)
        self.assertNotIn("secret", str(exc.exception))
        self.assertEqual(self.transport.open.call_count, 1)

    def test_explicit_nonretryable_server_400(self):
        body = b'{"detail":{"code":"chat_idempotency_unsupported","retryable":false}}'
        self.transport.open.side_effect = HTTPError("https://sdk.test.invalid", 400, "bad request", {}, io.BytesIO(body))
        with self.assertRaises(HttpError) as exc:
            self.client.chat("synthetic")
        self.assertEqual(exc.exception.status, 400)
        self.assertEqual(self.transport.open.call_count, 1)

    def test_transport_failure_no_retry(self):
        self.transport.open.side_effect = URLError("secret diag")
        with self.assertRaises(TransportError) as exc:
            self.client.chat("secret prompt")
        self.assertNotIn("secret", str(exc.exception))
        self.assertEqual(self.transport.open.call_count, 1)

    def test_invalid_input_no_call(self):
        for op in (
            lambda: self.client.chat(""),
            lambda: self.client.chat("demo", max_steps=21),
            lambda: self.client.list_events("demo", after=2**53),
            lambda: self.client.run_agent("../x", "demo"),
        ):
            with self.assertRaises(ValueError):
                op()
        self.transport.open.assert_not_called()

    def test_origins_and_headers(self):
        for bad in ("http://outside.invalid", "https://a.invalid/private", "https://user@a.invalid", "https://a.invalid?", "https://a.invalid#"):
            with self.assertRaises(ValueError):
                QianzhiClient(bad, "demo", "workspace")
        with self.assertRaises(ValueError):
            QianzhiClient("https://a.invalid", "demo\r\nX-Evil: yes", "workspace")
        QianzhiClient("http://127.0.0.1:8765", "demo", "workspace")
        QianzhiClient("https://a.invalid", "demo", "workspace")

    def test_no_redirect_handler(self):
        from qianzhi_sdk.client import NoRedirect
        self.assertIsNone(NoRedirect().redirect_request(None, None, 302, "", {}, "https://evil.invalid"))


if __name__ == "__main__":
    unittest.main()
