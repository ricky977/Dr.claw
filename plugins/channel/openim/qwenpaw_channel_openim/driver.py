# -*- coding: utf-8 -*-
"""OpenIM generic Driver for QwenPaw 2.3.0 channel_protocol.

Preserves Dr.ClawApp OpenIM contracts:
- Outbound WS receive & send (no REST fallback)
- Inbound contentType 101-106 + custom 110 (current_patient / ward_round_voice)
- Outbound custom 110 cards: 920 (toolGuardApproval), 921/922/923 (tool/thinking)
- Group chat require_mention, share_session_in_group, and sessionType=3 outbound
"""

from __future__ import annotations

import asyncio
import logging
import re
import uuid
from collections import OrderedDict
from pathlib import Path
from typing import Any, Dict, Tuple

from qwenpaw.channel_protocol.models import InboundEvent
from qwenpaw.channel_protocol.response_lifecycle import ResponseResourceRef
from qwenpaw.channel_protocol.response_policy import (
    ResponsePolicy,
    SendFormatPolicy,
)
from qwenpaw.channel_protocol.shared_response_driver import (
    SharedResponseDriver,
)
from qwenpaw.channel_protocol.targets import decode_reply_target

from .constants import (
    CONTENT_TYPE_FILE,
    CONTENT_TYPE_SOUND,
    CONTENT_TYPE_VIDEO,
    PROCESSED_MSG_IDS_MAX,
    SESSION_TYPE_DM,
    SESSION_TYPE_SUPER_GROUP,
)
from .parsers import (
    build_inbound_content_parts,
    detect_bot_mentioned,
    is_group_session,
    localize_inbound_parts,
    parse_sound_meta,
    parse_video_meta,
    should_handle_inbound,
)
from .platform import OpenIMDeliveryError, OpenIMPlatform

logger = logging.getLogger(__name__)

_TOOL_LABEL_RE = re.compile(r"(?:🔧|✅|🛠️?|Tool|Calling)\s*`?([A-Za-z0-9_.:-]+)`?")


