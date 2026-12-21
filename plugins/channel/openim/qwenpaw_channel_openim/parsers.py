# -*- coding: utf-8 -*-
"""OpenIM inbound/outbound message parsing and media localization helpers."""

from __future__ import annotations

import json
import logging
import mimetypes
import os
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import quote, urlparse, urlsplit, urlunsplit
from uuid import uuid4

from .constants import (
    AT_ALL_TAG,
    CONTENT_TYPE_AT_TEXT,
    CONTENT_TYPE_CUSTOM,
    CONTENT_TYPE_FILE,
    CONTENT_TYPE_PICTURE,
    CONTENT_TYPE_SOUND,
    CONTENT_TYPE_TEXT,
    CONTENT_TYPE_VIDEO,
    INBOUND_CONTENT_TYPES,
    INBOUND_SESSION_TYPES,
    PATIENT_CONTEXT_CUSTOM_TYPES,
    SESSION_TYPE_DM,
    SESSION_TYPE_GROUP,
    SESSION_TYPE_SUPER_GROUP,
)

logger = logging.getLogger(__name__)


def encode_url_for_retrieve(url: str) -> str:
    """Percent-encode URL path so non-ASCII filenames work with urlretrieve."""
    parts = urlsplit(url)
    if not parts.scheme or not parts.netloc:
        return url
    encoded_path = quote(parts.path, safe="/:@")
    return urlunsplit(
        (
            parts.scheme,
            parts.netloc,
            encoded_path,
            parts.query,
            parts.fragment,
        ),
    )


def file_url_to_local_path(url: str) -> Optional[str]:
    """Convert a local filesystem path or file:// URI into a local path."""
    raw = (url or "").strip()
    if not raw:
        return None
    if raw.startswith("file://"):
        parsed = urlparse(raw)
        path = urllib.request.url2pathname(parsed.path)
        return path or None
    if "://" not in raw:
        return raw
    return None


def _as_content_dict(content: Any) -> Dict[str, Any]:
    if content is None:
        return {}
    if isinstance(content, dict):
        return content
    if isinstance(content, str):
        raw = content.strip()
        if raw.startswith("{") and raw.endswith("}"):
            try:
                obj = json.loads(raw)
            except json.JSONDecodeError:
                return {}
            if isinstance(obj, dict):
                return obj
        return {}
    return {}


def parse_text_content(content: Any) -> str:
    """Extract plain text from OpenIM content field."""
    if content is None:
        return ""
    if isinstance(content, dict):
        text = content.get("content")
        return str(text) if text is not None else ""
    if isinstance(content, str):
        raw = content.strip()
        if not raw:
            return ""
        if raw.startswith("{") and raw.endswith("}"):
            try:
                obj = json.loads(raw)
            except json.JSONDecodeError:
                return content
            if isinstance(obj, dict) and "content" in obj:
                return str(obj.get("content") or "")
        return content
    return str(content)


def _parse_custom_payload(content: Any) -> Dict[str, Any]:
    """Parse OpenIM custom message content into App payload dict."""
    obj = _as_content_dict(content)
    raw = obj.get("data")
    if raw is None and "customType" in obj:
        return obj
    if isinstance(raw, dict):
        return raw
    if isinstance(raw, str):
        text = raw.strip()
        if not text:
            return {}
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            return {}
        return parsed if isinstance(parsed, dict) else {}
    return {}


def parse_patient_context_custom(content: Any) -> Tuple[str, str]:
    """Parse patient/ward-round custom 110 payload -> (customType, textFallback)."""
    payload = _parse_custom_payload(content)
    if not payload:
        return "", ""
    custom_type = str(payload.get("customType") or "").strip()
    if custom_type not in PATIENT_CONTEXT_CUSTOM_TYPES:
        return "", ""
    data = payload.get("data")
    if not isinstance(data, dict):
        data = {}
    fallback = str(data.get("textFallback") or "").strip()
    return custom_type, fallback


