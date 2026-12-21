# -*- coding: utf-8 -*-
"""Worker-owned OpenIM WS platform adapter for QwenPaw 2.3.0."""

from __future__ import annotations

import asyncio
import json
import logging
import time
from pathlib import Path
from typing import Any, Callable, Coroutine, Dict, Optional

from .client import OpenIMClient, derive_ws_url
from .constants import (
    CUSTOM_TYPE_THINKING,
    CUSTOM_TYPE_TOOL_CALL,
    CUSTOM_TYPE_TOOL_GUARD_APPROVAL,
    CUSTOM_TYPE_TOOL_RESULT,
    DEFAULT_MEDIA_DURATION_S,
    SESSION_TYPE_DM,
    SESSION_TYPE_SUPER_GROUP,
    WS_START_CONNECT_TIMEOUT_S,
)
from .credentials import resolve_app_secret, resolve_identity
from .parsers import file_url_to_local_path
from .ws_client import OpenIMWSRunner, openim_sdk_available

logger = logging.getLogger(__name__)

DEFAULT_TOKEN_TIMEOUT_S = 30.0


class OpenIMDeliveryError(RuntimeError):
    """Safe determinate/uncertain OpenIM delivery error."""

    def __init__(
        self,
        reason_code: str,
        *,
        side_effect_possible: bool = False,
        retryable: bool = False,
    ) -> None:
        self.reason_code = reason_code
        self.side_effect_possible = side_effect_possible
        self.retryable = retryable
        super().__init__(reason_code)


