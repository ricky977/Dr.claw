"""Portal iamCode sign-in and the Hub's private per-runtime MCP relay."""

from __future__ import annotations

import asyncio
import os
import secrets
import time
from dataclasses import dataclass, field
from urllib.parse import parse_qs, urlsplit

import httpx
from fastapi import HTTPException, Request
from fastapi.responses import HTMLResponse, StreamingResponse
from starlette.concurrency import run_in_threadpool

from .auth import HubAuthService

RUNTIME_SECRET = "QWENPAW_HDSP_MCP_TOKEN"
RELAY_PATH = "/api/hub/hdsp/mcp"


@dataclass(repr=False)
class Session:
    hub_token: str
    iam_token: str
    expires: int
    bearer: str = ""
    valid_until: float = 0
    timer: asyncio.TimerHandle | None = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)


def _origin(name: str) -> str:
    value = os.environ.get(name, "").rstrip("/")
    url = urlsplit(value)
    schemes = {"https"}
    if os.getenv("DRCLAW_IAM_ALLOW_HTTP") == "true":
        schemes.add("http")
    if (
        url.scheme not in schemes
        or not url.hostname
        or url.username is not None
        or value != f"{url.scheme}://{url.netloc}"
        or any(c in value for c in " ;'\\\r\n\t")
    ):
        raise ValueError(f"Invalid origin for {name}")
    return value


def _data(response: httpx.Response) -> dict:
    body = response.json()
    if not isinstance(body, dict) or body.get("code") != 200:
        raise PermissionError()
    if not isinstance(body.get("data"), dict):
        raise PermissionError()
    return body["data"]


def _secret(data: dict, name: str) -> str:
    value = data.get(name)
    if not isinstance(value, str) or not value or len(value) > 16384:
        raise PermissionError()
    return value