def parse_picture_meta(content: Any) -> Tuple[str, int, int]:
    """Parse picture URL, width, height."""
    obj = _as_content_dict(content)
    for key in (
        "sourcePicture",
        "source_picture",
        "bigPicture",
        "big_picture",
        "snapshotPicture",
        "snapshot_picture",
    ):
        pic = obj.get(key) or {}
        if not isinstance(pic, dict):
            continue
        url = str(pic.get("url") or "").strip()
        if url:
            return (
                url,
                int(pic.get("width") or 0),
                int(pic.get("height") or 0),
            )
    return "", 0, 0


def parse_file_meta(content: Any) -> Tuple[str, str, int, str]:
    """Parse file URL, filename, size, file_type."""
    obj = _as_content_dict(content)
    url = str(obj.get("sourceUrl") or obj.get("source_url") or "").strip()
    name = str(obj.get("fileName") or obj.get("file_name") or "file").strip()
    size = int(obj.get("fileSize") or obj.get("file_size") or 0)
    file_type = str(obj.get("fileType") or obj.get("file_type") or "").strip()
    return url, name or "file", size, file_type


def parse_sound_meta(content: Any) -> Tuple[str, int, str]:
    """Parse sound URL, duration, sound_type."""
    obj = _as_content_dict(content)
    url = str(obj.get("sourceUrl") or obj.get("source_url") or "").strip()
    duration = int(obj.get("duration") or 0)
    sound_type = str(
        obj.get("soundType") or obj.get("sound_type") or "",
    ).strip()
    return url, duration, sound_type


def parse_video_meta(content: Any) -> Tuple[str, int, str, str]:
    """Parse video URL, duration, snapshot_url, video_type."""
    obj = _as_content_dict(content)
    url = str(obj.get("videoUrl") or obj.get("video_url") or "").strip()
    duration = int(obj.get("duration") or 0)
    snapshot = str(
        obj.get("snapshotUrl") or obj.get("snapshot_url") or "",
    ).strip()
    video_type = str(
        obj.get("videoType") or obj.get("video_type") or "",
    ).strip()
    return url, duration, snapshot, video_type


def parse_at_text_content(content: Any) -> str:
    """Parse @text message content."""
    obj = _as_content_dict(content)
    if obj:
        text = obj.get("text")
        if text is not None:
            return str(text)
        if "content" in obj:
            return str(obj.get("content") or "")
    if isinstance(content, str):
        return content
    return ""


def _at_user_ids_from_content(content: Any) -> List[str]:
    obj = _as_content_dict(content)
    raw = obj.get("atUserList") or obj.get("at_user_list") or []
    if not isinstance(raw, list):
        return []
    return [str(v) for v in raw if v is not None and str(v)]


def detect_bot_mentioned(body: Dict[str, Any], *, app_id: str) -> bool:
    """Return True if the message @-mentions the bot or @All."""
    if not app_id:
        return False
    at_list = [
        str(v)
        for v in (
            body.get("atUserIDList") or body.get("at_user_id_list") or []
        )
        if v is not None
    ]
    at_list.extend(_at_user_ids_from_content(body.get("content")))
    normalized = {x for x in at_list if x}
    if app_id in normalized or AT_ALL_TAG in normalized:
        return True
    obj = _as_content_dict(body.get("content"))
    if obj.get("isAtSelf") or obj.get("is_at_self"):
        return True
    return False


def strip_bot_at_text(text: str, content: Any, *, app_id: str) -> str:
    """Strip @bot_nickname placeholder from @text body."""
    if not text:
        return ""
    result = text
    obj = _as_content_dict(content)
    infos = obj.get("atUsersInfo") or obj.get("at_users_info") or []
    if isinstance(infos, list):
        for info in infos:
            if not isinstance(info, dict):
                continue
            uid = str(info.get("atUserID") or info.get("at_user_id") or "")
            nick = str(
                info.get("groupNickname") or info.get("group_nickname") or "",
            ).strip()
            if uid == app_id and nick:
                result = result.replace(f"@{nick}", "")
    return result.strip()


def is_group_session(session_type: int) -> bool:
    return session_type in (SESSION_TYPE_GROUP, SESSION_TYPE_SUPER_GROUP)


