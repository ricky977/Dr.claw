# -*- coding: utf-8 -*-
"""OpenIM 2.3.0 插件单元测试：101-106 / 110 患者消息 / 920-923 卡片 / 群聊 sessionType=3。"""
from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from typing import Any, Dict, List

_PLUGIN_ROOT = (
    Path(__file__).resolve().parents[3] / "plugins" / "channel" / "openim"
)
if str(_PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(_PLUGIN_ROOT))

from qwenpaw_channel_openim.constants import (  # noqa: E402
    CONTENT_TYPE_AT_TEXT,
    CONTENT_TYPE_CUSTOM,
    CONTENT_TYPE_FILE,
    CONTENT_TYPE_PICTURE,
    CONTENT_TYPE_SOUND,
    CONTENT_TYPE_TEXT,
    CONTENT_TYPE_VIDEO,
    CUSTOM_TYPE_THINKING,
    CUSTOM_TYPE_TOOL_CALL,
    CUSTOM_TYPE_TOOL_GUARD_APPROVAL,
    CUSTOM_TYPE_TOOL_RESULT,
    SESSION_TYPE_DM,
    SESSION_TYPE_SUPER_GROUP,
)
from qwenpaw_channel_openim.parsers import (  # noqa: E402
    build_inbound_content_parts,
    detect_bot_mentioned,
    parse_patient_context_custom,
    should_handle_inbound,
)
from qwenpaw_channel_openim.platform import OpenIMPlatform  # noqa: E402


class _FakeRunner:
    def __init__(self) -> None:
        self.is_connected = True
        self.sent_texts: List[Dict[str, Any]] = []
        self.sent_customs: List[Dict[str, Any]] = []
        self.sent_images: List[Dict[str, Any]] = []
        self.sent_files: List[Dict[str, Any]] = []

    def send_text_sync(
        self,
        recv_id: str,
        text: str,
        *,
        group_id: str = "",
        session_type: int = 1,
    ) -> bool:
        self.sent_texts.append(
            {
                "recv_id": recv_id,
                "text": text,
                "group_id": group_id,
                "session_type": session_type,
            },
        )
        return True

    def send_custom_sync(
        self,
        recv_id: str,
        data: str,
        *,
        description: str = "",
        extension: str = "",
        group_id: str = "",
        session_type: int = 1,
    ) -> bool:
        self.sent_customs.append(
            {
                "recv_id": recv_id,
                "payload": json.loads(data),
                "description": description,
                "group_id": group_id,
                "session_type": session_type,
            },
        )
        return True

    def send_image_by_url_sync(
        self,
        recv_id: str,
        url: str,
        *,
        group_id: str = "",
        session_type: int = 1,
    ) -> bool:
        self.sent_images.append(
            {
                "recv_id": recv_id,
                "url": url,
                "group_id": group_id,
                "session_type": session_type,
            },
        )
        return True

    def send_file_by_url_sync(
        self,
        recv_id: str,
        url: str,
        *,
        file_name: str = "file",
        group_id: str = "",
        session_type: int = 1,
    ) -> bool:
        self.sent_files.append(
            {
                "recv_id": recv_id,
                "url": url,
                "file_name": file_name,
                "group_id": group_id,
                "session_type": session_type,
            },
        )
        return True


