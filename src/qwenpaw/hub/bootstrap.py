# -*- coding: utf-8 -*-
"""Lightweight local bootstrap and 2.0->2.3 migration helpers for Dr.Claw Hub."""

from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path

from ..constant import SECRET_DIR, WORKING_DIR
from ..env_resolve import get_env
from .auth import HubAuthService, HubUser
from .credentials import TenantCredentialVault
from .models import RuntimeRecord, RuntimeState
from .registry import RuntimeRegistry

logger = logging.getLogger(__name__)

_LEGACY_MIGRATION_MARKER = ".drclaw_2_0_migrated.json"
_LEGACY_WORKING_ITEMS: tuple[str, ...] = (
    "config.json",
    "workspaces",
    "sessions",
    "memory",
    "active_skills",
    "customized_skills",
    "skill_pool",
    "plugins",
    "media",
    "openim_ws",
    "chats.json",
    "jobs.json",
    "token_usage.json",
    "HEARTBEAT.md",
)
_LEGACY_SECRET_ITEMS: tuple[str, ...] = (
    "envs.json",
    "credentials",
    ".master_key",
)


def get_hub_root() -> Path:
    """Resolve the Hub data root without loading runtime provisioners."""
    configured = get_env("DRCLAW_HUB_DIR", "").strip()
    if configured:
        return Path(configured).expanduser().resolve()
    return (WORKING_DIR / "hub").resolve()


def _auth_service() -> HubAuthService:
    """Build the lightweight authentication service for the Hub data root."""
    root_dir = get_hub_root()
    database_path = root_dir / "control.db"
    credential_vault = TenantCredentialVault(
        database_path,
        root_dir / "secrets" / ".vault_key",
    )
    return HubAuthService(
        database_path,
        credential_vault,
    )


def has_enabled_admin() -> bool:
    """Return whether Hub already has at least one active administrator."""
    return _auth_service().has_enabled_admin()


def ensure_admin_initialization_available() -> None:
    """Reject local initialization before requesting a password."""
    if _auth_service().user_count() > 0:
        raise PermissionError("Hub is already initialized.")


def initialize_hub_admin(username: str, password: str) -> HubUser:
    """Initialize the first administrator without runtime provisioners."""
    return _auth_service().initialize_admin(username, password)


def _detect_legacy_admin_username(secret_dir: Path) -> str:
    """Read username from legacy 2.0 single-user auth.json if present."""
    auth_file = secret_dir / "auth.json"
    if not auth_file.is_file():
        return ""
    try:
        data = json.loads(auth_file.read_text(encoding="utf-8"))
        user = data.get("user") if isinstance(data, dict) else None
        if isinstance(user, dict):
            return str(user.get("username") or "").strip()
    except (OSError, ValueError, TypeError):
        pass
    return ""


def _has_legacy_single_user_data(working_dir: Path) -> bool:
    """Return True when the root working_dir holds pre-Hub 2.0 user data."""
    for name in (
        "config.json",
        "workspaces",
        "sessions",
        "customized_skills",
        "active_skills",
        "skill_pool",
    ):
        candidate = working_dir / name
        if candidate.exists():
            return True
    return False