def should_handle_inbound(body: Dict[str, Any], *, app_id: str) -> bool:
    """Filter inbound DM/group messages for supported OpenIM content types."""
    if not app_id:
        return False
    send_id = str(body.get("sendID") or "")
    recv_id = str(body.get("recvID") or "")
    group_id = str(body.get("groupID") or body.get("group_id") or "")
    if not send_id or send_id == app_id:
        return False
    try:
        session_type = int(body.get("sessionType") or SESSION_TYPE_DM)
    except (TypeError, ValueError):
        return False
    if session_type not in INBOUND_SESSION_TYPES:
        return False
    if is_group_session(session_type):
        if not group_id:
            return False
    else:
        if recv_id and recv_id != app_id:
            return False
    try:
        content_type = int(body.get("contentType") or 0)
    except (TypeError, ValueError):
        return False
    if content_type not in INBOUND_CONTENT_TYPES:
        return False
    content = body.get("content")
    if content_type in (CONTENT_TYPE_TEXT, CONTENT_TYPE_AT_TEXT):
        text = (
            parse_at_text_content(content)
            if content_type == CONTENT_TYPE_AT_TEXT
            else parse_text_content(content)
        )
        return bool(text.strip()) or content_type == CONTENT_TYPE_AT_TEXT
    if content_type == CONTENT_TYPE_PICTURE:
        return bool(parse_picture_meta(content)[0])
    if content_type == CONTENT_TYPE_FILE:
        return bool(parse_file_meta(content)[0])
    if content_type == CONTENT_TYPE_SOUND:
        return bool(parse_sound_meta(content)[0])
    if content_type == CONTENT_TYPE_VIDEO:
        return bool(parse_video_meta(content)[0])
    if content_type == CONTENT_TYPE_CUSTOM:
        _, fallback = parse_patient_context_custom(content)
        return bool(fallback)
    return False


def build_inbound_content_parts(
    content_type: int,
    content: Any,
    *,
    app_id: str = "",
) -> Tuple[str, List[Dict[str, Any]]]:
    """Build (text, channel_protocol content_parts dicts) from OpenIM payload."""
    if content_type == CONTENT_TYPE_TEXT:
        text = parse_text_content(content)
        return text, [{"type": "text", "text": text}]
    if content_type == CONTENT_TYPE_AT_TEXT:
        text = parse_at_text_content(content)
        if app_id:
            text = strip_bot_at_text(text, content, app_id=app_id)
        if not text.strip():
            text = " "
        return text, [{"type": "text", "text": text}]
    if content_type == CONTENT_TYPE_PICTURE:
        url, _, _ = parse_picture_meta(content)
        return "", [{"type": "image", "image_url": url}]
    if content_type == CONTENT_TYPE_FILE:
        url, name, _, _ = parse_file_meta(content)
        return "", [{"type": "file", "file_url": url, "filename": name}]
    if content_type == CONTENT_TYPE_SOUND:
        url, _, sound_type = parse_sound_meta(content)
        fmt = (sound_type or "").strip().lstrip(".")
        if not fmt or fmt.lower() in ("audio", "sound", "octet-stream"):
            suffix = Path(urlparse(url).path).suffix.lstrip(".")
            fmt = suffix or "m4a"
        return "", [{"type": "audio", "data": url, "format": fmt}]
    if content_type == CONTENT_TYPE_VIDEO:
        url, _, _, _ = parse_video_meta(content)
        return "", [{"type": "video", "video_url": url}]
    if content_type == CONTENT_TYPE_CUSTOM:
        _, fallback = parse_patient_context_custom(content)
        if not fallback:
            return "", []
        return fallback, [{"type": "text", "text": fallback}]
    return "", []