class TestOpenIMInboundParsers(unittest.TestCase):
    def test_inbound_101_text_and_self_loop_guard(self) -> None:
        dm = {
            "sendID": "doc_1",
            "recvID": "bot_1",
            "sessionType": SESSION_TYPE_DM,
            "contentType": CONTENT_TYPE_TEXT,
            "content": json.dumps({"content": "请总结血常规"}),
        }
        self.assertTrue(should_handle_inbound(dm, app_id="bot_1"))
        text, parts = build_inbound_content_parts(
            CONTENT_TYPE_TEXT,
            dm["content"],
            app_id="bot_1",
        )
        self.assertEqual(text, "请总结血常规")
        self.assertEqual(parts, [{"type": "text", "text": "请总结血常规"}])

        self_loop = dict(dm, sendID="bot_1")
        self.assertFalse(should_handle_inbound(self_loop, app_id="bot_1"))

    def test_inbound_102_to_106_media_and_at_text(self) -> None:
        pic = {"sourcePicture": {"url": "https://im/a.png", "width": 100, "height": 80}}
        _, p_parts = build_inbound_content_parts(CONTENT_TYPE_PICTURE, pic)
        self.assertEqual(p_parts, [{"type": "image", "image_url": "https://im/a.png"}])

        snd = {"sourceUrl": "https://im/v.m4a", "duration": 12, "soundType": "audio"}
        _, s_parts = build_inbound_content_parts(CONTENT_TYPE_SOUND, snd)
        self.assertEqual(
            s_parts,
            [{"type": "audio", "data": "https://im/v.m4a", "format": "m4a"}],
        )

        vid = {"videoUrl": "https://im/v.mp4", "duration": 8, "videoType": "mp4"}
        _, v_parts = build_inbound_content_parts(CONTENT_TYPE_VIDEO, vid)
        self.assertEqual(v_parts, [{"type": "video", "video_url": "https://im/v.mp4"}])

        fil = {"sourceUrl": "https://im/r.pdf", "fileName": "病历.pdf", "fileSize": 1024}
        _, f_parts = build_inbound_content_parts(CONTENT_TYPE_FILE, fil)
        self.assertEqual(
            f_parts,
            [{"type": "file", "file_url": "https://im/r.pdf", "filename": "病历.pdf"}],
        )

        at_body = {
            "sendID": "doc_2",
            "groupID": "grp_1",
            "sessionType": SESSION_TYPE_SUPER_GROUP,
            "contentType": CONTENT_TYPE_AT_TEXT,
            "content": {
                "text": "@DrClaw 帮我查3床检验",
                "atUserList": ["bot_1"],
                "atUsersInfo": [{"atUserID": "bot_1", "groupNickname": "DrClaw"}],
            },
        }
        self.assertTrue(should_handle_inbound(at_body, app_id="bot_1"))
        self.assertTrue(detect_bot_mentioned(at_body, app_id="bot_1"))
        text, a_parts = build_inbound_content_parts(
            CONTENT_TYPE_AT_TEXT,
            at_body["content"],
            app_id="bot_1",
        )
        self.assertEqual(text, "帮我查3床检验")
        self.assertEqual(a_parts, [{"type": "text", "text": "帮我查3床检验"}])

    def test_inbound_110_patient_and_ward_round_custom(self) -> None:
        patient_payload = {
            "data": json.dumps(
                {
                    "customType": "current_patient",
                    "data": {"patientId": "P001", "textFallback": "当前患者：张三（住院号1001）"},
                },
            ),
        }
        ctype, fallback = parse_patient_context_custom(patient_payload)
        self.assertEqual(ctype, "current_patient")
        self.assertIn("张三", fallback)

        ward_body = {
            "sendID": "doc_1",
            "recvID": "bot_1",
            "sessionType": SESSION_TYPE_DM,
            "contentType": CONTENT_TYPE_CUSTOM,
            "content": {
                "data": json.dumps(
                    {
                        "customType": "ward_round_voice",
                        "data": {"textFallback": "查房录音：体温正常，继续观察"},
                    },
                ),
            },
        }
        self.assertTrue(should_handle_inbound(ward_body, app_id="bot_1"))
        text, parts = build_inbound_content_parts(
            CONTENT_TYPE_CUSTOM,
            ward_body["content"],
        )
        self.assertEqual(text, "查房录音：体温正常，继续观察")
        self.assertEqual(parts, [{"type": "text", "text": "查房录音：体温正常，继续观察"}])

        unrelated = {
            "sendID": "doc_1",
            "recvID": "bot_1",
            "sessionType": SESSION_TYPE_DM,
            "contentType": CONTENT_TYPE_CUSTOM,
            "content": {"data": json.dumps({"customType": 902, "data": {}})},
        }
        self.assertFalse(should_handle_inbound(unrelated, app_id="bot_1"))


