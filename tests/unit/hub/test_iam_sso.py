"""The browser, private runtime and IAM use different credentials."""

import json
import re
import time
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from qwenpaw.hub import control_app
from qwenpaw.hub.auth import HubAuthService
from qwenpaw.hub.credentials import TenantCredentialVault
from qwenpaw.hub.iam_sso import RELAY_PATH, RUNTIME_SECRET, IamBridge


def test_username_linking(tmp_path):
    db = tmp_path / "hub.db"
    auth = HubAuthService(db, TenantCredentialVault(db, tmp_path / "vault"))
    auth.initialize_admin("root", "random-password")
    existing = auth.create_user(username="alice", password="random-password")
    expiry = int(time.time()) + 60
    user, token = auth.iam_login("iam", "alice", 1, expiry)
    assert user.user_id == existing.user_id
    assert auth.verify_token(token).user_id == user.user_id
    new, _ = auth.iam_login("iam", "bob", 2, expiry)
    assert new.username == "bob" and new.role == "user"
    assert auth.iam_login("iam", "bob", 2, expiry)[0].user_id == new.user_id
    for name, uid in [("alice", 3), ("ALICE", 1), ("other", 1), ("ROOT", 4)]:
        with pytest.raises(PermissionError):
            auth.iam_login("iam", name, uid, expiry)
    auth.update_user(user.user_id, disabled=True)
    assert auth.verify_token(token) is None
    with pytest.raises(PermissionError):
        auth.iam_login("iam", "alice", 1, expiry)


def test_iam_admin_keeps_local_role_and_identity(tmp_path):
    db = tmp_path / "hub.db"
    auth = HubAuthService(db, TenantCredentialVault(db, tmp_path / "vault"))
    admin = auth.initialize_admin("admin", "random-password")
    expiry = int(time.time()) + 60
    for _ in range(2):
        user, token = auth.iam_login("iam", "admin", 1, expiry)
        assert user.user_id == admin.user_id
        assert auth.verify_token(token).is_admin
    assert auth.user_count() == 1
    for issuer, name, uid in [
        ("iam", "admin", 2),
        ("other-iam", "admin", 1),
        ("iam", "renamed", 1),
    ]:
        with pytest.raises(PermissionError):
            auth.iam_login(issuer, name, uid, expiry)
    auth.create_user(username="backup", password="random-password", role="admin")
    auth.update_user(admin.user_id, disabled=True)
    with pytest.raises(PermissionError):
        auth.iam_login("iam", "admin", 1, expiry)


def test_portal_and_private_runtime(tmp_path, monkeypatch):
    for key, host in [
        ("IAM", "iam"),
        ("PORTAL", "portal"),
        ("HDSP_MCP", "mcp"),
    ]:
        monkeypatch.setenv("DRCLAW_" + key + "_ORIGIN", "https://" + host)
    issued = []
    used = set()

    def handle(req):
        if req.url.host == "iam":
            assert req.headers["appid"] == "drclaw"
            if req.url.path.endswith("/code2token"):
                code = req.url.params["iamCode"]
                if code in used:
                    return httpx.Response(200, json={"code": 401})
                used.add(code)
                data = {"iamToken": "iam-" + code, "expiresIn": 300}
            elif req.url.path.endswith("/rest/user"):
                name = req.headers["iamtoken"][4:]
                ids = {"admin": 1, "alice": 2, "bob": 3}
                data = {"userId": ids[name], "userName": name}
            else:
                assert req.url.path.endswith("/rest/authorize/code")
                assert req.url.params["targetAppId"] == "hdsp_mcp"
                name = req.headers["iamtoken"][4:]
                issued.append(name)
                data = {"iamCode": "mcp-" + name}
            return httpx.Response(200, json={"code": 200, "data": data})
        assert req.url.host == "mcp" and "iamtoken" not in req.headers
        if req.url.path == "/auth/iam/code":
            return httpx.Response(
                200,
                json={
                    "access_token": "opaque-" + json.loads(req.content)["iamCode"],
                    "token_type": "Bearer",
                    "expires_in": 200,
                },
            )
        assert req.url.path == "/mcp" and "x-hdsp-runtime" not in req.headers
        return httpx.Response(
            200,
            text=req.headers["authorization"],
            headers={
                "mcp-session-id": "session",
            },
        )

    monkeypatch.setattr(
        control_app,
        "IamBridge",
        lambda auth: IamBridge(auth, httpx.MockTransport(handle)),
    )
    app = control_app.create_hub_app(root_dir=tmp_path)
    auth = app.state.auth_service
    admin = auth.initialize_admin("admin", "random-password")
    service = app.state.runtime_service
    vault = auth.credential_vault
    records = {}
    monkeypatch.setattr(service, "get", records.__getitem__)
    browser = TestClient(app)
    relay = TestClient(app.state.model_listener.app)
    origins = {"Origin": "https://portal"}
    assert browser.post("/sso/iam", data={"iamCode": "alice"}).status_code == 401
    assert not used
    headers = {}
    for name in ("admin", "alice", "bob"):
        result = browser.post("/sso/iam", data={"iamCode": name}, headers=origins)
        assert result.status_code == 200 and "iam-" + name not in result.text
        token = re.search(r'drclaw_iam_token","([^"]+)"', result.text)[1]
        user = auth.verify_token(token)
        assert user.username == name
        assert user.is_admin == (name == "admin")
        if user.is_admin:
            assert user.user_id == admin.user_id
        records[name] = SimpleNamespace(
            runtime_id=name,
            tenant_id=name,
            owner_user_id=user.user_id,
        )
        secret = vault.get_or_create_runtime_secret(
            tenant_id=name,
            runtime_id=name,
            name=RUNTIME_SECRET,
        )
        headers[name] = {"X-HDSP-Runtime": name, "Authorization": "Bearer " + secret}
    assert (
        browser.post("/sso/iam", data={"iamCode": "alice"}, headers=origins).status_code
        == 401
    )
    assert (
        relay.post(
            RELAY_PATH,
            headers={
                **headers["alice"],
                "X-HDSP-Runtime": "bob",
            },
        ).status_code
        == 403
    )
    for name in ("admin", "alice", "alice", "bob", "alice"):
        result = relay.post(RELAY_PATH, headers=headers[name])
        assert result.text == "Bearer opaque-mcp-" + name
        assert result.headers["mcp-session-id"] == "session"
    assert issued == ["admin", "alice", "bob"]
    auth.update_user(records["alice"].owner_user_id, disabled=True)
    assert relay.post(RELAY_PATH, headers=headers["alice"]).status_code == 403