def download_media_to_local(
    url: str,
    *,
    media_dir: Path,
    msg_id: str = "",
    kind: str = "media",
    type_hint: str = "",
    default_ext: str = "bin",
    filename_hint: str = "",
) -> Optional[str]:
    """Download remote OpenIM media URL to local media_dir."""
    raw = (url or "").strip()
    if not raw:
        return None
    if os.path.isfile(raw):
        return raw
    if raw.startswith("file://"):
        local = urllib.request.url2pathname(urlparse(raw).path)
        return local if os.path.isfile(local) else None

    generic_names = {
        "file",
        "file.bin",
        "audio",
        "video",
        "sound",
        "media",
        "bin",
        "octet-stream",
    }
    hint_name = Path(filename_hint or "").name.strip()
    if hint_name and hint_name.lower() not in generic_names:
        filename = hint_name
    else:
        ext = ""
        if type_hint:
            if "/" in type_hint:
                ext = type_hint.rsplit("/", 1)[-1]
            else:
                ext = type_hint.lstrip(".")
        if ext.lower() in generic_names:
            ext = ""
        if not ext:
            path_name = urlparse(raw).path
            guessed = mimetypes.guess_extension(
                mimetypes.guess_type(path_name)[0] or "",
            )
            if guessed:
                ext = guessed.lstrip(".")
            else:
                suffix = Path(path_name).suffix.lstrip(".")
                ext = suffix or default_ext
        if not ext or ext.lower() in generic_names:
            ext = default_ext
        filename = f"{kind}.{ext}"

    safe_id = (
        "".join(c for c in (msg_id or uuid4().hex) if c.isalnum())[:32]
        or uuid4().hex
    )
    media_dir.mkdir(parents=True, exist_ok=True)
    dest = media_dir / f"{safe_id}_{filename}"
    try:
        fetch_url = encode_url_for_retrieve(raw)
        urllib.request.urlretrieve(fetch_url, dest)  # noqa: S310
        if dest.is_file() and dest.stat().st_size > 0:
            return str(dest.resolve())
        logger.warning("openim %s download empty: %s", kind, raw[:120])
        return None
    except Exception:
        logger.exception("openim %s download failed url=%s", kind, raw[:120])
        return None


def localize_inbound_parts(
    content_type: int,
    content_parts: List[Dict[str, Any]],
    *,
    media_dir: Path,
    msg_id: str = "",
    video_type: str = "",
) -> List[Dict[str, Any]]:
    """Download audio/video/file parts to local disk for transcription and tools."""
    out: List[Dict[str, Any]] = []
    for part in content_parts:
        ptype = part.get("type")
        if content_type == CONTENT_TYPE_SOUND and ptype == "audio":
            url = str(part.get("data") or "").strip()
            fmt = str(part.get("format") or "")
            local = (
                download_media_to_local(
                    url,
                    media_dir=media_dir,
                    msg_id=msg_id,
                    kind="audio",
                    type_hint=fmt,
                    default_ext="m4a",
                )
                if url
                else None
            )
            if local:
                out.append(
                    {"type": "audio", "data": local, "format": fmt or "m4a"},
                )
            else:
                out.append(part)
        elif content_type == CONTENT_TYPE_VIDEO and ptype == "video":
            url = str(part.get("video_url") or "").strip()
            local = (
                download_media_to_local(
                    url,
                    media_dir=media_dir,
                    msg_id=msg_id,
                    kind="video",
                    type_hint=video_type,
                    default_ext="mp4",
                )
                if url
                else None
            )
            if local:
                out.append(
                    {
                        "type": "file",
                        "file_url": local,
                        "filename": Path(local).name,
                    },
                )
            else:
                out.append(part)
        elif content_type == CONTENT_TYPE_FILE and ptype == "file":
            url = str(part.get("file_url") or "").strip()
            name = str(part.get("filename") or "file").strip() or "file"
            type_hint = Path(name).suffix.lstrip(".")
            local = (
                download_media_to_local(
                    url,
                    media_dir=media_dir,
                    msg_id=msg_id,
                    kind="file",
                    type_hint=type_hint,
                    default_ext="bin",
                    filename_hint=name,
                )
                if url
                else None
            )
            if local:
                out.append(
                    {
                        "type": "file",
                        "file_url": local,
                        "filename": name if name != "file" else Path(local).name,
                    },
                )
            else:
                out.append(part)
        else:
            out.append(part)
    return out