def migrate_legacy_data_to_admin_runtime(
    admin_user: HubUser,
    *,
    hub_root: Path | None = None,
    legacy_working_dir: Path | None = None,
    legacy_secret_dir: Path | None = None,
) -> bool:
    """Non-destructively copy 2.0 standalone data & custom Skills to admin runtime.

    Original files in ``legacy_working_dir`` and ``legacy_secret_dir`` are left
    untouched so a 1-minute rollback to Dr.Claw 2.0 remains possible.
    """
    resolved_hub = (hub_root or get_hub_root()).resolve()
    src_working = (legacy_working_dir or WORKING_DIR).resolve()
    src_secret = (legacy_secret_dir or SECRET_DIR).resolve()
    marker_path = resolved_hub / _LEGACY_MIGRATION_MARKER
    if marker_path.exists():
        return False

    if not _has_legacy_single_user_data(src_working):
        return False

    runtime_id = f"personal-{admin_user.user_id[:24]}"
    tenant_id = f"personal-{admin_user.user_id}"
    runtime_root = resolved_hub / "runtimes" / runtime_id
    dst_working = runtime_root / "working"
    dst_secret = runtime_root / "secrets"
    dst_backup = runtime_root / "backups"
    dst_logs = runtime_root / "logs"

    for directory in (dst_working, dst_secret, dst_backup, dst_logs):
        directory.mkdir(parents=True, exist_ok=True)

    registry = RuntimeRegistry(resolved_hub / "control.db")
    if registry.get(runtime_id) is None:
        registry.create(
            RuntimeRecord(
                runtime_id=runtime_id,
                tenant_id=tenant_id,
                owner_user_id=admin_user.user_id,
                provisioner="local",
                host="127.0.0.1",
                port=0,
                state=RuntimeState.CREATED,
                working_dir=dst_working,
                secret_dir=dst_secret,
                backup_dir=dst_backup,
                log_file=dst_logs / "app.log",
                metadata={"hub_default": True},
            ),
        )

    copied_items: list[str] = []
    for item_name in _LEGACY_WORKING_ITEMS:
        src_item = src_working / item_name
        dst_item = dst_working / item_name
        if not src_item.exists() or dst_item.exists():
            continue
        if src_item.resolve() == resolved_hub or resolved_hub.is_relative_to(
            src_item.resolve(),
        ):
            continue
        if src_item.is_dir():
            shutil.copytree(src_item, dst_item, dirs_exist_ok=True)
        else:
            shutil.copy2(src_item, dst_item)
        copied_items.append(item_name)

    for secret_name in _LEGACY_SECRET_ITEMS:
        src_sec = src_secret / secret_name
        dst_sec = dst_secret / secret_name
        if not src_sec.exists() or dst_sec.exists():
            continue
        if src_sec.is_dir():
            shutil.copytree(src_sec, dst_sec, dirs_exist_ok=True)
        else:
            shutil.copy2(src_sec, dst_sec)
        copied_items.append(f"secret:{secret_name}")

    marker_path.write_text(
        json.dumps(
            {
                "admin_user_id": admin_user.user_id,
                "admin_username": admin_user.username,
                "runtime_id": runtime_id,
                "copied_items": copied_items,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    logger.info(
        "Migrated Dr.Claw 2.0 data into Hub admin '%s' runtime (%s): %s",
        admin_user.username,
        runtime_id,
        ", ".join(copied_items),
    )
    return True


def bootstrap_container_hub() -> dict[str, object]:
    """Idempotent container startup bootstrap for multi-user Dr.Claw Hub."""
    hub_root = get_hub_root()
    hub_root.mkdir(parents=True, exist_ok=True)
    auth = _auth_service()

    created_admin = False
    used_default_password = False
    admin_user: HubUser | None = None

    if not auth.has_enabled_admin():
        username = (
            get_env("DRCLAW_AUTH_USERNAME", "").strip()
            or _detect_legacy_admin_username(SECRET_DIR)
            or "admin"
        )
        password = get_env("DRCLAW_AUTH_PASSWORD", "").strip()
        if len(password) < 8:
            password = "DrClaw@2026!"
            used_default_password = True
        admin_user = auth.initialize_admin(username, password)
        created_admin = True
    else:
        admins = [u for u in auth.list_users() if u.is_admin and not u.disabled]
        admin_user = admins[0] if admins else None

    migrated = False
    if admin_user is not None:
        migrated = migrate_legacy_data_to_admin_runtime(
            admin_user,
            hub_root=hub_root,
        )

    return {
        "hub_root": str(hub_root),
        "admin_username": admin_user.username if admin_user else "",
        "created_admin": created_admin,
        "used_default_password": used_default_password,
        "migrated_legacy_2_0": migrated,
    }