class TestOpenIMPlatformOutbound(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()

        async def _noop(*_args: Any, **_kwargs: Any) -> None:
            return None

        self.platform = OpenIMPlatform(
            {
                "api_url": "http://127.0.0.1:10002",
                "app_id": "bot_1",
                "app_secret": "openIM123",
                "bot_prefix": "[AI] ",
            },
            data_dir=Path(self._tmp.name),
            on_message=_noop,
            on_state=_noop,
        )
        self.fake = _FakeRunner()
        self.platform._ws_runner = self.fake  # type: ignore[assignment]

    async def asyncTearDown(self) -> None:
        self._tmp.cleanup()

    async def test_group_session_type_defaults_to_super_group_3(self) -> None:
        st = OpenIMPlatform.resolve_session_type(None, group_id="grp_1")
        self.assertEqual(st, SESSION_TYPE_SUPER_GROUP)
        await self.platform.send_text(
            recv_id="",
            group_id="grp_1",
            session_type=st,
            text="查房记录已生成",
        )
        self.assertEqual(len(self.fake.sent_texts), 1)
        self.assertEqual(self.fake.sent_texts[0]["group_id"], "grp_1")
        self.assertEqual(self.fake.sent_texts[0]["session_type"], 3)
        self.assertEqual(self.fake.sent_texts[0]["text"], "[AI] 查房记录已生成")

    async def test_approval_and_runtime_cards_920_to_923(self) -> None:
        await self.platform.send_approval_card(
            recv_id="doc_1",
            group_id="",
            session_type=SESSION_TYPE_DM,
            approval={
                "request_id": "req-001",
                "tool_name": "save_medical_document",
                "severity": "high",
            },
            summary="写入查房记录需确认",
        )
        await self.platform.send_runtime_card(
            recv_id="doc_1",
            group_id="",
            session_type=SESSION_TYPE_DM,
            kind="tool_call",
            text='{"patientId":"P001"}',
            tool_name="list_patients",
        )
        await self.platform.send_runtime_card(
            recv_id="doc_1",
            group_id="",
            session_type=SESSION_TYPE_DM,
            kind="tool_result",
            text="ok",
            tool_name="list_patients",
        )
        await self.platform.send_runtime_card(
            recv_id="doc_1",
            group_id="",
            session_type=SESSION_TYPE_DM,
            kind="thinking",
            text="先核对检验单",
        )

        custom_types = [c["payload"]["customType"] for c in self.fake.sent_customs]
        self.assertEqual(
            custom_types,
            [
                CUSTOM_TYPE_TOOL_GUARD_APPROVAL,
                CUSTOM_TYPE_TOOL_CALL,
                CUSTOM_TYPE_TOOL_RESULT,
                CUSTOM_TYPE_THINKING,
            ],
        )
        self.assertEqual(
            self.fake.sent_customs[0]["payload"]["data"]["requestId"],
            "req-001",
        )

    async def test_send_media_image_and_file(self) -> None:
        await self.platform.send_media_part(
            recv_id="doc_1",
            group_id="",
            session_type=SESSION_TYPE_DM,
            part={"type": "image", "image_url": "https://cdn/x.png"},
        )
        await self.platform.send_media_part(
            recv_id="",
            group_id="grp_1",
            session_type=SESSION_TYPE_SUPER_GROUP,
            part={"type": "file", "file_url": "https://cdn/a.pdf", "filename": "a.pdf"},
        )
        self.assertEqual(len(self.fake.sent_images), 1)
        self.assertEqual(len(self.fake.sent_files), 1)
        self.assertEqual(self.fake.sent_files[0]["session_type"], 3)


if __name__ == "__main__":
    unittest.main()
