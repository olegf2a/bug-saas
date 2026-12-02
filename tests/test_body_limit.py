"""BodySizeLimitMiddleware driven directly over ASGI (no HTTP client in between)."""

import asyncio
import json

from starlette.types import Message, Receive, Scope, Send

from app.api.body_limit import MAX_BODY_BYTES, BodySizeLimitMiddleware


class InnerApp:
    """ASGI app that answers 200 without ever reading the request body."""

    def __init__(self) -> None:
        self.calls = 0

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        self.calls += 1
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})


def _drive(
    scope: Scope, inner: InnerApp, body: bytes = b"", limit: int = MAX_BODY_BYTES
) -> list[Message]:
    sent: list[Message] = []

    async def receive() -> Message:
        return {"type": "http.request", "body": body, "more_body": False}

    async def send(message: Message) -> None:
        sent.append(message)

    asyncio.run(BodySizeLimitMiddleware(inner, max_bytes=limit)(scope, receive, send))
    return sent


def _http_scope(content_length: bytes | None) -> Scope:
    headers = [] if content_length is None else [(b"content-length", content_length)]
    return {"type": "http", "headers": headers}


def _status(sent: list[Message]) -> int:
    start = sent[0]
    assert start["type"] == "http.response.start"
    status = start["status"]
    assert isinstance(status, int)
    return status


def test_declared_length_over_limit_rejected_before_app_runs() -> None:
    inner = InnerApp()
    sent = _drive(_http_scope(str(MAX_BODY_BYTES + 1).encode()), inner)
    assert _status(sent) == 413
    assert inner.calls == 0


def test_declared_length_at_limit_reaches_app() -> None:
    inner = InnerApp()
    sent = _drive(_http_scope(str(MAX_BODY_BYTES).encode()), inner)
    assert _status(sent) == 200
    assert inner.calls == 1


def test_unparsable_content_length_falls_back_to_streamed_count() -> None:
    inner = InnerApp()
    sent = _drive(_http_scope(b"not-a-number"), inner)
    assert _status(sent) == 200
    assert inner.calls == 1


def test_non_http_scope_passes_through_untouched() -> None:
    inner = InnerApp()
    sent = _drive({"type": "lifespan"}, inner)
    assert _status(sent) == 200
    assert inner.calls == 1


def _body_of(sent: list[Message]) -> bytes:
    body = sent[1]
    assert body["type"] == "http.response.body"
    payload = body["body"]
    assert isinstance(payload, bytes)
    return payload


def test_rejection_is_a_complete_json_413_response() -> None:
    sent = _drive(_http_scope(str(MAX_BODY_BYTES + 1).encode()), InnerApp())
    assert len(sent) == 2
    payload = _body_of(sent)
    assert json.loads(payload) == {"detail": "Request body too large"}
    assert sent[0]["headers"] == [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(payload)).encode()),
    ]


class ReadingApp:
    """ASGI app that reads the whole body, then answers 200 (like a real endpoint)."""

    def __init__(self) -> None:
        self.seen: list[str] = []

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        while True:
            message = await receive()
            self.seen.append(message["type"])
            if message["type"] != "http.request" or not message.get("more_body"):
                break
        await send({"type": "http.response.start", "status": 200, "headers": []})
        await send({"type": "http.response.body", "body": b"ok"})


def _drive_chunks(chunks: list[bytes], limit: int) -> tuple[list[Message], ReadingApp]:
    sent: list[Message] = []
    pending = list(chunks)
    app = ReadingApp()

    async def receive() -> Message:
        chunk = pending.pop(0)
        return {"type": "http.request", "body": chunk, "more_body": bool(pending)}

    async def send(message: Message) -> None:
        sent.append(message)

    middleware = BodySizeLimitMiddleware(app, max_bytes=limit)
    asyncio.run(middleware({"type": "http", "headers": []}, receive, send))
    return sent, app


def test_streamed_bytes_over_limit_give_only_413_and_app_sees_disconnect() -> None:
    sent, app = _drive_chunks([b"a" * 6, b"b" * 5], limit=10)
    assert [m["type"] for m in sent] == ["http.response.start", "http.response.body"]
    assert _status(sent) == 413
    assert app.seen == ["http.request", "http.disconnect"]


def test_streamed_bytes_exactly_at_limit_pass() -> None:
    sent, app = _drive_chunks([b"a" * 6, b"b" * 4], limit=10)
    assert _status(sent) == 200
    assert app.seen == ["http.request", "http.request"]


def test_default_limit_is_256_kib() -> None:
    assert MAX_BODY_BYTES == 262144
    assert BodySizeLimitMiddleware(InnerApp()).max_bytes == 262144


class PollingApp:
    """ASGI app that polls receive() a fixed number of times and keeps the messages."""

    def __init__(self, polls: int) -> None:
        self.polls = polls
        self.messages: list[Message] = []

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        for _ in range(self.polls):
            self.messages.append(await receive())


def test_receive_keeps_reporting_disconnect_after_rejection() -> None:
    pending = [b"a" * 6, b"b" * 5]
    sent: list[Message] = []
    app = PollingApp(polls=3)

    async def receive() -> Message:
        chunk = pending.pop(0)
        return {"type": "http.request", "body": chunk, "more_body": bool(pending)}

    async def send(message: Message) -> None:
        sent.append(message)

    middleware = BodySizeLimitMiddleware(app, max_bytes=10)
    asyncio.run(middleware({"type": "http", "headers": []}, receive, send))
    assert app.messages[1:] == [{"type": "http.disconnect"}] * 2
    assert _status(sent) == 413
    assert len(sent) == 2


def test_non_http_scope_and_receive_are_forwarded_unchanged() -> None:
    scope: Scope = {"type": "websocket"}
    got: list[object] = []

    async def inner(scope_: Scope, receive_: Receive, send_: Send) -> None:
        got.extend([scope_, receive_, send_])

    async def receive() -> Message:
        return {"type": "websocket.connect"}

    async def send(message: Message) -> None:
        return None

    asyncio.run(BodySizeLimitMiddleware(inner)(scope, receive, send))
    assert got == [scope, receive, send]