class IamBridge:
    def __init__(self, auth: HubAuthService, transport=None):
        self.auth = auth
        self.portal = _origin("DRCLAW_PORTAL_ORIGIN")
        self.iam = _origin("DRCLAW_IAM_ORIGIN") + "/iam/api"
        self.mcp = _origin("DRCLAW_HDSP_MCP_ORIGIN")
        self.sessions: dict[str, Session] = {}
        self.transport = transport

    def _client(self):
        return httpx.AsyncClient(
            trust_env=False,
            follow_redirects=False,
            transport=self.transport,
            timeout=httpx.Timeout(10, connect=4),
        )

    async def login(self, request: Request):
        if (
            request.headers.get("origin") != self.portal
            or request.headers.get("content-type", "").split(";")[0]
            != "application/x-www-form-urlencoded"
        ):
            raise PermissionError()
        raw = await request.body()
        if len(raw) > 8192:
            raise PermissionError()
        (code,) = parse_qs(raw.decode(), max_num_fields=1)["iamCode"]
        if not code or len(code) > 2048:
            raise PermissionError()
        started = int(time.time())
        async with self._client() as client:
            # IAM requires GET. Use the transport directly so httpx INFO logs
            # never print the single-use code in the request URL.
            req = client.build_request(
                "GET",
                self.iam + "/auth/authorize/code2token",
                params={"iamCode": code},
                headers={"appId": "drclaw"},
            )
            transport = self.transport or httpx.AsyncHTTPTransport(trust_env=False)
            async with transport:
                response = await transport.handle_async_request(req)
                try:
                    await response.aread()
                    if response.status_code != 200:
                        raise PermissionError()
                    data = _data(response)
                finally:
                    await response.aclose()
            iam_token = _secret(data, "iamToken")
            expires = started + int(data["expiresIn"]) - 5
            profile = _data(
                (
                    await client.get(
                        self.iam + "/rest/user",
                        headers={"appId": "drclaw", "iamToken": iam_token},
                    )
                ).raise_for_status()
            )
        user, token = await run_in_threadpool(
            self.auth.iam_login,
            self.iam,
            _secret(profile, "userName" if "userName" in profile else "user_name"),
            int(profile["userId"]),
            expires,
        )
        session = Session(token, iam_token, expires)
        previous = self.sessions.get(user.user_id)
        if previous and previous.timer:
            previous.timer.cancel()
        self.sessions[user.user_id] = session
        session.timer = asyncio.get_running_loop().call_later(
            max(0, expires - time.time()),
            self.sessions.pop,
            user.user_id,
            None,
        )
        nonce = secrets.token_urlsafe(24)
        page = HTMLResponse(
            '<!doctype html><meta charset="utf-8"><title>Dr.Claw</title>'
            f'<script nonce="{nonce}">'
            f'sessionStorage.setItem("drclaw_iam_token","{token}");'
            'location.replace("/chat");</script>正在进入 Dr.Claw…',
            headers={
                "Cache-Control": "no-store",
                "Referrer-Policy": "no-referrer",
                "Content-Security-Policy": (
                    f"default-src 'none'; script-src 'nonce-{nonce}'; "
                    f"frame-ancestors {self.portal}"
                ),
            },
        )
        return user, page

    async def _bearer(self, session: Session, client: httpx.AsyncClient):
        async with session.lock:
            now = time.time()
            if session.valid_until > now:
                return session.bearer
            code = _data(
                (
                    await client.post(
                        self.iam + "/rest/authorize/code",
                        headers={"appId": "drclaw", "iamToken": session.iam_token},
                        params={"targetAppId": "hdsp_mcp"},
                    )
                ).raise_for_status()
            )
            result = (
                (
                    await client.post(
                        self.mcp + "/auth/iam/code",
                        json={"iamCode": _secret(code, "iamCode")},
                    )
                )
                .raise_for_status()
                .json()
            )
            if not isinstance(result, dict) or result.get("token_type") != "Bearer":
                raise PermissionError()
            session.bearer = _secret(result, "access_token")
            session.valid_until = min(
                session.expires, now + int(result["expires_in"]) - 3
            )
            if session.valid_until <= time.time():
                raise PermissionError()
            return session.bearer

    def _runtime_owner(self, request, service, vault):
        record = service.get(request.headers["x-hdsp-runtime"])
        secret = vault.get_runtime_secret(
            tenant_id=record.tenant_id,
            runtime_id=record.runtime_id,
            name=RUNTIME_SECRET,
        )
        if not secret or not secrets.compare_digest(
            request.headers.get("authorization", ""),
            "Bearer " + secret,
        ):
            raise PermissionError()
        return record.owner_user_id

    async def relay(self, request: Request, service, vault):
        client = self._client()
        response = None
        try:
            owner = await run_in_threadpool(
                self._runtime_owner, request, service, vault
            )
            session = self.sessions[owner]
            user = await run_in_threadpool(self.auth.verify_token, session.hub_token)
            if not user or user.user_id != owner or session.expires <= time.time():
                raise PermissionError()
            token = await self._bearer(session, client)
            if self.sessions.get(owner) is not session:
                raise PermissionError()
            headers = {
                k: v
                for k, v in request.headers.items()
                if k in {"accept", "content-type", "last-event-id"}
                or k.startswith("mcp-")
            }
            headers["Authorization"] = "Bearer " + token
            req = client.build_request(
                request.method,
                self.mcp + "/mcp",
                headers=headers,
                content=await request.body(),
                timeout=httpx.Timeout(120, connect=4),
            )
            response = await client.send(req, stream=True)
            # Never replay a tool call. Refresh on the next request only.
            if response.status_code == 401 and session.bearer == token:
                session.valid_until = 0
        except (
            KeyError,
            ValueError,
            TypeError,
            PermissionError,
            httpx.HTTPStatusError,
        ):
            raise HTTPException(403, "HDSP authorization required") from None
        except httpx.HTTPError:
            raise HTTPException(502, "HDSP unavailable") from None
        finally:
            if response is None:
                await client.aclose()

        async def body():
            try:
                async for chunk in response.aiter_bytes():
                    yield chunk
            finally:
                await response.aclose()
                await client.aclose()

        return StreamingResponse(
            body(),
            status_code=response.status_code,
            headers={
                k: v
                for k, v in response.headers.items()
                if k in {"content-type", "cache-control"} or k.startswith("mcp-")
            },
        )