class OpenIMDriver(SharedResponseDriver):
    """Own one OpenIM outbound WS connection and durable reply routes."""

    def __init__(self) -> None:
        super().__init__(
            "openim",
            "openim.shared.responses",
            OpenIMDeliveryError,
        )
        self._processed_msg_ids: OrderedDict[str, None] = OrderedDict()

    def _resolve_data_dir(self) -> Path:
        workspace = self._config.get("workspace_dir")
        if workspace:
            return Path(str(workspace)).expanduser() / "openim_ws"
        from qwenpaw.constant import WORKING_DIR

        return Path(WORKING_DIR) / "openim_ws"

    async def start(self, config: Dict[str, Any]) -> None:
        self._config = dict(config)
        self._stopping = False
        await self._restore_responses()
        for snapshot in self._routes.pending_cleanups():
            async with self._lock(snapshot.response_handle):
                await self._cleanup(snapshot)
        self._platform = OpenIMPlatform(
            self._config,
            data_dir=self._resolve_data_dir(),
            on_message=self._on_inbound_message,
            on_state=self._state_changed,
        )
        await self._state_changed("connecting")
        try:
            await self._platform.start()
        except BaseException:
            await self._state_changed("failed")
            raise

    async def _state_changed(self, state: str) -> None:
        self._connected = state == "connected"
        self._connection_generation += 1
        await self._context.set_platform_state(state)

    def _require_connected(self) -> OpenIMPlatform:
        if not self._connected or self._stopping or self._platform is None:
            raise ValueError("NOT_CONNECTED")
        return self._platform

    async def stop(self) -> None:
        await self._stop_platform()

    def response_policy(self, response_handle: str) -> ResponsePolicy:
        return ResponsePolicy(send_format=SendFormatPolicy(False, False))

    def _remember_msg_id(self, msg_id: str) -> bool:
        if not msg_id:
            return True
        if msg_id in self._processed_msg_ids:
            return False
        self._processed_msg_ids[msg_id] = None
        while len(self._processed_msg_ids) > PROCESSED_MSG_IDS_MAX:
            self._processed_msg_ids.popitem(last=False)
        return True

    def _resolve_session_id(
        self,
        sender_id: str,
        *,
        is_group: bool,
        group_id: str,
    ) -> str:
        if is_group:
            if self._platform and self._platform.share_session_in_group:
                return f"openim:group:{group_id}"
            return f"openim:group:{group_id}:{sender_id}"
        return f"openim:dm:{sender_id}"

    @staticmethod
    def _parse_target(
        to_handle: str,
        meta: Dict[str, Any],
    ) -> Tuple[str, str, int]:
        """Resolve (recv_id, group_id, session_type) from handle and meta."""
        raw_session_type = meta.get("session_type")
        try:
            parsed_st = int(raw_session_type) if raw_session_type is not None else None
        except (TypeError, ValueError):
            parsed_st = None

        if meta.get("is_group") and meta.get("group_id"):
            gid = str(meta["group_id"])
            return "", gid, OpenIMPlatform.resolve_session_type(parsed_st, group_id=gid)

        decoded = decode_reply_target(str(to_handle))
        candidate = str(to_handle or "").strip()
        if decoded is not None:
            session = str(decoded.get("session_id") or "")
            if session.startswith("openim:group:"):
                rest = session[len("openim:group:") :]
                gid = rest.split(":", 1)[0]
                return "", gid, OpenIMPlatform.resolve_session_type(parsed_st, group_id=gid)
            if session.startswith("openim:dm:"):
                uid = session[len("openim:dm:") :]
                return uid, "", SESSION_TYPE_DM
            uid = str(decoded.get("user_id") or "").strip()
            if uid:
                return uid, "", SESSION_TYPE_DM

        if candidate.startswith("openim:group:"):
            rest = candidate[len("openim:group:") :]
            gid = rest.split(":", 1)[0]
            return "", gid, OpenIMPlatform.resolve_session_type(parsed_st, group_id=gid)
        if candidate.startswith("openim:dm:"):
            uid = candidate[len("openim:dm:") :]
            return uid, "", SESSION_TYPE_DM
        if candidate:
            return candidate, "", SESSION_TYPE_DM

        sender_id = str(meta.get("sender_id") or meta.get("user_id") or "").strip()
        if sender_id:
            return sender_id, "", SESSION_TYPE_DM
        return "", "", SESSION_TYPE_DM

    async def _open(self, params: Dict[str, Any], request: Any) -> Dict[str, Any]:
        self._identity(params)
        self._require_connected()
        meta = dict(params.get("meta") or {})
        recv_id, group_id, session_type = self._parse_target(
            str(params.get("to_handle") or ""),
            meta,
        )
        if not recv_id and not group_id:
            raise ValueError("OUTBOUND_TARGET_UNKNOWN")
        handle = "openim:reply:" + uuid.uuid4().hex
        await self._persist_route(
            handle,
            {
                "recv_id": recv_id,
                "group_id": group_id,
                "session_type": str(session_type),
            },
        )
        return {"response_handle": handle}

    async def _on_inbound_message(self, body: Dict[str, Any]) -> None:
        platform = self._platform
        if platform is None or self._stopping:
            return
        if not should_handle_inbound(body, app_id=platform.app_id):
            return
        msg_id = str(
            body.get("serverMsgID")
            or body.get("clientMsgID")
            or uuid.uuid4().hex,
        )
        if not self._remember_msg_id(msg_id):
            logger.debug("openim skip duplicate msg_id=%s", msg_id)
            return

        send_id = str(body.get("sendID") or "")
        try:
            content_type = int(body.get("contentType") or 0)
            session_type = int(body.get("sessionType") or SESSION_TYPE_DM)
        except (TypeError, ValueError):
            return

        group_id = str(body.get("groupID") or body.get("group_id") or "")
        is_group = is_group_session(session_type)
        bot_mentioned = detect_bot_mentioned(body, app_id=platform.app_id)
        if is_group and platform.require_mention and not bot_mentioned:
            logger.debug(
                "openim skip group message without mention group=%s",
                group_id,
            )
            return

        meta: Dict[str, Any] = {
            "recv_id": str(body.get("recvID") or platform.app_id),
            "session_type": session_type,
            "content_type": content_type,
            "server_msg_id": body.get("serverMsgID"),
            "client_msg_id": body.get("clientMsgID"),
            "sender_nickname": body.get("senderNickname"),
            "sender_id": send_id,
            "user_id": send_id,
            "is_group": is_group,
            "group_id": group_id if is_group else "",
            "bot_mentioned": bot_mentioned,
        }
        video_type = ""
        if content_type == CONTENT_TYPE_SOUND:
            _, duration, _ = parse_sound_meta(body.get("content"))
            if duration > 0:
                meta["duration"] = duration
        elif content_type == CONTENT_TYPE_VIDEO:
            _, duration, snapshot, video_type = parse_video_meta(
                body.get("content"),
            )
            if duration > 0:
                meta["duration"] = duration
            if snapshot:
                meta["snapshot_url"] = snapshot

        _, parts = build_inbound_content_parts(
            content_type,
            body.get("content"),
            app_id=platform.app_id,
        )
        if not parts:
            return
        if content_type in (
            CONTENT_TYPE_SOUND,
            CONTENT_TYPE_VIDEO,
            CONTENT_TYPE_FILE,
        ):
            parts = await asyncio.to_thread(
                localize_inbound_parts,
                content_type,
                parts,
                media_dir=platform.media_dir,
                msg_id=msg_id,
                video_type=video_type,
            )

        session_id = self._resolve_session_id(
            send_id,
            is_group=is_group,
            group_id=group_id,
        )
        meta["session_id"] = session_id
        meta["debounce_key"] = session_id

        handle = "openim:reply:" + msg_id
        route_session_type = OpenIMPlatform.resolve_session_type(
            session_type,
            group_id=group_id if is_group else "",
        )
        await self._persist_route(
            handle,
            {
                "recv_id": "" if is_group else send_id,
                "group_id": group_id if is_group else "",
                "session_type": str(route_session_type),
            },
        )

        event = InboundEvent(
            **self._context.identity.to_mapping(),
            event_id=msg_id,
            event_kind="message",
            conversation={
                "id": group_id if is_group else send_id,
                "type": "group" if is_group else "dm",
                "thread_id": None,
            },
            sender_id=send_id,
            acl_sender_id=send_id,
            sender_name=str(body.get("senderNickname") or ""),
            content_parts=tuple(parts),
            metadata=meta,
            response_handle=handle,
        )
        await self._admit_event(event, True)

    @staticmethod
    def _classify_rendered_card(text: str) -> Tuple[str, str]:
        """Classify host-rendered tool call/output text for custom 921/922 cards."""
        lower = text.lstrip()
        match = _TOOL_LABEL_RE.search(lower[:160])
        tool_name = match.group(1) if match else "tool"
        if "✅" in lower[:8] or "result" in lower[:40].lower() or "output" in lower[:40].lower():
            return "tool_result", tool_name
        return "tool_call", tool_name

    async def _perform_send(self, params: Any) -> ResponseResourceRef:
        platform = self._require_connected()
        if params.operation.value != "message.create":
            raise OpenIMDeliveryError(
                "OPERATION_UNSUPPORTED",
                side_effect_possible=False,
            )
        attrs = self._route_attrs(params.to_handle)
        recv_id = str(attrs.get("recv_id") or "")
        group_id = str(attrs.get("group_id") or "")
        try:
            session_type = int(
                attrs.get("session_type")
                or (SESSION_TYPE_SUPER_GROUP if group_id else SESSION_TYPE_DM),
            )
        except (TypeError, ValueError):
            session_type = (
                SESSION_TYPE_SUPER_GROUP if group_id else SESSION_TYPE_DM
            )

        # 1. Tool Guard approval card (customType=920)
        if params.approval is not None:
            summary_parts = [
                str(p.get("text") or "")
                for p in params.content_parts
                if p.get("type") == "text" and p.get("text")
            ]
            await platform.send_approval_card(
                recv_id=recv_id,
                group_id=group_id,
                session_type=session_type,
                approval=params.approval.to_mapping(),
                summary="\n".join(summary_parts).strip(),
            )
            return ResponseResourceRef.create(
                "openim.delivery",
                params.delivery_id,
                {"kind": "approval_card"},
            )

        # 2. Separate semantic reasoning/rendered cards from normal text/media
        message_texts: list[str] = []
        reasoning_texts: list[str] = []
        rendered_texts: list[str] = []
        media_parts: list[Dict[str, Any]] = []

        for part in params.content_parts:
            ptype = part.get("type")
            role = part.get("role")
            if ptype in {"text", "refusal"}:
                txt = str(part.get("text") or part.get("refusal") or "")
                if not txt:
                    continue
                if role == "reasoning":
                    reasoning_texts.append(txt)
                elif role == "rendered":
                    rendered_texts.append(txt)
                else:
                    message_texts.append(txt)
            elif ptype in {"image", "file", "audio", "video"}:
                media_parts.append(part)

        for rtxt in reasoning_texts:
            await platform.send_runtime_card(
                recv_id=recv_id,
                group_id=group_id,
                session_type=session_type,
                kind="thinking",
                text=rtxt.strip(),
            )

        for ttxt in rendered_texts:
            kind, tool_name = self._classify_rendered_card(ttxt)
            await platform.send_runtime_card(
                recv_id=recv_id,
                group_id=group_id,
                session_type=session_type,
                kind=kind,
                text=ttxt.strip(),
                tool_name=tool_name,
            )

        body = "\n".join(message_texts).strip()
        if body:
            await platform.send_text(
                recv_id=recv_id,
                group_id=group_id,
                session_type=session_type,
                text=body,
            )

        for media in media_parts:
            await platform.send_media_part(
                recv_id=recv_id,
                group_id=group_id,
                session_type=session_type,
                part=media,
            )

        return ResponseResourceRef.create(
            "openim.delivery",
            params.delivery_id,
            {"kind": "message"},
        )