class OpenIMPlatform:
    """Own OpenIM REST token client and outbound WebSocket runner."""

    def __init__(
        self,
        config: Dict[str, Any],
        *,
        data_dir: Path,
        on_message: Callable[[Dict[str, Any]], Coroutine[Any, Any, None]],
        on_state: Callable[[str], Coroutine[Any, Any, None]],
    ) -> None:
        self.config = dict(config)
        self.data_dir = data_dir
        self.media_dir = data_dir / "media"
        self.on_message = on_message
        self.on_state = on_state

        self.api_url = str(config.get("api_url") or "").strip().rstrip("/")
        raw_id = str(config.get("app_id") or "").strip()
        if raw_id:
            self.app_id, self.encoded_app_id = resolve_identity(raw_id)
        else:
            self.app_id = ""
            self.encoded_app_id = ""
        self.app_secret = resolve_app_secret(
            self.encoded_app_id or self.app_id,
            str(config.get("app_secret") or ""),
        )
        self.bot_prefix = str(config.get("bot_prefix") or "")
        self.ws_url = derive_ws_url(
            self.api_url,
            str(config.get("ws_url") or ""),
        )
        self.admin_user_id = str(config.get("admin_user_id") or "imAdmin")
        self.platform_id = int(config.get("platform_id") or 7)
        self.share_session_in_group = bool(
            config.get("share_session_in_group", False),
        )
        self.require_mention = bool(config.get("require_mention", False))

        self._client = OpenIMClient(
            api_url=self.api_url,
            secret=self.app_secret,
            admin_user_id=self.admin_user_id,
            platform_id=self.platform_id,
        )
        self._ws_runner: Optional[OpenIMWSRunner] = None
        self._loop: Optional[asyncio.AbstractEventLoop] = None
        self._tasks: set[asyncio.Task[Any]] = set()
        self._stopping = False

    def _token_provider(self) -> str:
        loop = self._loop
        if loop is None or not loop.is_running():
            raise RuntimeError("openim event loop is not available for token")
        fut = asyncio.run_coroutine_threadsafe(
            self._client.get_user_token(self.app_id, force=True),
            loop,
        )
        return fut.result(timeout=DEFAULT_TOKEN_TIMEOUT_S)

    def _on_ws_message(self, body: Dict[str, Any]) -> None:
        if self._stopping or self._loop is None or not self._loop.is_running():
            return

        def _spawn() -> None:
            if self._stopping:
                return
            task = asyncio.create_task(self.on_message(body))
            self._tasks.add(task)
            task.add_done_callback(self._tasks.discard)

        self._loop.call_soon_threadsafe(_spawn)

    async def start(self) -> None:
        if not self.api_url or not self.app_id or not self.app_secret:
            raise OpenIMDeliveryError(
                "OPENIM_CONFIG_INCOMPLETE",
                side_effect_possible=False,
            )
        if not openim_sdk_available():
            raise OpenIMDeliveryError(
                "OPENIM_SDK_MISSING",
                side_effect_possible=False,
            )
        if not self.ws_url:
            raise OpenIMDeliveryError(
                "OPENIM_WS_URL_EMPTY",
                side_effect_possible=False,
            )

        self._stopping = False
        self._loop = asyncio.get_running_loop()
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.media_dir.mkdir(parents=True, exist_ok=True)

        await self._client.start()
        # Pre-warm token to fail fast on invalid credentials.
        await self._client.get_user_token(self.app_id)

        self._ws_runner = OpenIMWSRunner(
            ws_url=self.ws_url,
            api_url=self.api_url,
            data_dir=self.data_dir,
            robot_user_id=self.app_id,
            platform_id=self.platform_id,
            on_message=self._on_ws_message,
            token_provider=self._token_provider,
        )
        self._ws_runner.start_background(user_id=self.app_id)

        connected = await asyncio.to_thread(
            self._ws_runner.wait_connected,
            WS_START_CONNECT_TIMEOUT_S,
        )
        if not connected:
            err = self._ws_runner.last_error or "timeout waiting for WS connect"
            await self.stop()
            raise OpenIMDeliveryError(
                f"OPENIM_WS_CONNECT_FAILED:{err}",
                side_effect_possible=False,
                retryable=True,
            )
        await self.on_state("connected")

    async def stop(self) -> None:
        self._stopping = True
        for task in list(self._tasks):
            task.cancel()
        if self._tasks:
            await asyncio.gather(*self._tasks, return_exceptions=True)
            self._tasks.clear()
        if self._ws_runner is not None:
            runner = self._ws_runner
            self._ws_runner = None
            await asyncio.to_thread(runner.stop)
        await self._client.close()

    def _require_runner(self) -> OpenIMWSRunner:
        runner = self._ws_runner
        if runner is None or not runner.is_connected:
            raise OpenIMDeliveryError(
                "NOT_CONNECTED",
                side_effect_possible=False,
                retryable=True,
            )
        return runner

    @staticmethod
    def resolve_session_type(
        session_type: int | None,
        *,
        group_id: str,
    ) -> int:
        if group_id:
            if session_type in (2, 3):
                return int(session_type)
            return SESSION_TYPE_SUPER_GROUP
        return SESSION_TYPE_DM

    async def send_text(
        self,
        *,
        recv_id: str,
        group_id: str,
        session_type: int,
        text: str,
    ) -> None:
        body = f"{self.bot_prefix}{text}" if self.bot_prefix else text
        runner = self._require_runner()
        ok = await asyncio.to_thread(
            runner.send_text_sync,
            recv_id,
            body,
            group_id=group_id,
            session_type=session_type,
        )
        if not ok:
            raise OpenIMDeliveryError(
                "PLATFORM_SEND_FAILED",
                side_effect_possible=True,
                retryable=True,
            )

    async def send_custom(
        self,
        *,
        recv_id: str,
        group_id: str,
        session_type: int,
        custom_type: int,
        data: Dict[str, Any],
        description: str,
    ) -> None:
        runner = self._require_runner()
        payload = {"customType": custom_type, "data": data}
        data_str = json.dumps(payload, ensure_ascii=False)
        ok = await asyncio.to_thread(
            runner.send_custom_sync,
            recv_id,
            data_str,
            description=description,
            extension="",
            group_id=group_id,
            session_type=session_type,
        )
        if not ok:
            raise OpenIMDeliveryError(
                "PLATFORM_SEND_FAILED",
                side_effect_possible=True,
                retryable=True,
            )

    async def send_approval_card(
        self,
        *,
        recv_id: str,
        group_id: str,
        session_type: int,
        approval: Dict[str, Any],
        summary: str,
    ) -> None:
        """Send Tool Guard approval card (customType=920) aligned with DrClawApp."""
        data = {
            "requestId": str(approval.get("request_id") or ""),
            "toolName": str(approval.get("tool_name") or "tool"),
            "toolSource": "",
            "severity": str(approval.get("severity") or "medium"),
            "findingsCount": 0,
            "summary": summary,
            "toolParams": {},
            "createdAt": time.time(),
            "timeoutSeconds": 300.0,
            "isGeneralized": False,
            "exactTarget": "",
            "similarTarget": "",
            "status": "pending",
        }
        await self.send_custom(
            recv_id=recv_id,
            group_id=group_id,
            session_type=session_type,
            custom_type=CUSTOM_TYPE_TOOL_GUARD_APPROVAL,
            data=data,
            description="tool_guard_approval",
        )

    async def send_runtime_card(
        self,
        *,
        recv_id: str,
        group_id: str,
        session_type: int,
        kind: str,
        text: str,
        tool_name: str = "tool",
    ) -> None:
        """Send thinking/tool_call/tool_result card (customType=921/922/923)."""
        if kind == "thinking":
            custom_type = CUSTOM_TYPE_THINKING
            data: Dict[str, Any] = {"kind": "thinking", "text": text}
        elif kind == "tool_call":
            custom_type = CUSTOM_TYPE_TOOL_CALL
            data = {"kind": "tool_call", "toolName": tool_name, "body": text}
        else:
            custom_type = CUSTOM_TYPE_TOOL_RESULT
            data = {"kind": "tool_result", "toolName": tool_name, "body": text}
        await self.send_custom(
            recv_id=recv_id,
            group_id=group_id,
            session_type=session_type,
            custom_type=custom_type,
            data=data,
            description=kind,
        )

    async def send_media_part(
        self,
        *,
        recv_id: str,
        group_id: str,
        session_type: int,
        part: Dict[str, Any],
    ) -> None:
        runner = self._require_runner()
        ptype = part.get("type")
        duration = DEFAULT_MEDIA_DURATION_S

        if ptype == "image":
            url = str(part.get("image_url") or "").strip()
            if not url:
                return
            local = file_url_to_local_path(url) or ""
            if local and Path(local).is_file():
                ok = await asyncio.to_thread(
                    runner.send_image_sync,
                    recv_id,
                    local,
                    group_id=group_id,
                    session_type=session_type,
                )
            else:
                ok = await asyncio.to_thread(
                    runner.send_image_by_url_sync,
                    recv_id,
                    url,
                    group_id=group_id,
                    session_type=session_type,
                )
            if not ok:
                raise OpenIMDeliveryError(
                    "PLATFORM_SEND_FAILED",
                    side_effect_possible=True,
                    retryable=True,
                )
            return

        if ptype == "file":
            url = str(part.get("file_url") or "").strip()
            name = str(part.get("filename") or "file")
            if not url:
                return
            local = file_url_to_local_path(url) or ""
            if local and Path(local).is_file():
                ok = await asyncio.to_thread(
                    runner.send_file_sync,
                    recv_id,
                    local,
                    file_name=name,
                    group_id=group_id,
                    session_type=session_type,
                )
            else:
                ok = await asyncio.to_thread(
                    runner.send_file_by_url_sync,
                    recv_id,
                    url,
                    file_name=name,
                    group_id=group_id,
                    session_type=session_type,
                )
            if not ok:
                raise OpenIMDeliveryError(
                    "PLATFORM_SEND_FAILED",
                    side_effect_possible=True,
                    retryable=True,
                )
            return

        if ptype == "audio":
            url = str(part.get("data") or "").strip()
            if not url:
                return
            sound_type = str(part.get("format") or "")
            local = file_url_to_local_path(url) or ""
            if local and Path(local).is_file():
                ok = await asyncio.to_thread(
                    runner.send_sound_sync,
                    recv_id,
                    local,
                    duration=duration,
                    sound_type=sound_type,
                    group_id=group_id,
                    session_type=session_type,
                )
            else:
                ok = await asyncio.to_thread(
                    runner.send_sound_by_url_sync,
                    recv_id,
                    url,
                    duration=duration,
                    sound_type=sound_type,
                    group_id=group_id,
                    session_type=session_type,
                )
            if not ok:
                raise OpenIMDeliveryError(
                    "PLATFORM_SEND_FAILED",
                    side_effect_possible=True,
                    retryable=True,
                )
            return

        if ptype == "video":
            url = str(part.get("video_url") or "").strip()
            if not url:
                return
            local = file_url_to_local_path(url) or ""
            if local and Path(local).is_file():
                ok = await asyncio.to_thread(
                    runner.send_video_sync,
                    recv_id,
                    local,
                    duration=duration,
                    snapshot_path="",
                    group_id=group_id,
                    session_type=session_type,
                )
            else:
                ok = await asyncio.to_thread(
                    runner.send_video_by_url_sync,
                    recv_id,
                    url,
                    duration=duration,
                    snapshot_url="",
                    group_id=group_id,
                    session_type=session_type,
                )
            if not ok:
                raise OpenIMDeliveryError(
                    "PLATFORM_SEND_FAILED",
                    side_effect_possible=True,
                    retryable=True,
                )
            return
