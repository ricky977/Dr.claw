# -*- coding: utf-8 -*-
"""OpenIM 凭证单元测试：userID -> App ID；App Secret 加解密往返。"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

_PLUGIN_ROOT = (
    Path(__file__).resolve().parents[3] / "plugins" / "channel" / "openim"
)
if str(_PLUGIN_ROOT) not in sys.path:
    sys.path.insert(0, str(_PLUGIN_ROOT))

from qwenpaw_channel_openim.credentials import (  # noqa: E402
    decode_app_id,
    encode_app_id,
    is_app_id,
    is_app_secret,
    open_app_secret,
    resolve_app_secret,
    resolve_identity,
    seal_app_secret,
    seal_openim_credentials,
    verify_app_secret,
)


class TestOpenIMCredentials(unittest.TestCase):
    def test_userid_to_app_id(self) -> None:
        uid = "6208248507"
        app_id = encode_app_id(uid)
        self.assertEqual(app_id, "cli_00000001720a5abb")
        self.assertEqual(decode_app_id(app_id), uid)

    def test_seal_openim123_with_app_id(self) -> None:
        uid = "6208248507"
        plain = "openIM123"
        app_id, sealed = seal_openim_credentials(uid, plain)
        self.assertEqual(app_id, "cli_00000001720a5abb")
        self.assertTrue(is_app_secret(sealed))
        self.assertNotEqual(sealed, plain)
        self.assertEqual(open_app_secret(sealed, app_id), plain)
        self.assertEqual(open_app_secret(sealed, uid), plain)
        self.assertEqual(resolve_app_secret(app_id, sealed), plain)

    def test_seal_roundtrip_same_for_numeric_or_encoded(self) -> None:
        plain = "openIM123"
        a = seal_app_secret(plain, "6208248507")
        b = seal_app_secret(plain, "cli_00000001720a5abb")
        self.assertEqual(a, b)

    def test_resolve_plaintext_legacy(self) -> None:
        self.assertEqual(
            resolve_app_secret("6208248507", "openIM123"),
            "openIM123",
        )

    def test_verify(self) -> None:
        app_id, sealed = seal_openim_credentials("6208248507", "openIM123")
        self.assertTrue(verify_app_secret(app_id, sealed, "openIM123"))
        self.assertFalse(verify_app_secret(app_id, sealed, "wrong"))

    def test_legacy_string_identity(self) -> None:
        uid, encoded = resolve_identity("drclaw_bot")
        self.assertEqual(uid, "drclaw_bot")
        self.assertTrue(is_app_id(encoded))
        sealed = seal_app_secret("openIM123", "drclaw_bot")
        self.assertEqual(open_app_secret(sealed, encoded), "openIM123")


if __name__ == "__main__":
    unittest.main()
